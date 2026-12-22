"""Rules and checks for workflow folders (skill liferay-workflows, #244).

A workflow folder holds workflow.xml (the Kaleo definition) and workflow.json (its title per language and the CMS
structures it is linked to). deploy_workflow.py validates both with validate_folder() before it contacts Liferay.
Every rule here was checked live on 2026.Q4.3 against the XSD and validators the instance ships
(liferay-workflow-definition_7_4_0.xsd in portal-impl, the node validators in portal-workflow-kaleo-definition-impl).
A rule exists because Liferay rejects the definition with "Unable to parse definition" or another unclear message,
or because it accepts the definition and the workflow then fails (a misspelled role is created empty, an undefined
template variable leaves the entry stuck without a task, a condition node has no evaluator without scripting).
"""

import json
import re
import xml.etree.ElementTree as ET

from lda.objects import ERC, LANGUAGE, Problems
from lda.rest import error_text

WORKFLOW = "/o/headless-admin-workflow/v1.0"
NAMESPACE = "urn:liferay.com:liferay-workflow_7.4.0"
SCHEMA_LOCATION = "http://www.liferay.com/dtd/liferay-workflow-definition_7_4_0.xsd"
XSI = "http://www.w3.org/2001/XMLSchema-instance"

NAME = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
# Liferay's own pattern for the script language of a workflow action client extension (XSD script-language-type).
FUNCTION = re.compile(r"^function#[a-z][a-zA-Z0-9]*(-[a-zA-Z0-9]+)*$")
EMAIL = re.compile(r"^[^@\s]+@[^.\s]+\..+$")
RESOURCE_ACTION = re.compile(r"^[A-Z][A-Z_]*$")
MAX_NODE_NAME = 200  # KaleoDefinitionValidationException.MustSetValidNodeNameLength

# WorkflowConstants status codes a <status> action may set.
STATUSES = {
    0: "approved",
    1: "pending",
    2: "draft",
    3: "expired",
    4: "denied",
    5: "inactive",
    6: "incomplete",
    7: "scheduled",
}
ROLE_TYPES = {"regular", "site", "depot"}
# Accepted by Liferay, but a task of an object entry assigned to such a role gets no assignee (checked on 2026.Q4.3):
# entries carry no organization or account context for the role.
REFUSED_ROLE_TYPES = {"organization", "account"}
NOTIFICATION_TYPES = {"email", "user-notification"}
TEMPLATE_LANGUAGES = {"text", "freemarker"}
SCALES = {"second", "minute", "hour", "day", "week", "month", "year"}
RECEPTION_TYPES = {"to", "cc", "bcc"}
NODES = {"state", "task", "fork", "join", "join-xor"}

REFUSED_NODES = {
    "condition": (
        "condition nodes need a Groovy, Java or DRL script, and Liferay refuses scripts while Script Management is "
        "off (the default); a condition with function# has no evaluator and leaves the entry stuck. Let a backend "
        "action choose the transition instead (WORKFLOW_RECIPES.md, 'Backend actions')"
    ),
    "ai-decision": "AI nodes belong to the AI Hub, which LDA builds from v1.1",
    "ai-hub-agent": "AI nodes belong to the AI Hub, which LDA builds from v1.1",
    "llm": "AI nodes belong to the AI Hub, which LDA builds from v1.1",
    "http-request": "LDA does not build HTTP request nodes; call a backend action (function#) instead",
    "service": "service nodes call Java code deployed into Liferay, which LDA does not build",
}
REFUSED_ELEMENTS = {
    "timers": "timers on states, forks and joins are not built by LDA; put a task timer on the task that waits",
    "task-forms": "task forms belong to Kaleo Forms, which LDA does not build",
    "scripted-assignment": "scripted assignments need Groovy, which Liferay refuses while Script Management is off",
    "scripted-recipient": "scripted recipients need Groovy, which Liferay refuses while Script Management is off",
    "role-id": "role ids differ per instance: name the role with <role-type> and <name>",
    "user-id": "user ids differ per instance: name the user with <email-address>",
    "screen-name": "name the user with <email-address>",
    "script-required-contexts": "LDA builds no script actions",
}

