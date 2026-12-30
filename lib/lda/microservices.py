"""Checks a microservice client extension's OAuth application on the running instance.

When Liferay starts, it re-registers each client extension's OAuth application. If that runs before an object's REST
application is up, the application keeps only some of that object's methods (e.g. GET without POST/PATCH), and every
call that writes the object fails with 403 while Liferay reports healthy. There is no API for an application's scope
grants, so this reads them from the database, read-only (PostgreSQL, LDM's default).

What a scope grants depends on its family (SCOPE_FAMILIES): object and REST scopes grant HTTP methods, JSON web
services scopes grant Liferay's own `everything.*` scopes. A family the table doesn't know passes with one grant and a
notice; only object and REST grants can go missing in the start-order race, so only they are repaired by a redeploy.

It also records which source a deployment was built from (source_hash, code_problems): a container or a zip that is
older than the project's source is reported, with the plain deploy as the fix (#300).

It also checks the addresses LDM wrote into a deployed extension (address_problems), wires them itself for an
extension with a payment integration, which LDM does not cover (wire_addresses, LDM bug, #410), checks the home page URL
Liferay holds for such an extension (home_page_problems, #398), and holds the workarounds for
LDM and Liferay bugs that deploy_microservice.py applies (repair_dxp_routes), each tracked in its own LDA issue.
"""

import datetime
import hashlib
import json
import re
import subprocess
import zipfile
from pathlib import Path

from lda.languages import by_language_id

WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
OBJECT_METHODS = {"GET"} | WRITE_METHODS
OAUTH_TYPES = {"oAuthApplicationUserAgent", "oAuthApplicationHeadlessServer"}
# Extensions Liferay calls at their OAuth application's home page URL plus a fixed path (no resourcePath): their
# application must carry the container's address, because the public host is unreachable from Liferay's container.
# commercePaymentIntegration: /set-up-payment, /authorize, /capture, /cancel, /refund (checked on 2026.Q4.3).
HOME_PAGE_TYPES = {"commercePaymentIntegration"}


def internal_applications(config):
    """ERCs of the OAuth applications that HOME_PAGE_TYPES entries use, in a parsed *.client-extension-config.json."""
    return {
        entry.get("oAuth2ApplicationExternalReferenceCode")
        for entry in config.values()
        if entry.get("type") in HOME_PAGE_TYPES and entry.get("oAuth2ApplicationExternalReferenceCode")
    }


def address_problems(config, public_host, internal_address):
    """
    Where the addresses in a deployed extension's parsed *.client-extension-config.json don't let browsers and Liferay
    reach the service (empty when they do). `ldm deploy <project> <zip>` writes them (LDM 2.27.6, LDM-#2707), but
    reports a failed rewrite only as a warning:

    - a user agent application is called by browsers at the service's public host (`<LCP id>.<LDM host>`); one that a
      payment integration uses (HOME_PAGE_TYPES) and a headless server application are called by Liferay, at the
      service's container (`<ldm project>-<LCP id>:<port>`, over http);
    - Liferay calls an action at its absolute `resourcePath`, or at its application's address plus the relative one:
      either way it must end up at the container.
    """
    problems = []
    internal = internal_applications(config)
    applications = {}
    for pid, entry in config.items():
        if entry.get("type") not in OAUTH_TYPES:
            continue
        erc = pid.split("~", 1)[-1]
        inside = erc in internal or entry.get("type") == "oAuthApplicationHeadlessServer"
        applications[erc] = inside
        want = internal_address if inside else public_host
        if entry.get(".serviceAddress") != want:
            # builder-only: the deployment's state, not a spec choice
            problems.append(f"OAuth application {erc} has the address {entry.get('.serviceAddress')}, not {want}")
        elif inside and entry.get(".serviceScheme") != "http":
            # builder-only: the deployment's state, not a spec choice
            problems.append(f"OAuth application {erc} uses {entry.get('.serviceScheme')}; its container answers http")
    for pid, entry in config.items():
        path = entry.get("resourcePath")
        application = entry.get("oAuth2ApplicationExternalReferenceCode")
        if not application or not isinstance(path, str):
            continue
        if path.startswith("/") and not applications.get(application):
            # builder-only: the deployment's state, not a spec choice
            problems.append(f"{pid.split('~', 1)[-1]} has the relative resourcePath {path}, which Liferay can't reach")
        elif path.startswith("http") and "://localhost" in path:
            # builder-only: the deployment's state, not a spec choice
            problems.append(f"{pid.split('~', 1)[-1]} still calls {path}")
    return problems


def home_page_url(routes_dir, application):
    """The home page URL Liferay published for an OAuth application (routes/default/<project>), or None."""
    path = Path(routes_dir) / f"{application}.oauth2.home.page.uri"
    try:
        return path.read_text(encoding="utf-8").strip().rstrip("/")
    except OSError:
        return None


def home_page_problems(routes_dir, config, internal_address):
    """
    Where the home page URLs Liferay holds for the applications a payment integration uses (internal_applications)
    are not the service's container over http (empty when they are). Liferay calls a payment integration at that URL:
    with https, every payment fails with an SSLException (#398). Liferay publishes the URL it holds in the extension's
    routes (`<erc>.oauth2.home.page.uri`), not the zip, so a zip built by older code shows up here.
    """
    problems = []
    want = f"http://{internal_address}"
    for application in sorted(internal_applications(config)):
        found = home_page_url(routes_dir, application)
        if found is None:
            # builder-only: the deployment's state, not a spec choice
            problems.append(f"Liferay has published no home page URL for OAuth application {application}")
        elif found != want:
            # builder-only: the deployment's state, not a spec choice
            problems.append(
                f"Liferay calls the payment integration of OAuth application {application} at {found}, not {want}"
            )
    return problems


