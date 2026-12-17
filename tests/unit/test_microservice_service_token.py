"""Unit tests for privileged steps (#302): a headless server application next to the user agent application passes
--check when every file lists it, LDM's docker-compose.yml env drift is found, and the Python template's service token
is cached and fetched again for a new client id."""

import importlib.util
import json
import os
import pathlib
import sys
import types

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))
from lda import microservices as ms  # noqa: E402

TEMPLATES = ROOT / "skills" / "liferay-microservices" / "templates"
SERVER = (
    "acme-orders-actions-oahs:\n    .serviceAddress: localhost:8000\n    .serviceScheme: http\n"
    "    name: ACME Orders Service\n    scopes:\n        -   Liferay.Headless.Admin.Site.everything\n"
    "    type: oAuthApplicationHeadlessServer\n    userAccountScreenName: orders-service\n"
)


def check(project):
    descriptor = (project / "client-extension.yaml").read_text(encoding="utf-8")
    lcp = json.loads((project / "LCP.json").read_text(encoding="utf-8"))
    return ms.consistency_problems(project, descriptor, lcp)


def with_server(tmp_path, stack, lcp_codes, properties_codes=None, service=None, server=SERVER):
    project = tmp_path / "acme-orders-actions"
    ms.scaffold(TEMPLATES, project, "acme-orders-actions", stack)
    descriptor = project / "client-extension.yaml"
    descriptor.write_text(descriptor.read_text(encoding="utf-8") + server, encoding="utf-8")
    lcp_file = project / "LCP.json"
    lcp = json.loads(lcp_file.read_text(encoding="utf-8"))
    lcp["env"]["LIFERAY_OAUTH_APPLICATION_EXTERNAL_REFERENCE_CODES"] = lcp_codes
    lcp_file.write_text(json.dumps(lcp), encoding="utf-8")
    if stack == "spring-boot":
        properties = project / "src" / "main" / "resources" / "application-default.properties"
        text = properties.read_text(encoding="utf-8").replace(
            "codes=acme-orders-actions-oaua", f"codes={properties_codes or lcp_codes}"
        )
        if service:
            text += f"liferay.service.application.external.reference.code={service}\n"
        properties.write_text(text, encoding="utf-8")
    return project


BOTH = "acme-orders-actions-oaua,acme-orders-actions-oahs"


def test_python_project_with_a_headless_server_application(tmp_path):
    problems, warnings = check(with_server(tmp_path, "python", BOTH))
    assert problems == []
    assert not any("userAccountScreenName" in w for w in warnings)


def test_spring_boot_project_with_a_headless_server_application(tmp_path):
    project = with_server(tmp_path, "spring-boot", BOTH, service="acme-orders-actions-oahs")
    assert check(project)[0] == []


def test_user_agent_application_must_come_first(tmp_path):
    problems, _ = check(with_server(tmp_path, "python", "acme-orders-actions-oahs,acme-orders-actions-oaua"))
    assert any("LIFERAY_OAUTH_APPLICATION_EXTERNAL_REFERENCE_CODES" in p and BOTH in p for p in problems)


def test_headless_server_application_must_be_listed(tmp_path):
    problems, _ = check(with_server(tmp_path, "python", "acme-orders-actions-oaua"))
    assert any(f"expected '{BOTH}'" in p for p in problems)


def test_spring_boot_needs_the_service_application_property(tmp_path):
    problems, _ = check(with_server(tmp_path, "spring-boot", BOTH))
    assert any("liferay.service.application.external.reference.code" in p for p in problems)


def test_spring_boot_properties_must_list_both(tmp_path):
    project = with_server(
        tmp_path, "spring-boot", BOTH, properties_codes="acme-orders-actions-oaua", service="acme-orders-actions-oahs"
    )
    problems, _ = check(project)
    assert any("liferay.oauth.application.external.reference.codes" in p for p in problems)


def test_a_headless_server_application_without_a_user_is_a_warning(tmp_path):
    project = with_server(
        tmp_path, "python", BOTH, server=SERVER.replace("    userAccountScreenName: orders-service\n", "")
    )
    problems, warnings = check(project)
    assert problems == []
    assert any("default-service-account" in w for w in warnings)


COMPOSE = """services:
  liferay:
    environment:
      - LIFERAY_OAUTH_APPLICATION_EXTERNAL_REFERENCE_CODES=other
  demo-acmeorders:
    image: demo-acmeorders:latest
    environment:
      - LIFERAY_OAUTH_APPLICATION_EXTERNAL_REFERENCE_CODES=acme-orders-actions-oaua
      - LIFERAY_ROUTES_DXP=/etc/liferay/lxc/dxp-metadata
      - LIFERAY_ROUTES_DXP=/etc/liferay/lxc/routes/dxp
    healthcheck:
      test:
        - CMD-SHELL
networks:
  liferay-net:
"""


