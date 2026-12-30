#!/usr/bin/env python3
"""
Creates or updates one role and makes its permissions match a role file exactly, then verifies them.

  python <skill_dir>/scripts/deploy_role.py liferay/roles/<slug>/role.json           Deploy and verify.
  python <skill_dir>/scripts/deploy_role.py liferay/roles/<slug>/role.json --check   Validate the file offline.
  python <skill_dir>/scripts/deploy_role.py liferay/roles/<slug>/role.json --verify  Compare with Liferay, write nothing.
  python <skill_dir>/scripts/deploy_role.py liferay/roles/<slug>/role.json --remove-item-grants
      Deploy, and remove the role's grants on single documents and object or CMS entries.

Run it from the workspace root. The file format is documented in references/ROLE_FILE_REFERENCE.md.
The role is matched by external reference code; company-, site- and own-scoped permissions Liferay holds beyond the
file are removed. Permissions on single items (individual scope, e.g. VIEW on one page) are not part of the file:
the script lists them after deploying, and removes those on documents and object or CMS entries only with
--remove-item-grants. Page permissions always stay: a page's layout file sets them on purpose.
"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import roles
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
SCOPE_COMPANY, SCOPE_GROUP, SCOPE_GROUP_TEMPLATE, SCOPE_INDIVIDUAL = 1, 2, 3, 4
# The scopes a role file describes. Individual scope (4) holds permissions on single items, such as a page's VIEW
# permission set by the page script; the role file never manages those, so they are not compared or removed.
MANAGED_SCOPES = {SCOPE_COMPANY, SCOPE_GROUP, SCOPE_GROUP_TEMPLATE}
# Without this header the roles API leaves the title and description translation maps (name_i18n, description_i18n) out.
ALL_LANGUAGES = {"X-Accept-All-Languages": "true"}
OBJECT_ADD_ACTION = "ADD_OBJECT_ENTRY"
# Grants on single items that --remove-item-grants removes: documents, and entries of custom objects and CMS
# structures. A role's access to these comes from Space-, site- or company-scoped rows (#319). Everything else, such
# as page (Layout) permissions that page layouts set on purpose, is only listed.
REMOVABLE_ITEM_RESOURCES = ("com.liferay.document.library.kernel.model.DLFileEntry",)
REMOVABLE_ITEM_PREFIXES = ("com.liferay.object.model.ObjectDefinition#",)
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
        problems.append(
            "erc: [user-permission-management.role-erc] must be uppercase letters, digits and '_' (the 'L_' prefix is reserved for Liferay)"
        )
    if data.get("type") not in ROLE_TYPES:
        problems.append(f"type: [user-permission-management.role-types] must be one of {list(ROLE_TYPES)}")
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
                f"{where}.resource: [user-permission-management.widget-resource] 'widget:' takes a client extension ERC such as 'widget:acme-claim-form'"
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
                f"{where}.scope: [user-permission-management.role-scope] {data.get('type')} roles only take 'own' (the permission applies where the user holds the role)"
            )
        if not scoped and not (
            scope == "company" or (isinstance(scope, str) and re.match(r"^(site|space):[A-Z0-9_]+$", scope))
        ):
            problems.append(
                f"{where}.scope: [user-permission-management.role-scope] must be 'company', 'site:<site ERC>' or 'space:<space ERC>'"
            )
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
                sys.exit(
                    f"Error: [user-permission-management.role-dependencies-first] {what} does not exist; deploy it before this role."
                )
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


def item_grants(role):
    """The role's individual-scope grants: {resourceName: [(primaryKey, [actions])]}, sorted."""
    grants = {}
    for p in role.get("rolePermissions") or []:
        if int(p["scope"]) == SCOPE_INDIVIDUAL and p.get("actionIds"):
            grants.setdefault(p["resourceName"], []).append((str(p["primaryKey"]), sorted(p["actionIds"])))
    return {name: sorted(items) for name, items in sorted(grants.items())}


