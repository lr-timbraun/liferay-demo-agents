"""Unit tests for the liferay-workflows skill (#244, #29): the offline checks of a workflow folder, the comparison
that lets a second run skip an unchanged definition, and the live lookups' decisions (roles, backend actions)."""

import importlib.util
import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SKILL = ROOT / "skills/liferay-workflows"
sys.path.insert(0, str(ROOT / "lib"))

from lda import workflows  # noqa: E402

spec = importlib.util.spec_from_file_location("deploy_workflow", SKILL / "scripts/deploy_workflow.py")
deploy_workflow = importlib.util.module_from_spec(spec)
spec.loader.exec_module(deploy_workflow)

# The tests edit a frozen copy of the skill's example workflow, so rewording the example the skill ships breaks none of
# them (#627); test_the_shipped_template_is_valid checks the example itself.
FIXTURE = ROOT / "tests/unit/fixtures/liferay-workflows"
TEMPLATE = (FIXTURE / "workflow.xml").read_text(encoding="utf-8")
SETTINGS = json.loads((FIXTURE / "workflow.json").read_text(encoding="utf-8"))
APPROVE = "<status>0</status>"
REJECT_TRANSITION = """<transition>
				<labels>
					<label language-id="en_US">Reject</label>
				</labels>
				<name>reject</name>
				<target>rejected</target>
				<default>false</default>
			</transition>"""


def check(xml=TEMPLATE, settings=None, folder="sample-approval"):
    return workflows.validate_folder(xml, SETTINGS if settings is None else settings, folder)


def edited(old, new, xml=TEMPLATE):
    assert old in xml, old
    return xml.replace(old, new, 1)


def only(problems, text):
    assert any(text in p for p in problems), problems


# ---- the template ----------------------------------------------------------------------------------------------


def test_template_is_valid():
    assert check() == []


def test_the_shipped_template_is_valid():
    xml = (SKILL / "templates/workflow.xml").read_text(encoding="utf-8")
    settings = json.loads((SKILL / "templates/workflow.json").read_text(encoding="utf-8"))
    assert workflows.validate_folder(xml, settings) == []  # a copy's folder takes its name: not checked here


def test_folder_name_must_match():
    only(check(folder="claim-approval"), "must be the folder's name")


def test_name_format():
    only(check(edited("<name>sample-approval</name>", "<name>Sample_Approval</name>"), folder=None), "lowercase")


# ---- the file format -----------------------------------------------------------------------------------------


def test_not_well_formed():
    only(check(edited("</task>", "</tsk>")), "not well-formed XML")


@pytest.mark.parametrize("namespace", ["urn:liferay.com:liferay-workflow_7.3.0", "urn:other"])
def test_namespace(namespace):
    only(check(TEMPLATE.replace("urn:liferay.com:liferay-workflow_7.4.0", namespace)), "must use the namespace")


def test_unknown_element():
    only(check(edited("<initial>true</initial>", "<initial>true</initial><foo>bar</foo>")), "<foo> is not allowed")


def test_children_out_of_order():
    xml = edited(
        """<name>approve</name>
				<target>approved</target>""",
        """<name>approve</name>
				<labels><label language-id="en_US">Again</label></labels>
				<target>approved</target>""",
    )
    only(check(xml), "out of order")


def test_task_needs_assignments():
    start = TEMPLATE.index("<assignments>")
    end = TEMPLATE.index("</assignments>") + len("</assignments>")
    only(check(TEMPLATE[:start] + TEMPLATE[end:]), "needs a <assignments>")


@pytest.mark.parametrize(
    "node, reason",
    [
        ("<condition><name>c</name><script/><script-language>groovy</script-language></condition>", "condition"),
        ("<http-request><name>h</name></http-request>", "HTTP request"),
        ("<llm><name>l</name></llm>", "AI Hub"),
    ],
)
def test_refused_nodes(node, reason):
    only(check(edited("</workflow-definition>", node + "</workflow-definition>")), reason)


def test_state_timers_refused():
    only(check(edited("<initial>true</initial>", "<timers/><initial>true</initial>")), "task timer")


# ---- the graph -------------------------------------------------------------------------------------------------


