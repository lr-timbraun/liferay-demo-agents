#!/usr/bin/env python3
"""
Creates or updates the taxonomy of one Space from a taxonomy file: one vocabulary with its category tree,
and/or the Space's tags. Then verifies the result.

  python <skill_dir>/scripts/deploy_taxonomy.py liferay/taxonomy/<slug>/taxonomy.json           Deploy and verify.
  python <skill_dir>/scripts/deploy_taxonomy.py liferay/taxonomy/<slug>/taxonomy.json --check   Validate offline.

Run it from the workspace root. The file format is documented in references/TAXONOMY_FILE_REFERENCE.md.
Everything is matched by external reference code, so running the file again updates in place.
Taxonomy lives only in Spaces: vocabularies and tags are created in the Space the file names.
A public vocabulary and its categories are made visible to guests: Liferay gives Space taxonomy no Guest
view, and the Category Facet hides categories the visitor cannot view.
"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda.rest import Liferay, error_text, quote

TAXONOMY = "/o/headless-admin-taxonomy/v1.0"
OBJECTS = "/o/object-admin/v1.0/object-definitions"
SPACES = "/o/headless-asset-library/v1.0/asset-libraries"
ERC = re.compile(r"^[A-Z][A-Z0-9_]*$")
LANGUAGE = re.compile(r"^[a-z]{2,3}-[A-Z]{2}$")


def text_map(value, where, problems, default, required=True):
    if value is None:
        if required:
            problems.append(f"{where}: is required")
        return
    if isinstance(value, str) and value.strip():
        return
    if not isinstance(value, dict) or not value or not all(isinstance(k, str) and LANGUAGE.match(k) for k in value):
        problems.append(f'{where}: must be a string or a map of translations such as {{"en-US": "..."}}')
    elif default not in value:
        problems.append(f"{where}: needs a value in the default language '{default}'")


def validate(data):
    problems = []
    if not isinstance(data, dict):
        return ["file: must be a JSON object"]
    for key in data:
        if key not in {"space", "defaultLanguage", "vocabulary", "categories", "tags"}:
            problems.append(f"file: unknown property '{key}'")
    if not isinstance(data.get("space"), str) or not ERC.match(data["space"]):
        problems.append("space: the ERC of the Space that holds the vocabulary and tags is required")
    if "vocabulary" not in data and "tags" not in data:
        problems.append("file: needs a 'vocabulary', 'tags', or both")
    default = data.get("defaultLanguage", "en-US")
    if not isinstance(default, str) or not LANGUAGE.match(default):
        problems.append("defaultLanguage: must be a language code such as 'en-US'")
    vocabulary = data.get("vocabulary")
    if vocabulary is not None:
        if not isinstance(vocabulary, dict):
            problems.append("vocabulary: must be an object")
            vocabulary = {}
        for key in vocabulary:
            if key not in {"erc", "name", "description", "visibility", "multiValued", "contentTypes"}:
                problems.append(f"vocabulary: unknown property '{key}'")
        if (
            not isinstance(vocabulary.get("erc"), str)
            or not ERC.match(vocabulary["erc"])
            or vocabulary["erc"].startswith("L_")
        ):
            problems.append("vocabulary.erc: must be uppercase letters, digits and '_' ('L_' is reserved)")
        text_map(vocabulary.get("name"), "vocabulary.name", problems, default)
        text_map(vocabulary.get("description"), "vocabulary.description", problems, default, required=False)
        if vocabulary.get("visibility", "public") not in ("public", "internal"):
            problems.append("vocabulary.visibility: must be 'public' or 'internal'")
        if not isinstance(vocabulary.get("multiValued", True), bool):
            problems.append("vocabulary.multiValued: must be true or false")
        for index, entry in enumerate(vocabulary.get("contentTypes") or []):
            if (
                not isinstance(entry, dict)
                or not isinstance(entry.get("type"), str)
                or not ERC.match(entry["type"])
                or not isinstance(entry.get("required", False), bool)
            ):
                problems.append(
                    f'vocabulary.contentTypes[{index}]: must be {{"type": "<structure or object ERC>", "required": false}}'
                )
    seen = set()
    for index, category in enumerate(data.get("categories") or []):
        where = f"categories[{index}]"
        if vocabulary is None:
            problems.append(f"{where}: categories need a vocabulary")
            break
        if not isinstance(category, dict):
            problems.append(f"{where}: must be an object")
            continue
        for key in category:
            if key not in {"erc", "parent", "name", "description"}:
                problems.append(f"{where}: unknown property '{key}'")
        if not isinstance(category.get("erc"), str) or not ERC.match(category["erc"]):
            problems.append(f"{where}.erc: must be uppercase letters, digits and '_'")
        elif category["erc"] in seen:
            problems.append(f"{where}.erc: '{category['erc']}' is defined twice")
        if category.get("parent") is not None and category["parent"] not in seen:
            problems.append(f"{where}.parent: '{category['parent']}' must be a category listed before this one")
        text_map(category.get("name"), f"{where}.name", problems, default)
        text_map(category.get("description"), f"{where}.description", problems, default, required=False)
        seen.add(category.get("erc"))
    tags = data.get("tags")
    if tags is not None and (
        not isinstance(tags, list)
        or not tags
        or not all(isinstance(n, str) and n.strip() and n == n.lower() for n in tags)
    ):
        problems.append("tags: must be a list of lowercase tag names")
    return problems


def i18n(value, default):
    return {default: value} if isinstance(value, str) else (value or {})


def tag_erc(name):
    return "TAG_" + re.sub(r"[^A-Z0-9]+", "_", name.upper()).strip("_")


def with_guest_view(permissions):
    """The permission list with Guest VIEW merged in, or None when Guest can already view."""
    roles = {p["roleName"]: set(p.get("actionIds") or []) for p in (permissions or {}).get("items", [])}
    if "VIEW" in roles.get("Guest", set()):
        return None
    roles.setdefault("Guest", set()).add("VIEW")
    return [{"roleName": role, "actionIds": sorted(actions)} for role, actions in roles.items()]


def guest_can_view(permissions):
    return any(
        p.get("roleName") == "Guest" and "VIEW" in (p.get("actionIds") or [])
        for p in (permissions or {}).get("items", [])
    )


class Deployer:
    def __init__(self, liferay, data):
        self.liferay = liferay
        self.data = data
        self.default = data.get("defaultLanguage", "en-US")

    def call(self, method, path, body=None, what=""):
        status, data = self.liferay.request(method, path, body)
        if status not in (200, 201, 204):
            sys.exit(f"Error: {what} failed (HTTP {status}): {error_text(data)}")
        return data

    def deploy(self):
        space = self.data["space"]
        status, data = self.liferay.get(f"{SPACES}/{quote(space)}")
        if status != 200:
            sys.exit(f"Error: space '{space}' does not exist; deploy its site file before this taxonomy.")
        # The taxonomy endpoints for Spaces take the Space's numeric id, not its ERC.
        self.base = f"{TAXONOMY}/asset-libraries/{data['id']}"
        if "vocabulary" in self.data:
            self.deploy_vocabulary()
        if "tags" in self.data:
            for name in self.data["tags"]:
                erc = tag_erc(name)
                self.call(
                    "PUT",
                    f"{self.base}/keywords/by-external-reference-code/{quote(erc)}",
                    {"externalReferenceCode": erc, "name": name},
                    f"saving tag '{name}'",
                )
            print(f"{len(self.data['tags'])} tags saved in space '{space}'.")

    def content_type(self, entry):
        """Liferay identifies a content type in a vocabulary by its label in the default language."""
        status, definition = self.liferay.get(f"{OBJECTS}/by-external-reference-code/{quote(entry['type'])}")
        if status != 200:
            sys.exit(f"Error: content type '{entry['type']}' does not exist; deploy the structure or object first.")
        if not definition.get("enableCategorization", False):
            sys.exit(f"Error: '{entry['type']}' does not allow categories (enableCategorization is off).")
        label = definition["label"].get(definition.get("defaultLanguageId", "en_US")) or next(
            iter(definition["label"].values())
        )
        return {"type": label, "subtype": "AllAssetSubtypes", "typeId": 0, "required": bool(entry.get("required"))}

    def deploy_vocabulary(self):
        v = self.data["vocabulary"]
        names = i18n(v["name"], self.default)
        types = [self.content_type(t) for t in v.get("contentTypes") or []] or [
            {"type": "AllAssetTypes", "subtype": "AllAssetSubtypes", "typeId": 0, "required": False}
        ]
        body = {
            "externalReferenceCode": v["erc"],
            "name": names.get(self.default),
            "name_i18n": names,
            "description_i18n": i18n(v.get("description"), self.default),
            "visibilityType": v.get("visibility", "public").upper(),
            "multiValued": v.get("multiValued", True),
            "assetTypes": types,
        }
        self.vocabulary_path = f"{self.base}/taxonomy-vocabularies/by-external-reference-code/{quote(v['erc'])}"
        vocabulary = self.call("PUT", self.vocabulary_path, body, f"saving vocabulary '{v['erc']}'")
        self.vocabulary_id = vocabulary["id"]
        self.expected_types = {t["type"] for t in types}
        print(f"Vocabulary '{v['erc']}' (id {self.vocabulary_id}) saved in space '{self.data['space']}'.")

        ids = {}
        for category in self.data.get("categories") or []:
            names = i18n(category["name"], self.default)
            body = {
                "externalReferenceCode": category["erc"],
                "name": names.get(self.default) or next(iter(names.values())),
                "name_i18n": names,
                "description_i18n": i18n(category.get("description"), self.default),
            }
            path = f"{TAXONOMY}/taxonomy-vocabularies/{self.vocabulary_id}/taxonomy-categories/by-external-reference-code/{quote(category['erc'])}"
            status, existing = self.liferay.get(path)
            if status == 200:
                saved = self.call("PUT", path, body, f"updating category '{category['erc']}'")
            elif category.get("parent"):
                # PUT ignores the parent when creating, so children are created under their parent.
                saved = self.call(
                    "POST",
                    f"{TAXONOMY}/taxonomy-categories/{ids[category['parent']]}/taxonomy-categories",
                    body,
                    f"creating category '{category['erc']}'",
                )
            else:
                saved = self.call(
                    "POST",
                    f"{TAXONOMY}/taxonomy-vocabularies/{self.vocabulary_id}/taxonomy-categories",
                    body,
                    f"creating category '{category['erc']}'",
                )
            ids[category["erc"]] = saved["id"]
        if ids:
            print(f"{len(ids)} categories saved: " + ", ".join(f"{erc} ({cid})" for erc, cid in ids.items()))
        self.category_ids = ids
        if self.public():
            granted = [
                path
                for path in [f"{TAXONOMY}/taxonomy-vocabularies/{self.vocabulary_id}"]
                + [f"{TAXONOMY}/taxonomy-categories/{cid}" for cid in ids.values()]
                if self.grant_guest_view(path)
            ]
            if granted:
                print(f"Guest view granted ({len(granted)} of the vocabulary and its {len(ids)} categories).")

    def public(self):
        return self.data["vocabulary"].get("visibility", "public") == "public"

    def grant_guest_view(self, path):
        # Space taxonomy has no Guest view by default, and the Category Facet shows guests nothing without it.
        # PUT replaces the whole permission list, so Guest VIEW is merged into the current one.
        status, permissions = self.liferay.get(f"{path}/permissions")
        if status != 200:
            sys.exit(f"Error: cannot read the permissions of {path} (HTTP {status}).")
        merged = with_guest_view(permissions)
        if merged is None:
            return False
        self.call("PUT", f"{path}/permissions", merged, f"granting Guest view on {path}")
        return True

    def verify(self):
        problems = []
        if "vocabulary" in self.data:
            status, vocabulary = self.liferay.get(self.vocabulary_path)
            if status != 200:
                return ["the vocabulary cannot be read back"]
            stored_types = {t.get("type") for t in vocabulary.get("assetTypes") or []}
            if stored_types != self.expected_types:
                problems.append(
                    f"vocabulary content types are {sorted(stored_types)}, expected {sorted(self.expected_types)}"
                )
            if self.public() and not guest_can_view(
                self.liferay.get(f"{TAXONOMY}/taxonomy-vocabularies/{self.vocabulary_id}/permissions")[1]
            ):
                problems.append("the vocabulary is public but not visible to Guest")
            for category in self.data.get("categories") or []:
                status, stored = self.liferay.get(
                    f"{TAXONOMY}/taxonomy-vocabularies/{self.vocabulary_id}/taxonomy-categories/by-external-reference-code/{quote(category['erc'])}"
                )
                if status != 200:
                    problems.append(f"category '{category['erc']}' cannot be read back")
                    continue
                if self.public() and not guest_can_view(
                    self.liferay.get(f"{TAXONOMY}/taxonomy-categories/{stored['id']}/permissions")[1]
                ):
                    problems.append(f"category '{category['erc']}' is not visible to Guest")
                parent = (stored.get("parentTaxonomyCategory") or {}).get("externalReferenceCode")
                if parent != category.get("parent"):
                    problems.append(
                        f"category '{category['erc']}' is below {parent or 'the vocabulary'}, expected {category.get('parent') or 'the vocabulary'}"
                    )
        for name in self.data.get("tags") or []:
            if self.liferay.get(f"{self.base}/keywords/by-external-reference-code/{quote(tag_erc(name))}")[0] != 200:
                problems.append(f"tag '{name}' cannot be read back")
        return problems


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", help="the taxonomy file (liferay/taxonomy/<slug>/taxonomy.json)")
    parser.add_argument("--check", action="store_true", help="validate the file offline, without Liferay")
    args = parser.parse_args()
    try:
        data = json.loads(Path(args.file).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        sys.exit(f"Error: cannot read {args.file}: {error}")
    problems = validate(data)
    if problems:
        print(f"Error: {args.file} has {len(problems)} problem(s):")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    summary = f"{len(data.get('categories') or [])} categories, {len(data.get('tags') or [])} tags"
    if args.check:
        print(f"OK: {args.file} is valid ({summary}). Liferay was not contacted.")
        return
    deployer = Deployer(Liferay(), data)
    deployer.deploy()
    problems = deployer.verify()
    if problems:
        print("Error: the taxonomy was sent but does not match the file:")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    facet = f" Category Facet reference: {data['space']}&&{data['vocabulary']['erc']}" if data.get("vocabulary") else ""
    print(f"Taxonomy deployed and verified ({summary}).{facet}")


if __name__ == "__main__":
    main()