# Child grammar of each element LDA builds: (children in the order the XSD requires, required children, children
# that may repeat). An order of None means any order (an XSD choice that repeats).
_ACTION = (
    ["name", "description", "script", "script-language", "status", "priority", "execution-type"],
    {"name", "execution-type"},
    set(),
)
_NOTIFICATION = (
    ["name", "description", "template", "template-language", "notification-type", "recipients", "execution-type"],
    {"name", "template", "template-language", "notification-type", "execution-type"},
    {"notification-type", "recipients"},
)
_ROLE = (["role-external-reference-code", "role-type", "name", "auto-create"], {"role-type", "name"}, set())
_USER = (["user-external-reference-code", "email-address"], set(), set())
GRAMMAR = {
    "workflow-definition": (None, {"name"}, set()),  # name, description, version first; checked separately
    "state": (
        ["name", "description", "metadata", "actions", "initial", "labels", "transitions"],
        {"name"},
        set(),
    ),
    "task": (
        ["name", "description", "metadata", "actions", "assignments", "labels", "task-timers", "transitions"],
        {"name", "assignments", "transitions"},
        set(),
    ),
    "fork": (["name", "description", "metadata", "actions", "labels", "transitions"], {"name", "transitions"}, set()),
    "actions": (None, set(), {"action", "notification"}),
    "action": _ACTION,
    "timer-action": (
        ["name", "description", "script", "script-language", "status", "priority"],
        {"name"},
        set(),
    ),
    "notification": _NOTIFICATION,
    "timer-notification": (_NOTIFICATION[0][:-1], _NOTIFICATION[1] - {"execution-type"}, _NOTIFICATION[2]),
    "recipients": (["address", "roles", "user", "assignees"], set(), {"address", "user"}),
    "roles": (["role"], {"role"}, {"role"}),
    "role": _ROLE,
    "user": _USER,
    "assignments": (None, set(), {"user"}),
    "reassignments": (None, set(), {"user"}),
    "resource-actions": (["resource-action"], {"resource-action"}, {"resource-action"}),
    "labels": (["label"], {"label"}, {"label"}),
    "transitions": (["transition"], {"transition"}, {"transition"}),
    "transition": (["labels", "name", "target", "default"], {"name", "target"}, set()),
    "task-timers": (["task-timer"], {"task-timer"}, {"task-timer"}),
    "task-timer": (
        ["name", "description", "delay", "recurrence", "blocking", "timer-actions"],
        {"name", "delay", "timer-actions"},
        set(),
    ),
    "delay": (["duration", "scale"], {"duration", "scale"}, set()),
    "recurrence": (["duration", "scale"], {"duration", "scale"}, set()),
    "timer-actions": (None, set(), {"timer-action", "timer-notification", "reassignments"}),
}
GRAMMAR["join"] = GRAMMAR["join-xor"] = GRAMMAR["fork"]
# Elements whose content is text only.
TEXT = {
    "name",
    "description",
    "metadata",
    "version",
    "initial",
    "label",
    "target",
    "default",
    "script",
    "script-language",
    "status",
    "priority",
    "execution-type",
    "template",
    "template-language",
    "notification-type",
    "address",
    "role-external-reference-code",
    "role-type",
    "auto-create",
    "user-external-reference-code",
    "email-address",
    "resource-action",
    "duration",
    "scale",
    "blocking",
    "assignees",
}

# FreeMarker variables Liferay sets for every notification (checked live; the rest of the workflow context depends on
# the asset). Any other variable needs a default (${url!""}) or a guard (<#if url??>, ?has_content): an undefined one
# aborts the step, and the entry stays pending without a task.
ALWAYS_SET = {"userName", "userId", "entryType", "entryClassPK", "entryClassName", "groupId", "companyId"}
SET_IN_TASKS = {"taskName", "workflowTaskAssignees"}
FTL_EXPRESSION = re.compile(r"\$\{(.*?)\}", re.S)
FTL_GUARD = re.compile(r"([A-Za-z_]\w*)\s*(\?\?|\?has_content)")
IDENTIFIER = re.compile(r"^\s*([A-Za-z_]\w*)")


def local(tag):
    return tag.split("}", 1)[1] if tag.startswith("{") else tag


def text(element, child):
    found = element.find(f"{{{NAMESPACE}}}{child}")
    return (found.text or "").strip() if found is not None else None


def children(element, tag=None):
    return [c for c in element if tag is None or local(c.tag) == tag]


def default_transition(transition):
    """A transition is the default one unless it says <default>false</default> (XSD default true)."""
    return (text(transition, "default") or "true").lower() != "false"


# ---- the folder ------------------------------------------------------------------------------------------------


def erc_of(name):
    """The workflow definition's ERC, derived from its name (claim-approval -> CLAIM_APPROVAL)."""
    return name.upper().replace("-", "_")  # not a language key


def link_erc(name, space, structure):
    return f"{erc_of(name)}_{space}_{structure}"


# ---- the definition API (#565) -------------------------------------------------------------------------------------
# 2026.Q4 reads and writes a definition by its ERC (GET and PUT .../workflow-definitions/by-external-reference-code/
# {erc}). 2026.Q3 and the 2026.Q1 LTS have neither: there a definition is read by its name (.../by-name/{name}) and
# deployed with POST .../workflow-definitions/deploy, which keeps the externalReferenceCode of the body and makes a
# redeploy the next version of the same definition (checked on 2026.Q1.16 LTS). Their link endpoints are the same.

OPENAPI = f"{WORKFLOW}/openapi.json"
BY_ERC = "/v1.0/workflow-definitions/by-external-reference-code/{externalReferenceCode}"


