"""
Unit tests for deploy_microservice.py --repair (#217; named --verify before #179) and its read-only --verify (#179).
--repair (#217): a redeploy for missing scope grants makes Liferay write the
extension's routes again, so routes are repaired and the container restarted after it, before "verified". The
redeploy also deletes a payment integration's channel payment methods (#393), so they are restored after it too.
#298: grants a redeploy can't repair are not redeployed for, and a redeploy that didn't help says so. #300: a deployed
build older than the source fails the check. #398: a payment integration's home page URL must be the container over
http; a zip that carries https is rewired and redeployed.
"""

import importlib.util
import json
import pathlib
import zipfile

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


PID = "com.liferay.client.extension.type.configuration.CETConfiguration"
ADDRESS = "demo-acmeclaims:8000"


def payment_zip(path, scheme):
    """A deployed zip of an extension with a payment integration whose application has `scheme`."""
    config = {
        f"{PID}~acme-claims-oaua": {
            "type": "oAuthApplicationUserAgent",
            ".serviceAddress": ADDRESS,
            ".serviceScheme": scheme,
        },
        f"{PID}~acme-claims-pay": {
            "type": "commercePaymentIntegration",
            "oAuth2ApplicationExternalReferenceCode": "acme-claims-oaua",
        },
    }
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(f"{NAME}.client-extension-config.json", json.dumps(config))


def liferay_registers(workspace):
    """What Liferay does after a redeploy: publishes the deployed zip's home page URL in the routes."""
    with zipfile.ZipFile(workspace / "osgi" / "client-extensions" / f"{NAME}.zip") as archive:
        app = json.loads(archive.read(f"{NAME}.client-extension-config.json"))[f"{PID}~acme-claims-oaua"]
    home_page = workspace / "routes" / "default" / NAME / "acme-claims-oaua.oauth2.home.page.uri"
    home_page.write_text(f"{app['.serviceScheme']}://{app['.serviceAddress']}", encoding="utf-8")


def run_repair(script, monkeypatch, workspace, grants, repairable=True, stale=(), scheme=None, registers=True):
    """
    Runs repair() with the stack faked; `grants` are the successive results of the grant check. With `scheme`, the
    deployed zip (and the home page Liferay holds) is a payment integration's with that scheme; `registers` says
    whether Liferay publishes the redeployed zip's home page.
    """
    events = []
    project = workspace / "liferay" / "client-extensions" / NAME
    project.mkdir(parents=True)
    (workspace / "osgi" / "client-extensions").mkdir(parents=True)
    deployed = workspace / "osgi" / "client-extensions" / f"{NAME}.zip"
    routes = workspace / "routes" / "default" / NAME
    routes.mkdir(parents=True)
    if scheme:
        payment_zip(deployed, scheme)
        liferay_registers(workspace)
    else:
        deployed.write_bytes(b"zip")
    results = iter(grants)

    def grant_report(meta, project, notices=True):
        events.append("grants")
        missing = next(results)
        if not missing:
            # Liferay registers the application again and writes its routes.
            if scheme:
                liferay_registers(workspace)
            else:
                (routes / "acme-claims-oaua.oauth2.home.page.uri").write_text("https://acmeclaims.demo")
        return {"problems": missing, "notices": [], "repairable": repairable}

    monkeypatch.chdir(workspace)
    monkeypatch.setattr(script.ldm, "read_meta", lambda: {"project_name": "demo", "container_name": "demo-liferay"})
    monkeypatch.setattr(script, "drop_old_image_override", lambda workspace: None)
    monkeypatch.setattr(script, "code_problems", lambda *args: (list(stale), []))
    monkeypatch.setattr(script, "zip_source_hash", lambda path: None)
    monkeypatch.setattr(script, "grant_report", grant_report)
    monkeypatch.setattr(script, "repair_routes", lambda workspace: events.append("repair_routes"))
    monkeypatch.setattr(script, "restart_if_stale", lambda *args: events.append("restart_if_stale"))
    monkeypatch.setattr(script, "reachable_from_liferay", lambda *args: (events.append("reachable"), (True, ""))[1])
    monkeypatch.setattr(script, "payment_integration_keys", lambda workspace, project: {"acme-pay"})
    monkeypatch.setattr(
        script, "restore_payment_methods", lambda workspace, keys: (events.append(f"restore {sorted(keys)}"), [])[1]
    )
    monkeypatch.setattr(script.ldm, "get_host", lambda meta: "https://demo.demo")
    monkeypatch.setattr(script.time, "sleep", lambda seconds: registers and scheme and liferay_registers(workspace))
    script.repair(project, LCP)
    return events


def test_routes_are_repaired_after_the_redeploy_for_missing_grants(script, monkeypatch, tmp_path, capsys):
    events = run_repair(script, monkeypatch, tmp_path, [["'x-oaua': scope c_claim.everything lacks PATCH"], []])
    assert events == [
        "grants",
        "grants",
        "repair_routes",
        "restart_if_stale",
        "restore ['acme-pay']",
        "reachable",
    ]
    output = capsys.readouterr().out
    assert "Missing OAuth scope grants:" in output
    assert "Likely cause: Liferay registered the application before" in output
    assert "verified" in output