def wire_addresses(config, public_host, internal_address):
    """
    Sets a built extension's addresses, in its parsed *.client-extension-config.json, for an extension with a payment
    integration (HOME_PAGE_TYPES). LDM writes the addresses of every other extension on `ldm deploy`, but gives every
    user agent application the public host over https, where Liferay can't call a payment integration (LDM bug, #410):

    - each OAuth application's address is the service's public host over https (`<LCP id>.<LDM host>`, LDM's
      route). Browsers call it there: OAuth2Client sends requests only under the application's home page URL.
    - each action's relative `resourcePath` becomes the absolute URL of the service's container on LDM's network
      (`http://<ldm project>-<LCP id>:<port><path>`). Liferay calls an absolute resourcePath as it is, and inside
      Liferay's container the public host resolves to the container itself.
    - an OAuth application that a payment integration uses (HOME_PAGE_TYPES) gets the container's address instead:
      Liferay calls the integration at the application's home page URL, and no browser calls such a service. So does
      a headless server application, as LDM does it: only Liferay calls it.

    Returns the ERCs of the changed actions.
    """
    changed = []
    internal = internal_applications(config)
    for pid, entry in config.items():
        if entry.get("type") in OAUTH_TYPES:
            inside = pid.split("~", 1)[-1] in internal or entry.get("type") == "oAuthApplicationHeadlessServer"
            entry[".serviceAddress"] = internal_address if inside else public_host
            entry[".serviceScheme"] = "http" if inside else "https"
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


#: What Liferay's scope finders grant for each scope family, as stored in oauth2scopegrant.scope (checked on
#: Liferay 2026.Q4.3). Per alias suffix: the grants that must all be there, and whether one write method is enough.
#: `repairable`: grants of this family can go missing when Liferay registers the application before the API is up,
#: and a redeploy of the zip brings them back.
JSONWS_PREFIX = "liferay-json-web-services."
SCOPE_FAMILIES = {
    "object": {
        "repairable": True,
        "everything": (OBJECT_METHODS, False),
        "everything.read": ({"GET"}, False),
        "everything.write": (WRITE_METHODS, False),
    },
    # A REST application grants only the methods it has (Liferay.Segments.Asah.REST: DELETE, GET, POST)
    "rest": {
        "repairable": True,
        "everything": ({"GET"}, True),
        "everything.read": ({"GET"}, False),
        "everything.write": (set(), True),
    },
    # JSON web services: Liferay's own scopes. .everything.read also grants everything.read.documents.download and
    # everything.read.userprofile; .everything grants all of them and `everything`
    "json-ws": {
        "repairable": False,
        "everything": ({"everything", "everything.read", "everything.write"}, False),
        "everything.read": ({"everything.read"}, False),
        "everything.write": ({"everything.write"}, False),
    },
}


def scope_family(alias):
    """The SCOPE_FAMILIES key of a scope alias, or None for a family the check doesn't know."""
    if alias.startswith("c_"):
        return "object"
    if alias.startswith(JSONWS_PREFIX):
        return "json-ws"
    if alias.startswith("Liferay.") and alias.endswith((".everything", ".everything.read", ".everything.write")):
        return "rest"
    return None


def _suffix(alias):
    for suffix in ("everything.read", "everything.write", "everything"):
        if alias.endswith("." + suffix):
            return suffix
    return None


def expected_grants(alias):
    """(grants that must all be there, whether one write method must be there), or None: at least one grant, nothing
    more is known."""
    family = SCOPE_FAMILIES.get(scope_family(alias))
    suffix = _suffix(alias)
    if family is None or suffix is None:
        return None
    required, one_write = family[suffix]
    return set(required), one_write


def compare_grants(alias, granted):
    """
    (problem, notice) for one scope alias and its stored grants: problem names what is missing (None when nothing
    is), notice says that the family is unknown and only one grant was required (None otherwise).
    """
    if not granted:
        return f"scope {alias} has no grants", None
    wanted = expected_grants(alias)
    if wanted is None:
        return None, (
            f"scope {alias}: a scope family this check doesn't know; it has {len(granted)} grant(s) "
            f"({', '.join(sorted(granted))}), which is all that is checked"
        )
    required, one_write = wanted
    missing = sorted(required - granted)
    if one_write and not granted & WRITE_METHODS:
        missing.append("any write method")
    if missing:
        return f"scope {alias} lacks {', '.join(missing)} (granted: {', '.join(sorted(granted))})", None
    return None, None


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