def has_erc_endpoints(get):
    """True when Liferay reads and writes a definition by its ERC. `get(path)` returns (status, data).

    Decided by what the instance offers, never by its release name. An unreadable API counts as available, so the
    script keeps its usual path and reports the real error there."""
    status, data = get(OPENAPI)
    if status != 200 or not isinstance(data, dict) or not isinstance(data.get("paths"), dict):
        return True
    operations = data["paths"].get(BY_ERC) or {}
    return "get" in operations and "put" in operations


def deploy_body(xml, name, erc, title):
    """The body of POST .../workflow-definitions/deploy, where Liferay has no endpoints by ERC."""
    return {"content": xml, "name": name, "externalReferenceCode": erc, "title_i18n": title, "active": True}


# ---- workflow links (#255) -----------------------------------------------------------------------------------------
# Liferay has no API to delete a workflow definition link, and a PUT never changes a link's version: a link switched to
# another workflow keeps the old version number, and new items then wait without a task (checked on 2026.Q4.3).
# A link that no longer applies is detached instead (an empty workflow name on a class name that is no model; it is
# then listed under no workflow), and a new link is POSTed, which takes the version it is given.

UNLINKED = "lda.unlinked."


class LinkError(Exception):
    """Liferay refused or changed a new workflow link."""


def link_site(link):
    """The site or Space ERC a stored workflow link applies in, or '' for the whole instance."""
    return (link.get("groupExternalReferenceCode") or "") if int(link.get("groupId") or 0) else ""


def fits(link, class_name, site, name, version):
    """Whether a stored link names the workflow at its current version, for that class name and place."""
    return (
        link.get("className") == class_name
        and link_site(link) == site
        and link.get("workflowDefinitionName") == name
        and int(link.get("workflowDefinitionVersion") or 0) == version
    )


def detached(link):
    """The PUT body that detaches a stored link; None when it has no ERC to address it by."""
    erc = link.get("externalReferenceCode")
    if not erc:
        return None
    return {
        "externalReferenceCode": erc,
        "className": UNLINKED + link["className"],
        "groupId": int(link.get("groupId") or 0),
        "workflowDefinitionName": "",
        "workflowDefinitionVersion": int(link.get("workflowDefinitionVersion") or 0),
    }


def post_link(liferay, definition, body, erc, tries=20):
    """POST a new link of a definition ({id, name, version}) and return its ERC.

    A detached link keeps its ERC, so when Liferay says the ERC is in use, the next one is tried: <erc>_2, <erc>_3 ..."""
    version = int(definition["version"])
    for attempt in range(1, tries + 1):
        candidate = erc if attempt == 1 else f"{erc}_{attempt}"
        status, data = liferay.request(
            "POST",
            f"{WORKFLOW}/workflow-definitions/{definition['id']}/workflow-definition-links",
            dict(body, externalReferenceCode=candidate, workflowDefinitionName=definition["name"],
                 workflowDefinitionVersion=version),
        )  # fmt: skip
        if status == 400 and "already in use" in error_text(data):
            continue
        if status not in (200, 201):
            raise LinkError(f"linking workflow '{definition['name']}' failed (HTTP {status}): {error_text(data)}")
        if data.get("workflowDefinitionName") != definition["name"] or (
            int(data.get("workflowDefinitionVersion") or 0) != version
        ):
            raise LinkError(
                f"linking workflow '{definition['name']}': Liferay stored link {candidate} as "
                f"{data.get('workflowDefinitionName')} version {data.get('workflowDefinitionVersion')}"
            )
        return candidate
    raise LinkError(f"linking workflow '{definition['name']}': every link ERC from {erc} to {erc}_{tries} is in use")


def validate_settings(data, problems, where="workflow.json"):
    """workflow.json: {"title": {"en_US": ...}, "links": [{"structure": ERC, "space": ERC}]}."""
    if not isinstance(data, dict):
        problems.add(where, "must be a JSON object")
        return {}
    for key in data:
        if key not in ("title", "links"):
            problems.add(where, f"unknown property '{key}' (a workflow file has 'title' and 'links')")
    title = data.get("title")
    if not isinstance(title, dict) or not title:
        problems.add(f"{where} title", 'must be a map of translations such as {"en_US": "Claim Approval"}')
        title = {}
    for language, value in title.items():
        if not LANGUAGE.match(str(language)):
            problems.add(f"{where} title", f"'{language}' must be a language id such as 'en_US' (underscore)")
        if not isinstance(value, str) or not value.strip():
            problems.add(f"{where} title", f"the {language} title must not be empty")
    links = data.get("links", [])
    if not isinstance(links, list):
        problems.add(f"{where} links", "must be a list")
        links = []
    seen = set()
    for index, link in enumerate(links):
        at = f"{where} links[{index}]"
        if not isinstance(link, dict):
            problems.add(at, 'must be an object such as {"structure": "ACME_NEWS", "space": "ACME_NEWSROOM"}')
            continue
        if "object" in link:
            problems.add(
                at,
                '[liferay-workflows.objects-link-themselves] objects link their workflow in their own definition file ("workflow": "<name>", liferay-objects '
                "skill); list only CMS content structures here",
            )
            continue
        for key in link:
            if key not in ("structure", "space"):
                problems.add(at, f"unknown property '{key}' (a link has 'structure' and 'space')")
        for key in ("structure", "space"):
            if not isinstance(link.get(key), str) or not ERC.match(link.get(key) or ""):
                problems.add(at, f"'{key}' must be an ERC (uppercase letters, digits and '_')")
        pair = (link.get("structure"), link.get("space"))
        if pair in seen:
            problems.add(at, f"structure '{pair[0]}' in Space '{pair[1]}' is listed twice")
        seen.add(pair)
    return {k for k in title if LANGUAGE.match(str(k))}


