#!/usr/bin/env python3
"""
Creates or updates one role and makes its permissions match a role file exactly, then verifies them.

  python <skill_dir>/scripts/deploy_role.py liferay/roles/<slug>/role.json           Deploy and verify.
  python <skill_dir>/scripts/deploy_role.py liferay/roles/<slug>/role.json --check   Validate the file offline.

Run it from the workspace root. The file format is documented in references/ROLE_FILE_REFERENCE.md.
The role is matched by external reference code; company-, site- and own-scoped permissions Liferay holds beyond the
file are removed. Permissions on single items (individual scope, e.g. VIEW on one page) are never touched: other
scripts and agents set those.
"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda.rest import Liferay, error_text, quote

ROLES = "/o/headless-admin-user/v1.0/roles"
ERC = re.compile(r"^[A-Z0-9][A-Z0-9_]*$")
LANGUAGE = re.compile(r"^[a-z]{2,3}-[A-Z]{2}$")
ACTION = re.compile(r"^[A-Z][A-Z0-9_]*$")
# Spec role type -> Liferay roleType ("depot" is Liferay's name for Space roles).
ROLE_TYPES = {
    "regular": "regular",
    "site": "site",
    "organization": "organization",
    "account": "account",
    "space": "depot",
}
SCOPE_COMPANY, SCOPE_GROUP, SCOPE_GROUP_TEMPLATE = 1, 2, 3
# The scopes a role file describes. Individual scope (4) holds permissions on single items, such as a page's VIEW
# permission set by the page script; the role file never manages those, so they are not compared or removed.
MANAGED_SCOPES = {SCOPE_COMPANY, SCOPE_GROUP, SCOPE_GROUP_TEMPLATE}
OBJECT_ADD_ACTION = "ADD_OBJECT_ENTRY"
# A custom element's widget is a portlet whose name holds the company id and the client extension's ERC as Liferay
# registers an extension deployed from the workspace (LXC:<ERC>, every character other than a letter or digit as '_').
CLIENT_EXTENSION_WIDGET = "com_liferay_client_extension_web_internal_portlet_ClientExtensionEntryPortlet"
WIDGET_ERC = re.compile(r"^[a-z0-9][a-z0-9-]*$")
# Reading a picklist (/o/headless-admin-list-type/...) needs VIEW on this portal resource. Liferay honors it only at
# company scope (every picklist, also later ones) or on a single definition; a site, organization, account or Space
# role's own scope does not count, because picklists belong to no site (verified on 2026.Q4.3, #285).
PICKLIST_RESOURCE = "com.liferay.list.type.model.ListTypeDefinition"
PICKLIST_TYPES = {"Picklist", "MultiselectPicklist"}
ENTRY_ACCESS = {"VIEW", OBJECT_ADD_ACTION}


def validate(data):
    problems = []
    if not isinstance(data, dict):
        return ["file: must be a JSON object"]
    for key in data:
        if key not in {"erc", "type", "name", "title", "description", "permissions"}:
            problems.append(f"file: unknown property '{key}'")
    erc = data.get("erc")
    if not isinstance(erc, str) or not ERC.match(erc) or erc.startswith("L_"):
        problems.append("erc: must be uppercase letters, digits and '_' (the 'L_' prefix is reserved for Liferay)")
    if data.get("type") not in ROLE_TYPES:
        problems.append(f"type: must be one of {list(ROLE_TYPES)}")
    if not isinstance(data.get("name"), str) or not data["name"].strip():
        problems.append("name: the role's unique system name is required")
    for field in ("title", "description"):
        value = data.get(field)
        if value is None and field == "description":
            continue
        if not isinstance(value, dict) or not value or not all(isinstance(k, str) and LANGUAGE.match(k) for k in value):
            problems.append(f'{field}: must be a map of translations, e.g. {{"en-US": "..."}}')
    scoped = data.get("type") not in (None, "regular")
    for index, permission in enumerate(data.get("permissions", []) or []):
        where = f"permissions[{index}]"
        if not isinstance(permission, dict):
            problems.append(f"{where}: must be an object")
            continue
        for key in permission:
            if key not in {"resource", "actions", "scope"}:
                problems.append(f"{where}: unknown property '{key}'")
        if not isinstance(permission.get("resource"), str) or not permission["resource"]:
            problems.append(
                f"{where}.resource: required (a resource name, 'object:<object ERC>' or 'widget:<client extension ERC>')"
            )
        elif permission["resource"].startswith("widget:") and not WIDGET_ERC.match(permission["resource"][7:]):
            problems.append(
                f"{where}.resource: 'widget:' takes a client extension ERC such as 'widget:acme-claim-form'"
            )
        actions = permission.get("actions")
        if (
            not isinstance(actions, list)
            or not actions
            or not all(isinstance(a, str) and ACTION.match(a) for a in actions)
        ):
            problems.append(f"{where}.actions: must be a list of action ids such as ['VIEW', 'UPDATE']")
        scope = permission.get("scope", "own" if scoped else "company")
        if scoped and scope != "own":
            problems.append(
                f"{where}.scope: {data.get('type')} roles only take 'own' (the permission applies where the user holds the role)"
            )
        if not scoped and not (
            scope == "company" or (isinstance(scope, str) and re.match(r"^(site|space):[A-Z0-9_]+$", scope))
        ):
            problems.append(f"{where}.scope: must be 'company', 'site:<site ERC>' or 'space:<space ERC>'")
    return problems


class Resolver:
    """Turns the file's resources and scopes into Liferay resource names, scopes and primary keys."""

    def __init__(self, liferay, company_id=None):
        self.liferay = liferay
        self.company_id = company_id
        self.cache = {}
        # Objects the file lets holders view or add entries of, with their picklist fields: {object ERC: [fields]}.
        self.picklist_objects = {}

    def lookup(self, key, path, what):
        if key not in self.cache:
            status, data = self.liferay.get(path)
            if status != 200:
                sys.exit(f"Error: {what} does not exist; deploy it before this role.")
            self.cache[key] = data
        return self.cache[key]

    def resources(self, resource, actions):
        """Yields (resourceName, actions). An object splits into its entry and its add-entry resources; a client
        extension widget becomes its portlet ID."""
        if resource.startswith("widget:"):
            return [(widget_resource(resource.split(":", 1)[1], self.company_id), actions)]
        if not resource.startswith("object:"):
            return [(resource, actions)]
        erc = resource.split(":", 1)[1]
        definition = self.lookup(
            ("object", erc),
            f"/o/object-admin/v1.0/object-definitions/by-external-reference-code/{quote(erc)}",
            f"object '{erc}'",
        )
        picklists = [f["name"] for f in definition.get("objectFields") or [] if f.get("businessType") in PICKLIST_TYPES]
        if picklists and ENTRY_ACCESS & set(actions):
            self.picklist_objects[erc] = picklists
        result = []
        entry_actions = [a for a in actions if a != OBJECT_ADD_ACTION]
        if entry_actions:
            result.append((definition["className"], entry_actions))
        if OBJECT_ADD_ACTION in actions:
            result.append((f"com.liferay.object#{definition['id']}", [OBJECT_ADD_ACTION]))
        return result

    def scope(self, scope, company_id):
        if scope == "company":
            return SCOPE_COMPANY, str(company_id)
        if scope == "own":
            return SCOPE_GROUP_TEMPLATE, "0"
        kind, erc = scope.split(":", 1)
        if kind == "site":
            site = self.lookup(("site", erc), f"/o/headless-admin-site/v1.0/sites/{quote(erc)}", f"site '{erc}'")
            return SCOPE_GROUP, str(site["id"])
        space = self.lookup(
            ("space", erc), f"/o/headless-asset-library/v1.0/asset-libraries/{quote(erc)}", f"space '{erc}'"
        )
        return SCOPE_GROUP, str(space["siteId"])