def scope_report(meta, project):
    """
    The scope grants of every OAuth application a project declares, against what each scope's family grants:
    {"problems": [...], "notices": [...], "repairable": bool}. `repairable` is True when a redeploy can repair every
    problem (an application that isn't registered, or missing object or REST grants). Raises RuntimeError when the
    database cannot be read.
    """
    problems, notices, repairable = [], [], True
    descriptor = (Path(project) / "client-extension.yaml").read_text(encoding="utf-8")
    for erc, scopes in oauth_applications(descriptor).items():
        grants = stored_grants(meta, erc)
        if grants is None:
            problems.append(f"OAuth application '{erc}' is not registered in Liferay")
            continue
        for alias in scopes:
            problem, notice = compare_grants(alias, grants.get(alias, set()))
            if problem:
                # builder-only: scope grants are the instance's state, not a spec choice
                problems.append(f"'{erc}': {problem}")
                family = SCOPE_FAMILIES.get(scope_family(alias))
                repairable = repairable and bool(family and family["repairable"])
            if notice:
                notices.append(f"'{erc}': {notice}")
    return {"problems": problems, "notices": notices, "repairable": repairable}


def race_explained(problems):
    """Whether the start-order race (Liferay registered the application before the API was up) may explain these
    problems: only object and REST scopes, and applications that aren't registered."""
    for problem in problems:
        match = re.search(r"scope (\S+) ", problem)
        if match and scope_family(match.group(1)) not in ("object", "rest"):
            return False
    return True


OBJECT_ERC = re.compile(r"^[A-Z][A-Z0-9_]*$")

# Object action triggers every object has; Liferay refuses `standalone` on system objects (ERCs starting with L_).
OBJECT_ACTION_TRIGGERS = ["onAfterAdd", "onAfterUpdate", "onAfterDelete", "standalone"]
# Triggers of single system objects: Liferay registers each as a message bus destination of one model class
# (commerce: CommerceMessagingConfigurator). Only those that fire for the object are listed. Checked on 2026.Q4.3.
SYSTEM_OBJECT_TRIGGERS = {
    "L_COMMERCE_ORDER": ["liferay/commerce_order_status", "liferay/commerce_payment_status"],
}


def object_action_trigger_problem(object_erc, trigger):
    """Why an object action can't use `trigger` on the object `object_erc`, or None when it can."""
    system = str(object_erc or "").startswith("L_")
    allowed = [t for t in OBJECT_ACTION_TRIGGERS if not (system and t == "standalone")]
    allowed += SYSTEM_OBJECT_TRIGGERS.get(object_erc, [])
    if trigger in allowed:
        return None
    if trigger == "standalone":
        return "Liferay refuses 'standalone' on a system object; use one of " + str(allowed)
    owners = [erc for erc, triggers in SYSTEM_OBJECT_TRIGGERS.items() if trigger in triggers]
    if owners:
        return f"'{trigger}' is a trigger of {', '.join(owners)} only"
    return f"must be one of {allowed}"


def descriptor_entries(descriptor_text, entry_type):
    """ERCs of the entries of one type in client-extension.yaml (top-level keys with `    type: <entry_type>`)."""
    return set(
        re.findall(rf"^([a-z0-9-]+):\n(?:    .*\n)*?    type: {re.escape(entry_type)}\s*$", descriptor_text, flags=re.M)
    )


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
            problems.append(
                f"{where}.externalReferenceCode: [liferay-microservices.validation-rule-erc] an uppercase ERC for the rule is required"
            )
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
    return problems


def validation_rule_body(rule):
    """The object admin API body of one object-validation-rules.json entry."""
    return {
        "active": True,
        "engine": f"function#{rule['rule']}",
        "errorLabel": by_language_id(rule["errorMessage"]),
        "externalReferenceCode": rule["externalReferenceCode"],
        "name": by_language_id(rule["label"]),
        "outputType": "fullValidation",
        "script": "",
    }


# ---- New projects from the templates, and the names that must agree across a project's files -------------------

PROJECT_NAME = re.compile(r"^[a-z][a-z0-9]*(-[a-z0-9]+)*$")
STACKS = {"python": "python-microservice", "spring-boot": "spring-boot-microservice"}
#: LCP.json keeps Liferay Cloud's routes paths, as in Liferay's samples; LDM sets its own on purpose (#151).
ROUTES_VARIABLES = {
    "LIFERAY_ROUTES_CLIENT_EXTENSION": "/etc/liferay/lxc/ext-init-metadata",
    "LIFERAY_ROUTES_DXP": "/etc/liferay/lxc/dxp-metadata",
}
#: The names the templates use, which scaffold() derives from the new project's name.
_TEMPLATE_NAME = "acme-claims-actions"
_TEMPLATE_PACKAGE = "com.acme.claims"
_TEMPLATE_APPLICATION_CLASS = "ClaimsActionsApplication"
_TEMPLATE_TITLE = "ACME Claims Actions"
#: Display names of the templates' example functions; a project that still has them hasn't replaced the examples.
TEMPLATE_EXAMPLE_NAMES = {"ACME Claim Triage", "ACME Claim Auto Approval", "ACME Claim Amount Limit"}
# The template's example custom route (no client-extension.yaml entry: a custom element calls it directly).
TEMPLATE_EXAMPLE_ROUTES = {"/claims/estimate"}
_SKIPPED_PARTS = {".gradle", "bin", "build", "dist", "node_modules", "__pycache__"}
_JAVA_KEYWORDS = set(
    "abstract assert boolean break byte case catch char class const continue default do double else enum extends "
    "false final finally float for goto if implements import instanceof int interface long native new null package "
    "private protected public return short static strictfp super switch synchronized this throw throws transient "
    "true try void volatile while".split()
)