def parse(xml_text, problems, where="workflow.xml"):
    try:
        return ET.fromstring(xml_text.encode("utf-8") if isinstance(xml_text, str) else xml_text)
    except ET.ParseError as error:
        problems.add(where, f"is not well-formed XML: {error}")
        return None


def validate_folder(xml_text, settings, folder_name=None):
    """All offline problems of a workflow folder, as a Problems list (empty when it is valid)."""
    problems = Problems()
    languages = validate_settings(settings, problems)
    root = parse(xml_text, problems)
    if root is not None:
        validate_definition(root, problems, languages, folder_name)
    return problems


# ---- the definition --------------------------------------------------------------------------------------------


def validate_definition(root, problems, languages=(), folder_name=None):
    where = "workflow.xml"
    if root.tag != f"{{{NAMESPACE}}}workflow-definition":
        if local(root.tag) == "workflow-definition":
            problems.add(
                where,
                f"the root element must use the namespace {NAMESPACE} (copy the header from the template); Liferay "
                "parses other namespaces with old rules",
            )
        else:
            problems.add(where, f"the root element must be <workflow-definition>, not <{local(root.tag)}>")
        return
    name = text(root, "name")
    if not name:
        problems.add(where, "needs a <name>: the workflow's name, lowercase with '-' (e.g. claim-approval)")
    elif not NAME.match(name):
        problems.add(
            "<name>",
            f"[liferay-workflows.name-format] '{name}' must be lowercase letters, digits and '-' (e.g. claim-approval)",
        )
    elif folder_name and name != folder_name:
        problems.add("<name>", f"'{name}' must be the folder's name, '{folder_name}'")
    _validate_root_order(root, problems)
    nodes = {}
    for element in root:
        tag = local(element.tag)
        if tag in ("name", "description", "version"):
            continue
        node_name = text(element, "name") or ""
        at = f"{tag} '{node_name}'" if node_name else f"<{tag}>"
        if tag in REFUSED_NODES:
            problems.add(at, f"[liferay-workflows.unbuilt-elements] not built: {REFUSED_NODES[tag]}")
            continue
        if tag not in NODES:
            problems.add(at, f"unknown element (a definition holds {sorted(NODES)} nodes)")
            continue
        _validate_element(element, at, problems, context=tag)
        if not node_name:
            continue
        if len(node_name) > MAX_NODE_NAME:
            problems.add(at, f"the name is longer than {MAX_NODE_NAME} characters")
        if node_name in nodes:
            problems.add(at, "a node with this name exists twice; node names must be unique")
        nodes[node_name] = element
    if root.find(f"{{{NAMESPACE}}}version") is not None and not (text(root, "version") or "").isdigit():
        problems.add("<version>", "must be a whole number; leave it out, Liferay counts versions itself")
    _validate_graph(nodes, problems)
    _validate_labels(nodes, languages, problems)
    _validate_positions(nodes, problems)
    return problems


def _validate_root_order(root, problems):
    seen_node = False
    order = ["name", "description", "version"]
    last = -1
    for element in root:
        tag = local(element.tag)
        if tag in order:
            if seen_node or order.index(tag) < last:
                problems.add(
                    f"<{tag}>", "must come before the nodes, in the order name, description, version (XSD order)"
                )
            if order.index(tag) == last:
                problems.add(f"<{tag}>", "appears twice")
            last = order.index(tag)
        else:
            seen_node = True