def removable_item_resource(resource_name):
    """True for documents and object or CMS entries; never for pages or anything else."""
    return resource_name in REMOVABLE_ITEM_RESOURCES or resource_name.startswith(REMOVABLE_ITEM_PREFIXES)


def item_grant_report(grants):
    """Lines that list the role's per-item grants by resource name."""
    if not grants:
        return []
    lines = ["The role holds grants on single items (individual scope); the role file does not control them:"]
    for name, items in grants.items():
        actions = sorted({a for _, item_actions in items for a in item_actions})
        note = "" if removable_item_resource(name) else " (kept by --remove-item-grants)"
        lines.append(f"  - {name}: {len(items)} item(s), {', '.join(actions)}{note}")
    if any(removable_item_resource(name) for name in grants):
        lines.append(
            "  Access to content belongs in Space- or company-scoped rows of the role file; run with "
            "--remove-item-grants to remove the grants on documents and object or CMS entries."
        )
    return lines


def remove_item_grants(liferay, role, company_id):
    """Removes the role's grants on single documents and object or CMS entries. Returns the problems."""
    problems = []
    for name, items in item_grants(role).items():
        if not removable_item_resource(name):
            continue
        for primary_key, actions in items:
            for action_id in actions:
                status, result = liferay.jsonws(
                    "resourcepermission/remove-resource-permission",
                    groupId=0,
                    companyId=company_id,
                    name=name,
                    scope=SCOPE_INDIVIDUAL,
                    primKey=primary_key,
                    roleId=role["id"],
                    actionId=action_id,
                )
                if status != 200:
                    problems.append(f"could not remove {action_id} on {name} item {primary_key} (HTTP {status})")
        print(f"Removed the grants on {len(items)} single item(s) of {name}.")
    return problems


def company_id_of(liferay):
    """The instance's company id, the primary key of company-scoped permissions. Both JSON-WS services only read."""
    status, company = liferay.jsonws(
        "company/get-company-by-virtual-host", virtualHost=liferay.host.split("://", 1)[1].split("/")[0].split(":")[0]
    )
    company_id = company.get("companyId") if status == 200 and isinstance(company, dict) else None
    if company_id is None:
        status, company = liferay.jsonws("company/get-companies")
        if status != 200 or not company:
            sys.exit("Error: cannot determine the instance's company id.")
        company_id = company[0]["companyId"]
    return company_id


def wanted_permissions(liferay, data, company_id):
    """The rows the deploy sends and the permissions the role must then hold, as (resource, scope, key, action), plus
    the picklist note (message, whether it is a warning) or None. Reads only."""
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
    note = (message, row is None) if message else None
    return request_permissions, wanted, note


def read_role(liferay, erc):
    """The stored role by ERC with its object resources under the names the script uses, or None. Asks for every
    language, or Liferay leaves the title and description maps out."""
    status, role = liferay.get(f"{ROLES}/by-external-reference-code/{quote(erc)}", headers=ALL_LANGUAGES)
    if status != 200 or not isinstance(role, dict):
        return None
    return roles.normalize(liferay, role)


def translations(value):
    """A translation map without empty values: Liferay may return {} or "" entries for a description never set."""
    return {k: v for k, v in value.items() if v} if isinstance(value, dict) else {}


SCOPE_NAMES = {SCOPE_COMPANY: "company", SCOPE_GROUP: "site or Space", SCOPE_GROUP_TEMPLATE: "own"}


