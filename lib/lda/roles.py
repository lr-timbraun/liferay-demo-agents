"""Company-wide permissions of Liferay's built-in roles (Guest, User), through the roles API.

Role files manage custom roles completely. Built-in roles hold hundreds of default permissions that a file must
not replace, so these helpers only add one: Liferay's roles API adds the permissions a PUT sends and keeps the
others, and the role's name and titles are sent back unchanged (verified on 2026.Q4.2).
"""

from lda.rest import quote

ROLES = "/o/headless-admin-user/v1.0/roles"
COMPANY_SCOPE = 1


def find(liferay, name):
    """A role by name, with its permissions."""
    status, data = liferay.get(f"{ROLES}?pageSize=200&search={quote(name)}")
    if status != 200:
        raise SystemExit(f"Error: cannot read Liferay's roles (HTTP {status}).")
    found = next((r for r in data.get("items", []) if r.get("name") == name), None)
    if found is None:
        raise SystemExit(f"Error: Liferay has no role named '{name}'.")
    status, full = liferay.get(f"{ROLES}/{found['id']}")
    if status != 200:
        raise SystemExit(f"Error: cannot read role '{name}' (HTTP {status}).")
    return full


def company_id(stored):
    """The company id, read from a role's company-scoped permissions (their primary key)."""
    for permission in stored.get("rolePermissions") or []:
        if int(permission.get("scope", 0)) == COMPANY_SCOPE:
            return str(permission["primaryKey"])
    return None


def holds(stored, resource_name, action):
    """Whether a role (as find() returns it) holds an action on a resource at company scope."""
    return any(
        p.get("resourceName") == resource_name
        and int(p.get("scope", 0)) == COMPANY_SCOPE
        and action in (p.get("actionIds") or [])
        for p in stored.get("rolePermissions") or []
    )


def grant(liferay, name, resource_name, actions):
    """Adds company-scoped actions on a resource to a built-in role; returns the actions it added."""
    stored = find(liferay, name)
    missing = [a for a in actions if not holds(stored, resource_name, a)]
    if not missing:
        return []
    company = company_id(stored) or company_id(find(liferay, "User"))
    if company is None:
        raise SystemExit("Error: cannot determine the instance's company id.")
    body = {
        "externalReferenceCode": stored["externalReferenceCode"],
        "name": stored["name"],
        "name_i18n": stored.get("name_i18n") or {},
        "description_i18n": stored.get("description_i18n") or {},
        "roleType": stored["roleType"],
        "rolePermissions": [
            {"resourceName": resource_name, "actionIds": missing, "scope": COMPANY_SCOPE, "primaryKey": company}
        ],
    }
    status, _ = liferay.request(
        "PUT", f"{ROLES}/by-external-reference-code/{quote(stored['externalReferenceCode'])}", body
    )
    if status != 200:
        raise SystemExit(f"Error: Liferay refused the permission for role '{name}' (HTTP {status}).")
    return missing
