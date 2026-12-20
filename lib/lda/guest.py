"""Guest visibility of a Space's CMS content and taxonomy as a rule, not as grants on single items (#292).

A Guest permission on a resource with the Space's group scope (for example VIEW on a structure's entries,
`com.liferay.object.model.ObjectDefinition#<code>`, or on `com.liferay.asset.kernel.model.AssetCategory`) is checked
by Liferay when an item is read, so it covers the items that exist and every item created later, by a script or
by an editor in the CMS. Removing it hides them again. Verified on 2026.Q4.3.

A file's `guestView` decides the rule: true ensures it, false removes it (unless the Space is public, see
space_is_public), absent leaves it as it is. Grants on the file's own items that earlier LDA versions wrote are
removed by without_guest(), so they don't keep items visible after `guestView` is switched off.
"""

import json

from lda import roles
from lda.rest import error_text, quote

ROLES = "/o/headless-admin-user/v1.0/roles"
GUEST = "L_GUEST"
GUEST_NAME = "Guest"
USER_NAME = "User"
COMPANY_SCOPE = 1
GROUP_SCOPE = 2
DEFAULT_PERMISSIONS = "/o/cms/default-permissions"
SPACE_CLASS = "com.liferay.depot.model.DepotEntry"


def space_defaults(liferay, space_erc):
    """The Space's CMS default permissions (parsed), or None when Liferay has none for it (no such Space)."""
    path = f"{DEFAULT_PERMISSIONS}?pageSize=20&filter=" + quote(f"classExternalReferenceCode eq '{space_erc}'")
    status, data = liferay.get(path)
    if status != 200:
        raise SystemExit(f"Error: cannot read the default permissions of space '{space_erc}' (HTTP {status}).")
    for entry in data.get("items") or []:
        if entry.get("className") == SPACE_CLASS and entry.get("classExternalReferenceCode") == space_erc:
            try:
                return json.loads(entry.get("defaultPermissions") or "{}")
            except ValueError:
                return {}
    return None


def space_is_public(liferay, space_erc):
    """Whether the Space's CMS default permissions give Guest VIEW on new contents (L_CONTENTS). Only the site file
    sets that (spaces[].guestView, #325); then every item of the Space is meant for guests, and a content file must
    not take guest access away from one structure."""
    defaults = space_defaults(liferay, space_erc) or {}
    return "VIEW" in ((defaults.get("L_CONTENTS") or {}).get(GUEST_NAME) or [])


def space_is_closed(liferay, space_erc):
    """Whether the Space is closed to signed-in users without a role: its CMS default permissions give the User role
    no VIEW on new contents. Only the site file sets that (spaces[].signedInView false, #447). Liferay gives signed-in
    users every Guest permission, so a Guest grant on a structure would open the closed Space's items to all of them."""
    defaults = space_defaults(liferay, space_erc)
    return defaults is not None and "VIEW" not in ((defaults.get("L_CONTENTS") or {}).get(USER_NAME) or [])


def plan(guest_view, held, managed, space_public):
    """What to change for one resource: (add, remove, kept_by_space). managed are the actions the file's
    guestView stands for; held are the ones Guest holds now."""
    if guest_view is True:
        return sorted(managed - held), [], False
    if guest_view is False:
        if space_public:
            return [], [], bool(managed & held)
        return [], sorted(managed & held), False
    return [], [], False


def without_guest(permissions):
    """The permission list of an item without Guest, for a PUT, or None when Guest holds nothing on it. The PUT
    replaces the whole list (a list with only Guest drops every other role but CMS Administrator, verified on
    2026.Q4.3), so every other role is sent back as it was read."""
    items = (permissions or {}).get("items") or []
    guest = [p for p in items if is_guest(p) and p.get("actionIds")]
    if not guest:
        return None
    return [
        {"roleName": p["roleName"], "actionIds": sorted(p.get("actionIds") or [])} for p in items if not is_guest(p)
    ]


def is_guest(permission):
    return permission.get("roleExternalReferenceCode") == GUEST or permission.get("roleName") == GUEST_NAME


def guest_actions(permissions):
    """The actions Guest holds in an item's permission list."""
    return {a for p in (permissions or {}).get("items") or [] if is_guest(p) for a in p.get("actionIds") or []}


def with_view(permissions, roles):
    """The permission list of an item with VIEW added for the roles (role names), for a PUT, or None when every
    role already holds VIEW. The PUT replaces the whole list, so every other role is sent back as it was read."""
    items = [
        {"roleName": p["roleName"], "actionIds": sorted(set(p.get("actionIds") or []))}
        for p in (permissions or {}).get("items") or []
    ]
    changed = False
    for role in roles:
        held = next((p for p in items if p["roleName"] == role), None)
        if held is None:
            items.append({"roleName": role, "actionIds": ["VIEW"]})
            changed = True
        elif "VIEW" not in held["actionIds"]:
            held["actionIds"] = sorted(held["actionIds"] + ["VIEW"])
            changed = True
    return items if changed else None