def differences(data, role, wanted):
    """What differs between the file and the stored role, one line per difference (empty: they match).

    The deploy run's read-back and --verify both use it: the role's name, type, title and description, and the exact
    permissions in the scopes the file manages. The id, dates and grants on single items are not compared."""
    item = f"role '{data['erc']}'"
    problems = []
    fields = (
        ("name", role.get("name"), data["name"]),
        ("type", role.get("roleType"), ROLE_TYPES[data["type"]]),
        ("title", translations(role.get("name_i18n")), translations(data["title"])),
        ("description", translations(role.get("description_i18n")), translations(data.get("description"))),
    )
    for field, found, expected in fields:
        if found != expected:
            problems.append(f"{item}: {field} is {found!r}, expected {expected!r}")  # builder-only
    stored = stored_permissions(role)
    for resource, scope, key, action in sorted(wanted - stored):
        problems.append(  # builder-only
            f"{item}: {action} on {resource} ({SCOPE_NAMES.get(scope, scope)} scope, key {key}) is not held, "
            "expected held"
        )
    for resource, scope, key, action in sorted(stored - wanted):
        problems.append(  # builder-only
            f"{item}: {action} on {resource} ({SCOPE_NAMES.get(scope, scope)} scope, key {key}) is held, "
            "expected not held (the file does not list it)"
        )
    return problems


def print_note(note):
    if note:
        message, warning = note
        print(f"Warning: {message}" if warning else message)


def deploy(liferay, data, remove_items=False):
    erc = data["erc"]
    role_type = ROLE_TYPES[data["type"]]
    status, existing = liferay.get(f"{ROLES}/by-external-reference-code/{quote(erc)}")
    exists = status == 200
    if exists and existing.get("roleType") != role_type:
        sys.exit(
            f"Error: [user-permission-management.role-type-fixed] role '{erc}' already exists with type {existing.get('roleType')}; a role's type cannot change."
        )

    company_id = company_id_of(liferay)
    request_permissions, wanted, note = wanted_permissions(liferay, data, company_id)
    print_note(note)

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
        role = roles.normalize(liferay, role) if status in (200, 201) else role
        action = "updated"
    else:
        status, role = liferay.request("POST", ROLES, body)
        role = roles.normalize(liferay, role) if status in (200, 201) else role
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

    role = read_role(liferay, erc)
    if role is None:
        return [f"role '{erc}' cannot be read back"]  # builder-only
    problems = differences(data, role, wanted)

    if remove_items and any(removable_item_resource(name) for name in item_grants(role)):
        problems += remove_item_grants(liferay, role, company_id)
        role = read_role(liferay, erc)
        if role is None:
            return problems + ["the role cannot be read back after removing per-item grants"]
        left = [name for name in item_grants(role) if removable_item_resource(name)]
        problems += [f"per-item grants on {name} are still there after removing them" for name in left]
    for line in item_grant_report(item_grants(role)):
        print(line)
    return problems


def verify(liferay, data):
    """--verify: the deploy run's read-back without its writes. Returns the differences."""
    role = read_role(liferay, data["erc"])
    if role is None:
        return [f"role '{data['erc']}' does not exist"]  # builder-only
    _, wanted, note = wanted_permissions(liferay, data, company_id_of(liferay))
    print_note(note)
    problems = differences(data, role, wanted)
    for line in item_grant_report(item_grants(role)):
        print(line)
    return problems


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", help="the role file (liferay/roles/<slug>/role.json)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="validate the file offline, without Liferay")
    mode.add_argument("--verify", action="store_true", help="compare Liferay with the file and write nothing")
    parser.add_argument(
        "--remove-item-grants",
        action="store_true",
        help="also remove the role's grants on single documents and object or CMS entries (never page permissions)",
    )
    args = parser.parse_args()
    if args.verify and args.remove_item_grants:
        parser.error("--remove-item-grants writes to Liferay; it cannot be combined with --verify")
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
    if args.verify:
        problems = verify(Liferay(), data)
    else:
        problems = deploy(Liferay(), data, remove_items=args.remove_item_grants)
    if problems:
        heading = "differs from the file" if args.verify else "was sent but does not match the file"
        print(f"Error: role '{data['erc']}' {heading} in {len(problems)} point(s):")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    if args.verify:
        print(
            f"Role '{data['erc']}' ({len(data.get('permissions') or [])} permission row(s)) matches {args.file}. "
            "Nothing was changed."
        )
        return
    print(f"Role '{data['erc']}' deployed and verified.")


if __name__ == "__main__":
    main()
