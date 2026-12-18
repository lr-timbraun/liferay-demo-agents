#!/usr/bin/env python3
"""
Creates or updates one object definition from a definition file, with its picklists, relationships, workflow link
and guest permissions, publishes it and verifies the result.

  python <skill_dir>/scripts/create-object-definition.py liferay/objects/<erc>/definition.json            Deploy and verify.
  python <skill_dir>/scripts/create-object-definition.py liferay/objects/<erc>/definition.json --check    Validate offline.
  python <skill_dir>/scripts/create-object-definition.py liferay/objects/<erc>/definition.json --verify   Compare, write nothing.
  python <skill_dir>/scripts/create-object-definition.py --new --name AcmeTicket --erc ACME_TICKET          Start from the template.

Run it from the workspace root. The file is Liferay's object definition payload plus LDA's own keys (picklists,
workflow, workflowSites, guestView, guestAdd); references/DEFINITION_FILE_REFERENCE.md documents it. Everything is
matched by external reference code, so running the file again adds what is missing and changes nothing else.
"""

import argparse
import copy
import json
import sys
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import access_policies, languages, objects, roles, workflows
from lda.objects import DEFINITIONS, PICKLISTS, WORKFLOW
from lda.rest import Liferay, error_text, quote

TEMPLATE = Path(__file__).resolve().parents[1] / "templates"

# Guests of an object with guestView or guestAdd read its picklists (custom elements, fragments with restClient).
# They need both: VIEW on every picklist, a company-scope rule that also covers picklists created later, and a
# default Service Access Policy entry for the read methods, without which Liferay answers 403 to every visitor who
# is not signed in. Page forms list picklist options without either (rendered on the server). Verified on 2026.Q4.3.
PICKLIST_RESOURCE = "com.liferay.list.type.model.ListTypeDefinition"
PICKLIST_POLICY = "LDA_GUEST_PICKLISTS"
PICKLIST_POLICY_TITLE = "LDA: guests read picklists"
_LIST_TYPE = "com.liferay.headless.admin.list.type.internal.resource.v1_0."
PICKLIST_SIGNATURES = (
    _LIST_TYPE + "ListTypeDefinitionResourceImpl#getListTypeDefinition",
    _LIST_TYPE + "ListTypeDefinitionResourceImpl#getListTypeDefinitionByExternalReferenceCode",
    _LIST_TYPE + "ListTypeDefinitionResourceImpl#getListTypeDefinitionsPage",
    _LIST_TYPE + "ListTypeEntryResourceImpl#getListTypeDefinitionByExternalReferenceCodeListTypeEntriesPage",
    _LIST_TYPE + "ListTypeEntryResourceImpl#getListTypeDefinitionListTypeEntriesPage",
    _LIST_TYPE + "ListTypeEntryResourceImpl#getListTypeEntry",
)


class Stop(Exception):
    """A deploy step failed: the message says what to do."""


def plan_workflow_links(places, links, name, version, class_names):
    """Which links of an object fit, which to detach, and which places need a new link.

    places: (ERC, body) for each place the workflow must be linked (Deployer.workflow_links); links: every stored
    workflow link; class_names: the class names a link of this object can carry (by name and by numeric id). A link
    fits when it names the workflow at its current version, with the object's class name, in that place. Every other
    link of the object is detached: a link of another workflow, a stale version, a link by numeric id, or a link in a
    place the object does not use. Returns (fitting links, links to detach, places without a fitting link)."""
    own = [link for link in links if link.get("className") in class_names]
    fitting, missing = [], []
    for erc, body in places:
        site = body.get("groupExternalReferenceCode", "")
        found = next(
            (x for x in own if workflows.fits(x, body["className"], site, name, version) and x not in fitting), None
        )
        if found is None:
            missing.append((erc, body))
        else:
            fitting.append(found)
    return fitting, [link for link in own if link not in fitting], missing


