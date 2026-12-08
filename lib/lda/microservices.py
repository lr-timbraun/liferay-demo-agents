"""Checks a microservice client extension's OAuth application on the running instance.

When Liferay starts, it re-registers each client extension's OAuth application. If that runs before an object's REST
application is up, the application keeps only some of that object's methods (e.g. GET without POST/PATCH), and every
call that writes the object fails with 403 while Liferay reports healthy. There is no API for an application's scope
grants, so this reads them from the database, read-only (PostgreSQL, LDM's default).

It also wires a built extension's addresses for LDM (wire_addresses).
"""

import re
import subprocess
from pathlib import Path

WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
OBJECT_METHODS = {"GET"} | WRITE_METHODS
OAUTH_TYPES = {"oAuthApplicationUserAgent", "oAuthApplicationHeadlessServer"}


def wire_addresses(config, public_host, internal_address):
    """
    Sets a built extension's addresses for LDM, in its parsed *.client-extension-config.json:

    - each OAuth application's address is the service's public host over https (`<LCP id>.<LDM host>`, LDM's
      route). Browsers call it there: OAuth2Client sends requests only under the application's home page URL.
    - each action's relative `resourcePath` becomes the absolute URL of the service's container on LDM's network
      (`http://<ldm project>-<LCP id>:<port><path>`). Liferay calls an absolute resourcePath as it is, and inside
      Liferay's container the public host resolves to the container itself.

    Returns the ERCs of the changed actions.
    """
    changed = []
    for pid, entry in config.items():
        if entry.get("type") in OAUTH_TYPES:
            entry[".serviceAddress"] = public_host
            entry[".serviceScheme"] = "https"
        path = entry.get("resourcePath")
        if entry.get("oAuth2ApplicationExternalReferenceCode") and isinstance(path, str) and path.startswith("/"):
            entry["resourcePath"] = f"http://{internal_address}{path}"
            changed.append(pid.split("~", 1)[-1])
    return changed


def find_projects(workspace=Path(".")):
    """Microservice projects in the workspace: client extensions with an LCP.json and an oAuthApplicationUserAgent."""
    root = Path(workspace) / "liferay" / "client-extensions"
    if not root.is_dir():
        return []
    return sorted(
        p
        for p in root.iterdir()
        if (p / "LCP.json").is_file()
        and (p / "client-extension.yaml").is_file()
        and "type: oAuthApplicationUserAgent" in (p / "client-extension.yaml").read_text(encoding="utf-8")
    )


def oauth_applications(descriptor_text):
    """{application ERC: [scope aliases]} for every oAuthApplicationUserAgent/HeadlessServer in client-extension.yaml."""
    applications = {}
    blocks = re.split(r"^(?=[A-Za-z0-9][\w.-]*:\s*$)", descriptor_text, flags=re.M)
    for block in blocks:
        header = re.match(r"^([A-Za-z0-9][\w.-]*):\s*$", block, flags=re.M)
        if not header or not re.search(
            r"^\s+type:\s*oAuthApplication(UserAgent|HeadlessServer)\s*$", block, flags=re.M
        ):
            continue
        scopes = []
        listing = re.search(r"^(\s+)scopes:\s*\n((?:\1\s+-.*\n?)+)", block, flags=re.M)
        if listing:
            scopes = [re.sub(r"^\s*-\s*", "", line).strip() for line in listing.group(2).splitlines() if line.strip()]
        applications[header.group(1)] = scopes
    return applications


def expected_methods(alias):
    """The methods a scope alias must grant. None means: at least one grant, nothing more is known."""
    is_object = alias.startswith("c_")
    if alias.endswith(".everything"):
        return OBJECT_METHODS if is_object else {"GET", "WRITE"}
    if alias.endswith(".everything.read"):
        return {"GET"}
    if alias.endswith(".everything.write"):
        return WRITE_METHODS if is_object else {"WRITE"}
    return None