def test_unknown_target():
    only(check(edited("<target>approved</target>", "<target>aproved</target>")), "target 'aproved' is not a node")


def test_unreachable_node():
    only(
        check(edited("</workflow-definition>", "<state><name>orphan</name></state></workflow-definition>")),
        "no transition leads to this node",
    )


def test_one_initial_state():
    start = TEMPLATE.index("<initial>true</initial>")
    problems = check(TEMPLATE[:start] + TEMPLATE[start + len("<initial>true</initial>") :])
    only(problems, "needs one initial state")


def test_two_initial_states():
    xml = edited("<name>approved</name>", "<name>approved</name>\n\t\t<initial>true</initial>")
    only(check(xml), "initial state")


def test_terminal_state_needed():
    loop = "<transitions><transition><name>again</name><target>review</target></transition></transitions>"
    assert "</actions>\n\t</state>" in TEMPLATE
    xml = TEMPLATE.replace("</actions>\n\t</state>", "</actions>\n\t\t" + loop + "\n\t</state>")  # every state
    only(check(xml), "needs a terminal state")


def test_two_default_transitions():
    only(check(edited("<default>false</default>", "<default>true</default>")), "2 default transitions")


def test_default_is_true_when_left_out():
    only(check(edited("<default>false</default>", "")), "default transitions")


def test_fork_needs_join():
    xml = edited("<target>review</target>", "<target>split</target>")
    fork = (
        "<fork><name>split</name><transitions>"
        "<transition><name>a</name><target>review</target></transition>"
        "<transition><name>b</name><target>review</target><default>false</default></transition>"
        "</transitions></fork></workflow-definition>"
    )
    only(check(xml.replace("</workflow-definition>", fork)), "fork(s) and 0 join(s)")


def test_node_name_length():
    long = "r" * 201
    xml = edited("<name>review</name>", f"<name>{long}</name>").replace(
        "<target>review</target>", f"<target>{long}</target>"
    )
    only(check(xml), "longer than 200")


# ---- labels ----------------------------------------------------------------------------------------------------


def test_labels_in_every_title_language():
    problems = check(settings={"title": {"en_US": "Sample", "de_DE": "Beispiel"}})
    only(problems, "for de_DE")
    assert sum("de_DE" in p for p in problems) == 3  # the task and its two transitions


def test_label_language_id():
    only(check(edited('language-id="en_US">Review<', 'language-id="en-US">Review<')), "language-id like 'en_US'")


# ---- actions -----------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("language", ["groovy", "java", "drl"])
def test_scripts_refused(language):
    xml = edited(APPROVE, f"<script><![CDATA[x]]></script><script-language>{language}</script-language>")
    only(check(xml), "Script Management")


@pytest.mark.parametrize("function", ["function#Acme-claims", "function#acme_claims", "function#acme--claims"])
def test_function_syntax(function):
    xml = edited(APPROVE, f"<script><![CDATA[]]></script><script-language>{function}</script-language>")
    only(check(xml), "no '_'")


def test_function_valid():
    xml = edited(APPROVE, "<script><![CDATA[]]></script><script-language>function#acme-claims-v2</script-language>")
    assert check(xml) == []


def test_function_needs_empty_script():
    xml = edited(APPROVE, "<script-language>function#acme-claims</script-language>")
    only(check(xml), "empty <script>")


def test_status_or_script_not_both():
    only(check(edited(APPROVE, "")), "either <status>")


def test_status_values():
    only(check(edited(APPROVE, "<status>9</status>")), "<status> '9'")


def test_on_assignment_only_in_tasks():
    only(
        check(edited("<execution-type>onEntry</execution-type>", "<execution-type>onAssignment</execution-type>")),
        "onAssignment exists only in tasks",
    )


# ---- notifications -------------------------------------------------------------------------------------------


def notification(template="Hello", language="text", kind="user-notification", recipients="<user />", when="onEntry"):
    return (
        f"<notification><name>n</name><template><![CDATA[{template}]]></template>"
        f"<template-language>{language}</template-language><notification-type>{kind}</notification-type>"
        f"<recipients>{recipients}</recipients><execution-type>{when}</execution-type></notification>"
    )