def test_compose_environment_reads_one_service():
    env = ms.compose_environment(COMPOSE, "demo-acmeorders")
    assert env["LIFERAY_OAUTH_APPLICATION_EXTERNAL_REFERENCE_CODES"] == ["acme-orders-actions-oaua"]
    assert env["LIFERAY_ROUTES_DXP"] == ["/etc/liferay/lxc/dxp-metadata", "/etc/liferay/lxc/routes/dxp"]


def test_env_drift_finds_a_changed_variable():
    lcp = {"env": {"LIFERAY_OAUTH_APPLICATION_EXTERNAL_REFERENCE_CODES": BOTH, **ms.ROUTES_VARIABLES}}
    assert ms.env_drift(COMPOSE, "demo-acmeorders", lcp) == ["LIFERAY_OAUTH_APPLICATION_EXTERNAL_REFERENCE_CODES"]


def test_env_drift_ignores_the_routes_variables_and_matching_values():
    lcp = {
        "env": {"LIFERAY_OAUTH_APPLICATION_EXTERNAL_REFERENCE_CODES": "acme-orders-actions-oaua", **ms.ROUTES_VARIABLES}
    }
    assert ms.env_drift(COMPOSE, "demo-acmeorders", lcp) == []


# ---- the Python template's service token -------------------------------------------------------------------------


@pytest.fixture
def template(monkeypatch):
    fastapi = types.ModuleType("fastapi")
    fastapi.HTTPException = type("HTTPException", (Exception,), {})
    fastapi.Request = object
    fastapi.Response = object
    requests = types.ModuleType("requests")
    requests.packages = types.SimpleNamespace(urllib3=types.SimpleNamespace(disable_warnings=lambda: None))
    for name, module in {"fastapi": fastapi, "jwt": types.ModuleType("jwt"), "requests": requests}.items():
        monkeypatch.setitem(sys.modules, name, module)
    monkeypatch.setitem(os.environ, "LIFERAY_OAUTH_APPLICATION_EXTERNAL_REFERENCE_CODES", "x-oaua,x-oahs")
    spec = importlib.util.spec_from_file_location("template_liferay_302", TEMPLATES / "python-microservice/liferay.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module, requests


ROUTES = {
    "com.liferay.lxc.dxp.mainDomain": "demo.example",
    "x-oahs.oauth2.headless.server.client.id": "id-1",
    "x-oahs.oauth2.headless.server.client.secret": "secret",
    "x-oahs.oauth2.token.uri": "/o/oauth2/token",
}


def test_service_client_uses_the_headless_server_application(template, monkeypatch):
    liferay, requests = template
    assert liferay.APPLICATION_ERC == "x-oaua" and liferay.SERVICE_ERCS == ["x-oahs"]
    calls = []

    def post(url, data, **kwargs):
        calls.append((url, data))
        return types.SimpleNamespace(
            status_code=200, json=lambda: {"access_token": f"token-{len(calls)}", "expires_in": 600}
        )

    requests.post = post
    routes = dict(ROUTES)
    monkeypatch.setattr(liferay, "config", lambda: routes)
    first = liferay.service_client()
    assert first.headers["Authorization"] == "Bearer token-1"
    assert calls == [
        (
            "https://demo.example/o/oauth2/token",
            {"grant_type": "client_credentials", "client_id": "id-1", "client_secret": "secret"},
        )
    ]
    assert liferay.service_client().headers["Authorization"] == "Bearer token-1"  # cached
    routes["x-oahs.oauth2.headless.server.client.id"] = "id-2"  # Liferay registered the application again
    assert liferay.service_client().headers["Authorization"] == "Bearer token-2"


def test_service_client_without_a_headless_server_application(template, monkeypatch):
    liferay, _ = template
    monkeypatch.setattr(liferay, "SERVICE_ERCS", [])
    with pytest.raises(RuntimeError, match="no headless server application"):
        liferay.service_client()


def test_caller_roles_reads_the_callers_account(template):
    liferay, _ = template
    portal = types.SimpleNamespace(
        get=lambda path: (
            {"roleBriefs": [{"name": "Claims Manager"}, {"name": "User"}]}
            if path.startswith("/o/headless-admin-user/v1.0/my-user-account")
            else None
        )
    )
    assert liferay.caller_roles(portal) == {"Claims Manager", "User"}
