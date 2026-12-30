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
    monkeypatch.setattr(uw, "has_verify", lambda script: False)  # the check before the scripts had --verify
    _frontend_project(workspace, "acme-css")
    asked = []
    monkeypatch.setattr(uw.client_extensions, "url_status", lambda url, timeout=20: asked.append(url) or 200)
    report = uw.Report()
    uw.check_client_extensions(report, "https://acme.demo")
    assert asked == ["https://acme.demo/o/acme-css/global.abc.css"]
    assert not report.failed


def test_client_extension_not_served_names_the_repair(workspace, monkeypatch):
    monkeypatch.setattr(uw, "has_verify", lambda script: False)  # the check before the scripts had --verify
    _frontend_project(workspace, "acme-css")
    monkeypatch.setattr(uw.client_extensions, "url_status", lambda url, timeout=20: 404)
    monkeypatch.setattr(uw.client_extensions.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(uw.client_extensions.time, "time", iter(range(0, 10000, 100)).__next__)
    report = uw.Report()
    uw.check_client_extensions(report, "https://acme.demo")
    assert len(report.failed) == 1 and "deploy_global_css.py" in report.failed[0][2]


def test_client_extension_not_deployed(workspace, monkeypatch):
    monkeypatch.setattr(uw, "has_verify", lambda script: False)
    _frontend_project(workspace, "acme-css", deployed=False)
    report = uw.Report()
    uw.check_client_extensions(report, "https://acme.demo")
    assert len(report.failed) == 1 and "not deployed" in report.failed[0][2]


def test_client_extension_uses_its_script_verify(workspace, monkeypatch):
    _frontend_project(workspace, "acme-css")
    monkeypatch.setattr(uw, "has_verify", lambda script: True)
    calls = []
    monkeypatch.setattr(uw, "capture", lambda command, timeout=600: calls.append(command) or (0, "matches"))
    report = uw.Report()
    uw.check_client_extensions(report, "https://acme.demo")
    assert calls[0][1].name == "deploy_global_css.py" and calls[0][-2:] == ["acme-css", "--verify"]
    assert report.results == [(True, "client extension acme-css", "matches")]


def test_a_microservice_is_compared_by_its_read_only_verify(workspace, monkeypatch):
    project = workspace / "liferay/client-extensions/acme-actions"
    project.mkdir(parents=True)
    (project / "client-extension.yaml").write_text(
        "acme-action:\n    name: A\n    type: objectAction\n", encoding="utf-8"
    )
    calls = []
    monkeypatch.setattr(uw, "capture", lambda command, timeout=600: calls.append(command) or (0, "matches"))
    report = uw.Report()
    uw.check_client_extensions(report, "https://acme.demo")
    assert calls[0][1] == uw.MICROSERVICE_SCRIPT
    assert calls[0][-2:] == ["liferay/client-extensions/acme-actions", "--verify"]
    assert report.results == [(True, "microservice liferay/client-extensions/acme-actions", "matches")]


def test_a_microservice_script_whose_verify_repairs_is_not_run(workspace, monkeypatch, tmp_path):
    # Before #179, deploy_microservice.py --verify redeployed and restarted the service; it had no --repair
    old = tmp_path / "old_deploy_microservice.py"
    old.write_text('mode.add_argument("--verify")\n', encoding="utf-8")
    monkeypatch.setattr(uw, "MICROSERVICE_SCRIPT", old)
    monkeypatch.setattr(uw, "cx_script", lambda project: (old, [f"liferay/client-extensions/{project.name}"]))
    monkeypatch.setattr(uw, "capture", lambda *a, **k: pytest.fail("a --verify that repairs must not run"))
    project = workspace / "liferay/client-extensions/acme-actions"
    project.mkdir(parents=True)
    (project / "client-extension.yaml").write_text("acme-action:\n    type: objectAction\n", encoding="utf-8")
    report = uw.Report()
    uw.check_client_extensions(report, "https://acme.demo")
    assert not report.failed and report.results[0][0] is None


# ---------------------------------------------------------------- component --verify (#185)


def write(path, text="{}"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def script(tmp_path, name, verify=True):
    path = tmp_path / "scripts" / name
    write(path, 'parser.add_argument("--verify")\n' if verify else 'parser.add_argument("--check")\n')
    return path


def test_component_files_are_found_in_dependency_order(workspace):
    for rel in [
        "liferay/commerce/shop/catalog.json",
        "liferay/objects/TICKET/entries.json",
        "liferay/objects/TICKET/definition.json",
        "liferay/sites/acme/site.json",
        "liferay/stylebooks/acme-style/style-book.json",
        "liferay/fragments/acme/collection.json",
        "liferay/workflows/approval/workflow.json",
        "liferay/commerce/shop/categories.json",
    ]:
        write(workspace / rel)
    targets = [(label, target) for label, target, _ in uw.component_targets(uw.COMPONENTS)]
    assert targets == [
        ("site", "liferay/sites/acme/site.json"),
        ("style book", "liferay/stylebooks/acme-style"),
        ("fragment set", "liferay/fragments/acme"),
        ("object", "liferay/objects/TICKET/definition.json"),
        ("workflow", "liferay/workflows/approval"),
        ("object entries", "liferay/objects/TICKET/entries.json"),
        ("product categories", "liferay/commerce/shop/categories.json"),
        ("catalog", "liferay/commerce/shop/catalog.json"),
    ]


def test_every_component_script_exists():
    for _, _, rel in uw.COMPONENTS + uw.LATE_COMPONENTS:
        assert (uw.SKILLS / rel).is_file(), rel


def test_a_matching_component(workspace, monkeypatch):
    calls = []
    monkeypatch.setattr(uw, "capture", lambda command, timeout=600: calls.append(command) or (0, "matches"))
    report = uw.Report()
    uw.verify_component(report, "site", "liferay/sites/acme/site.json", script(workspace, "deploy_site.py"))
    assert report.results == [(True, "site liferay/sites/acme/site.json", "matches")]
    assert calls[0][-2:] == ["liferay/sites/acme/site.json", "--verify"]


def test_a_differing_component_names_its_differences(workspace, monkeypatch):
    output = (
        "Validated.\nError: site 'acme' differs from the file in 2 point(s):\n"
        "  - name is 'Old', expected 'Acme'\n  - languages are ['en_US'], expected ['en_US', 'de_DE']\n"
    )
    monkeypatch.setattr(
        uw, "capture", lambda command, timeout=600: (1, output) if command[-1] == "--verify" else (0, "")
    )
    report = uw.Report()
    uw.verify_component(report, "site", "liferay/sites/acme/site.json", script(workspace, "deploy_site.py"))
    ok, step, detail = report.results[0]
    assert ok is False
    assert report.failed
    assert detail == (
        "differs: Error: site 'acme' differs from the file in 2 point(s): | - name is 'Old', expected 'Acme' "
        "| - languages are ['en_US'], expected ['en_US', 'de_DE']"
    )


def test_long_difference_lists_are_cut(workspace):
    output = "Error: x differs\n" + "".join(f"  - field {i}\n" for i in range(20))
    lines = uw.differences(output)
    assert len(lines) == uw.MAX_DIFFERENCES + 1
    assert lines[-1] == f"(and {21 - uw.MAX_DIFFERENCES} more)"


def test_a_script_without_verify_is_listed_and_not_run(workspace, monkeypatch):
    monkeypatch.setattr(uw, "capture", lambda *a, **k: pytest.fail("a script without --verify must not run"))
    report = uw.Report()
    uw.verify_component(report, "role", "liferay/roles/r/role.json", script(workspace, "deploy_role.py", False))
    assert report.results == [
        (None, "role liferay/roles/r/role.json", "not verified (deploy_role.py has no --verify mode)")
    ]
    assert not report.failed


def test_a_file_its_script_refuses_is_not_called_different(workspace, monkeypatch):
    refused = (
        "Error: liferay/taxonomy/t/taxonomy.json has 1 problem(s):\n  - space: [liferay-content.taxonomy-in-cms] ...\n"
    )
    monkeypatch.setattr(uw, "capture", lambda command, timeout=600: (1, refused))
    report = uw.Report()
    uw.verify_component(report, "taxonomy", "liferay/taxonomy/t/taxonomy.json", script(workspace, "deploy_taxonomy.py"))
    assert report.failed[0][2].startswith("fails its script's checks: Error: liferay/taxonomy/t/taxonomy.json")


def test_a_collection_file_is_not_taken_for_a_fragment_set(workspace):
    write(workspace / "liferay/collections/news/collection.json")
    write(workspace / "liferay/fragments/acme/collection.json")
    targets = [(label, target) for label, target, _ in uw.component_targets(uw.COMPONENTS)]
    assert targets == [
        ("fragment set", "liferay/fragments/acme"),
        ("collection", "liferay/collections/news/collection.json"),
    ]


def test_a_rule_refusal_after_reading_liferay_is_not_called_different(workspace, monkeypatch):
    # data-set-creation refuses slot field types only once it has read the object's fields: --check passes
    refused = "Error: nothing was sent:\n  - list.title: [data-set-creation.slot-field-types] 'stage' (Picklist) ...\n"
    monkeypatch.setattr(
        uw, "capture", lambda command, timeout=600: (1, refused) if command[-1] == "--verify" else (0, "")
    )
    report = uw.Report()
    uw.verify_component(
        report, "data set", "liferay/data-sets/d/data-set.json", script(workspace, "deploy_data_set.py")
    )
    assert report.failed[0][2].startswith("fails its script's checks: Error: nothing was sent")