def test_complete_grants_need_no_redeploy(script, monkeypatch, tmp_path, capsys):
    events = run_repair(script, monkeypatch, tmp_path, [[]])
    assert events == ["grants", "repair_routes", "restart_if_stale", "restore ['acme-pay']", "reachable"]
    output = capsys.readouterr().out
    assert "Redeployed" not in output and "verified" in output


def test_grants_a_redeploy_cannot_repair_are_not_redeployed_for(script, monkeypatch, tmp_path, capsys):
    missing = ["'x-oaua': scope liferay-json-web-services.everything.read lacks everything.read (granted: x)"]
    with pytest.raises(SystemExit):
        run_repair(script, monkeypatch, tmp_path, [missing], repairable=False)
    output = capsys.readouterr().out
    assert "Redeployed" not in output
    assert "Likely cause" not in output
    assert "doesn't repair grants of this scope family" in output


def test_a_redeploy_that_did_not_help_says_so(script, monkeypatch, tmp_path, capsys):
    missing = ["'x-oaua': scope c_claim.everything lacks PATCH (granted: GET)"]
    monkeypatch.setattr(script.time, "time", iter(range(0, 10_000, 100)).__next__)
    with pytest.raises(SystemExit):
        run_repair(script, monkeypatch, tmp_path, [missing] * 50)
    output = capsys.readouterr().out
    assert "Redeployed" in output
    assert "The redeploy didn't help" in output


def test_a_build_older_than_the_source_fails_repair(script, monkeypatch, tmp_path, capsys):
    with pytest.raises(SystemExit):
        run_repair(
            script, monkeypatch, tmp_path, [[]], stale=["the running container holds code older than the source"]
        )
    output = capsys.readouterr().out
    assert "FAIL  the running container holds code older" in output
    assert "--repair builds nothing; run this script without --repair" in output
    assert "verified:" not in output


def test_a_payment_zip_with_https_is_rewired_and_redeployed(script, monkeypatch, tmp_path, capsys):
    # A zip built before #394: Liferay calls https://<container>, and every payment fails with an SSLException.
    events = run_repair(script, monkeypatch, tmp_path, [[]], scheme="https")
    output = capsys.readouterr().out
    assert "FAIL  OAuth application acme-claims-oaua uses https; its container answers http" in output
    assert "FAIL  Liferay calls the payment integration of OAuth application acme-claims-oaua at https://" in output
    assert "Rewired osgi/client-extensions/acme-claims.zip" in output
    assert f"ok    Liferay calls the payment integration at http://{ADDRESS} (repaired)" in output
    assert "verified" in output
    home_page = tmp_path / "routes" / "default" / NAME / "acme-claims-oaua.oauth2.home.page.uri"
    assert home_page.read_text(encoding="utf-8") == f"http://{ADDRESS}"
    assert events[-1] == "reachable"


def test_a_payment_zip_with_http_needs_no_redeploy(script, monkeypatch, tmp_path, capsys):
    run_repair(script, monkeypatch, tmp_path, [[]], scheme="http")
    output = capsys.readouterr().out
    assert "Redeployed" not in output
    assert f"ok    Liferay calls the payment integration at http://{ADDRESS}" in output
    assert "verified" in output


def test_a_home_page_the_redeploy_does_not_repair_fails_repair(script, monkeypatch, tmp_path, capsys):
    # A real start time: zipfile stamps the test's zip with it
    monkeypatch.setattr(script.time, "time", iter(range(1_700_000_000, 1_700_010_000, 100)).__next__)
    with pytest.raises(SystemExit):
        run_repair(script, monkeypatch, tmp_path, [[]], scheme="https", registers=False)
    output = capsys.readouterr().out
    assert "Redeployed" in output
    assert "run this script without --repair to rebuild and deploy it" in output
    assert "verified:" not in output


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


# ---------------------------------------------------------------- read-only --verify (#179)


class NoWrites:
    """A Liferay client that allows only reads."""

    def get(self, path):
        raise AssertionError(f"unexpected REST read {path}")

    def request(self, method, path, *args, **kwargs):
        raise AssertionError(f"--verify must not call {method} {path}")


