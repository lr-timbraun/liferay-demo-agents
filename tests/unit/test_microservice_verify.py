"""
Unit tests for deploy_microservice.py --verify (#217): a redeploy for missing scope grants makes Liferay write the
extension's routes again, so routes are repaired and the container restarted after it, before "verified". The
redeploy also deletes a payment integration's channel payment methods (#393), so they are restored after it too.
"""

import importlib.util
import pathlib

import pytest

SCRIPT = pathlib.Path(__file__).resolve().parents[2] / "skills" / "liferay-microservices" / "scripts"
NAME = "acme-claims"
LCP = {"id": "acmeclaims", "loadBalancer": {"targetPort": 8000}, "readinessProbe": {"httpGet": {"path": "/ready"}}}


@pytest.fixture
def script():
    spec = importlib.util.spec_from_file_location("deploy_microservice_under_test", SCRIPT / "deploy_microservice.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_verify(script, monkeypatch, workspace, grants):
    """Runs verify() with the stack faked; `grants` are the successive results of the grant check."""
    events = []
    project = workspace / "liferay" / "client-extensions" / NAME
    project.mkdir(parents=True)
    (workspace / "osgi" / "client-extensions").mkdir(parents=True)
    (workspace / "osgi" / "client-extensions" / f"{NAME}.zip").write_bytes(b"zip")
    routes = workspace / "routes" / "default" / NAME
    routes.mkdir(parents=True)
    results = iter(grants)

    def grant_problems(meta, project):
        events.append("grants")
        missing = next(results)
        if not missing:
            # Liferay registers the application again and writes its routes.
            (routes / "acme-claims-oaua.oauth2.home.page.uri").write_text("https://acmeclaims.demo")
        return missing

    monkeypatch.chdir(workspace)
    monkeypatch.setattr(script.ldm, "read_meta", lambda: {"project_name": "demo", "container_name": "demo-liferay"})
    monkeypatch.setattr(script, "drop_old_image_override", lambda workspace: None)
    monkeypatch.setattr(script, "grant_problems", grant_problems)
    monkeypatch.setattr(script, "repair_routes", lambda workspace: events.append("repair_routes"))
    monkeypatch.setattr(script, "restart_if_stale", lambda *args: events.append("restart_if_stale"))
    monkeypatch.setattr(script, "reachable_from_liferay", lambda *args: (events.append("reachable"), (True, ""))[1])
    monkeypatch.setattr(script, "payment_integration_keys", lambda workspace, project: {"acme-pay"})
    monkeypatch.setattr(
        script, "restore_payment_methods", lambda workspace, keys: (events.append(f"restore {sorted(keys)}"), [])[1]
    )
    monkeypatch.setattr(script.time, "sleep", lambda seconds: None)
    script.verify(project, LCP)
    return events


def test_routes_are_repaired_after_the_redeploy_for_missing_grants(script, monkeypatch, tmp_path, capsys):
    events = run_verify(script, monkeypatch, tmp_path, [["c_claim.everything: GET only"], []])
    assert events == [
        "grants",
        "grants",
        "repair_routes",
        "restart_if_stale",
        "restore ['acme-pay']",
        "reachable",
    ]
    assert "verified" in capsys.readouterr().out


def test_complete_grants_need_no_redeploy(script, monkeypatch, tmp_path, capsys):
    events = run_verify(script, monkeypatch, tmp_path, [[]])
    assert events == ["grants", "repair_routes", "restart_if_stale", "restore ['acme-pay']", "reachable"]
    output = capsys.readouterr().out
    assert "Redeployed" not in output and "verified" in output


def test_payment_integration_keys_come_from_the_descriptor(script, tmp_path):
    project = tmp_path / "liferay" / "client-extensions" / NAME
    project.mkdir(parents=True)
    (project / "client-extension.yaml").write_text(
        "acme-claims-oaua:\n"
        "    type: oAuthApplicationUserAgent\n"
        "acme-claims-pay:\n"
        "    key: acme-pay\n"
        "    oAuth2ApplicationExternalReferenceCode: acme-claims-oaua\n"
        "    paymentIntegrationType: 3\n"
        "    type: commercePaymentIntegration\n",
        encoding="utf-8",
    )
    assert script.payment_integration_keys(tmp_path, project) == {"acme-pay"}


def test_a_payment_method_no_catalog_lists_is_reported_not_claimed(script, monkeypatch, tmp_path, capsys):
    # The microservice is built before the catalog: nothing was checked, so "on their channels" would be false.
    monkeypatch.setattr(script, "Liferay", lambda: None)
    monkeypatch.setattr(script.commerce, "restore_payment_methods", lambda liferay, workspace, keys: ([], []))
    assert script.restore_payment_methods(tmp_path, {"acme-pay"}) == []
    output = capsys.readouterr().out
    assert "no catalog file under liferay/commerce lists payment method 'acme-pay'" in output
    assert "on their channels" not in output
