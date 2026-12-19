#!/usr/bin/env python3
"""
Creates or updates the entries of one object from an entries file, then verifies them.

  python <skill_dir>/scripts/deploy_entries.py liferay/objects/<erc>/entries.json            Deploy and verify.
  python <skill_dir>/scripts/deploy_entries.py liferay/objects/<erc>/entries.json --check    Validate offline.
  python <skill_dir>/scripts/deploy_entries.py liferay/objects/<erc>/entries.json --verify   Compare, write nothing.

Run it from the workspace root, after create-object-definition.py has deployed the object. The file is checked
against the definition file next to it (definition.json); references/ENTRIES_FILE_REFERENCE.md documents both.

Entries are matched by external reference code. An entry that already holds the file's values is left alone,
because every update of an entry restarts its workflow; a changed value is written again, so editing the file and
running it again patches the entries, and an interrupted run continues where it stopped.
"""

import argparse
import base64
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import languages, objects, personas
from lda.objects import DEFINITIONS
from lda.rest import Liferay, error_text, quote

USERS = "/o/headless-admin-user/v1.0/user-accounts"
DOCUMENTS = "/o/headless-delivery/v1.0/documents"


class Stop(Exception):
    pass


class Entries:
    def __init__(self, liferay, data, base_dir):
        self.liferay = liferay
        self.data = data
        self.base_dir = Path(base_dir)
        status, definition = liferay.get(f"{DEFINITIONS}/by-external-reference-code/{quote(data['object'])}")
        if status != 200:
            raise Stop(f"object '{data['object']}' does not exist; deploy its definition file first")
        if (definition.get("status") or {}).get("label") != "approved":
            raise Stop(f"object '{data['object']}' is not published; run its definition file again")
        self.definition = definition
        self.fields = {f["name"]: f for f in definition.get("objectFields") or []}
        self.check_fields()
        base = definition["restContextPath"]
        self.base = f"{base}/scopes/{quote(data['site'])}" if data.get("site") else base
        self.users = {}
        self.related = {}
        self.demo_day = demo_day_fields(self.base_dir / "demo-day.json")

    def check_fields(self):
        """Refuses the file before anything is sent when an entry sets a field the object in Liferay does not have:
        the file was checked against the definition file, which may not be deployed (or may have been refused)."""
        missing = [
            (entry["erc"], name)
            for entry in self.data["entries"]
            for name in entry.get("values", {})
            if name not in self.fields
        ]
        if missing:
            lines = "\n".join(f"  - entry '{erc}': field '{name}'" for erc, name in missing)
            custom = sorted(name for name, field in self.fields.items() if not field.get("system"))
            raise Stop(
                f"object '{self.data['object']}' in Liferay has no field for {len(missing)} value(s) of the file; "
                f"nothing was sent:\n{lines}\n"
                f"Its fields: {', '.join(custom)}. Deploy the definition file first "
                "(create-object-definition.py) and fix what it refuses, or correct the field names in the entries file."
            )

    def path(self, erc):
        return f"{self.base}/by-external-reference-code/{quote(erc)}"

    def get(self, erc):
        status, stored = self.liferay.get(self.path(erc))
        if status == 200:
            return stored
        if status == 404:
            return None
        raise Stop(f"cannot read entry '{erc}' (HTTP {status}): {error_text(stored)}")

    # ---- what the file says, in Liferay's terms ----------------------------------------------------------------

    def parent_field(self, relationship):
        field = objects.relationship_field(self.definition, relationship)
        if field is None:
            raise Stop(
                f"object '{self.data['object']}' is not the child of a relationship '{relationship}'; "
                "deploy the definition file that declares it first"
            )
        return field[: -len("Id")] + "ERC"

    def check_links(self, relationship):
        found = next(
            (r for r in self.definition.get("objectRelationships") or [] if r.get("name") == relationship), None
        )
        if found is None or found.get("type") != "manyToMany":
            raise Stop(
                f"'{relationship}' is not a many-to-many relationship of '{self.data['object']}' "
                "(links are set on the object that declares the relationship)"
            )

    def differences(self, entry, stored):
        """What differs between the file's entry and the stored one: (field, expected, found) for each difference
        (empty: unchanged)."""
        if stored is None:
            return [("(new)", None, None)]
        changed = []
        for name, value in entry.get("values", {}).items():
            field = self.fields.get(name)
            if field is None:
                raise Stop(f"entry '{entry['erc']}': '{name}' is not a field of '{self.data['object']}' in Liferay")
            if name in self.demo_day.get(entry["erc"], ()):
                continue  # demo_day.py moves this date relative to the demo day
            if field.get("businessType") == "Attachment":
                if not self.same_file(stored.get(name), value):
                    changed.append((name, value, (stored.get(name) or {}).get("name")))
            elif field.get("localized") and isinstance(value, dict):
                held = languages.by_language_id(stored.get(f"{name}_i18n"))
                if not languages.covers(held, value):
                    changed.append((name, value, held))
            elif not objects.stored_matches(field, value, stored.get(name)):
                changed.append((name, value, stored.get(name)))
        for relationship, parent in entry.get("parents", {}).items():
            if stored.get(self.parent_field(relationship)) != parent:
                changed.append((relationship, parent, stored.get(self.parent_field(relationship))))
        return changed

    def same_file(self, stored, path):
        """Whether the stored attachment is the local file: Liferay stores a second copy for every upload."""
        if not isinstance(stored, dict) or not stored.get("id"):
            return False
        content = (self.base_dir / path).read_bytes()
        status, document = self.liferay.get(f"{DOCUMENTS}/{stored['id']}?nestedFields=contentValue")
        if status == 200 and document.get("contentValue"):
            return base64.b64decode(document["contentValue"]) == content
        return stored.get("name") == Path(path).name  # the file cannot be read back: compare its name

    def body(self, entry, stored):
        body = {"externalReferenceCode": entry["erc"]}
        for name, value in entry.get("values", {}).items():
            if stored is not None and name in self.demo_day.get(entry["erc"], ()):
                continue
            field = self.fields[name]
            if field.get("businessType") == "Attachment":
                if self.same_file(stored.get(name) if stored else None, value):
                    body[name] = stored[name]["id"]
                else:
                    content = (self.base_dir / value).read_bytes()
                    body[name] = {"name": Path(value).name, "fileBase64": base64.b64encode(content).decode()}
            elif field.get("localized") and isinstance(value, dict):
                body[name] = value.get("en_US") or next(iter(value.values()))
                body[f"{name}_i18n"] = value
            else:
                body[name] = value
        for relationship, parent in entry.get("parents", {}).items():
            body[self.parent_field(relationship)] = parent
        return body

    # ---- deploying ---------------------------------------------------------------------------------------------

    def client_for(self, owner):
        try:
            return personas.client(self.liferay, owner)
        except personas.PersonaError as error:
            raise Stop(f"owner {owner}: {error}") from None

    def deploy(self):
        counts = {"created": 0, "updated": 0, "unchanged": 0}
        for entry in self.data["entries"]:
            for relationship in entry.get("links", {}):
                self.check_links(relationship)
            stored = self.get(entry["erc"])
            changed = self.differences(entry, stored)
            if changed:
                owner = entry.get("owner") if stored is None else None
                client = self.client_for(owner) if owner else self.liferay
                status, saved = client.request("PUT", self.path(entry["erc"]), self.body(entry, stored))
                if status in (401, 403) and owner:
                    raise Stop(
                        f"entry '{entry['erc']}': {owner} may not add entries of '{self.data['object']}' "
                        f"(HTTP {status}); give their role the add permission (role file), deploy it and run again"
                    )
                if status != 200:
                    raise Stop(f"entry '{entry['erc']}' was refused (HTTP {status}): {error_text(saved)}")
                kind = "created" if stored is None else "updated"
                counts[kind] += 1
                note = (
                    f" ({', '.join(c[0] for c in changed)})"
                    if stored is not None
                    else (f" as {owner}" if owner else "")
                )
                print(f"Entry '{entry['erc']}' {kind}{note}.")
                for transition in entry.get("transitions", []):
                    self.take(entry["erc"], saved["id"], transition)
            else:
                counts["unchanged"] += 1
                if stored is not None and entry.get("owner") and not self.owned_by(stored, entry["owner"]):
                    print(
                        f"Note: entry '{entry['erc']}' exists and belongs to someone else; owners are set only at creation."
                    )
            self.link(entry)
        return counts

    def link(self, entry):
        # By ids: the ERC routes answer 404 (link) and 500 (list) for relationships to system objects such as
        # L_USER on 2026.Q4.3 (upstream issue #253 in the LDA repository); they work only between custom objects
        for relationship, related in entry.get("links", {}).items():
            have = self.linked(entry["erc"], relationship)
            for erc in related:
                if erc in have:
                    continue
                own, other = self.entry_id(entry["erc"]), self.related_id(relationship, erc)
                status, data = self.liferay.request("PUT", f"{self.base_id()}/{own}/{relationship}/{other}")
                if status not in (200, 204):
                    raise Stop(
                        f"entry '{entry['erc']}': cannot link '{erc}' through '{relationship}' (HTTP {status}): "
                        f"{error_text(data)}"
                    )
                print(f"Entry '{entry['erc']}' linked to '{erc}' ({relationship}).")

    def base_id(self):
        return self.definition["restContextPath"]

    def entry_id(self, erc):
        stored = self.get(erc)
        if stored is None:
            raise Stop(f"entry '{erc}' does not exist")
        return stored["id"]

    def related_id(self, relationship, erc):
        found = next(r for r in self.definition.get("objectRelationships") or [] if r.get("name") == relationship)
        other = found["objectDefinitionExternalReferenceCode2"]
        if other not in self.related:
            status, data = self.liferay.get(f"{DEFINITIONS}/by-external-reference-code/{quote(other)}")
            if status != 200:
                raise Stop(f"related object '{other}' cannot be read (HTTP {status})")
            rest = data["restContextPath"]
            if data.get("scope") == "site" and self.data.get("site"):
                rest = f"{rest}/scopes/{quote(self.data['site'])}"
            self.related[other] = rest
        status, data = self.liferay.get(f"{self.related[other]}/by-external-reference-code/{quote(erc)}")
        if status != 200:
            raise Stop(
                f"'{erc}' does not exist in '{other}' (HTTP {status}); deploy it first, then run this file again"
            )
        return data["id"]

    def linked(self, erc, relationship):
        stored = self.get(erc)
        if stored is None:
            return set()
        status, data = self.liferay.get(f"{self.base_id()}/{stored['id']}/{relationship}?pageSize=500")
        if status != 200:
            raise Stop(f"cannot read the '{relationship}' links of entry '{erc}' (HTTP {status}): {error_text(data)}")
        return {item.get("externalReferenceCode") for item in data.get("items") or []}

    def take(self, erc, entry_id, transition):
        try:
            print(objects.take_transition(self.liferay, erc, entry_id, transition))
        except objects.WorkflowError as error:
            raise Stop(str(error)) from None

    # ---- verifying (read only) ---------------------------------------------------------------------------------

    def user_id(self, email):
        if email not in self.users:
            status, user = self.liferay.get(f"{USERS}/by-email-address/{quote(email)}")
            self.users[email] = user.get("id") if status == 200 else None
        return self.users[email]

    def owned_by(self, stored, email):
        return (stored.get("creator") or {}).get("id") == self.user_id(email)

    def verify(self, has_workflow):
        problems = []
        for entry in self.data["entries"]:
            erc = entry["erc"]
            stored = self.get(erc)
            if stored is None:
                problems.append(f"entry '{erc}' does not exist")
                continue
            for name, expected, found in self.differences(entry, stored):
                problems.append(f"entry '{erc}': {name} is {found!r}, expected {expected!r}")
            for relationship, related in entry.get("links", {}).items():
                missing = set(related) - self.linked(erc, relationship)
                if missing:
                    problems.append(f"entry '{erc}': not linked to {sorted(missing)} through '{relationship}'")
            if entry.get("owner") and not self.owned_by(stored, entry["owner"]):
                problems.append(
                    f"entry '{erc}' belongs to {(stored.get('creator') or {}).get('name')}, not {entry['owner']}"
                )
            expected = entry.get("status")
            if expected is None and not entry.get("transitions"):
                expected = "pending" if has_workflow else "approved"
            found = (stored.get("status") or {}).get("label")
            # Liferay sets the status a moment after the last transition (after a join, for example).
            for _ in range(5 if expected and found == "pending" and expected != "pending" else 0):
                time.sleep(2)
                found = ((self.get(erc) or {}).get("status") or {}).get("label")
                if found == expected:
                    break
            if expected and found != expected:
                problems.append(f"entry '{erc}' is {found}, expected {expected}")
        return problems