def _validate_element(element, at, problems, context):
    """Checks the children of one element against GRAMMAR and the values of its text children."""
    tag = local(element.tag)
    if element.tag.startswith("{") and not element.tag.startswith(f"{{{NAMESPACE}}}"):
        problems.add(at, f"<{tag}> is in another namespace; every element uses {NAMESPACE}")
        return
    if tag in TEXT:
        if len(element):
            problems.add(at, f"<{tag}> holds text only, not elements")
        _validate_values(element, tag, at, problems, context)
        return
    order, required, repeats = GRAMMAR[tag]
    found = []
    last = -1
    for child in element:
        if not isinstance(child.tag, str):
            continue  # comments
        name = local(child.tag)
        child_at = _child_at(at, child)
        if not child.tag.startswith(f"{{{NAMESPACE}}}"):
            problems.add(child_at, f"<{name}> is not in the namespace {NAMESPACE}")
            continue
        if name in REFUSED_ELEMENTS:
            problems.add(child_at, f"[liferay-workflows.unbuilt-elements] not built: {REFUSED_ELEMENTS[name]}")
            continue
        allowed = _allowed(tag, context)
        if name not in allowed:
            problems.add(child_at, f"<{name}> is not allowed in <{tag}> (allowed: {', '.join(sorted(allowed))})")
            continue
        if order is not None:
            index = order.index(name)
            if index < last:
                problems.add(
                    child_at,
                    f"<{name}> is out of order: Liferay requires the children of <{tag}> in the order "
                    f"{', '.join(o for o in order if o in allowed)}",
                )
            last = max(last, index)
        if name in found and name not in repeats:
            problems.add(child_at, f"<{name}> appears twice in <{tag}>")
        found.append(name)
        _validate_element(child, child_at, problems, _context(context, tag, name))
    for name in sorted(required - set(found)):
        if name == "execution-type" and context.startswith("timer"):
            continue
        problems.add(at, f"<{tag}> needs a <{name}>")
    _validate_values(element, tag, at, problems, context)


def _child_at(at, child):
    name = local(child.tag)
    label = text(child, "name") if name in ("transition", "action", "notification", "task-timer", "role") else None
    return f"{at} > {name}" + (f" '{label}'" if label else "")


def _allowed(tag, context):
    order, _, repeats = GRAMMAR[tag]
    if tag in ("assignments", "reassignments"):
        return {"roles", "user", "resource-actions"}
    if tag == "actions":
        return {"action", "notification"}
    if tag == "timer-actions":
        return {"timer-action", "timer-notification", "reassignments"}
    allowed = set(order)
    if tag == "recipients" and not context.startswith("task"):
        allowed.discard("assignees")
    return allowed


def _context(context, tag, child):
    """Where an element sits: task, task-timer (timer actions of a task) or the node type."""
    if child == "task-timer":
        return "task-timer"
    return context


