"""Unit tests for the upgrade skill's upgrade_workspace.py (#81, #82)."""

import datetime
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))
from lda import liferay_version as lv  # noqa: E402

SPEC = importlib.util.spec_from_file_location("upgrade_workspace", ROOT / "skills/upgrade/scripts/upgrade_workspace.py")
uw = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(uw)

SUPPORTED = [
    {"version": "2026.Q4.2", "tag": "2026.q4.2", "why": "Latest quarterly release"},
    {"version": "2026.Q3.10", "tag": "2026.q3.10", "why": "Previous quarterly release"},
    {"version": "2026.Q1.15 LTS", "tag": "2026.q1.15-lts", "why": "Latest LTS release"},
]


@pytest.fixture(autouse=True)
def workspace(tmp_path, monkeypatch):
    monkeypatch.setattr(lv, "SUPPORTED_VERSIONS", SUPPORTED)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "liferay").mkdir()
    (tmp_path / "liferay/gradle.properties").write_text(
        "liferay.workspace.modules.dir=modules\nliferay.workspace.product=dxp-2026.q4.1\n", encoding="utf-8"
    )
    monkeypatch.setattr(uw.shutil, "which", lambda name: f"/usr/bin/{name}")
    return tmp_path


@pytest.mark.parametrize("tag", ["2026.q4.1", "2026.q1.15-lts", "2026.q3.10"])
def test_snapshot_name_carries_the_source_version(tag):
    version = lv.parse(tag)
    name = uw.snapshot_name(version, datetime.datetime(2026, 12, 10, 9, 5, 7))
    assert name.endswith("_20261210_090507")
    assert uw.snapshot_version(name) == version


def test_snapshot_version_rejects_other_names():
    assert uw.snapshot_version("pre_testing_state_20261210_090507") is None
    assert uw.snapshot_version(None) is None


def test_upgrade_allowed():
    assert uw.upgrade_problems(lv.parse("2026.q4.1"), lv.parse("2026.q4.2"), False) == []


@pytest.mark.parametrize(
    "current, target, expected",
    [
        ("2026.q4.2", "2026.q4.2", "already runs"),
        ("2026.q4.2", "2026.q3.10", "downgrades are not supported"),
        ("2026.q4.1", "2026.q4.3", "not a version LDA supports"),
        ("2026.q4.1", "latest", "not a Liferay DXP quarterly version"),
    ],
)
def test_upgrade_refused(current, target, expected):
    problems = uw.upgrade_problems(lv.parse(current), lv.parse(target), False)
    assert any(expected in problem for problem in problems)


def test_unsupported_target_allowed_after_confirmation():
    assert uw.upgrade_problems(lv.parse("2026.q4.1"), lv.parse("2026.q4.3"), True) == []


def test_unsupported_refusal_names_the_recommended_target():
    problems = uw.upgrade_problems(lv.parse("2026.q4.1"), lv.parse("2026.q4.3"), False)
    assert any("recommended: 2026.Q4.2" in problem for problem in problems)


def test_missing_workspace_and_ldm(monkeypatch, workspace):
    (workspace / "liferay/gradle.properties").unlink()
    monkeypatch.setattr(uw.shutil, "which", lambda name: None)
    problems = uw.upgrade_problems(lv.parse("2026.q4.1"), lv.parse("2026.q4.2"), False)
    assert any("gradle.properties" in p for p in problems) and any("ldm" in p for p in problems)


def test_write_product_keeps_other_lines(workspace):
    assert uw.write_product(lv.parse("2026.q4.2")) is True
    text = (workspace / "liferay/gradle.properties").read_text(encoding="utf-8")
    assert "liferay.workspace.product=dxp-2026.q4.2" in text and "modules.dir=modules" in text
    assert uw.read_product() == "dxp-2026.q4.2"
    assert uw.write_product(lv.parse("2026.q4.2")) is False


@pytest.mark.parametrize(
    "current, recommended, word",
    [
        ("2026.q4.1", "2026.Q4.2", "not supported"),
        ("2026.q3.8", "2026.Q3.10", "not supported"),
        ("2026.q4.2", None, "supported and current"),
        ("2027.q1.0", None, "no supported version is newer"),
    ],
)
def test_status_report(current, recommended, word):
    report = uw.status_report(lv.parse(current), "test")
    assert report["recommended"] == recommended
    assert word in report["message"]


def test_status_report_unknown_version():
    report = uw.status_report(None, "no LDM meta file")
    assert report["recommended"] is None and "unknown" in report["message"]