class Deployer:
    def __init__(self, liferay, data):
        self.liferay = liferay
        self.data = data
        self.erc = data["externalReferenceCode"]
        self.pending = []  # steps that wait for something another task deploys

    # ---- reading -----------------------------------------------------------------------------------------------

    def definition(self, erc=None):
        status, data = self.liferay.get(f"{DEFINITIONS}/by-external-reference-code/{quote(erc or self.erc)}")
        if status == 200:
            return data
        if status == 404:
            return None
        raise Stop(f"cannot read object '{erc or self.erc}' (HTTP {status}): {error_text(data)}")

    def call(self, method, path, body=None, what=""):
        status, data = self.liferay.request(method, path, body)
        if status not in (200, 201, 204):
            raise Stop(f"{what} failed (HTTP {status}): {error_text(data)}")
        return data

    def missing_references(self):
        """Picklists that exist neither in this file nor in Liferay (read only)."""
        missing = []
        own = {p["externalReferenceCode"] for p in self.data.get("picklists") or []}
        for field in self.data["objectFields"]:
            picklist = field.get("listTypeDefinitionExternalReferenceCode")
            if picklist and picklist not in own:
                status, _ = self.liferay.get(f"{PICKLISTS}/by-external-reference-code/{quote(picklist)}")
                if status != 200:
                    missing.append(
                        f"field '{field['name']}': picklist {picklist} does not exist; add it to 'picklists' "
                        "(Liferay accepts the field and leaves it without values)"
                    )
        return missing

    # ---- deploying ---------------------------------------------------------------------------------------------

    def deploy(self):
        missing = self.missing_references()
        if missing:
            raise Stop("; ".join(missing))
        for picklist in self.data.get("picklists") or []:
            self.deploy_picklist(picklist)
        stored = self.deploy_definition()
        # Relationships before publishing: account restriction needs the relationship to L_ACCOUNT on the draft
        for relationship in self.data.get("objectRelationships") or []:
            self.deploy_relationship(relationship)
        if self.data.get("accountEntryRestricted"):
            self.restrict_to_accounts(stored)
        if (stored.get("status") or {}).get("label") != "approved":
            self.call("POST", f"{DEFINITIONS}/{stored['id']}/publish", what=f"publishing '{self.erc}'")
            print(f"Object '{self.erc}' published.")
        stored = self.deploy_flags(self.definition())
        self.deploy_validation_rules(stored)
        if self.data.get("workflow"):
            self.deploy_workflow(stored)
        for resource, action, what in self.guest_rules(stored):
            self.grant_guest(resource, action, what)
        if self.guest_picklists():
            self.open_picklists_to_guests()
        return stored

    def deploy_flags(self, stored):
        """Sets the feature switches that differ from the file. The create call drops enableObjectEntryHistory
        (2026.Q4.3, #288) and a PATCH with only the switches sets them and keeps everything else; the stored settings
        go along, because a PATCH without them may clear them. Returns the definition as stored afterwards."""
        changes = objects.flag_differences(self.data, stored)
        if not changes:
            return stored
        body = dict(changes)
        if stored.get("objectDefinitionSettings"):
            body["objectDefinitionSettings"] = stored["objectDefinitionSettings"]
        self.call("PATCH", f"{DEFINITIONS}/{stored['id']}", body, f"setting the features of '{self.erc}'")
        print(f"Object '{self.erc}': " + ", ".join(f"{k} {str(v).lower()}" for k, v in sorted(changes.items())) + ".")
        return self.definition()

    def guest_rules(self, stored):
        """The Guest permissions the file asks for, as (resource, action, what): each one a company-scope rule.

        Liferay checks a role's company-scope permission on the object's class name when an entry is read, so
        guestView covers entries created later by forms, users or microservices, and LDA never grants Guest anything
        on single entries (verified on 2026.Q4.3, #326). ADD_OBJECT_ENTRY belongs to the object's portlet resource."""
        rules = []
        if self.data.get("guestView"):
            rules.append((stored["className"], "VIEW", "view the entries"))
        if self.data.get("guestAdd"):
            rules.append((f"com.liferay.object#{stored['id']}", "ADD_OBJECT_ENTRY", "add entries"))
        if self.guest_picklists():
            rules.append((PICKLIST_RESOURCE, "VIEW", "read picklists"))
        return rules

    def guest_picklists(self):
        """The ERCs of the picklists guests must read: those of the picklist fields, when guests view or add."""
        if not (self.data.get("guestView") or self.data.get("guestAdd")):
            return []
        return sorted(
            {
                f["listTypeDefinitionExternalReferenceCode"]
                for f in self.data["objectFields"]
                if f.get("listTypeDefinitionExternalReferenceCode")
            }
        )

    def company_id(self):
        company = roles.company_id(roles.find(self.liferay, "Guest")) or roles.company_id(
            roles.find(self.liferay, "User")
        )
        if company is None:
            raise Stop("cannot determine the instance's company id")
        return company

    def open_picklists_to_guests(self):
        try:
            done = access_policies.ensure(
                self.liferay, self.company_id(), PICKLIST_POLICY, PICKLIST_POLICY_TITLE, PICKLIST_SIGNATURES
            )
        except access_policies.PolicyError as error:
            raise Stop(str(error)) from None
        print(
            f"Service Access Policy '{PICKLIST_POLICY}' lets guests call the picklist API"
            + (f" ({done})." if done else " (already in place).")
        )

    def account_field(self):
        """The relationship field that ties each entry to an account (from the relationship with L_ACCOUNT)."""
        stored = self.definition()
        for relationship in self.data.get("objectRelationships") or []:
            if objects.relationship_ends(relationship, self.erc) == ("L_ACCOUNT", self.erc):
                return objects.relationship_field(stored, relationship["name"])
        return None

    def restrict_to_accounts(self, stored):
        field = self.account_field()
        if stored.get("accountEntryRestricted") and stored.get("accountEntryRestrictedObjectFieldName") == field:
            return
        if (stored.get("status") or {}).get("label") == "approved":
            raise Stop(
                f"object '{self.erc}' is published without account restriction; Liferay sets it only before "
                "publishing. Delete the object in Liferay (its entries too) and run this file again"
            )
        self.call(
            "PATCH",
            f"{DEFINITIONS}/{stored['id']}",
            {"accountEntryRestricted": True, "accountEntryRestrictedObjectFieldName": field},
            f"restricting '{self.erc}' to accounts",
        )
        print(f"Object '{self.erc}': entries restricted to their account ({field}).")

    def deploy_validation_rules(self, stored):
        held = {_first(r.get("name") or {"": ""}) for r in stored.get("objectValidationRules") or []}
        for rule in self.data.get("objectValidationRules") or []:
            if _first(rule["name"]) in held:
                print(f"Validation rule '{_first(rule['name'])}' up to date.")
                continue
            self.call(
                "POST",
                f"{DEFINITIONS}/{stored['id']}/object-validation-rules",
                rule,
                f"adding validation rule '{_first(rule['name'])}'",
            )
            print(f"Validation rule '{_first(rule['name'])}' added to '{self.erc}'.")

    def deploy_picklist(self, picklist):
        erc = picklist["externalReferenceCode"]
        path = f"{PICKLISTS}/by-external-reference-code/{quote(erc)}"
        status, stored = self.liferay.get(path)
        wanted = {i["key"]: i["name_i18n"] for i in picklist["listTypeEntries"]}
        if status == 200:
            held = {i["key"]: i.get("name_i18n") or {} for i in stored.get("listTypeEntries") or []}
            names = stored.get("name_i18n") or {}
            if all(_covers(held.get(k), v) for k, v in wanted.items()) and _covers(names, picklist["name_i18n"]):
                print(f"Picklist '{erc}' up to date.")
                return
        body = {
            "externalReferenceCode": erc,
            "name": _first(picklist["name_i18n"]),
            "name_i18n": picklist["name_i18n"],
            "listTypeEntries": [
                {"key": key, "name": _first(names), "name_i18n": names} for key, names in wanted.items()
            ],
        }
        if status == 200:  # keep items the file no longer lists: entries may still store their keys
            body["listTypeEntries"] += [
                {"key": i["key"], "name": i.get("name"), "name_i18n": languages.by_language_id(i.get("name_i18n"))}
                for i in stored.get("listTypeEntries") or []
                if i["key"] not in wanted
            ]
        self.call("PUT", path, body, f"saving picklist '{erc}'")
        print(f"Picklist '{erc}' saved ({len(wanted)} items).")

    def payload(self):
        body = {k: copy.deepcopy(v) for k, v in self.data.items() if k in objects.DEFINITION_KEYS}
        body.pop("objectRelationships", None)  # created from the parent's side afterwards (see deploy_relationship)
        body.pop("accountEntryRestricted", None)  # set once the relationship to L_ACCOUNT exists
        body.pop("accountEntryRestrictedObjectFieldName", None)
        body.setdefault("active", True)
        body.setdefault("scope", "company")
        body.update({k: v for k, v in objects.wanted_flags(self.data).items() if k not in body})  # portlet: false
        return body

    def deploy_definition(self):
        stored = self.definition()
        if stored is None:
            created = self.call("POST", DEFINITIONS, self.payload(), f"creating object '{self.erc}'")
            print(f"Object '{self.erc}' created (id {created['id']}).")
            for rule in self.data.get("objectValidationRules") or []:
                print(f"Validation rule '{_first(rule['name'])}' added to '{self.erc}'.")
            return created
        problems = []
        if stored.get("name") != self.data["name"]:
            problems.append(
                f"[liferay-objects.fixed-after-publishing] its name is '{stored.get('name')}' in Liferay; a name cannot change"
            )
        if stored.get("scope") != self.data.get("scope", "company"):
            problems.append(
                f"[liferay-objects.fixed-after-publishing] its scope is '{stored.get('scope')}' in Liferay; a scope cannot change after publishing"
            )
        separator = self.data.get("friendlyURLSeparator")
        if separator and stored.get("friendlyURLSeparator") != separator:
            problems.append(
                f"[liferay-objects.url-separator-fixed] it uses the URL separator '{stored.get('friendlyURLSeparator')}'; changing it breaks every entry URL"
            )
        held = {f["name"]: f for f in stored.get("objectFields") or []}
        for field in self.data["objectFields"]:
            current = held.get(field["name"])
            if current is None:
                continue
            for key, label in (("businessType", "type"), ("required", "mandatory setting")):
                want = field.get(key, False) if key == "required" else field[key]
                if current.get(key) != want:
                    problems.append(
                        f"[liferay-objects.fixed-after-publishing] field '{field['name']}' has {label} {current.get(key)!r} in Liferay, the file says {want!r}; "
                        f"a field's {label} cannot change after publishing (use a new field name)"
                    )
        if problems:
            raise Stop(f"object '{self.erc}' exists, but " + "; ".join(problems))
        for field in self.data["objectFields"]:
            current = held.get(field["name"])
            if current is not None and "label" in field and not _covers(current.get("label"), field["label"]):
                self.call(
                    "PATCH",
                    f"/o/object-admin/v1.0/object-fields/{current['id']}",
                    {"label": field["label"]},
                    f"relabeling field '{field['name']}'",
                )
                print(f"Field '{field['name']}' of '{self.erc}' relabeled.")
            if current is None:
                self.call(
                    "POST", f"{DEFINITIONS}/{stored['id']}/object-fields", field, f"adding field '{field['name']}'"
                )
                print(f"Field '{field['name']}' added to '{self.erc}'.")
        changes = {
            k: self.data[k] for k in objects.UPDATABLE if k in self.data and not _same(self.data[k], stored.get(k))
        }
        if changes:
            if stored.get("objectDefinitionSettings"):  # a PATCH without them may clear them (#288)
                changes["objectDefinitionSettings"] = stored["objectDefinitionSettings"]
            self.call("PATCH", f"{DEFINITIONS}/{stored['id']}", changes, f"updating '{self.erc}'")
            changes.pop("objectDefinitionSettings", None)
            print(f"Object '{self.erc}': {', '.join(sorted(changes))} updated.")
        print(f"Object '{self.erc}' up to date.")
        return self.definition()

    def deploy_relationship(self, relationship):
        parent_erc, child_erc = objects.relationship_ends(relationship, self.erc)
        name = relationship["name"]
        parent, child = self.definition(parent_erc), self.definition(child_erc)
        absent = [e for e, d in ((parent_erc, parent), (child_erc, child)) if d is None]
        if absent:
            self.pending.append(
                f"relationship '{name}' waits for object(s) {absent}; deploy them, then run this file again"
            )
            return
        current = next((r for r in parent.get("objectRelationships") or [] if r.get("name") == name), None)
        if current is not None:
            if (
                current.get("type") != relationship["type"]
                or current.get("objectDefinitionExternalReferenceCode2") != child_erc
            ):
                raise Stop(
                    f"relationship '{name}' of '{parent_erc}' exists as {current.get('type')} to "
                    f"{current.get('objectDefinitionExternalReferenceCode2')}; a relationship cannot change"
                )
            print(f"Relationship '{name}' ({parent_erc} -> {child_erc}) up to date.")
            return
        # Posted on the parent: in a creation payload Liferay makes the new object the parent, whatever side 1 says
        body = {
            "name": name,
            "label": relationship["label"],
            "type": relationship["type"],
            "deletionType": relationship.get("deletionType", "cascade"),
            "objectDefinitionExternalReferenceCode2": child_erc,
        }
        try:
            self.call(
                "POST",
                f"{DEFINITIONS}/by-external-reference-code/{quote(parent_erc)}/object-relationships",
                body,
                f"creating relationship '{name}'",
            )
        except Stop as error:
            if "same name" in str(error) or "already an object relationship" in str(error):
                raise Stop(
                    f"{error} A relationship name must be unique on both objects, and system objects such as "
                    f"L_USER hold every relationship to them: name it after this object, e.g. "
                    f"'{self.data['name'][0].lower() + self.data['name'][1:]}{name[0].upper() + name[1:]}'."
                ) from None
            raise
        print(f"Relationship '{name}' ({parent_erc} -> {child_erc}) created.")

    def workflow_links(self, stored):
        """(link ERC, link body without version) for each place the workflow must be linked."""
        base = {"className": stored["className"], "workflowDefinitionName": self.data["workflow"]}
        if stored.get("scope") == "site":
            return [
                (f"{self.erc}_WORKFLOW_{site}", dict(base, groupExternalReferenceCode=site))
                for site in self.data["workflowSites"]
            ]
        return [(f"{self.erc}_WORKFLOW", dict(base, groupId=0))]

    def class_names(self, stored):
        """The class names a workflow link of this object can carry: its own, and the numeric id Liferay accepts."""
        return {stored["className"], f"com.liferay.object.model.ObjectDefinition#{stored['id']}"}

    def stored_links(self):
        """Every workflow link of every workflow definition."""
        status, data = self.liferay.get(f"{WORKFLOW}/workflow-definitions?pageSize=200")
        if status != 200:
            raise Stop(f"cannot read the workflow definitions (HTTP {status}): {error_text(data)}")
        links = []
        for workflow in data.get("items") or []:
            status, found = self.liferay.get(
                f"{WORKFLOW}/workflow-definitions/{workflow['id']}/workflow-definition-links?pageSize=200"
            )
            if status != 200:
                raise Stop(f"cannot read the links of workflow '{workflow.get('name')}' (HTTP {status})")
            links += found.get("items") or []
        return links

    def deploy_workflow(self, stored):
        name = self.data["workflow"]
        status, workflow = self.liferay.get(f"{WORKFLOW}/workflow-definitions/by-name/{quote(name)}")
        if status != 200:
            self.pending.append(f"workflow '{name}' does not exist; deploy it, then run this file again")
            return
        version = int(workflow.get("version") or 1)
        _, detach, missing = plan_workflow_links(
            self.workflow_links(stored), self.stored_links(), name, version, self.class_names(stored)
        )
        # Detach first: with two links for one place, entries may follow the wrong one
        for link in detach:
            self.detach_link(link)
        for erc, body in missing:
            self.create_link(dict(workflow, version=version), erc, body)
        if not detach and not missing:
            print(f"Workflow '{name}' is already linked to '{self.erc}'.")

    def detach_link(self, link):
        what = f"{link.get('workflowDefinitionName')} version {link.get('workflowDefinitionVersion')}"
        body = workflows.detached(link)
        if body is None:
            raise Stop(
                f"object '{self.erc}' has a workflow link without an external reference code ({what}); "
                "remove it in Process Builder > Configuration, then run this file again"
            )
        erc = body["externalReferenceCode"]
        self.call(
            "PUT",
            f"{WORKFLOW}/workflow-definition-links/by-external-reference-code/{quote(erc)}",
            body,
            f"detaching workflow link {erc}",
        )
        print(f"Workflow link {erc} ({what}) detached from '{self.erc}'.")

    def create_link(self, workflow, erc, body):
        try:
            workflows.post_link(self.liferay, workflow, body, erc)
        except workflows.LinkError as error:
            raise Stop(str(error)) from None
        where = body.get("groupExternalReferenceCode") or "the whole instance"
        print(f"Workflow '{workflow['name']}' (version {workflow['version']}) linked to '{self.erc}' ({where}).")

    def grant_guest(self, resource, action, what):
        added = roles.grant(self.liferay, "Guest", resource, [action])
        print(f"Guests may {what}" + (" (granted)." if added else " (already granted)."))

    # ---- verifying (read only) ---------------------------------------------------------------------------------

    def verify(self):
        problems = []
        stored = self.definition()
        if stored is None:
            return [f"object '{self.erc}' does not exist"]
        if (stored.get("status") or {}).get("label") != "approved":
            problems.append(f"object '{self.erc}' is not published")
        for key in ("name", "scope"):
            want = self.data.get(key, "company" if key == "scope" else None)
            if stored.get(key) != want:
                problems.append(f"object '{self.erc}': {key} is {stored.get(key)!r}, expected {want!r}")
        for key in objects.UPDATABLE + ("friendlyURLSeparator",):
            if key in self.data and not _same(self.data[key], stored.get(key)):
                problems.append(f"object '{self.erc}': {key} is {stored.get(key)!r}, expected {self.data[key]!r}")
        for key, want in sorted(objects.flag_differences(self.data, stored).items()):
            problems.append(
                f"object '{self.erc}': {key} is {bool(stored.get(key))!r}, expected {want!r}"
            )  # builder-only
        held = {f["name"]: f for f in stored.get("objectFields") or []}
        for field in self.data["objectFields"]:
            problems += _field_differences(field, held.get(field["name"]))
        for picklist in self.data.get("picklists") or []:
            problems += self.picklist_differences(picklist)
        for relationship in self.data.get("objectRelationships") or []:
            problems += self.relationship_differences(relationship)
        if self.data.get("accountEntryRestricted"):
            field = self.account_field()
            if not stored.get("accountEntryRestricted") or stored.get("accountEntryRestrictedObjectFieldName") != field:
                problems.append(f"object '{self.erc}' is not restricted to accounts through {field}")
        held = {_first(r.get("name") or {"": ""}) for r in stored.get("objectValidationRules") or []}
        for rule in self.data.get("objectValidationRules") or []:
            if _first(rule["name"]) not in held:
                problems.append(f"validation rule '{_first(rule['name'])}' does not exist")
        if self.data.get("workflow"):
            problems += self.workflow_differences(stored)
        problems += self.guest_differences(stored)
        return problems

    def picklist_differences(self, picklist):
        erc = picklist["externalReferenceCode"]
        status, stored = self.liferay.get(f"{PICKLISTS}/by-external-reference-code/{quote(erc)}")
        if status != 200:
            return [f"picklist '{erc}' does not exist"]
        held = {i["key"]: i.get("name_i18n") or {} for i in stored.get("listTypeEntries") or []}
        problems = []
        for item in picklist["listTypeEntries"]:
            if item["key"] not in held:
                problems.append(f"picklist '{erc}': item '{item['key']}' is missing")
            elif not _covers(held[item["key"]], item["name_i18n"]):
                problems.append(f"picklist '{erc}': item '{item['key']}' is named {held[item['key']]}")
        return problems

    def relationship_differences(self, relationship):
        parent_erc, child_erc = objects.relationship_ends(relationship, self.erc)
        parent = self.definition(parent_erc)
        name = relationship["name"]
        current = next((r for r in (parent or {}).get("objectRelationships") or [] if r.get("name") == name), None)
        if current is None:
            return [f"relationship '{name}' ({parent_erc} -> {child_erc}) does not exist"]
        problems = []
        if current.get("type") != relationship["type"]:
            problems.append(f"relationship '{name}' is {current.get('type')}, expected {relationship['type']}")
        if current.get("objectDefinitionExternalReferenceCode2") != child_erc:
            problems.append(
                f"relationship '{name}' leads to {current.get('objectDefinitionExternalReferenceCode2')}, "
                f"expected {child_erc}"
            )
        return problems

    def workflow_differences(self, stored):
        name = self.data["workflow"]
        status, workflow = self.liferay.get(f"{WORKFLOW}/workflow-definitions/by-name/{quote(name)}")
        if status != 200:
            return [f"workflow '{name}' does not exist"]
        version = int(workflow.get("version") or 1)
        try:
            links = self.stored_links()
        except Stop as error:
            return [str(error)]
        _, detach, missing = plan_workflow_links(
            self.workflow_links(stored), links, name, version, self.class_names(stored)
        )
        problems = [
            f"workflow '{name}' (version {version}) is not linked to '{self.erc}' "
            f"({body.get('groupExternalReferenceCode') or 'the whole instance'})"
            for _, body in missing
        ]
        for link in detach:
            problems.append(
                f"object '{self.erc}' has another workflow link ({link.get('externalReferenceCode')}: "
                f"{link.get('workflowDefinitionName')} version {link.get('workflowDefinitionVersion')}, "
                f"{link.get('className')}, {workflows.link_site(link) or 'the whole instance'}); entries may skip the workflow "
                "or wait without a task: run this file without --verify to detach it"
            )
        return problems

    def guest_differences(self, stored):
        wanted = self.guest_rules(stored)
        if not wanted:
            return []
        problems = []
        guest = roles.find(self.liferay, "Guest")
        for resource, action, what in wanted:
            if not roles.holds(guest, resource, action):
                problems.append(f"Guest may not {what}")
        if self.data.get("guestView") and stored.get("scope") != "site":
            status, _ = self.liferay.as_guest().get(f"{stored['restContextPath']}?pageSize=1")
            if status != 200:
                problems.append(f"a visitor who is not signed in cannot read the entries (HTTP {status})")
        return problems + self.guest_picklist_differences()

    def guest_picklist_differences(self):
        """The policy entry and a guest's read of each picklist (the VIEW rule is one of guest_rules)."""
        picklists = self.guest_picklists()
        if not picklists:
            return []
        problems = []
        try:
            entry = access_policies.find(self.liferay, self.company_id(), PICKLIST_POLICY)
        except access_policies.PolicyError as error:
            return problems + [str(error)]
        problems += access_policies.differences(entry, PICKLIST_POLICY, PICKLIST_SIGNATURES)
        visitor = self.liferay.as_guest()
        for erc in picklists:
            status, _ = visitor.get(f"{PICKLISTS}/by-external-reference-code/{quote(erc)}/list-type-entries")
            if status != 200:
                problems.append(f"a visitor who is not signed in cannot read picklist '{erc}' (HTTP {status})")
        return problems