def _validate_values(element, tag, at, problems, context):
    if tag in ("action", "timer-action"):
        script, status = text(element, "script"), text(element, "status")
        language = text(element, "script-language")
        if (status is None) == (language is None):
            problems.add(
                at,
                "needs either <status> (set the workflow status) or <script> with <script-language>function#<erc>"
                "</script-language> (call a backend action), not both",
            )
        if language is not None:
            if language.lower() in ("groovy", "java", "drl"):
                problems.add(
                    at,
                    f"[liferay-workflows.no-scripts] script language '{language}' is refused by Liferay while Script Management is off (the default)"
                    ": use <status> or a backend action (function#<erc>)",
                )
            elif not FUNCTION.match(language):
                problems.add(
                    at,
                    f"'{language}' must be function#<erc>, where the ERC of the workflowAction starts with a "
                    "lowercase letter and holds letters, digits and single '-' (no '_'), e.g. function#acme-claims-"
                    "auto-approve",
                )
            if script is None:
                problems.add(
                    at, "a backend action needs an empty <script><![CDATA[]]></script> before <script-language>"
                )
        if status is not None:
            if not status.lstrip("-").isdigit() or int(status) not in STATUSES:
                problems.add(
                    at,
                    f"<status> '{status}' must be one of "
                    + ", ".join(f"{code} ({label})" for code, label in STATUSES.items()),
                )
        _int(element, "priority", at, problems)
    if tag in ("action", "notification"):
        execution = text(element, "execution-type")
        allowed = {"onEntry", "onExit"} | ({"onAssignment"} if context == "task" else set())
        if execution is not None and execution not in allowed:
            problems.add(
                at,
                f"<execution-type> '{execution}' must be one of {', '.join(sorted(allowed))}"
                + ("" if context == "task" else " (onAssignment exists only in tasks)"),
            )
    if tag in ("notification", "timer-notification"):
        _validate_notification(element, at, problems, context)
    if tag == "recipients":
        reception = element.get("receptionType", "to")
        if reception not in RECEPTION_TYPES:
            problems.add(at, f"receptionType '{reception}' must be one of {', '.join(sorted(RECEPTION_TYPES))}")
        for address in children(element, "address"):
            if not EMAIL.match((address.text or "").strip()):
                problems.add(at, f"<address> '{(address.text or '').strip()}' is not an email address")
        if not len(element):
            problems.add(at, "names nobody: add <assignees/>, <user/>, <user> with <email-address>, or <roles>")
    if tag == "role":
        role_type = text(element, "role-type")
        if role_type in REFUSED_ROLE_TYPES:
            problems.add(
                at,
                f"[liferay-workflows.no-organization-account-roles] {role_type} roles get no task: Liferay assigns an object entry's task to nobody for them. Use a "
                "regular role (or a site role for site-scoped objects, a depot role for Spaces)",
            )
        elif role_type is not None and role_type not in ROLE_TYPES:
            problems.add(at, f"<role-type> '{role_type}' must be one of {', '.join(sorted(ROLE_TYPES))}")
        auto = text(element, "auto-create")
        if auto is not None and auto not in ("true", "false"):
            problems.add(at, "<auto-create> must be true or false")
    if tag == "user":
        email = text(element, "email-address")
        if email is not None and not EMAIL.match(email):
            problems.add(at, f"<email-address> '{email}' is not an email address")
    if tag in ("assignments", "reassignments"):
        kinds = {local(c.tag) for c in element if isinstance(c.tag, str)} & {"roles", "user", "resource-actions"}
        if len(kinds) > 1:
            problems.add(at, f"use one kind of assignment, not {', '.join(sorted(kinds))}")
        if not kinds:
            problems.add(at, "names nobody: add <roles>, <user/> (the creator), a <user> or <resource-actions>")
    if tag == "resource-action" and not RESOURCE_ACTION.match((element.text or "").strip()):
        problems.add(at, f"'{(element.text or '').strip()}' must be an action key in capitals, e.g. UPDATE")
    if tag == "label":
        language = element.get("language-id")
        if not language or not LANGUAGE.match(language):
            problems.add(at, f"needs language-id like 'en_US', found {language!r}")
        if not (element.text or "").strip():
            problems.add(at, "is empty")
    if tag in ("delay", "recurrence"):
        duration, scale = text(element, "duration"), text(element, "scale")
        try:
            if duration is not None and float(duration) <= 0:
                raise ValueError
        except ValueError:
            problems.add(at, f"<duration> '{duration}' must be a number above 0")
        if scale is not None and scale not in SCALES:
            problems.add(at, f"<scale> '{scale}' must be one of {', '.join(sorted(SCALES))}")
    for flag in ("initial", "default", "blocking"):
        if tag in ("state", "transition", "task-timer"):
            value = text(element, flag)
            if value is not None and value not in ("true", "false"):
                problems.add(at, f"<{flag}> must be true or false")
    if tag == "timer-actions" and not len(element):
        problems.add(at, "needs at least one timer-action, timer-notification or reassignments")


def _int(element, child, at, problems):
    value = text(element, child)
    if value is not None and not value.lstrip("-").isdigit():
        problems.add(at, f"<{child}> must be a whole number")


def _validate_notification(element, at, problems, context):
    language = text(element, "template-language")
    if language is not None and language not in TEMPLATE_LANGUAGES:
        problems.add(
            at,
            f"<template-language> '{language}' must be freemarker or text (Liferay refuses velocity)",
        )
    for kind in children(element, "notification-type"):
        value = (kind.text or "").strip()
        if value not in NOTIFICATION_TYPES:
            problems.add(
                at,
                f"[liferay-workflows.notification-types] <notification-type> '{value}' must be user-notification (the bell menu) or email (needs a mail "
                "server); Liferay refuses im, and LDA does not build the others",
            )
    template = text(element, "template")
    if template is None:
        return
    if not template:
        problems.add(at, "the <template> is empty; Liferay refuses empty notification templates")
        return
    if language == "text" and "${" in template:
        problems.add(at, "the template uses ${...} but <template-language> is text: use freemarker")
    if language == "freemarker":
        for variable in template_variables_without_default(template, context):
            problems.add(
                at,
                f"[liferay-workflows.notification-variables] ${{{variable}}} may be undefined here, and an undefined variable leaves the entry stuck without a "
                f'task: write ${{{variable}!""}} or guard it with <#if {variable}??> (always set: '
                f"{', '.join(sorted(ALWAYS_SET | (SET_IN_TASKS if context.startswith('task') else set())))})",
            )


def template_variables_without_default(template, context="task"):
    """Variables a FreeMarker template uses without a default or guard, in order of first use."""
    known = ALWAYS_SET | (SET_IN_TASKS if context.startswith("task") else set())
    guarded = {m.group(1) for m in FTL_GUARD.finditer(template)}
    missing = []
    for expression in FTL_EXPRESSION.findall(template):
        match = IDENTIFIER.match(expression)
        if not match:
            continue
        variable = match.group(1)
        rest = expression[match.end() :]
        if variable in known or variable in guarded or rest.lstrip().startswith("!") or "!" in rest.split("?")[0]:
            continue
        if variable not in missing:
            missing.append(variable)
    return missing


# ---- the graph -------------------------------------------------------------------------------------------------