def with_notification(**kwargs):
    return edited("</action>\n\t\t</actions>", "</action>\n" + notification(**kwargs) + "</actions>")


def test_notification_valid():
    assert check(with_notification()) == []


@pytest.mark.parametrize("kind", ["im", "private-message", "push-notification"])
def test_notification_types(kind):
    only(check(with_notification(kind=kind)), "must be user-notification")


def test_velocity_refused():
    only(check(with_notification(language="velocity")), "refuses velocity")


def test_empty_template():
    only(check(with_notification(template="")), "is empty")


def test_text_template_with_variables():
    only(check(with_notification(template="Hi ${userName}")), "use freemarker")


def test_assignees_only_in_tasks():
    only(check(with_notification(recipients="<assignees />")), "<assignees> is not allowed")


def test_recipients_need_someone():
    only(check(with_notification(recipients="")), "names nobody")


def test_undefined_variable_needs_default():
    only(check(with_notification(language="freemarker", template="Open ${url}")), '${url!""}')


@pytest.mark.parametrize(
    "template",
    [
        "${userName} sent a ${entryType} (${entryClassPK})",
        'Open ${url!"the list"}',
        "<#if taskComments?has_content>: ${taskComments}</#if>",
        "<#if url??>${url}</#if>",
        "${userName?upper_case}",
    ],
)
def test_defined_variables(template):
    assert check(with_notification(language="freemarker", template=template)) == []


def test_task_name_only_in_tasks():
    assert workflows.template_variables_without_default("${taskName}", "state") == ["taskName"]
    assert workflows.template_variables_without_default("${taskName}", "task") == []


# ---- assignments -------------------------------------------------------------------------------------------------


def test_one_kind_of_assignment():
    xml = edited("</roles>\n\t\t</assignments>", "</roles>\n\t\t\t<user />\n\t\t</assignments>")
    only(check(xml), "one kind of assignment")


@pytest.mark.parametrize(
    "element, text",
    [("<role-id>1</role-id>", "role ids"), ("<scripted-assignment/>", "Groovy")],
)
def test_refused_assignment_elements(element, text):
    only(check(edited("<roles>", element + "<roles>")), text)


def test_role_type_value():
    only(check(edited("<role-type>regular</role-type>", "<role-type>space</role-type>")), "<role-type> 'space'")


@pytest.mark.parametrize("role_type", ["organization", "account"])
def test_role_types_without_assignee(role_type):
    xml = edited("<role-type>regular</role-type>", f"<role-type>{role_type}</role-type>")
    only(check(xml), "assigns an object entry's task to nobody")


def test_user_by_email_only():
    xml = edited("<roles>", "<user><screen-name>anna</screen-name></user><roles>")
    only(check(xml), "<email-address>")


def test_timer_scale_and_actions():
    timer = (
        "<task-timers><task-timer><name>t</name><delay><duration>2</duration><scale>days</scale></delay>"
        "<timer-actions/></task-timer></task-timers>"
    )
    problems = check(edited("</labels>\n\t\t<transitions>", "</labels>\n" + timer + "<transitions>"))
    only(problems, "<scale> 'days'")
    only(problems, "at least one timer-action")


# ---- workflow.json ------------------------------------------------------------------------------------------------


def test_settings_need_title():
    only(check(settings={"links": []}), "title")


def test_settings_unknown_key():
    only(check(settings={"title": {"en_US": "S"}, "roles": []}), "unknown property 'roles'")


def test_object_links_belong_to_the_object():
    only(check(settings={"title": {"en_US": "S"}, "links": [{"object": "ACME_CLAIM"}]}), "own definition file")


def test_structure_link_format():
    problems = check(settings={"title": {"en_US": "S"}, "links": [{"structure": "acme-news", "space": "ACME"}]})
    only(problems, "'structure' must be an ERC")


# ---- what the definition names ------------------------------------------------------------------------------------

ROLES = [
    {"name": "Administrator", "roleType": "regular", "name_i18n": {}},
    {"name": "Asset Library Content Reviewer", "roleType": "depot", "name_i18n": {"en-US": "Space Content Reviewer"}},
]