def lcp_id(name):
    """LCP.json's id: the project name without '-' (acme-orders-actions -> acmeordersactions)."""
    return name.replace("-", "")


def title_of(name):
    return " ".join(part.capitalize() for part in name.split("-"))


def application_erc(name):
    return f"{name}-oaua"


def java_package(name):
    """com.<words> when every word is a Java identifier, else com.<LCP id>."""
    parts = name.split("-")
    if all(re.match(r"^[a-z][a-z0-9]*$", p) and p not in _JAVA_KEYWORDS for p in parts):
        return "com." + ".".join(parts)
    identifier = lcp_id(name)
    return (
        f"com.{identifier}"
        if re.match(r"^[a-z]", identifier) and identifier not in _JAVA_KEYWORDS
        else f"com.x{identifier}"
    )


def application_class(name):
    return "".join(part.capitalize() for part in name.split("-")) + "Application"


def scaffold(templates_dir, target, name, stack, title=None):
    """
    Copies a microservice template to target with every name derived from `name`: the OAuth application ERC
    (<name>-oaua) everywhere it appears, the example functions' ERCs (<name>-<suffix>), the application's display
    name, LCP.json's id, and for Spring Boot the Java package and application class. object-actions.json and
    object-validation-rules.json start empty, so the new project deploys before any object exists. Returns the files.
    """
    if not PROJECT_NAME.match(name):
        raise ValueError(f"'{name}' must be lowercase words joined by '-' (e.g. acme-orders-actions)")
    if stack not in STACKS:
        raise ValueError(f"unknown stack '{stack}' (one of {sorted(STACKS)})")
    template, target = Path(templates_dir) / STACKS[stack], Path(target)
    if target.exists():
        raise ValueError(f"{target} already exists")
    package = java_package(name)
    replacements = {
        application_erc(_TEMPLATE_NAME): application_erc(name),
        _TEMPLATE_NAME: name,
        _TEMPLATE_NAME.rsplit("-", 1)[0] + "-": name + "-",  # example function ERCs: acme-claims-triage
        lcp_id(_TEMPLATE_NAME): lcp_id(name),
        _TEMPLATE_TITLE: title or title_of(name),
        _TEMPLATE_APPLICATION_CLASS: application_class(name),
        f"package {_TEMPLATE_PACKAGE};": f"package {package};",
    }
    # One pass, longest name first: a replacement must never apply to text another one wrote (#261: the prefix
    # acme-claims- would otherwise turn a new acme-claims-actions-oaua into acme-claims-actions-actions-oaua).
    names = re.compile("|".join(re.escape(k) for k in sorted(replacements, key=len, reverse=True)))
    template_package_dir = Path(*_TEMPLATE_PACKAGE.split("."))
    written = []
    for source in sorted(template.rglob("*")):
        relative = source.relative_to(template)
        if source.is_dir() or _SKIPPED_PARTS & set(relative.parts):
            continue
        parts = relative.parts
        java_root = ("src", "main", "java")
        if parts[:3] == java_root and Path(*parts[3:]).parent == template_package_dir:
            relative = Path(
                *java_root,
                *package.split("."),
                relative.name.replace(_TEMPLATE_APPLICATION_CLASS, application_class(name)),
            )
        destination = target / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        if relative.name in ("object-actions.json", "object-validation-rules.json"):
            destination.write_text("[]\n", encoding="utf-8")
        else:
            try:
                text = source.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                destination.write_bytes(source.read_bytes())
            else:
                text = names.sub(lambda match: replacements[match.group(0)], text)
                destination.write_text(text, encoding="utf-8", newline="")
        written.append(destination)
    return written


_PYTHON_ROUTE = re.compile(r"@app\.(?:get|post|put|patch|delete)\(\s*[\"']([^\"']+)[\"']")
_JAVA_CLASS_MAPPING = re.compile(r"@RequestMapping\(\s*(?:(?:value|path)\s*=\s*)?\"([^\"]*)\"")
_JAVA_METHOD_MAPPING = re.compile(
    r"@(?:Get|Post|Put|Patch|Delete)Mapping(?:\(\s*(?:(?:value|path)\s*=\s*)?\"([^\"]*)\"\s*\))?"
)


def code_routes(project):
    """The paths the project's code serves: @app.<method>("...") in Python, @RequestMapping + @<Method>Mapping in Java."""
    project, routes = Path(project), set()
    for source in project.glob("*.py"):
        routes |= set(_PYTHON_ROUTE.findall(source.read_text(encoding="utf-8", errors="replace")))
    for source in (project / "src" / "main" / "java").rglob("*.java"):
        text = source.read_text(encoding="utf-8", errors="replace")
        base = (_JAVA_CLASS_MAPPING.search(text) or [None, ""])[1]
        methods = _JAVA_METHOD_MAPPING.findall(text)
        for sub in methods or ([""] if base else []):
            path = "/" + "/".join(p.strip("/") for p in (base, sub) if p.strip("/"))
            routes.add(path)
    return routes


def _properties(path):
    values = {}
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and not line.lstrip().startswith("#"):
                values[key.strip()] = value.strip()
    return values