def transitions_of(node):
    holder = node.find(f"{{{NAMESPACE}}}transitions")
    return children(holder, "transition") if holder is not None else []


def _validate_graph(nodes, problems):
    if not nodes:
        problems.add("workflow.xml", "has no nodes")
        return
    initial = [n for n, e in nodes.items() if local(e.tag) == "state" and (text(e, "initial") or "") == "true"]
    if not initial:
        problems.add(
            "workflow.xml",
            "[liferay-workflows.initial-and-end-states] needs one initial state: <state> with <initial>true</initial>",
        )
    elif len(initial) > 1:
        problems.add(
            "workflow.xml",
            f"[liferay-workflows.initial-and-end-states] has {len(initial)} initial states ({', '.join(initial)}); exactly one is allowed",
        )
    incoming = {n: [] for n in nodes}
    for name, element in nodes.items():
        tag = local(element.tag)
        at = f"{tag} '{name}'"
        transitions = transitions_of(element)
        names = [text(t, "name") for t in transitions]
        for duplicate in sorted({n for n in names if n and names.count(n) > 1}):
            problems.add(at, f"transition '{duplicate}' exists twice")
        for transition in transitions:
            target = text(transition, "target")
            if target and target not in nodes:
                problems.add(
                    f"{at} > transition '{text(transition, 'name')}'",
                    f"target '{target}' is not a node (nodes: {', '.join(nodes)})",
                )
            elif target:
                incoming[target].append(name)
        if tag == "task":
            defaults = [text(t, "name") for t in transitions if default_transition(t)]
            if len(defaults) > 1:
                problems.add(
                    at,
                    f"[liferay-workflows.one-default-transition] has {len(defaults)} default transitions ({', '.join(defaults)}): a transition is the default "
                    "unless it says <default>false</default>; mark all but one false",
                )
        if tag in ("fork",) and len(transitions) < 2:
            problems.add(at, "a fork needs at least two transitions (one per parallel branch)")
        if tag in ("task", "fork", "join", "join-xor") and not transitions:
            problems.add(at, "needs at least one transition")
    for name, sources in incoming.items():
        element = nodes[name]
        is_initial = name in initial
        if is_initial and sources:
            problems.add(
                f"state '{name}'",
                f"[liferay-workflows.no-return-to-initial] the initial state must not have incoming transitions (from {sources})",
            )
        if not is_initial and not sources:
            problems.add(f"{local(element.tag)} '{name}'", "no transition leads to this node")
        if local(element.tag) in ("join", "join-xor") and len(set(sources)) < 2:
            problems.add(f"{local(element.tag)} '{name}'", "a join needs transitions from at least two branches")
    terminals = [n for n, e in nodes.items() if local(e.tag) == "state" and not transitions_of(e)]
    if not terminals:
        problems.add(
            "workflow.xml",
            "[liferay-workflows.initial-and-end-states] needs a terminal state: a <state> without transitions, e.g. approved",
        )
    forks = [n for n, e in nodes.items() if local(e.tag) == "fork"]
    joins = [n for n, e in nodes.items() if local(e.tag) in ("join", "join-xor")]
    if len(forks) != len(joins):
        problems.add(
            "workflow.xml",
            f"[liferay-workflows.fork-needs-join] has {len(forks)} fork(s) and {len(joins)} join(s); every fork needs its own join or join-xor",
        )
    for fork in forks:
        if not _reaches(nodes, fork, joins):
            problems.add(
                f"fork '{fork}'",
                "[liferay-workflows.fork-needs-join] its branches must meet again in a join or join-xor",
            )
    if initial and terminals:
        reachable = _reachable(nodes, initial[0])
        if not reachable & set(terminals):
            problems.add("workflow.xml", "no terminal state can be reached from the initial state")
        for name in nodes:
            if name not in reachable and name not in initial and incoming[name]:
                problems.add(f"{local(nodes[name].tag)} '{name}'", "cannot be reached from the initial state")


def _reachable(nodes, start):
    seen, todo = set(), [start]
    while todo:
        name = todo.pop()
        if name in seen or name not in nodes:
            continue
        seen.add(name)
        todo += [text(t, "target") for t in transitions_of(nodes[name])]
    return seen


def _reaches(nodes, start, targets):
    return bool(_reachable(nodes, start) & set(targets))