def test_role_problems():
    wanted = [("Administrator", "regular"), ("Administrator", "site"), ("Claims Reviewr", "regular")]
    problems = workflows.role_problems(wanted, ROLES)
    assert len(problems) == 2
    only(problems, "is a regular role, not site")
    only(problems, "would create it empty")


def test_role_label_hint():
    only(workflows.role_problems([("Space Content Reviewer", "depot")], ROLES), "use that name")


def test_named_roles_users_functions():
    xml = with_notification(recipients="<user><email-address>anna@acme.example</email-address></user>")
    xml = edited(APPROVE, "<script><![CDATA[]]></script><script-language>function#acme-approve</script-language>", xml)
    root = workflows.parse(xml, workflows.Problems())
    assert workflows.named_roles(root) == [("Administrator", "regular")]
    assert workflows.named_users(root) == ["anna@acme.example"]
    assert workflows.named_functions(root) == ["acme-approve"]


def test_function_lookup(tmp_path):
    project = tmp_path / "liferay/client-extensions/acme-actions"
    project.mkdir(parents=True)
    (project / "LCP.json").write_text("{}", encoding="utf-8")
    (project / "client-extension.yaml").write_text(
        "acme-oaua:\n    type: oAuthApplicationUserAgent\nacme-approve:\n    name: A\n    type: workflowAction\n",
        encoding="utf-8",
    )
    deployer = deploy_workflow.Deployer(None, None, tmp_path)
    only(deployer.function_problems(["acme-approve"]), "is not deployed")
    only(deployer.function_problems(["acme-other"]), "defines a workflowAction 'acme-other'")
    (tmp_path / "osgi/client-extensions").mkdir(parents=True)
    (tmp_path / "osgi/client-extensions/acme-actions.zip").write_bytes(b"")
    assert deployer.function_problems(["acme-approve"]) == []


# ---- comparing with Liferay ----------------------------------------------------------------------------------------


def stored_form(element):
    """The JSON rendering of the XML that the headless API returns as content."""
    node = {"#tag-name": workflows.local(element.tag)}
    node.update({workflows.local(k): v for k, v in element.attrib.items() if not k.startswith("{")})
    kids = [stored_form(c) for c in element]
    if kids:
        node["#child-nodes"] = kids
    elif (element.text or "").strip():
        node["#cdata-value" if workflows.local(element.tag) == "template" else "#value"] = (
            [element.text.strip()] if (workflows.local(element.tag) == "template") else element.text.strip()
        )
    if workflows.local(element.tag) == "recipients":
        node.setdefault("receptionType", "to")
    return node


def test_same_definition():
    xml = with_notification(language="freemarker", template="${userName} approved it")
    root = workflows.parse(xml, workflows.Problems())
    stored = json.dumps(stored_form(root))
    assert workflows.same_definition(root, stored)
    changed = workflows.parse(xml.replace("approved it", "rejected it"), workflows.Problems())
    assert not workflows.same_definition(changed, stored)


def test_same_definition_bad_content():
    assert not workflows.same_definition(workflows.parse(TEMPLATE, workflows.Problems()), "not json")


def test_erc_of():
    assert workflows.erc_of("claim-approval") == "CLAIM_APPROVAL"
    assert (
        workflows.link_erc("claim-approval", "ACME_NEWSROOM", "ACME_NEWS") == "CLAIM_APPROVAL_ACME_NEWSROOM_ACME_NEWS"
    )


def test_new_folder(tmp_path):
    deploy_workflow.new_folder("claim-approval", tmp_path)
    folder = tmp_path / "claim-approval"
    xml = (folder / "workflow.xml").read_text(encoding="utf-8")
    settings = json.loads((folder / "workflow.json").read_text(encoding="utf-8"))
    assert settings["title"] == {"en_US": "Claim Approval"}
    assert workflows.validate_folder(xml, settings, "claim-approval") == []


# ---- positions for Process Builder ---------------------------------------------------------------------------------


def test_node_needs_position():
    only(check(edited('<metadata><![CDATA[{"xy": [450, 250]}]]></metadata>', "")), "needs a position")


def test_end_state_needs_terminal():
    xml = edited('{"terminal": true, "xy": [800, 150]}', '{"xy": [800, 150]}')
    only(check(xml), '"terminal": true')


