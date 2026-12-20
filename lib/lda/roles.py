"""Company-wide permissions of Liferay's built-in roles (Guest, User), through the roles API.

Role files manage custom roles completely. Built-in roles hold hundreds of default permissions that a file must
not replace, so these helpers only add one: Liferay's roles API adds the permissions a PUT sends and keeps the
others, and the role's name and titles are sent back unchanged (verified on 2026.Q4.2).

normalize() gives every object resource of a role the name the scripts write and compare: the definition's className,
and com.liferay.object#<id> for adding entries. The roles API reports them under other names on some releases
(2026.Q1.16: ObjectDefinition#<external reference code> and com.liferay.object#<external reference code>, #530).
"""

from lda.rest import quote

ROLES = "/o/headless-admin-user/v1.0/roles"
COMPANY_SCOPE = 1
OBJECT_DEFINITIONS = "/o/object-admin/v1.0/object-definitions"
OBJECT_PREFIX = "com.liferay.object.model.ObjectDefinition#"
# The resource of an object's add-entry permission (ADD_OBJECT_ENTRY), written as com.liferay.object#<id>
OBJECT_ADD_PREFIX = "com.liferay.object#"
_aliases = {}


def object_resource_names(definition):
    """Every name the roles API may report for an object definition's resource: its className, and
    ObjectDefinition#<id> and ObjectDefinition#<external reference code>."""
    names = {definition["className"]}
    for key in ("id", "externalReferenceCode"):
        if definition.get(key) not in (None, ""):
            names.add(f"{OBJECT_PREFIX}{definition[key]}")
    return names


def object_aliases(liferay, refresh=False):
    """{resource name: className} for every object definition of the instance, read once per client and run. An
    unreadable listing gives {}: the names then stay as the roles API reports them."""
    cached = getattr(liferay, "_lda_object_aliases", None)
    if cached is not None and not refresh:
        return cached
    aliases, page = {}, 1
    while True:
        status, data = liferay.get(
            f"{OBJECT_DEFINITIONS}?pageSize=200&page={page}&fields=id,externalReferenceCode,className"
        )
        if status != 200 or not isinstance(data, dict):
            break
        for definition in data.get("items") or []:
            if definition.get("className"):
                for name in object_resource_names(definition):
                    aliases[name] = definition["className"]
            if definition.get("id") and definition.get("externalReferenceCode"):
                add = f"{OBJECT_ADD_PREFIX}{definition['id']}"
                aliases[f"{OBJECT_ADD_PREFIX}{definition['externalReferenceCode']}"] = add
        if page >= (data.get("lastPage") or 1):
            break
        page += 1
    try:
        liferay._lda_object_aliases = aliases
    except AttributeError:
        pass
    return aliases


def normalize(liferay, role):
    """The role (as the roles API returns it) with each object resource under the name the scripts use (its
    definition's className, com.liferay.object#<id> for adding entries). Reads the
    object definitions only when the role has object resources, and again once when it names one not yet known
    (a definition created during the run)."""
    permissions = role.get("rolePermissions") if isinstance(role, dict) else None
    names = {str(p.get("resourceName", "")) for p in permissions or []}
    objects = {name for name in names if name.startswith((OBJECT_PREFIX, OBJECT_ADD_PREFIX))}
    if not objects:
        return role
    aliases = object_aliases(liferay)
    known = set(aliases) | set(aliases.values())
    if objects - known:
        aliases = object_aliases(liferay, refresh=True)
    return dict(
        role,
        rolePermissions=[
            dict(p, resourceName=aliases.get(p.get("resourceName"), p.get("resourceName"))) for p in permissions
        ],
    )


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
    return normalize(liferay, full)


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