def consistency_problems(project, descriptor_text, lcp):
    """
    (problems, warnings) for the names a microservice repeats across its files: the OAuth application ERC, the port,
    LCP.json's id, the routes variables, and a route in the code for every function and the readiness path.
    """
    from lda.client_extensions import read_descriptor

    project = Path(project)
    problems, warnings = [], []
    try:
        descriptor = read_descriptor(descriptor_text)
    except ValueError as error:
        return [f"client-extension.yaml can't be read: {error}"], []
    entries = {k: v for k, v in descriptor.items() if k != "assemble" and isinstance(v, dict)}
    applications = [k for k, v in entries.items() if v.get("type") == "oAuthApplicationUserAgent"]
    servers = [k for k, v in entries.items() if v.get("type") == "oAuthApplicationHeadlessServer"]
    functions = {
        k: v for k, v in entries.items() if v.get("type") in ("objectAction", "objectValidationRule", "workflowAction")
    }
    spring = (project / "build.gradle").is_file()
    properties = _properties(project / "src" / "main" / "resources" / "application-default.properties")
    env = lcp.get("env") or {}

    if len(applications) != 1:
        problems.append(
            f"[liferay-microservices.user-agent-app] client-extension.yaml needs exactly one oAuthApplicationUserAgent, found {applications}"
        )
    application = applications[0] if applications else None
    if application:
        # The user agent application first (the Python template takes it from there), then the headless server
        # applications for privileged steps (MICROSERVICE_GUIDE.md, "Whose token for which step")
        wanted = ",".join([application, *servers])
        listed = env.get("LIFERAY_OAUTH_APPLICATION_EXTERNAL_REFERENCE_CODES")
        if listed != wanted:
            # builder-only: names the project's files must repeat, not a spec choice
            problems.append(
                f"LCP.json env.LIFERAY_OAUTH_APPLICATION_EXTERNAL_REFERENCE_CODES is '{listed}', expected '{wanted}' "
                "(the oAuthApplicationUserAgent of client-extension.yaml first, then each oAuthApplicationHeadlessServer)"
            )
        if spring:
            codes = properties.get("liferay.oauth.application.external.reference.codes")
            if sorted((codes or "").split(",")) != sorted(wanted.split(",")):
                # builder-only: names the project's files must repeat, not a spec choice
                problems.append(
                    f"application-default.properties liferay.oauth.application.external.reference.codes is '{codes}', "
                    f"expected '{wanted}' (the OAuth applications in client-extension.yaml)"
                )
            service = properties.get("liferay.service.application.external.reference.code", "")
            if servers and service not in servers:
                # builder-only: names the project's files must repeat, not a spec choice
                problems.append(
                    f"application-default.properties liferay.service.application.external.reference.code is "
                    f"'{service}', expected one of {servers} (ServiceAccess takes the service's token from it)"
                )
            elif service and service not in servers:
                # builder-only: names the project's files must repeat, not a spec choice
                problems.append(
                    f"application-default.properties liferay.service.application.external.reference.code names "
                    f"'{service}', which is not an oAuthApplicationHeadlessServer in client-extension.yaml"
                )
        for erc, entry in functions.items():
            if entry.get("oAuth2ApplicationExternalReferenceCode") != application:
                problems.append(
                    f"'{erc}' oAuth2ApplicationExternalReferenceCode is "
                    f"'{entry.get('oAuth2ApplicationExternalReferenceCode')}', not the project's OAuth application "
                    f"'{application}'"
                )

    for erc in servers:
        if not ({"userAccountScreenName", "userAccountEmailAddress"} & set(entries[erc])):
            warnings.append(
                f"'{erc}' names no userAccountScreenName: its token acts as default-service-account, an administrator. "
                "Name a dedicated service user with only the roles its privileged steps need"
            )

    expected_id = lcp_id(project.name)
    if lcp.get("id") != expected_id:
        problems.append(f"LCP.json id is '{lcp.get('id')}', expected '{expected_id}' (the project name without '-')")

    for variable, value in ROUTES_VARIABLES.items():
        if env.get(variable) != value:
            problems.append(
                f"LCP.json env.{variable} must be '{value}' (Liferay Cloud's path, as in Liferay's samples; LDM sets "
                "its own on purpose)"
            )

    ports = {}
    address = (entries.get(application) or {}).get(".serviceAddress", "") if application else ""
    match = re.match(r"^localhost:(\d+)$", address)
    if match:
        ports["client-extension.yaml .serviceAddress"] = int(match.group(1))
    elif application:
        problems.append(f"'{application}' .serviceAddress must be 'localhost:<port>' (the script sets LDM's address)")
    ports["LCP.json loadBalancer.targetPort"] = (lcp.get("loadBalancer") or {}).get("targetPort")
    for index, port in enumerate(lcp.get("ports") or []):
        ports[f"LCP.json ports[{index}].port"] = (port or {}).get("port")
    for probe in ("livenessProbe", "readinessProbe"):
        if probe in lcp:
            ports[f"LCP.json {probe}.httpGet.port"] = ((lcp[probe] or {}).get("httpGet") or {}).get("port")
    dockerfile = project / "Dockerfile"
    docker_text = dockerfile.read_text(encoding="utf-8") if dockerfile.is_file() else ""
    for index, port in enumerate(re.findall(r"^EXPOSE\s+(\d+)", docker_text, flags=re.M)):
        ports["Dockerfile EXPOSE" + (f" #{index + 1}" if index else "")] = int(port)
    if spring:
        if "server.port" in properties:
            ports["application-default.properties server.port"] = (
                int(properties["server.port"]) if properties["server.port"].isdigit() else properties["server.port"]
            )
        else:
            problems.append("application-default.properties needs server.port")
    else:
        uvicorn = re.search(r"--port[\"',\s]+(\d+)", docker_text)
        if uvicorn:
            ports["Dockerfile CMD --port"] = int(uvicorn.group(1))
    distinct = {p for p in ports.values()}
    if len(distinct) > 1:
        problems.append(
            "the port differs across files: " + ", ".join(f"{where} = {port}" for where, port in ports.items())
        )

    routes = code_routes(project)
    readiness = ((lcp.get("readinessProbe") or {}).get("httpGet") or {}).get("path")
    wanted = {erc: entry.get("resourcePath") for erc, entry in functions.items()}
    if readiness:
        wanted["LCP.json readinessProbe"] = readiness
    for erc, path in wanted.items():
        if not path:
            problems.append(f"'{erc}' needs a resourcePath (the route Liferay calls)")
        elif path not in routes:
            where = "a @RequestMapping in src/main/java" if spring else "an @app.<method> route in *.py"
            problems.append(f"'{erc}' calls {path}, but no code serves it ({where}; served: {sorted(routes)})")

    rules_file = project / "object-validation-rules.json"
    try:
        rules = json.loads(rules_file.read_text(encoding="utf-8")) if rules_file.is_file() else []
    except ValueError:
        rules = []  # validate() reports the broken file
    wired = {r.get("rule") for r in rules if isinstance(r, dict)} if isinstance(rules, list) else set()
    for erc, entry in functions.items():
        if entry.get("type") == "objectValidationRule" and erc not in wired:
            warnings.append(
                f"objectValidationRule '{erc}' is not wired to an object in object-validation-rules.json: it does "
                "nothing until it is"
            )
    for path in sorted(routes & TEMPLATE_EXAMPLE_ROUTES):
        warnings.append(
            f"the code still serves the template's example custom route {path}: replace it with the spec's route or "
            "delete it"
        )
    custom = routes - {entry.get("resourcePath") for entry in functions.values()} - {readiness}
    if not functions and not custom:
        problems.append(
            "the project serves nothing but its readiness path: declare an objectAction, workflowAction or "
            "objectValidationRule in client-extension.yaml, or serve a custom route a custom element calls"
        )
    for erc, entry in functions.items():
        if entry.get("name") in TEMPLATE_EXAMPLE_NAMES:
            warnings.append(
                f"'{erc}' is still the template's example ({entry['name']}): replace it with the spec's function or "
                "delete it with its route"
            )
    return problems, warnings