def _first(texts):
    return texts.get("en_US") or next(iter(texts.values()))


def _covers(stored, wanted):
    """Whether a stored translation map holds every translation the file gives (Liferay may add others). Liferay
    returns BCP 47 keys (zh-Hans-CN for zh_CN): lda.languages compares them."""
    return languages.covers(stored, wanted)


def _same(wanted, stored):
    if isinstance(wanted, dict):
        return _covers(stored if isinstance(stored, dict) else {}, wanted)
    return wanted == stored


def _field_differences(field, stored):
    name = field["name"]
    if stored is None:
        return [f"field '{name}' does not exist"]
    problems = []
    checks = [
        ("businessType", field["businessType"]),
        ("required", field.get("required", False)),
        ("localized", field.get("localized", False)),
    ]
    if "listTypeDefinitionExternalReferenceCode" in field:
        checks.append(("listTypeDefinitionExternalReferenceCode", field["listTypeDefinitionExternalReferenceCode"]))
    for key, want in checks:
        if stored.get(key, False if key in ("required", "localized") else None) != want:
            problems.append(f"field '{name}': {key} is {stored.get(key)!r}, expected {want!r}")
    if "label" in field and not _covers(stored.get("label"), field["label"]):
        problems.append(f"field '{name}': label is {stored.get('label')}, expected {field['label']}")
    held = objects.settings(stored)
    for key, value in objects.settings(field).items():
        if key not in held or not objects.same_setting(value, held[key]):
            problems.append(f"field '{name}': setting {key} is {held.get(key)!r}, expected {value!r}")
    return problems