def without_view(permissions, roles):
    """The permission list without VIEW for the roles, or None when none of them holds it."""
    items = []
    changed = False
    for p in (permissions or {}).get("items") or []:
        actions = set(p.get("actionIds") or [])
        if p["roleName"] in roles and "VIEW" in actions:
            actions.discard("VIEW")
            changed = True
        items.append({"roleName": p["roleName"], "actionIds": sorted(actions)})
    return items if changed else None


def viewers(permissions):
    """The names of the roles that hold VIEW in an item's permission list."""
    return {p["roleName"] for p in (permissions or {}).get("items") or [] if "VIEW" in (p.get("actionIds") or [])}


def remove_item_grants(liferay, path, what):
    """Removes Guest from one item's permissions (path is the item's REST path); returns the actions removed."""
    status, permissions = liferay.get(f"{path}/permissions")
    if status != 200:
        raise SystemExit(f"Error: cannot read the permissions of {what} (HTTP {status}).")
    if (permissions or {}).get("totalCount", 0) > len((permissions or {}).get("items") or []):
        raise SystemExit(f"Error: the permissions of {what} came back incomplete; nothing was changed.")
    remaining = without_guest(permissions)
    if remaining is None:
        return []
    status, data = liferay.request("PUT", f"{path}/permissions", remaining)
    if status not in (200, 204):
        raise SystemExit(f"Error: removing Guest from {what} failed (HTTP {status}): {error_text(data)}")
    return sorted(guest_actions(permissions))


class GuestRule:
    """Guest's permissions on resources with a Space's group scope, read from and written to the Guest role."""

    def __init__(self, liferay):
        self.liferay = liferay
        self.reload()

    def reload(self):
        status, role = self.liferay.get(f"{ROLES}/by-external-reference-code/{GUEST}")
        if status != 200:
            raise SystemExit(f"Error: cannot read the Guest role (HTTP {status}).")
        self.role = roles.normalize(self.liferay, role)

    def held(self, resource_name, group_id):
        return {
            action
            for p in self.role.get("rolePermissions") or []
            if p.get("resourceName") == resource_name
            and int(p.get("scope", 0)) == GROUP_SCOPE
            and str(p.get("primaryKey")) == str(group_id)
            for action in p.get("actionIds") or []
        }

    def company_id(self):
        for permission in self.role.get("rolePermissions") or []:
            if int(permission.get("scope", 0)) == COMPANY_SCOPE:
                return str(permission["primaryKey"])
        raise SystemExit("Error: cannot determine the instance's company id from the Guest role.")

    def add(self, resource_name, group_id, actions):
        # The roles API adds the permissions a PUT sends and keeps the role's others (verified on 2026.Q4.3 for a
        # group-scoped row: nothing else of Guest's ~950 permissions changed).
        role = self.role
        body = {
            "externalReferenceCode": GUEST,
            "name": role["name"],
            "name_i18n": role.get("name_i18n") or {},
            "description_i18n": role.get("description_i18n") or {},
            "roleType": role["roleType"],
            "rolePermissions": [
                {
                    "resourceName": resource_name,
                    "actionIds": list(actions),
                    "scope": GROUP_SCOPE,
                    "primaryKey": str(group_id),
                }
            ],
        }
        status, data = self.liferay.request("PUT", f"{ROLES}/by-external-reference-code/{GUEST}", body)
        if status != 200:
            raise SystemExit(
                f"Error: granting Guest {list(actions)} on {resource_name} failed (HTTP {status}): {error_text(data)}"
            )

    def remove(self, resource_name, group_id, actions):
        # JSON-WS, because no headless API removes a single permission of a role: the roles API only adds, and
        # Guest's hundreds of default permissions must stay.
        company = self.company_id()
        for action in actions:
            status, data = self.liferay.jsonws(
                "resourcepermission/remove-resource-permission",
                groupId=0,
                companyId=company,
                name=resource_name,
                scope=GROUP_SCOPE,
                primKey=str(group_id),
                roleId=self.role["id"],
                actionId=action,
            )
            if status != 200:
                raise SystemExit(
                    f"Error: removing Guest {action} on {resource_name} failed (HTTP {status}): {error_text(data)}"
                )

    def apply(self, resource_name, group_id, guest_view, managed, space_public):
        """Brings one resource in line with guestView; returns (added, removed, kept_by_space)."""
        add, remove, kept = plan(guest_view, self.held(resource_name, group_id), set(managed), space_public)
        if add:
            self.add(resource_name, group_id, add)
        if remove:
            self.remove(resource_name, group_id, remove)
        if add or remove:
            self.reload()
        return add, remove, kept

    def problems(self, resource_name, group_id, guest_view, managed, space_public, what):
        """Read-back of apply(): what does not match."""
        held = self.held(resource_name, group_id)
        if guest_view is True and set(managed) - held:
            return [f"Guest lacks {sorted(set(managed) - held)} on {what} in the Space"]
        if guest_view is False and not space_public and set(managed) & held:
            return [f"Guest still holds {sorted(set(managed) & held)} on {what} in the Space"]
        return []
