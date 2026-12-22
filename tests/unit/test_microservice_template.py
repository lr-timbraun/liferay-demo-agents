"""Unit tests for the Python microservice template: same-origin rule (liferay.resolve, #130), routes reading (#299).

The template imports FastAPI, PyJWT and requests; they are stubbed so the test needs no packages.
"""

import importlib.util
import os
import pathlib
import shutil
import sys
import types

import pytest

TEMPLATE = pathlib.Path(__file__).resolve().parents[2] / "skills/liferay-microservices/templates/python-microservice"


def _load_template():
    fastapi = types.ModuleType("fastapi")
    fastapi.HTTPException = type("HTTPException", (Exception,), {})
    fastapi.Request = object
    fastapi.Response = object
    requests = types.ModuleType("requests")
    requests.packages = types.SimpleNamespace(urllib3=types.SimpleNamespace(disable_warnings=lambda: None))
    stubs = {"fastapi": fastapi, "jwt": types.ModuleType("jwt"), "requests": requests}
    saved = {name: sys.modules.get(name) for name in stubs}
    sys.modules.update(stubs)
    os.environ.setdefault("LIFERAY_OAUTH_APPLICATION_EXTERNAL_REFERENCE_CODES", "test-app")
    try:
        spec = importlib.util.spec_from_file_location("template_liferay", TEMPLATE / "liferay.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        for name, value in saved.items():
            if value is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = value


liferay = _load_template()
BASE = "https://demo.example"


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("/o/c/claims/1", "https://demo.example/o/c/claims/1"),
        ("https://demo.example/o/headless-admin-workflow/v1.0/tasks/7/change-transition",) * 2,
        ("HTTPS://Demo.Example:443/o/x?a=1", "https://demo.example/o/x?a=1"),
        ("https://demo.example", "https://demo.example/"),
    ],
)
def test_resolve_allows_this_liferay(path, expected):
    assert liferay.resolve(BASE, path) == expected


@pytest.mark.parametrize(
    "path",
    [
        "https://attacker.example/steal",
        "http://demo.example/o/x",
        "https://demo.example:8443/o/x",
        "https://demo.example.attacker.example/o/x",
        "https://demo.example@attacker.example/o/x",
        "//attacker.example/o/x",
        "o/c/claims/1",
        "https:///o/x",
        "file:///etc/passwd",
    ],
)
def test_resolve_refuses_other_origins(path):
    with pytest.raises(ValueError):
        liferay.resolve(BASE, path)


def test_resolve_always_starts_with_the_configured_liferay():
    for path in ("/o/x", "https://demo.example/o/x", "HTTPS://DEMO.EXAMPLE:443/o/x#f"):
        assert liferay.resolve(BASE, path).startswith(BASE + "/")


def test_resolve_keeps_the_configured_port():
    assert liferay.resolve("http://localhost:8080", "http://localhost:8080/o/x") == "http://localhost:8080/o/x"
    with pytest.raises(ValueError):
        liferay.resolve("http://localhost:8080", "http://localhost/o/x")


DOMAINS = {"com.liferay.lxc.dxp.domains": "demo.example:8080\nwww.demo.example:8443"}


@pytest.mark.parametrize(
    "origin",
    [
        "https://demo.example",
        "http://demo.example",
        "HTTPS://Demo.Example:443",
        "https://demo.example:8443",
        "https://www.demo.example",
    ],
)
def test_cors_allows_the_instance_domains(origin):
    assert liferay.allowed_origin(origin, DOMAINS) == origin


@pytest.mark.parametrize(
    "origin",
    [
        None,
        "",
        "null",
        "https://attacker.example",
        "https://demo.example.attacker.example",
        "https://demo.example:bad",
        "ftp://demo.example",
        "https://sub.demo.example",
    ],
)
def test_cors_refuses_other_origins(origin):
    assert liferay.allowed_origin(origin, DOMAINS) is None


# ---- Callback rules (#17) ----------------------------------------------------------------------------------------


def update(values, original):
    return {
        "objectActionTriggerKey": "onAfterUpdate",
        "objectEntry": {"values": values},
        "originalObjectEntry": {"values": original},
    }


def test_own_update_skips_a_change_of_only_the_written_fields():
    payload = update({"claimedAmount": 5000, "priority": "high"}, {"claimedAmount": 5000, "priority": ""})
    assert liferay.own_update(payload, {"priority"})


def test_own_update_runs_for_a_change_of_another_field():
    payload = update({"claimedAmount": 20000, "priority": "high"}, {"claimedAmount": 5000, "priority": "high"})
    assert not liferay.own_update(payload, {"priority"})


def test_own_update_compares_picklist_keys():
    payload = update({"priority": {"key": "high", "name": "High"}}, {"priority": {"key": "high", "name": "Hoch"}})
    assert liferay.changed_fields(payload) == set()