def new_files(name, erc, folder):
    folder = Path(folder or f"liferay/objects/{erc}")
    definition = folder / "definition.json"
    if definition.exists():
        sys.exit(f"Error: {definition.as_posix()} exists already; edit it instead.")
    data = json.loads((TEMPLATE / "definition.json").read_text(encoding="utf-8"))
    label = " ".join(_split_camel(name))
    data.update(externalReferenceCode=erc, name=name, label={"en_US": label}, pluralLabel={"en_US": label + "s"})
    entries = json.loads((TEMPLATE / "entries.json").read_text(encoding="utf-8"))
    entries["object"] = erc
    for index, entry in enumerate(entries["entries"], 1):
        entry["erc"] = f"{erc}_{index:03d}"
    folder.mkdir(parents=True, exist_ok=True)
    definition.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if not (folder / "entries.json").exists():
        (folder / "entries.json").write_text(json.dumps(entries, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Created {definition.as_posix()} and entries.json from the template. Edit them, then run --check.")


def _split_camel(name):
    word = ""
    for char in name:
        if char.isupper() and word:
            yield word
            word = ""
        word += char
    if word:
        yield word


def _waits(problem, pending):
    """A verification problem that only repeats a pending step (a relationship or workflow not created yet)."""
    names = [p.split("'")[1] for p in pending if "'" in p]
    return any(f"'{name}'" in problem for name in names)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", nargs="?", help="the definition file (liferay/objects/<erc>/definition.json)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="validate the file offline, without Liferay")
    mode.add_argument("--verify", action="store_true", help="compare Liferay with the file and write nothing")
    mode.add_argument("--new", action="store_true", help="create definition.json and entries.json from the template")
    parser.add_argument("--name", help="with --new: the object's CamelCase name, e.g. AcmeTicket")
    parser.add_argument("--erc", help="with --new: the object's ERC, e.g. ACME_TICKET")
    parser.add_argument("--dir", help="with --new: the folder (default liferay/objects/<erc>)")
    args = parser.parse_args()
    if args.new:
        if not args.name or not args.erc:
            parser.error("--new needs --name and --erc")
        if not objects.OBJECT_NAME.match(args.name) or not objects.ERC.match(args.erc) or args.erc.startswith("L_"):
            sys.exit(
                "Error: --name must be CamelCase (AcmeTicket), --erc uppercase letters, digits and '_' (ACME_TICKET)."
            )
        new_files(args.name, args.erc, args.dir)
        return
    if not args.file:
        parser.error("name the definition file")
    try:
        data = json.loads(Path(args.file).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        sys.exit(f"Error: cannot read {args.file}: {error}")
    problems = objects.validate_definition(data)
    if problems:
        print(f"Error: {args.file} has {len(problems)} problem(s):")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    erc = data["externalReferenceCode"]
    if args.check:
        print(
            f"OK: {args.file} is valid (object '{erc}', {len(data['objectFields'])} field(s)). Liferay was not contacted."
        )
        return
    deployer = Deployer(Liferay(), data)
    try:
        if not args.verify:
            deployer.deploy()
        problems = deployer.verify()
    except Stop as error:
        sys.exit(f"Error: {error}")
    if args.verify:
        if problems:
            print(f"Object '{erc}' differs from {args.file} in {len(problems)} point(s):")
            for problem in problems:
                print(f"  - {problem}")
            sys.exit(1)
        print(f"Object '{erc}' matches {args.file}. Nothing was changed.")
        return
    problems = [p for p in problems if not _waits(p, deployer.pending)]
    if problems or deployer.pending:
        print(f"Error: object '{erc}' was deployed, but:")
        for problem in deployer.pending + problems:
            print(f"  - {problem}")
        sys.exit(1)
    print(f"Object '{erc}' deployed and verified.")


if __name__ == "__main__":
    main()