def test_start_urls_prefer_before_the_demo(workspace):
    plan = workspace / "plan.md"
    plan.write_text(
        "## 3. Steps\n| 1 | Open https://acme.demo/web/acme/products |\n\n"
        "## 4. Before the Demo\n1. Warm up: open https://acme.demo/web/acme once.\n"
        "3. Browser on the start URL `https://acme.demo/web/acme/home`, signed out.\n\n## 5. Notes\nhttps://other.demo\n",
        encoding="utf-8",
    )
    assert uw.start_urls("https://acme.demo", plan) == ["https://acme.demo/web/acme", "https://acme.demo/web/acme/home"]


def test_start_urls_fall_back_to_the_first_url(workspace):
    plan = workspace / "plan.md"
    plan.write_text("## 3. Steps\nGo to https://acme.demo/web/acme/products.\n", encoding="utf-8")
    assert uw.start_urls("https://acme.demo", plan) == ["https://acme.demo/web/acme/products"]


def test_start_urls_without_plan(workspace):
    assert uw.start_urls("https://acme.demo", workspace / "missing.md") == []


def test_page_url():
    page = {"friendlyUrlPath_i18n": {"en-US": "/partners"}}
    assert uw.page_url("https://acme.demo", "/acme", page) == "https://acme.demo/web/acme/partners"
    assert uw.page_url("https://acme.demo", None, page) is None


@pytest.mark.parametrize(
    "types, script",
    [
        (["customElement"], uw.CX_SCRIPTS["customElement"]),
        (["globalCSS"], uw.CX_SCRIPTS["globalCSS"]),
        (["globalJS"], uw.CX_SCRIPTS["globalJS"]),
        (["oAuthApplicationUserAgent", "objectAction"], uw.MICROSERVICE_SCRIPT),
        (["themeCSS"], None),
    ],
)
def test_cx_script_dispatch(workspace, types, script):
    project = workspace / "liferay/client-extensions/demo"
    project.mkdir(parents=True)
    entries = "".join(f"entry-{i}:\n    name: Entry {i}\n    type: {t}\n" for i, t in enumerate(types))
    (project / "client-extension.yaml").write_text(entries, encoding="utf-8")
    found, args = uw.cx_script(project)
    assert found == script
    if script is not None:
        assert args


def test_snapshot_meta_finds_the_named_snapshot(workspace):
    for folder, name, database in (("20261210_090000", "other", "true"), ("20261210_091000", "wanted", "false")):
        (workspace / "snapshots" / folder).mkdir(parents=True)
        meta = {"name": name, "includes_database": database}
        (workspace / "snapshots" / folder / "meta").write_text(uw.json.dumps(meta), encoding="utf-8")
    assert uw.snapshot_meta("wanted")["includes_database"] == "false"
    assert uw.snapshot_meta("missing") is None


@pytest.mark.parametrize(
    "meta, ok",
    [({"includes_database": "true"}, True), ({"includes_database": "false"}, False), ({}, False), (None, False)],
)
def test_snapshot_without_database_is_refused(meta, ok):
    assert (uw.snapshot_problem(meta) is None) is ok


def test_ldm_services():
    assert uw.ldm_services({"project_name": "acme", "db_container_name": "acme-db"}) == ("acme", "liferay", "acme-db")


def _frontend_project(workspace, name, deployed=True):
    project = workspace / "liferay/client-extensions" / name
    project.mkdir(parents=True)
    (project / "client-extension.yaml").write_text(f"{name}:\n    name: Test\n    type: globalCSS\n", encoding="utf-8")
    if deployed:
        modules = workspace / "osgi/modules"
        modules.mkdir(parents=True, exist_ok=True)
        config = {
            f"com.liferay.client.extension.type.configuration.CETConfiguration~{name}": {
                "type": "globalCSS",
                "webContextPath": f"/{name}",
                "typeSettings": ["url=global.abc.css"],
            }
        }
        with uw.zipfile.ZipFile(modules / f"{name}.zip", "w") as archive:
            archive.writestr(f"{name}.client-extension-config.json", uw.json.dumps(config))


def test_client_extensions_served(workspace, monkeypatch):
    _frontend_project(workspace, "acme-css")
    asked = []
    monkeypatch.setattr(uw.client_extensions, "url_status", lambda url, timeout=20: asked.append(url) or 200)
    report = uw.Report()
    uw.check_client_extensions(report, "https://acme.demo")
    assert asked == ["https://acme.demo/o/acme-css/global.abc.css"]
    assert not report.failed