@pytest.mark.parametrize(
    "payload",
    [
        {"objectActionTriggerKey": "onAfterAdd", "objectEntry": {"values": {"priority": "high"}}},
        {"objectActionTriggerKey": "onAfterUpdate", "objectEntry": {"values": {"priority": "high"}}},
    ],
)
def test_own_update_never_skips_without_an_update_and_its_original(payload):
    assert not liferay.own_update(payload, {"priority"})


def test_changes_keeps_only_differing_fields():
    values = {"priority": {"key": "high"}, "status": "open"}
    assert liferay.changes(values, {"priority": "high", "status": "closed"}) == {"status": "closed"}
    assert liferay.changes(values, {"priority": "high"}) == {}


def test_run_later_logs_failures_and_keeps_running(caplog, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor

    monkeypatch.setattr(liferay, "WORKERS", ThreadPoolExecutor(max_workers=1))
    done = []

    def broken():
        raise RuntimeError("boom")

    liferay.run_later("broken action", broken)
    liferay.run_later("working action", done.append, 1)
    liferay.WORKERS.shutdown(wait=True)
    assert done == [1]
    assert "broken action failed" in caplog.text


def test_calls_back_wait_longer_than_thirty_seconds():
    assert liferay.READ_TIMEOUT >= 120


def _routes(tmp_path, monkeypatch):
    root = tmp_path / "routes"
    (root / "app").mkdir(parents=True)
    (root / "com.liferay.lxc.dxp.mainDomain").write_text("demo.example\n", encoding="utf-8")
    (root / "app" / "test-app.oauth2.user.agent.client.id").write_text("id-1", encoding="utf-8")
    (root / "app" / "test-app.oauth2.user.agent.scopes").write_text("everything", encoding="utf-8")
    monkeypatch.setenv("LIFERAY_ROUTES_CLIENT_EXTENSION", str(root))
    monkeypatch.delenv("LIFERAY_ROUTES_DXP", raising=False)
    return root


def test_config_skips_a_route_file_removed_between_listing_and_reading(tmp_path, monkeypatch):
    """Liferay deletes and rewrites the routes while it registers a redeployed extension (#299)."""
    _routes(tmp_path, monkeypatch)
    read_text = pathlib.Path.read_text

    def vanishing(path, *args, **kwargs):
        if path.name.endswith(".scopes"):
            path.unlink()  # Liferay removed it after the scan listed it
        return read_text(path, *args, **kwargs)

    monkeypatch.setattr(pathlib.Path, "read_text", vanishing)
    values = liferay.config()
    assert values == {"com.liferay.lxc.dxp.mainDomain": "demo.example", "test-app.oauth2.user.agent.client.id": "id-1"}
    assert liferay.route_problem(values) is None


def test_config_skips_a_route_folder_removed_during_the_scan(tmp_path, monkeypatch):
    root = _routes(tmp_path, monkeypatch)
    read_text = pathlib.Path.read_text

    def removing_folder(path, *args, **kwargs):
        shutil.rmtree(root / "app", ignore_errors=True)  # gone before the walk reaches it
        return read_text(path, *args, **kwargs)

    monkeypatch.setattr(pathlib.Path, "read_text", removing_folder)
    assert liferay.config() == {"com.liferay.lxc.dxp.mainDomain": "demo.example"}


def test_portal_url_drops_liferays_internal_port_from_an_https_domain():
    """LDM publishes host:8080 under https, and Liferay writes the routes again every two minutes (#158, #554)."""
    https = {"com.liferay.lxc.dxp.server.protocol": "https", "com.liferay.lxc.dxp.mainDomain": "demo.example:8080"}
    assert liferay.portal_url(https) == "https://demo.example"
    assert liferay.portal_url({**https, "com.liferay.lxc.dxp.mainDomain": "demo.example"}) == "https://demo.example"
    # #558: after a page view through LDM's proxy, Liferay appends the proxy's port
    assert liferay.portal_url({**https, "com.liferay.lxc.dxp.mainDomain": "demo.example:443"}) == "https://demo.example"
    # Plain http on 8080 is a Liferay reached directly: its port stays
    http = {"com.liferay.lxc.dxp.server.protocol": "http", "com.liferay.lxc.dxp.mainDomain": "localhost:8080"}
    assert liferay.portal_url(http) == "http://localhost:8080"
    assert liferay.portal_url({**https, "com.liferay.lxc.dxp.mainDomain": "demo.example:8443"}) == (
        "https://demo.example:8443"
    )


def test_the_spring_boot_template_drops_the_internal_port_before_its_beans_start():
    root = TEMPLATE.parent / "spring-boot-microservice" / "src" / "main" / "java"
    application = (root / "com" / "acme" / "claims" / "ClaimsActionsApplication.java").read_text(encoding="utf-8")
    fix = (root / "com" / "acme" / "claims" / "InternalPortFix.java").read_text(encoding="utf-8")
    assert "application.addListeners(new InternalPortFix());" in application
    assert 'replaceAll(":(8080|443)(?=\\\\s|$)", "")' in fix  # both ports Liferay appends (#558)
    assert "ApplicationEnvironmentPreparedEvent" in fix and "addFirst" in fix