def run_read_only(
    script,
    monkeypatch,
    workspace,
    *,
    stale=(),
    missing=(),
    port=False,
    started_early=False,
    payment_gaps=(),
    reachable=True,
):
    """Runs verify() with the stack faked; every repair, redeploy and restart fails the test. Returns the files'
    contents before and after, which must be the same."""
    project = workspace / "liferay" / "client-extensions" / NAME
    project.mkdir(parents=True)
    (workspace / "osgi" / "client-extensions").mkdir(parents=True)
    (workspace / "osgi" / "client-extensions" / f"{NAME}.zip").write_bytes(b"zip")
    dxp = workspace / "routes" / "default" / "dxp"
    dxp.mkdir(parents=True)
    (dxp / "com.liferay.lxc.dxp.server.protocol").write_text("https", encoding="utf-8")
    (dxp / "com.liferay.lxc.dxp.mainDomain").write_text("acme.demo:8080" if port else "acme.demo", encoding="utf-8")
    (workspace / "routes" / "default" / NAME).mkdir(parents=True)

    def forbidden(what):
        return lambda *args, **kwargs: pytest.fail(f"--verify must not {what}")

    def docker(*args):
        if args[0] != "ps":
            pytest.fail(f"--verify must not run docker {args[0]}")
        return "abc123"

    monkeypatch.chdir(workspace)
    monkeypatch.setattr(script.ldm, "read_meta", lambda: {"project_name": "demo", "container_name": "demo-liferay"})
    monkeypatch.setattr(script, "drop_old_image_override", forbidden("delete the old override file"))
    monkeypatch.setattr(script, "repair_routes", forbidden("repair the routes"))
    monkeypatch.setattr(script, "restart_if_stale", forbidden("restart the container"))
    monkeypatch.setattr(script, "restore_payment_methods", forbidden("restore payment methods"))
    monkeypatch.setattr(script.shutil, "copyfile", forbidden("redeploy the zip"))
    monkeypatch.setattr(script.client_extensions, "rewrite_config", forbidden("rewire the zip"))
    monkeypatch.setattr(script, "docker", docker)
    monkeypatch.setattr(script, "code_problems", lambda *args: (list(stale), []))
    monkeypatch.setattr(
        script,
        "grant_report",
        lambda meta, project, notices=True: {"problems": list(missing), "notices": [], "repairable": True},
    )
    monkeypatch.setattr(script, "started_before", lambda container, folders: started_early)
    monkeypatch.setattr(script, "payment_integration_keys", lambda workspace, project: {"acme-pay"})
    monkeypatch.setattr(script, "Liferay", NoWrites)
    monkeypatch.setattr(
        script.commerce, "missing_payment_methods", lambda liferay, workspace, keys: (list(payment_gaps), [])
    )
    monkeypatch.setattr(script, "reachable_from_liferay", lambda *args: (reachable, "" if reachable else "refused"))
    before = {f: f.read_bytes() for f in workspace.rglob("*") if f.is_file()}
    try:
        script.verify(project, LCP)
    finally:
        after = {f: f.read_bytes() for f in workspace.rglob("*") if f.is_file()}
        assert after == before, "--verify changed files"


def test_verify_matches_and_changes_nothing(script, monkeypatch, tmp_path, capsys):
    run_read_only(script, monkeypatch, tmp_path)
    assert "Microservice 'acme-claims' matches the project" in capsys.readouterr().out


def test_verify_reports_every_difference_with_its_fix(script, monkeypatch, tmp_path, capsys):
    gap = ("ACME_CHANNEL", 1, "en-US", [{"engine": "acme-pay"}])
    with pytest.raises(SystemExit):
        run_read_only(
            script,
            monkeypatch,
            tmp_path,
            stale=["the container runs an older build"],
            missing=["'x-oaua': scope c_claim.everything lacks PATCH"],
            port=True,
            started_early=True,
            payment_gaps=[gap],
            reachable=False,
        )
    output = capsys.readouterr().out
    assert "Error: microservice 'acme-claims' differs from the project in 6 point(s):" in output
    assert "the container runs an older build: deploy the current code (this script without --verify)" in output
    assert "missing OAuth scope grant: 'x-oaua': scope c_claim.everything lacks PATCH (--repair redeploys" in output
    assert "routes/default/dxp/com.liferay.lxc.dxp.mainDomain carries the port Liferay appends" in output
    assert "container demo-acmeclaims started before Liferay last wrote its routes" in output
    assert "payment method 'acme-pay' is missing on channel 'ACME_CHANNEL'" in output
    assert "Liferay cannot reach demo-acmeclaims:8000/ready: refused" in output


def test_dxp_route_ports_reads_without_writing(tmp_path):
    from lda import microservices

    (tmp_path / "com.liferay.lxc.dxp.server.protocol").write_text("https", encoding="utf-8")
    domain = tmp_path / "com.liferay.lxc.dxp.mainDomain"
    domain.write_text("acme.demo:443", encoding="utf-8")
    assert microservices.dxp_route_ports(tmp_path) == ["com.liferay.lxc.dxp.mainDomain"]
    assert domain.read_text(encoding="utf-8") == "acme.demo:443"
    assert microservices.repair_dxp_routes(tmp_path) == ["com.liferay.lxc.dxp.mainDomain"]
    assert domain.read_text(encoding="utf-8") == "acme.demo"
    assert microservices.dxp_route_ports(tmp_path) == []