# ---- Which source a deployment was built from (#300) -------------------------------------------------------------

#: The file the deploy adds to the built zip: the hash of the project's source. It reaches Liferay's copy
#: (osgi/client-extensions/<project>.zip), LDM's build folder (client-extensions/<project>/) and, through the
#: templates' `COPY . /app`, the container (/app/lda-source.sha256).
SOURCE_HASH_FILE = "lda-source.sha256"
CONTAINER_HASH_PATH = "/app/" + SOURCE_HASH_FILE


def source_hash(project):
    """SHA-256 over the project's source files (relative path and content), without build output."""
    project = Path(project)
    digest = hashlib.sha256()
    for path in sorted(project.rglob("*")):
        relative = path.relative_to(project)
        if not path.is_file() or _SKIPPED_PARTS & set(relative.parts) or relative.name == SOURCE_HASH_FILE:
            continue
        digest.update(relative.as_posix().encode("utf-8") + b"\0")
        digest.update(path.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return digest.hexdigest()


def add_source_hash(zip_path, value):
    """Writes the source hash into a built zip (replacing an older one)."""
    zip_path = Path(zip_path)
    with zipfile.ZipFile(zip_path) as archive:
        if SOURCE_HASH_FILE not in archive.namelist():
            members = None
        else:
            members = [(info, archive.read(info)) for info in archive.infolist() if info.filename != SOURCE_HASH_FILE]
    if members is not None:
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
            for info, data in members:
                archive.writestr(info, data)
    with zipfile.ZipFile(zip_path, "a", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(SOURCE_HASH_FILE, value + "\n")


def zip_source_hash(zip_path):
    """The source hash recorded in a built zip, or None."""
    try:
        with zipfile.ZipFile(zip_path) as archive:
            return archive.read(SOURCE_HASH_FILE).decode("utf-8").strip()
    except (OSError, KeyError, zipfile.BadZipFile):
        return None


def container_source_hash(service):
    """The source hash in a running container, '' when the container has none, None when it can't be read."""
    if _docker("inspect", "--format", "{{.State.Status}}", service) != "running":
        return None
    try:
        result = subprocess.run(
            ["docker", "exec", service, "cat", CONTAINER_HASH_PATH],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.strip() if result.returncode == 0 else ""


def compare_sources(current, deployed):
    """
    (problems, notices) for the project's current source hash against the deployed ones:
    {"container": hash, '' (none recorded) or None (not running), "ldm": hash or None, "liferay": hash or None}.
    """
    recorded = {where: value for where, value in deployed.items() if value}
    if not recorded:
        return [], [
            "no source hash recorded for the deployed build (deployed before LDA recorded one): run the plain deploy "
            "once so that the check can tell whether it runs the project's current code"
        ]
    where_names = {
        "container": "the running container",
        "ldm": "LDM's build folder (client-extensions/)",
        "liferay": "Liferay's copy (osgi/client-extensions/)",
    }
    older = [where_names[where] for where, value in recorded.items() if value != current]
    if deployed.get("container") == "" and recorded:
        older.insert(0, where_names["container"] + " (built before the source hash was recorded)")
    if not older:
        return [], []
    names = ", ".join(older[:-1]) + " and " + older[-1] if len(older) > 1 else older[0]
    return [f"{names} {'hold' if len(older) > 1 else 'holds'} code older than the project's source"], []


def code_problems(workspace, ldm_project, project):
    """
    (problems, notices): whether the deployed microservice was built from the project's current source. Compares the
    source hash with the one in the running container, in LDM's build folder and in Liferay's copy of the zip. A
    code change since the last plain deploy, or a snapshot restore that brought an older build back, shows here.
    Empty for a project that isn't deployed.
    """
    workspace, project = Path(workspace), Path(project)
    context = workspace / "client-extensions" / project.name
    liferay_zip = workspace / "osgi" / "client-extensions" / f"{project.name}.zip"
    try:
        service_id = json.loads((context / "LCP.json").read_text(encoding="utf-8")).get("id")
    except (OSError, ValueError):
        return [], []
    hash_file = context / SOURCE_HASH_FILE
    deployed = {
        "container": container_source_hash(f"{ldm_project}-{service_id}"),
        "ldm": hash_file.read_text(encoding="utf-8").strip() if hash_file.is_file() else None,
        "liferay": zip_source_hash(liferay_zip) if liferay_zip.is_file() else None,
    }
    return compare_sources(source_hash(project), deployed)


# ---- The containers LDM runs -------------------------------------------------------------------------------------


def _docker(*args):
    try:
        result = subprocess.run(
            ["docker", *args], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return result.stdout.strip()


def started_before(container, folders):
    """Whether the container started before a file in these folders was last written (it may hold old content)."""
    started = _docker("inspect", "--format", "{{.State.StartedAt}}", container)
    # Keep the fraction: Liferay often writes the routes in the same second the container starts.
    match = re.match(r"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(\.\d+)?", started)
    times = [f.stat().st_mtime for folder in folders if folder.is_dir() for f in folder.iterdir() if f.is_file()]
    if not match or not times:
        return False
    when = datetime.datetime.fromisoformat(match[1]).replace(tzinfo=datetime.timezone.utc).timestamp()
    return when + float("0" + (match[2] or "")) < max(times)


def compose_environment(compose_text, service):
    """{variable: [values]} of a service's `environment:` list in LDM's docker-compose.yml (empty without it)."""
    values, inside, in_env = {}, False, False
    for line in compose_text.splitlines():
        if re.match(r"^  \S", line):
            inside = line.strip() == f"{service}:"
            in_env = False
            continue
        if not inside:
            continue
        if re.match(r"^    \S", line):
            in_env = line.strip() == "environment:"
            continue
        match = re.match(r"^\s+-\s+([A-Za-z_][A-Za-z0-9_]*)=(.*)$", line) if in_env else None
        if match:
            values.setdefault(match[1], []).append(match[2].strip())
    return values


def env_drift(compose_text, service, lcp):
    """
    The LCP.json env variables whose value LDM's docker-compose.yml does not give the container yet. LDM writes
    LCP.json's env into docker-compose.yml only at `ldm run`; `ldm deploy --rebuild` keeps the old values, so a
    changed variable (for example a headless server application added to the OAuth application list) needs
    `ldm stop` and `ldm run`. The routes variables are left out: LDM sets its own on purpose (#151).
    """
    compose = compose_environment(compose_text, service)
    return sorted(
        key
        for key, value in (lcp.get("env") or {}).items()
        if key not in ROUTES_VARIABLES and str(value) not in compose.get(key, [])
    )


def container_problems(workspace, ldm_project, project):
    """
    Why a deployed microservice can't work after a Liferay start, as seen from its container: missing, stopped or
    unhealthy; Liferay's container port in routes/default/dxp while the service's code doesn't ignore it (#158, #558);
    a Spring Boot service that started before its OAuth routes changed (it reads them once at startup; the Python
    template reads them on every call).
    Empty for a project LDM doesn't run yet. `deploy_microservice.py --repair` repairs each of these.
    """
    workspace, project = Path(workspace), Path(project)
    copy = workspace / "client-extensions" / project.name / "LCP.json"
    try:
        service_id = json.loads(copy.read_text(encoding="utf-8")).get("id")
    except (OSError, ValueError):
        return []  # not deployed to LDM
    service = f"{ldm_project}-{service_id}"
    state = _docker(
        "inspect", "--format", "{{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{end}}", service
    )
    if not state:
        return [f"container {service} does not exist (LDM adds it at the next ldm stop + ldm run)"]
    problems = []
    compose_file = workspace / "docker-compose.yml"
    if compose_file.is_file():
        try:
            lcp = json.loads((project / "LCP.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            lcp = {}
        drift = env_drift(compose_file.read_text(encoding="utf-8"), service, lcp)
        if drift:
            # builder-only: LDM's state, not a spec choice
            problems.append(
                f"LCP.json env {', '.join(drift)} changed since LDM's last `ldm run`, which alone gives it to the "
                "container"
            )
    status, _, health = state.partition(" ")
    if status != "running" or health not in ("", "healthy"):
        problems.append(f"container {service} is {status if status != 'running' else health}")
    routes = workspace / "routes" / "default"
    dxp = routes / "dxp"
    protocol = dxp / "com.liferay.lxc.dxp.server.protocol"
    if (
        not ignores_internal_port(project)
        and protocol.is_file()
        and protocol.read_text(encoding="utf-8").strip() == "https"
        and any(
            _CONTAINER_PORT.search((dxp / name).read_text(encoding="utf-8"))
            for name in DXP_DOMAIN_FILES
            if (dxp / name).is_file()
        )
    ):
        # builder-only: Liferay's state and the template version, not a spec choice
        problems.append(
            "Liferay's routes carry its container port :8080 and this service's code, built from an older template, "
            "doesn't ignore it (LDA #158, #558): --repair repairs the routes for now; for good, copy liferay.py "
            "(Python) or InternalPortFix.java (Spring Boot) from the skill's template and deploy"
        )
    # Only the service's own OAuth routes: Liferay writes a new client id there when it registers the application
    # again, and a running Spring Boot service keeps the old one. Liferay also rewrites routes/default/dxp with
    # unchanged content (for example when another extension deploys); a dxp change that matters (:8080) is caught
    # above, and the Spring Boot service exits at startup on it.
    if (
        (project / "build.gradle").is_file()
        and status == "running"
        and started_before(service, [routes / project.name])
    ):
        problems.append(f"container {service} started before Liferay rewrote its OAuth routes")
    return problems


# ---- Workarounds for LDM and Liferay bugs, each tracked in its own LDA issue; remove them once fixed upstream -----

#: The route files that carry the instance's domains (routes/default/dxp in the LDM project).
DXP_DOMAIN_FILES = ("com.liferay.lxc.dxp.domains", "com.liferay.lxc.dxp.main.domain", "com.liferay.lxc.dxp.mainDomain")
_CONTAINER_PORT = re.compile(r"(?<=[A-Za-z0-9.-]):8080(?![0-9])")
#: The ports Liferay appends to the domains under https (#558): its container port, or the proxy's 443 after a page view.
_APPENDED_PORT = re.compile(r"(?<=[A-Za-z0-9.-]):(?:8080|443)(?![0-9])")


def ignores_internal_port(project):
    """
    True when the project's code drops Liferay's container port :8080 from an https domain in the routes itself, as
    the templates do since LDA #557: the Python template's liferay.py (INTERNAL_PORT), the Spring Boot template's
    InternalPortFix. Such a service works whatever Liferay writes into routes/default/dxp (#558).
    """
    project = Path(project)
    python = project / "liferay.py"
    if python.is_file() and "INTERNAL_PORT" in python.read_text(encoding="utf-8", errors="replace"):
        return True
    return any((project / "src").rglob("InternalPortFix.java")) if (project / "src").is_dir() else False


def repair_dxp_routes(routes_dir):
    """
    Workaround for a Liferay defect (#158, #558): Liferay appends the local port of the first request
    it serves after a start to the domains it writes into routes/default/dxp, Tomcat's connector port 8080 for LDM's
    plain http health check, which nothing serves over https. Microservices then call `https://<host>:8080` and fail. Liferay writes the
    routes again every two minutes: from then on with the local port of the first secure page view, which the
    workspace's RemoteIpValve sets to the proxy's 443 (lib/lda/tomcat.py), or without a port before one. Strips
    `:8080` and `:443` from the domain files when the protocol is https (443 is reachable, but a Spring Boot service
    built before LDA #558 then allows only https://<host>:443 as a browser origin). Returns the names of the files it
    changed.
    """
    changed = []
    for name in dxp_route_ports(routes_dir):
        path = Path(routes_dir) / name
        path.write_text(_APPENDED_PORT.sub("", path.read_text(encoding="utf-8")), encoding="utf-8")
        changed.append(name)
    return changed


def dxp_route_ports(routes_dir):
    """Read-only: the names of the domain files in routes/default/dxp that carry a port Liferay appended, which
    repair_dxp_routes strips (empty unless the protocol is https)."""
    routes_dir = Path(routes_dir)
    protocol = routes_dir / "com.liferay.lxc.dxp.server.protocol"
    if not protocol.is_file() or protocol.read_text(encoding="utf-8").strip() != "https":
        return []
    found = []
    for name in DXP_DOMAIN_FILES:
        path = routes_dir / name
        if path.is_file() and _APPENDED_PORT.search(path.read_text(encoding="utf-8")):
            found.append(name)
    return found


#: First line of the docker-compose.override.yml that LDA wrote for LDM before 2.27.4 (#159): lowercase image names for
#: an LDM project with an uppercase letter in its name. LDM 2.27.4 names them lowercase itself.
OVERRIDE_HEADER = "# Written by LDA's deploy_microservice.py. Do not edit: the script rewrites it."


def remove_old_image_override(workspace):
    """Deletes the docker-compose.override.yml LDA wrote for LDM before 2.27.4 (#159), and only that one: a leftover
    entry would make Docker Compose start a microservice --remove took away. Returns whether it deleted the file."""
    path = Path(workspace) / "docker-compose.override.yml"
    try:
        if not path.read_text(encoding="utf-8").startswith(OVERRIDE_HEADER):
            return False
    except OSError:
        return False
    path.unlink()
    return True