def stored_grants(meta, application_erc):
    """{scope alias: {granted methods}} as stored in the database, or None when the application is not registered.
    Raises RuntimeError when the database cannot be read."""
    if (meta.get("db_type") or "postgresql") != "postgresql":
        raise RuntimeError(f"scope grants can only be read from PostgreSQL (this project uses {meta.get('db_type')})")
    container = meta.get("db_container_name") or f"{meta.get('container_name')}-db"
    erc = application_erc.replace("'", "''")
    sql = (
        "select g.scope, g.scopealiases from oauth2scopegrant g join oauth2application a "
        f"on a.oa2ascopealiasesid = g.oa2ascopealiasesid where a.externalreferencecode = '{erc}' "
        f"union all select '#registered', '' from oauth2application where externalreferencecode = '{erc}'"
    )
    try:
        result = subprocess.run(
            ["docker", "exec", container, "psql", "-U", "lportal", "-d", "lportal", "-tAF", "|", "-c", sql],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise RuntimeError(f"cannot run psql in {container}: {error}") from error
    if result.returncode != 0:
        raise RuntimeError(f"cannot read the database in {container}: {result.stderr.strip()[:200]}")
    grants, registered = {}, False
    for line in result.stdout.splitlines():
        scope, _, aliases = line.partition("|")
        if scope == "#registered":
            registered = True
            continue
        for alias in aliases.split():
            grants.setdefault(alias, set()).add(scope)
    return grants if registered else None


def check_scope_grants(meta, project):
    """Problems with the scope grants of every OAuth application a project declares (empty list: all granted)."""
    problems = []
    descriptor = (Path(project) / "client-extension.yaml").read_text(encoding="utf-8")
    for erc, scopes in oauth_applications(descriptor).items():
        grants = stored_grants(meta, erc)
        if grants is None:
            problems.append(f"OAuth application '{erc}' is not registered in Liferay")
            continue
        for alias in scopes:
            granted = grants.get(alias, set())
            wanted = expected_methods(alias)
            if not granted:
                problems.append(f"'{erc}': scope {alias} has no grants")
                continue
            if wanted is None:
                continue
            missing = sorted(m for m in wanted - {"WRITE"} if m not in granted)
            if "WRITE" in wanted and not granted & WRITE_METHODS:
                missing.append("any write method")
            if missing:
                problems.append(
                    f"'{erc}': scope {alias} lacks {', '.join(missing)} (granted: {', '.join(sorted(granted))})"
                )
    return problems


OBJECT_ERC = re.compile(r"^[A-Z][A-Z0-9_]*$")


def descriptor_entries(descriptor_text, entry_type):
    """ERCs of the entries of one type in client-extension.yaml (top-level keys with `    type: <entry_type>`)."""
    return set(
        re.findall(rf"^([a-z0-9-]+):\n(?:    .*\n)*?    type: {re.escape(entry_type)}\s*$", descriptor_text, flags=re.M)
    )


def _i18n(value):
    """{"en-US": ...} as Liferay's object admin API takes it ({"en_US": ...})."""
    return {k.replace("-", "_"): v for k, v in value.items()}


def validation_rule_problems(rules, descriptor_text):
    """Problems of an object-validation-rules.json list against the project's objectValidationRule entries."""
    if not isinstance(rules, list):
        return ["object-validation-rules.json must be a list"]
    executors = descriptor_entries(descriptor_text, "objectValidationRule")
    problems, seen = [], set()
    for index, rule in enumerate(rules):
        where = f"object-validation-rules.json[{index}]"
        if not isinstance(rule, dict):
            problems.append(f"{where}: must be an object")
            continue
        unknown = sorted(set(rule) - {"object", "externalReferenceCode", "label", "rule", "errorMessage"})
        if unknown:
            problems.append(f"{where}: unknown keys {unknown}")
        if not OBJECT_ERC.match(str(rule.get("object", ""))):
            problems.append(f"{where}.object: the object ERC is required")
        erc = rule.get("externalReferenceCode")
        if not OBJECT_ERC.match(str(erc or "")):
            problems.append(f"{where}.externalReferenceCode: an uppercase ERC for the rule is required")
        elif erc in seen:
            problems.append(f"{where}.externalReferenceCode: '{erc}' is used twice")
        seen.add(erc)
        if rule.get("rule") not in executors:
            problems.append(
                f"{where}.rule: '{rule.get('rule')}' is not an objectValidationRule in client-extension.yaml "
                f"({sorted(executors)})"
            )
        for key in ("label", "errorMessage"):
            if not isinstance(rule.get(key), dict) or not rule[key]:
                problems.append(
                    f'{where}.{key}: a text per language is required ({{"en-US": ...}})'
                    + ("; Liferay shows it when the service answers false" if key == "errorMessage" else "")
                )
    for erc in sorted(executors - {r.get("rule") for r in rules if isinstance(r, dict)}):
        problems.append(f"objectValidationRule '{erc}' is not wired to an object in object-validation-rules.json")
    return problems


def validation_rule_body(rule):
    """The object admin API body of one object-validation-rules.json entry."""
    return {
        "active": True,
        "engine": f"function#{rule['rule']}",
        "errorLabel": _i18n(rule["errorMessage"]),
        "externalReferenceCode": rule["externalReferenceCode"],
        "name": _i18n(rule["label"]),
        "outputType": "fullValidation",
        "script": "",
    }