def test_metadata_must_be_json():
    only(check(edited('{"xy": [450, 250]}', "xy 450 250")), "must be JSON")


# ---- structure links (#255) ----------------------------------------------------------------------------------------

BLOG = "com.liferay.object.model.ObjectDefinition#B1O9"


class FakeFolder:
    def __init__(self, name, links):
        self.name, self.links, self.folder = name, links, pathlib.Path("liferay/workflows") / name


class FakeLinkApi:
    """Answers the calls of Deployer.link(); holds ERCs of detached links."""

    def __init__(self, links, taken=()):
        self.links, self.taken, self.calls = links, set(taken), []

    def get(self, path):
        if "/object-definitions/" in path:
            return 200, {"className": BLOG}
        if path.endswith("workflow-definitions?pageSize=200"):
            return 200, {"items": [{"id": 1}]}
        return 200, {"items": self.links}

    def request(self, method, path, body=None):
        self.calls.append((method, body["externalReferenceCode"], body["workflowDefinitionName"]))
        if method == "POST" and body["externalReferenceCode"] in self.taken:
            return 400, {"title": "This external reference code is already in use."}
        return 200, body


def space_link(erc, name, version):
    return {"externalReferenceCode": erc, "className": BLOG, "groupId": 7, "groupExternalReferenceCode": "ACME_SPACE",
            "workflowDefinitionName": name, "workflowDefinitionVersion": version}  # fmt: skip


def link_calls(links, taken=()):
    liferay = FakeLinkApi(links, taken)
    folder = FakeFolder("blog-review", [{"structure": "L_CMS_BLOG", "space": "ACME_SPACE"}])
    deployer = deploy_workflow.Deployer(liferay, folder)
    deployer.link(folder.links[0], {"id": 2, "name": "blog-review", "version": 4})
    return liferay.calls


def test_structure_link_switches_from_another_workflow():
    calls = link_calls([space_link("OLD_LINK", "old-review", 3)], taken={"BLOG_REVIEW_ACME_SPACE_L_CMS_BLOG"})
    assert calls == [
        ("PUT", "OLD_LINK", ""),
        ("POST", "BLOG_REVIEW_ACME_SPACE_L_CMS_BLOG", "blog-review"),
        ("POST", "BLOG_REVIEW_ACME_SPACE_L_CMS_BLOG_2", "blog-review"),
    ]


def test_structure_link_unchanged_writes_nothing():
    assert link_calls([space_link("BLOG_REVIEW_ACME_SPACE_L_CMS_BLOG", "blog-review", 4)]) == []


def test_structure_link_with_a_stale_version_is_replaced():
    calls = link_calls([space_link("BLOG_REVIEW_ACME_SPACE_L_CMS_BLOG", "blog-review", 3)])
    assert [c[0] for c in calls] == ["PUT", "POST"]


def test_two_folders_linking_one_structure_are_refused(tmp_path):
    for name in ("blog-review", "blog-fast-track"):
        folder = tmp_path / "liferay/workflows" / name
        folder.mkdir(parents=True)
        links = [{"structure": "L_CMS_BLOG", "space": "ACME_SPACE"}]
        (folder / "workflow.json").write_text(json.dumps({"title": {"en_US": name}, "links": links}), encoding="utf-8")
    folder = FakeFolder("blog-review", [{"structure": "L_CMS_BLOG", "space": "ACME_SPACE"}])
    only(deploy_workflow.Deployer(None, folder, tmp_path).claimed_elsewhere(), "blog-fast-track")
    other = FakeFolder("blog-review", [{"structure": "L_CMS_BASIC_WEB_CONTENT", "space": "ACME_SPACE"}])
    assert deploy_workflow.Deployer(None, other, tmp_path).claimed_elsewhere() == []


# ---- the definition API without endpoints by ERC (#565) ------------------------------------------------------------

BY_ERC_PATH = "/v1.0/workflow-definitions/by-external-reference-code/{externalReferenceCode}"