def demo_day_fields(path):
    """entry ERC -> the date fields the demo-day file next to the entries file moves (they are not reset)."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {
        e["erc"]: set(e.get("dates") or {})
        for e in data.get("entries") or []
        if isinstance(e, dict) and isinstance(e.get("erc"), str)
    }


def load(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        sys.exit(f"Error: cannot read {path}: {error}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", help="the entries file (liferay/objects/<erc>/entries.json)")
    parser.add_argument("--definition", help="the object's definition file (default: definition.json next to it)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="validate the file offline, without Liferay")
    mode.add_argument("--verify", action="store_true", help="compare Liferay with the file and write nothing")
    args = parser.parse_args()
    path = Path(args.file)
    definition_path = Path(args.definition) if args.definition else path.parent / "definition.json"
    data, definition = load(path), load(definition_path)
    problems = objects.validate_definition(definition)
    if problems:
        sys.exit(f"Error: {definition_path.as_posix()} is not valid; run create-object-definition.py --check on it.")
    problems = objects.validate_entries(data, definition, path.parent)
    if problems:
        print(f"Error: {args.file} has {len(problems)} problem(s):")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    count = len(data["entries"])
    if args.check:
        print(f"OK: {args.file} is valid ({count} entries of '{data['object']}'). Liferay was not contacted.")
        return
    has_workflow = bool(definition.get("workflow"))
    try:
        entries = Entries(Liferay(), data, path.parent)
        if not args.verify:
            counts = entries.deploy()
        problems = entries.verify(has_workflow)
    except Stop as error:
        sys.exit(f"Error: {error}")
    if problems:
        heading = "differs from the file" if args.verify else "was sent but does not match the file"
        print(f"Error: object '{data['object']}' {heading} in {len(problems)} point(s):")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    if args.verify:
        print(f"All {count} entries of '{data['object']}' match {args.file}. Nothing was changed.")
        return
    print(
        f"{count} entries of '{data['object']}' deployed and verified "
        f"({counts['created']} created, {counts['updated']} updated, {counts['unchanged']} unchanged)."
    )


if __name__ == "__main__":
    main()
