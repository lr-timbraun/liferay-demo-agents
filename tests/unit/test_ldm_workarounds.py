"""Unit tests for the LDM workarounds in lib/lda/microservices.py (#158, #159)."""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))

from lda import microservices as ms  # noqa: E402


def write_routes(folder, protocol="https", domain="test.demo:8080"):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "com.liferay.lxc.dxp.server.protocol").write_text(protocol, encoding="utf-8")
    for name in ms.DXP_DOMAIN_FILES:
        (folder / name).write_text(domain, encoding="utf-8")


def test_repair_strips_the_container_port(tmp_path):
    write_routes(tmp_path)
    (tmp_path / "com.liferay.lxc.dxp.domains").write_text("test.demo:8080,other.demo:8080", encoding="utf-8")
    assert ms.repair_dxp_routes(tmp_path) == list(ms.DXP_DOMAIN_FILES)
    assert (tmp_path / "com.liferay.lxc.dxp.mainDomain").read_text(encoding="utf-8") == "test.demo"
    assert (tmp_path / "com.liferay.lxc.dxp.domains").read_text(encoding="utf-8") == "test.demo,other.demo"
    assert ms.repair_dxp_routes(tmp_path) == []  # idempotent


def test_repair_leaves_other_ports_and_http_alone(tmp_path):
    write_routes(tmp_path / "a", domain="test.demo:18080")
    assert ms.repair_dxp_routes(tmp_path / "a") == []
    write_routes(tmp_path / "b", protocol="http")
    assert ms.repair_dxp_routes(tmp_path / "b") == []
    assert ms.repair_dxp_routes(tmp_path / "missing") == []


def test_image_override_round_trip():
    entries = {
        "LdaUpper-acme": ("ldaupper-acme:latest", "C:/Liferay/Projects/LdaUpper/client-extensions/acme"),
        "LdaUpper-other": ("ldaupper-other:latest", "/home/demo/LdaUpper/client-extensions/other"),
    }
    text = ms.render_image_overrides(entries)
    assert text.startswith(ms.OVERRIDE_HEADER) and "\nservices:\n" in text
    assert ms.read_image_overrides(text) == entries
    assert ms.render_image_overrides({}) == ""


def test_foreign_override_is_not_ours():
    assert ms.read_image_overrides("services:\n  web:\n    image: nginx\n") is None


def test_needs_image_override():
    assert ms.needs_image_override("LdaUpper-acmeclaimsactions")
    assert not ms.needs_image_override("ldatest-acmeclaimsactions")


def deployed(tmp_path, name="acme-actions", spring=False):
    project = tmp_path / "liferay" / "client-extensions" / name
    project.mkdir(parents=True)
    if spring:
        (project / "build.gradle").write_text("", encoding="utf-8")
    copy = tmp_path / "client-extensions" / name
    copy.mkdir(parents=True)
    (copy / "LCP.json").write_text('{"id": "acmeactions"}', encoding="utf-8")
    return project


def fake_docker(monkeypatch, state, started="2000-01-01T00:00:00"):
    def docker(*args):
        if "{{.State.StartedAt}}" in args:
            return started
        return state

    monkeypatch.setattr(ms, "_docker", docker)


def test_container_problems_stopped_and_missing(tmp_path, monkeypatch):
    project = deployed(tmp_path)
    fake_docker(monkeypatch, "exited ")
    assert ms.container_problems(tmp_path, "demo", project) == ["container demo-acmeactions is exited"]
    fake_docker(monkeypatch, "")
    assert "does not exist" in ms.container_problems(tmp_path, "demo", project)[0]


def test_container_problems_not_deployed(tmp_path, monkeypatch):
    project = tmp_path / "liferay" / "client-extensions" / "new"
    fake_docker(monkeypatch, "running healthy")
    assert ms.container_problems(tmp_path, "demo", project) == []


def test_container_problems_routes_port_and_stale_spring(tmp_path, monkeypatch):
    project = deployed(tmp_path, spring=True)
    write_routes(tmp_path / "routes" / "default" / "dxp")
    fake_docker(monkeypatch, "running healthy")
    problems = ms.container_problems(tmp_path, "demo", project)
    assert any(":8080" in p for p in problems)
    assert not any("started before" in p for p in problems)  # a dxp rewrite alone doesn't make it stale
    oauth = tmp_path / "routes" / "default" / "acme-actions"
    oauth.mkdir(parents=True)
    (oauth / "acme-actions-oaua.oauth2.user.agent.client.id").write_text("id-2", encoding="utf-8")
    problems = ms.container_problems(tmp_path, "demo", project)
    assert any("started before Liferay rewrote its OAuth routes" in p for p in problems)


def test_container_problems_stale_python_is_fine(tmp_path, monkeypatch):
    project = deployed(tmp_path)
    write_routes(tmp_path / "routes" / "default" / "dxp", domain="test.demo")
    fake_docker(monkeypatch, "running healthy")
    assert ms.container_problems(tmp_path, "demo", project) == []


def test_started_before_keeps_the_fraction_of_a_second(tmp_path, monkeypatch):
    import datetime
    import os

    route = tmp_path / "com.liferay.lxc.dxp.domains"
    route.write_text("test.demo", encoding="utf-8")
    written = datetime.datetime(2026, 12, 9, 8, 33, 24, 646000, tzinfo=datetime.timezone.utc).timestamp()
    os.utime(route, (written, written))
    fake_docker(monkeypatch, "", started="2026-12-09T08:33:24.910728509Z")
    assert ms.started_before("c", [tmp_path]) is False
    fake_docker(monkeypatch, "", started="2026-12-09T08:33:24.100000000Z")
    assert ms.started_before("c", [tmp_path]) is True