def test_client_extension_not_served_names_the_repair(workspace, monkeypatch):
    _frontend_project(workspace, "acme-css")
    monkeypatch.setattr(uw.client_extensions, "url_status", lambda url, timeout=20: 404)
    monkeypatch.setattr(uw.client_extensions.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(uw.client_extensions.time, "time", iter(range(0, 10000, 100)).__next__)
    report = uw.Report()
    uw.check_client_extensions(report, "https://acme.demo")
    assert len(report.failed) == 1 and "deploy_global_css.py" in report.failed[0][2]


def test_client_extension_not_deployed(workspace):
    _frontend_project(workspace, "acme-css", deployed=False)
    report = uw.Report()
    uw.check_client_extensions(report, "https://acme.demo")
    assert len(report.failed) == 1 and "not deployed" in report.failed[0][2]


def test_microservices_are_left_to_the_preflight(workspace):
    project = workspace / "liferay/client-extensions/acme-actions"
    project.mkdir(parents=True)
    (project / "client-extension.yaml").write_text(
        "acme-action:\n    name: A\n    type: objectAction\n", encoding="utf-8"
    )
    report = uw.Report()
    uw.check_client_extensions(report, "https://acme.demo")
    assert not report.failed and report.results[0][0] is None


RESTORE_OUTPUT = (
    "\x1b[0;32m\u2705  + Database restored successfully.\x1b[0m\n"
    "\u26a0\ufe0f  Search restore finished, but 2 index(es) cannot answer a search: ldm-acme-1-commerce-ml-forecast, "
    "ldm-acme-0.\n"
    "\x1b[1;31m\u274c  Restore finished, but 2 search index(es) cannot answer a search, so the project would boot "
    "with empty search-backed lists.\x1b[0m\n"
)


def test_probed_indexes_from_ldm_output():
    assert uw.probed_indexes(RESTORE_OUTPUT) == ["ldm-acme-1-commerce-ml-forecast", "ldm-acme-0"]


@pytest.mark.parametrize(
    "output",
    [
        RESTORE_OUTPUT.replace("Database restored successfully", "Database restore failed"),
        RESTORE_OUTPUT + "\u274c  Could not restore the document library.\n",
        "\u274c  Snapshot not found.\n",
    ],
)
def test_other_restore_failures_are_not_accepted(output):
    assert uw.probed_indexes(output) is None


def test_restore_accepts_the_false_probe_when_indexes_answer(monkeypatch):
    monkeypatch.setattr(uw, "capture", lambda command, timeout=600: (3, RESTORE_OUTPUT))
    monkeypatch.setattr(uw, "search_container", lambda meta: "search")
    monkeypatch.setattr(uw, "index_answers", lambda container, index: True)
    report = uw.Report()
    assert uw.restore(report, "pre_upgrade_2026_q4_1_20261210_213250") is True
    assert not report.failed


def test_restore_fails_when_an_index_does_not_answer(monkeypatch):
    monkeypatch.setattr(uw, "capture", lambda command, timeout=600: (3, RESTORE_OUTPUT))
    monkeypatch.setattr(uw, "search_container", lambda meta: "search")
    monkeypatch.setattr(uw, "index_answers", lambda container, index: index != "ldm-acme-0")
    monkeypatch.setattr(uw.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(uw.time, "time", iter(range(0, 10000, 50)).__next__)
    report = uw.Report()
    assert uw.restore(report, "pre_upgrade_2026_q4_1_20261210_213250") is False
    assert "ldm-acme-0" in report.failed[0][2]


def test_restore_fails_on_other_errors(monkeypatch):
    monkeypatch.setattr(uw, "capture", lambda command, timeout=600: (1, "\u274c  Snapshot not found.\n"))
    report = uw.Report()
    assert uw.restore(report, "missing") is False


def test_wait_reachable_waits_for_the_proxy(monkeypatch):
    answers = iter([404, 404, 200])
    monkeypatch.setattr(uw, "guest_status", lambda url: next(answers))
    monkeypatch.setattr(uw.time, "sleep", lambda seconds: None)
    monkeypatch.setattr("lda.env.get_host", lambda: "https://acme.demo")
    report = uw.Report()
    assert uw.wait_reachable(report) is True


def test_wait_reachable_gives_up(monkeypatch):
    monkeypatch.setattr(uw, "guest_status", lambda url: 404)
    monkeypatch.setattr(uw.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(uw.time, "time", iter(range(0, 100000, 100)).__next__)
    monkeypatch.setattr("lda.env.get_host", lambda: "https://acme.demo")
    report = uw.Report()
    assert uw.wait_reachable(report, timeout=900) is False and "HTTP 404" in report.failed[0][2]