def openapi(by_erc):
    paths = {
        "/v1.0/workflow-definitions/by-name/{name}": {"get": {}},
        "/v1.0/workflow-definitions/deploy": {"post": {}},
    }
    if by_erc:
        paths[BY_ERC_PATH] = {"get": {}, "put": {}}
    return 200, {"paths": paths}


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        (openapi(True), True),
        (openapi(False), False),
        ((200, {"paths": {BY_ERC_PATH: {"get": {}}}}), False),  # read by ERC, but no PUT
        ((404, None), True),  # unreadable: keep the usual path, which reports the real error
        ((200, "not json"), True),
    ],
)
def test_has_erc_endpoints(answer, expected):
    assert workflows.has_erc_endpoints(lambda path: answer) is expected


class OlderWorkflowApi:
    """A 2026.Q3 / 2026.Q1 LTS workflow API: no definition endpoints by ERC (they answer 404), POST /deploy instead."""

    def __init__(self, stored=None):
        self.stored, self.calls = stored, []

    def get(self, path):
        if path.endswith("/openapi.json"):
            return openapi(False)
        if "/workflow-definitions/by-external-reference-code/" in path and "/workflow-definition-links" not in path:
            return 404, {"status": "NOT_FOUND"}
        if "/workflow-definitions/by-name/" in path:
            return (200, self.stored) if self.stored else (404, {"status": "NOT_FOUND"})
        return 200, {"items": []}

    def request(self, method, path, body=None):
        self.calls.append((method, path))
        if "/by-external-reference-code/" in path:
            return 404, {"status": "NOT_FOUND"}
        if method == "POST" and path.endswith("/workflow-definitions/deploy"):
            version = int(self.stored["version"]) + 1 if self.stored else 1
            # Liferay answers with the definition as JSON, as 2026.Q4 does (checked on 2026.Q1.16 LTS)
            content = json.dumps(stored_form(workflows.parse(body["content"], workflows.Problems())))
            self.stored = dict(body, id=42, version=str(version), content=content)
            return 200, self.stored
        return 200, body


def template_folder(tmp_path):
    folder = tmp_path / "sample-approval"
    folder.mkdir()
    (folder / "workflow.xml").write_text(TEMPLATE, encoding="utf-8")
    (folder / "workflow.json").write_text(json.dumps(SETTINGS), encoding="utf-8")
    return deploy_workflow.Workflow(folder)


def test_older_api_deploys_by_name(tmp_path, capsys):
    wf = template_folder(tmp_path)
    api = OlderWorkflowApi()
    deploy_workflow.Deployer(api, wf, tmp_path).deploy()
    assert api.calls == [("POST", f"{workflows.WORKFLOW}/workflow-definitions/deploy")]
    assert api.stored["externalReferenceCode"] == wf.erc and api.stored["name"] == wf.name
    assert "created and published (id 42, version 1)" in capsys.readouterr().out


def test_older_api_second_run_changes_nothing(tmp_path, capsys):
    wf = template_folder(tmp_path)
    api = OlderWorkflowApi()
    deploy_workflow.Deployer(api, wf, tmp_path).deploy()
    api.calls.clear()
    deploy_workflow.Deployer(api, wf, tmp_path).deploy()
    assert api.calls == []
    assert "is unchanged" in capsys.readouterr().out


def test_older_api_takes_over_a_definition_with_another_erc(tmp_path, capsys):
    wf = template_folder(tmp_path)
    api = OlderWorkflowApi({"id": 42, "name": wf.name, "externalReferenceCode": "OTHER", "version": "3",
                            "content": json.dumps(stored_form(workflows.parse(TEMPLATE, workflows.Problems()))), "title_i18n": SETTINGS["title"], "active": True})  # fmt: skip
    deployer = deploy_workflow.Deployer(api, wf, tmp_path)
    assert deployer.stored() is None  # by name, but not the folder's ERC
    deployer.deploy()
    assert api.stored["externalReferenceCode"] == wf.erc and api.stored["version"] == "4"
    assert "gets the ERC" in capsys.readouterr().out


def test_older_api_verifies(tmp_path):
    wf = template_folder(tmp_path)
    api = OlderWorkflowApi()
    deployer = deploy_workflow.Deployer(api, wf, tmp_path)
    deployer.deploy()
    assert deployer.verify()[0] == []
