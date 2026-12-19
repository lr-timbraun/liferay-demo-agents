"""Unit tests for the refusals of deploy_microservice.py's project check: a new project of either stack passes, each
broken file or key is refused with its message (#463). Consistency checks are in test_microservice_scaffold.py,
object action triggers in test_microservice_order_triggers.py."""

import importlib.util
import json
import pathlib
import sys

import pytest
from spec_changes import refused

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))

from lda import microservices as ms  # noqa: E402

TEMPLATES = ROOT / "skills" / "liferay-microservices" / "templates"
_spec = importlib.util.spec_from_file_location(
    "deploy_microservice", ROOT / "skills" / "liferay-microservices" / "scripts" / "deploy_microservice.py"
)
deploy = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(deploy)

NAME = "acme-claims-actions"


def new(tmp_path, stack):
    project = tmp_path / NAME
    ms.scaffold(TEMPLATES, project, NAME, stack)
    return project


def problems_of(project):
    return deploy.validate(project)[0]


# Changes to a project: each takes the project folder.


def remove(name):
    return lambda project: (project / name).unlink()


def write(name, text):
    return lambda project: (project / name).write_text(text, encoding="utf-8")


def replace(name, old, new_text):
    def change(project):
        path = project / name
        text = path.read_text(encoding="utf-8")
        assert old in text, f"{old!r} not in {name}"
        path.write_text(text.replace(old, new_text), encoding="utf-8")

    return change


def edit_json(name, edit):
    def change(project):
        path = project / name
        data = json.loads(path.read_text(encoding="utf-8"))
        edit(data)
        path.write_text(json.dumps(data), encoding="utf-8")

    return change


# A new project has no object actions; this one runs the template's objectAction executor.
ACTION = {"object": "ACME_CLAIM", "name": "acmeClaimTriage", "trigger": "onAfterAdd", "action": f"{NAME}-triage"}


def actions(*items):
    return write("object-actions.json", json.dumps(list(items)))


def first_action(**fields):
    return actions({**ACTION, **fields})


@pytest.mark.parametrize("stack", ["python", "spring-boot"])
def test_a_new_project_passes(tmp_path, stack):
    assert problems_of(new(tmp_path, stack)) == []


def test_a_project_with_an_object_action_passes(tmp_path):
    project = new(tmp_path, "python")
    actions(ACTION)(project)
    problems, _, _, found, _ = deploy.validate(project)
    assert (problems, found) == ([], [ACTION])


@pytest.mark.parametrize("name", deploy.REQUIRED_FILES)
def test_a_missing_required_file_stops_the_check(tmp_path, name):
    project = new(tmp_path, "python")
    (project / name).unlink()
    problems, warnings, lcp, actions, rules = deploy.validate(project)
    assert problems == [f"{name} is missing"]
    assert (lcp, actions, rules) == (None, [], [])


PYTHON_CASES = {
    "no user agent application": (
        replace("client-extension.yaml", "type: oAuthApplicationUserAgent", "type: oAuthApplicationHeadlessServer"),
        "[liferay-microservices.user-agent-app]",
    ),
    "no service address": (
        replace("client-extension.yaml", ".serviceAddress:", ".serviceHost:"),
        "the oAuthApplicationUserAgent needs a .serviceAddress line",
    ),
    "no curl": (write("Dockerfile", "FROM python:3.12-slim\n"), "the Dockerfile must install curl"),
    "LCP.json not JSON": (write("LCP.json", "{"), "LCP.json is not valid JSON"),
    "LCP id": (edit_json("LCP.json", lambda lcp: lcp.update(id="Acme-Claims")), "LCP.json 'id' must be lowercase"),
    "no target port": (
        edit_json("LCP.json", lambda lcp: lcp.pop("loadBalancer")),
        "LCP.json needs loadBalancer.targetPort",
    ),
    "target port not a number": (
        edit_json("LCP.json", lambda lcp: lcp["loadBalancer"].update(targetPort="8000")),
        "LCP.json needs loadBalancer.targetPort",
    ),
    "no OAuth application ERC": (
        edit_json("LCP.json", lambda lcp: lcp["env"].pop("LIFERAY_OAUTH_APPLICATION_EXTERNAL_REFERENCE_CODES")),
        "LCP.json env needs LIFERAY_OAUTH_APPLICATION_EXTERNAL_REFERENCE_CODES",
    ),
    "no readiness probe": (
        edit_json("LCP.json", lambda lcp: lcp.pop("readinessProbe")),
        "LCP.json needs readinessProbe.httpGet.path",
    ),
    "neither Python nor Spring Boot": (remove("app.py"), "[liferay-microservices.runtime]"),
    "object actions not JSON": (write("object-actions.json", "["), "object-actions.json is not valid JSON"),
    "action not an object": (actions(ACTION, "triage"), "object-actions.json[1]: must be an object"),
    "action object ERC": (first_action(object="acme-claim"), "object-actions.json[0].object: the object ERC"),
    "action name": (first_action(name="Acme Claim Triage"), "object-actions.json[0].name: a camelCase action name"),
    "action executor": (
        first_action(action="acme-claims-unknown"),
        "object-actions.json[0].action: 'acme-claims-unknown' is not an objectAction",
    ),
    "validation rules not JSON": (
        write("object-validation-rules.json", "["),
        "object-validation-rules.json is not valid JSON",
    ),
}


@pytest.mark.parametrize("change, expected", PYTHON_CASES.values(), ids=PYTHON_CASES.keys())
def test_a_broken_python_project_is_refused(tmp_path, change, expected):
    project = new(tmp_path, "python")
    change(project)
    problems = problems_of(project)
    assert refused(problems, expected), problems


PROPERTIES = "src/main/resources/application-default.properties"

SPRING_CASES = {
    "no default properties": (remove(PROPERTIES), "Spring Boot: " + PROPERTIES + " needs"),
    "no OAuth ERC property": (
        write(PROPERTIES, "server.port=58081\n"),
        "Spring Boot: " + PROPERTIES + " needs liferay.oauth.application.external.reference.codes",
    ),
    "not assembled from bootJar": (
        replace("client-extension.yaml", "fromTask: bootJar", "fromTask: jar"),
        "Spring Boot: client-extension.yaml must assemble 'fromTask: bootJar'",
    ),
}


@pytest.mark.parametrize("change, expected", SPRING_CASES.values(), ids=SPRING_CASES.keys())
def test_a_broken_spring_boot_project_is_refused(tmp_path, change, expected):
    project = new(tmp_path, "spring-boot")
    change(project)
    problems = problems_of(project)
    assert refused(problems, expected), problems


def test_object_actions_and_validation_rules_are_optional(tmp_path):
    project = new(tmp_path, "python")
    (project / "object-actions.json").unlink()
    (project / "object-validation-rules.json").unlink()
    problems, _, _, found_actions, found_rules = deploy.validate(project)
    assert (problems, found_actions, found_rules) == ([], [], [])