def widget_resource(erc, company_id):
    """The portlet ID of a custom element client extension's widget (verified on 2026.Q4.3)."""
    return f"{CLIENT_EXTENSION_WIDGET}_{company_id}_LXC_{re.sub(r'[^A-Za-z0-9]', '_', erc)}"


def picklist_permission(role_type, picklist_objects, company_id, wanted):
    """The picklist read a role needs because the file lets its holders view or add entries of objects with picklist
    fields: (row to add or None, message or None). Part of what an object row means, like its add-entry resource:
    without it, holders see the entries' fields but cannot read the options a form or custom element offers."""
    if not picklist_objects:
        return None, None
    objects = ", ".join(f"{erc} ({', '.join(fields)})" for erc, fields in sorted(picklist_objects.items()))
    if role_type != "regular":
        return None, (
            f"holders may view or add entries of objects with picklist fields: {objects}. Liferay lets users read "
            f"picklists only with VIEW on {PICKLIST_RESOURCE} at company scope, which a {role_type} role cannot "
            f'hold: give them a regular role with {{"resource": "{PICKLIST_RESOURCE}", "actions": ["VIEW"]}}.'
        )
    if (PICKLIST_RESOURCE, SCOPE_COMPANY, str(company_id), "VIEW") in wanted:
        return None, None
    row = {
        "resourceName": PICKLIST_RESOURCE,
        "actionIds": ["VIEW"],
        "scope": SCOPE_COMPANY,
        "primaryKey": str(company_id),
    }
    return row, f"Includes VIEW on {PICKLIST_RESOURCE} (company): holders read the picklists of {objects}."