def _validate_positions(nodes, problems):
    """Process Builder draws nodes without a position on top of each other, and an end state without
    "terminal": true as a plain state; presenters show this diagram."""
    for name, element in nodes.items():
        at = f"{local(element.tag)} '{name}'"
        raw = text(element, "metadata")
        try:
            metadata = json.loads(raw) if raw else {}
        except ValueError:
            problems.add(at, '<metadata> must be JSON such as <![CDATA[{"xy": [100, 250]}]]>')
            continue
        xy = metadata.get("xy") if isinstance(metadata, dict) else None
        if not (isinstance(xy, list) and len(xy) == 2 and all(isinstance(v, (int, float)) for v in xy)):
            problems.add(
                at,
                'needs a position for Process Builder: <metadata><![CDATA[{"xy": [x, y]}]]></metadata> right after '
                "<name> (without one, the diagram draws the nodes on top of each other)",
            )
        is_end = local(element.tag) == "state" and not transitions_of(element)
        if is_end and isinstance(metadata, dict) and metadata.get("terminal") is not True:
            problems.add(
                at,
                'is an end state: add "terminal": true to its <metadata> so Process Builder draws it as an End node',
            )


def _validate_labels(nodes, languages, problems):
    """Tasks and their transitions are what reviewers see: label them in every language of the title."""
    if not languages:
        return
    for name, element in nodes.items():
        if local(element.tag) != "task":
            continue
        _need_labels(element, f"task '{name}'", languages, problems, "the task name in My Workflow Tasks")
        for transition in transitions_of(element):
            _need_labels(
                transition,
                f"task '{name}' > transition '{text(transition, 'name')}'",
                languages,
                problems,
                "the button the reviewer clicks",
            )


def _need_labels(element, at, languages, problems, what):
    holder = element.find(f"{{{NAMESPACE}}}labels")
    have = {label.get("language-id") for label in children(holder, "label")} if holder is not None else set()
    missing = sorted(set(languages) - have)
    if missing:
        problems.add(
            at,
            f'[liferay-workflows.task-labels] needs <labels> with a <label language-id="..."> for {", ".join(missing)} ({what}; without it '
            "Liferay shows the raw name)",
        )


# ---- what the definition names ----------------------------------------------------------------------------------


def named_roles(root):
    """(name, role type, where) of every role the definition assigns or notifies."""
    found = []
    for role in root.iter(f"{{{NAMESPACE}}}role"):
        found.append((text(role, "name"), text(role, "role-type") or "regular"))
    return sorted(set(found))


def named_users(root):
    return sorted({(u.text or "").strip() for u in root.iter(f"{{{NAMESPACE}}}email-address")})


def named_functions(root):
    return sorted(
        {
            (e.text or "").strip()[len("function#") :]
            for e in root.iter(f"{{{NAMESPACE}}}script-language")
            if (e.text or "").strip().startswith("function#")
        }
    )


def role_problems(wanted, stored_roles):
    """Roles the definition names that Liferay doesn't have with that type. stored_roles: headless role items."""
    problems = []
    by_name = {r.get("name"): r for r in stored_roles}
    for name, role_type in wanted:
        stored = by_name.get(name)
        if stored is None:
            label = next(
                (r for r in stored_roles if name in (r.get("name_i18n") or {}).values() and r.get("name") != name),
                None,
            )
            hint = f"; '{name}' is the label of '{label['name']}': use that name" if label else ""
            problems.append(
                f"[liferay-workflows.roles-must-exist] role '{name}' ({role_type}) does not exist{hint}. Liferay would create it empty, and nobody would "
                "get the task: deploy the role first (user-permission-management skill) or fix the name"
            )
        elif stored.get("roleType") != role_type:
            problems.append(
                f"[liferay-workflows.roles-must-exist] role '{name}' is a {stored.get('roleType')} role, not {role_type}: write "
                f"<role-type>{stored.get('roleType')}</role-type>"
            )
    return problems


# ---- comparing with Liferay -------------------------------------------------------------------------------------


def canonical_xml(root):
    """A comparable form of a definition element: (tag, text, attributes, children)."""
    tag = local(root.tag)
    kids = tuple(canonical_xml(c) for c in root if isinstance(c.tag, str))
    attrs = {local(k): v for k, v in root.attrib.items() if not k.startswith(f"{{{XSI}}}")}
    if tag == "recipients":
        attrs.setdefault("receptionType", "to")  # Liferay stores the XSD default
    if tag == "workflow-definition":
        attrs = {}
    return (tag, "" if kids else (root.text or "").strip(), tuple(sorted(attrs.items())), kids)


def canonical_stored(content):
    """The same form from the content the headless API returns: a JSON rendering of the XML."""
    node = json.loads(content) if isinstance(content, str) else content
    tag = node["#tag-name"]
    kids = tuple(canonical_stored(c) for c in node.get("#child-nodes") or [])
    value = node.get("#value") or "".join(node.get("#cdata-value") or [])
    attrs = {
        k: v
        for k, v in node.items()
        if not k.startswith("#") and not k.startswith("xmlns") and not k.startswith("xsi:")
    }
    if tag == "workflow-definition":
        attrs = {}
    return (tag, "" if kids else str(value).strip(), tuple(sorted(attrs.items())), kids)


def same_definition(root, stored_content):
    try:
        return canonical_xml(root) == canonical_stored(stored_content)
    except (ValueError, KeyError, TypeError):
        return False