def stored_permissions(role):
    """The role's permissions in the scopes a role file manages (individual-scope ones are left out)."""
    return {
        (p["resourceName"], int(p["scope"]), str(p["primaryKey"]), action)
        for p in role.get("rolePermissions") or []
        if int(p["scope"]) in MANAGED_SCOPES
        for action in p.get("actionIds") or []
    }


def deploy(liferay, data):
    erc = data["erc"]
    role_type = ROLE_TYPES[data["type"]]
    status, existing = liferay.get(f"{ROLES}/by-external-reference-code/{quote(erc)}")
    exists = status == 200
    if exists and existing.get("roleType") != role_type:
        sys.exit(
            f"Error: role '{erc}' already exists with type {existing.get('roleType')}; a role's type cannot change."
        )

    # The company id is the primary key of company-scoped permissions.
    status, company = liferay.jsonws(
        "company/get-company-by-virtual-host", virtualHost=liferay.host.split("://", 1)[1].split("/")[0].split(":")[0]
    )
    company_id = company.get("companyId") if status == 200 and isinstance(company, dict) else None
    if company_id is None:
        status, company = liferay.jsonws("company/get-companies")
        if status != 200 or not company:
            sys.exit("Error: cannot determine the instance's company id.")
        company_id = company[0]["companyId"]

    resolver = Resolver(liferay, company_id)
    wanted = set()
    request_permissions = []
    for permission in data.get("permissions", []) or []:
        scope = permission.get("scope", "company" if data["type"] == "regular" else "own")
        scope_id, primary_key = resolver.scope(scope, company_id)
        for resource_name, actions in resolver.resources(permission["resource"], permission["actions"]):
            request_permissions.append(
                {"resourceName": resource_name, "actionIds": actions, "scope": scope_id, "primaryKey": primary_key}
            )
            wanted |= {(resource_name, scope_id, primary_key, a) for a in actions}

    row, message = picklist_permission(data["type"], resolver.picklist_objects, company_id, wanted)
    if row:
        request_permissions.append(row)
        wanted.add((row["resourceName"], row["scope"], row["primaryKey"], "VIEW"))
        print(message)
    elif message:
        print(f"Warning: {message}")

    body = {
        "externalReferenceCode": erc,
        "name": data["name"],
        "name_i18n": data["title"],
        "description_i18n": data.get("description") or {},
        "roleType": role_type,
        "rolePermissions": request_permissions,
    }
    if exists:
        status, role = liferay.request("PUT", f"{ROLES}/by-external-reference-code/{quote(erc)}", body)
        action = "updated"
    else:
        status, role = liferay.request("POST", ROLES, body)
        action = "created"
    if status not in (200, 201):
        widgets = sorted({p["resource"] for p in data.get("permissions") or [] if p["resource"].startswith("widget:")})
        hint = (
            f". Liferay answers 404 for a widget it doesn't know: deploy the client extension(s) first ({', '.join(widgets)})."
            if status == 404 and widgets
            else ""
        )
        sys.exit(f"Error: Liferay rejected role '{erc}' (HTTP {status}): {error_text(role)}{hint}")
    print(f"Role '{erc}' (id {role.get('id')}) {action}.")

    # Liferay only adds permissions on update; remove the ones the file no longer lists (never individual-scope ones).
    for resource_name, scope_id, primary_key, action_id in sorted(stored_permissions(role) - wanted):
        status, result = liferay.jsonws(
            "resourcepermission/remove-resource-permission",
            groupId=0,
            companyId=company_id,
            name=resource_name,
            scope=scope_id,
            primKey=primary_key,
            roleId=role["id"],
            actionId=action_id,
        )
        if status != 200:
            sys.exit(
                f"Error: could not remove {action_id} on {resource_name} from role '{erc}' (HTTP {status}): {error_text(result)}"
            )
        print(f"Removed {action_id} on {resource_name} (not in the file).")

    status, role = liferay.get(f"{ROLES}/by-external-reference-code/{quote(erc)}")
    if status != 200:
        return ["the role cannot be read back"]
    stored = stored_permissions(role)
    problems = [f"missing {a} on {r} (scope {s}, key {k})" for r, s, k, a in sorted(wanted - stored)]
    problems += [f"unexpected {a} on {r} (scope {s}, key {k})" for r, s, k, a in sorted(stored - wanted)]
    return problems


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", help="the role file (liferay/roles/<slug>/role.json)")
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
    if args.check:
        print(
            f"OK: {args.file} is valid (role '{data['erc']}', {len(data.get('permissions') or [])} permission row(s)). Liferay was not contacted."
        )
        return
    problems = deploy(Liferay(), data)
    if problems:
        print(f"Error: role '{data['erc']}' was sent but its permissions do not match the file:")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    print(f"Role '{data['erc']}' deployed and verified.")


if __name__ == "__main__":
    main()
