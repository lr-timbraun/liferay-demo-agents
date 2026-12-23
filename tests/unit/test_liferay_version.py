"""Unit tests for lib/lda/liferay_version.py: supported versions, upgrade targets, COMPATIBILITY.md (#79, #82)."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))
from lda import liferay_version as lv  # noqa: E402
from lda.liferay_version import Version  # noqa: E402

SUPPORTED = [
    {"version": "2026.Q4.2", "tag": "2026.q4.2", "why": "Latest quarterly release"},
    {"version": "2026.Q3.10", "tag": "2026.q3.10", "why": "Previous quarterly release"},
    {"version": "2026.Q1.15 LTS", "tag": "2026.q1.15-lts", "why": "Latest LTS release"},
]


@pytest.fixture(autouse=True)
def supported(monkeypatch):
    monkeypatch.setattr(lv, "SUPPORTED_VERSIONS", SUPPORTED)


@pytest.mark.parametrize(
    "text, expected",
    [
        ("dxp-2026.q4.2", Version(2026, 4, 2)),
        ("2026.Q4.2", Version(2026, 4, 2)),
        ("liferay/dxp:2026.q4.10", Version(2026, 4, 10)),
        ("2026.q1.15-lts", Version(2026, 1, 15, True)),
        ("dxp-2026.q1.15-lts", Version(2026, 1, 15, True)),
        ("2026.Q1.15 LTS", Version(2026, 1, 15, True)),
        ("7.4.13", None),
        (None, None),
    ],
)
def test_parse(text, expected):
    assert lv.parse(text) == expected


def test_spellings():
    version = lv.parse("2026.q1.15-lts")
    assert (version.tag, version.blade, version.label) == ("2026.q1.15-lts", "dxp-2026.q1.15-lts", "2026.Q1.15 LTS")


def test_patches_compare_numerically():
    assert lv.parse("2026.q3.10").key > lv.parse("2026.q3.9").key


def test_supported_ignores_spelling():
    assert lv.is_supported(lv.parse("dxp-2026.q4.2"))
    assert lv.is_supported(lv.parse("2026.Q1.15"))
    assert not lv.is_supported(lv.parse("2026.q4.1"))
    assert not lv.is_supported(None)


@pytest.mark.parametrize(
    "current, target",
    [
        ("2026.q4.2", None),  # supported and current
        ("2026.q4.1", "2026.q4.2"),  # newer patch of the same quarterly
        ("2026.q3.4", "2026.q3.10"),  # same quarterly, even though a newer quarterly exists
        ("2026.q2.7", "2026.q4.2"),  # dropped out: newest release
        ("2025.q1.20-lts", "2026.q1.15-lts"),  # LTS stays on LTS
        ("2026.q1.9-lts", "2026.q1.15-lts"),
        ("2027.q1.0", None),  # newer than every supported version: never a downgrade
        ("2026.q4.5", None),
    ],
)
def test_upgrade_target(current, target):
    result = lv.upgrade_target(lv.parse(current))
    assert (result.tag if result else None) == target


def test_workspace_version_prefers_running_container(tmp_path, monkeypatch):
    (tmp_path / "meta").write_text(json.dumps({"liferay_container_name": "demo", "tag": "2026.q4.1"}))
    monkeypatch.setattr(lv, "running_image", lambda container: "liferay/dxp:2026.q4.2")
    version, source = lv.workspace_version(tmp_path)
    assert version.tag == "2026.q4.2" and "demo" in source


def test_workspace_version_falls_back_to_meta(tmp_path, monkeypatch):
    (tmp_path / "meta").write_text("container_name=demo\ntag=2026.q4.1\n")
    monkeypatch.setattr(lv, "running_image", lambda container: None)
    version, source = lv.workspace_version(tmp_path)
    assert version.tag == "2026.q4.1" and "metadata" in source


def test_workspace_version_without_meta(tmp_path):
    assert lv.workspace_version(tmp_path)[0] is None


TABLE = """# Supported

## Supported versions

| Liferay DXP | Docker image | Why it is supported | Last full test run |
| --- | --- | --- | --- |
| 2026.Q4.2 | `liferay/dxp:2026.q4.2` | Latest quarterly release | Not run yet |
| 2026.Q3.10 | `liferay/dxp:2026.q3.10` | Previous quarterly release | Not run yet |
| 2026.Q1.15 LTS | `liferay/dxp:2026.q1.15-lts` | Latest LTS release | Not run yet |

## Results per skill
"""


def test_compatibility_matches():
    assert lv.compatibility_problems(TABLE) == []


def test_compatibility_detects_a_changed_version():
    problems = lv.compatibility_problems(TABLE.replace("2026.Q4.2 |", "2026.Q4.3 |"))
    assert len(problems) == 1 and "row 1" in problems[0]


def test_compatibility_detects_a_missing_row():
    text = TABLE.replace("| 2026.Q3.10 | `liferay/dxp:2026.q3.10` | Previous quarterly release | Not run yet |\n", "")
    assert lv.compatibility_problems(text)


def test_repository_compatibility_matches_requirements(monkeypatch):
    monkeypatch.undo()
    assert lv.compatibility_problems((ROOT / "COMPATIBILITY.md").read_text(encoding="utf-8")) == []


def _tags(*names):
    # Release tags plus the noise Docker Hub also returns for a '<year>.q' filter.
    return [*names, "2026.q4.3-slim", "2026.q4.3-d11.0.36-20261210100545", "7.4.13.nightly", "latest"]


def test_policy_picks_two_quarterlies_and_the_lts():
    tags = _tags("2026.q4.2", "2026.q4.3", "2026.q3.9", "2026.q3.10", "2026.q2.20", "2026.q1.15-lts", "2025.q1.30-lts")
    assert lv.supported_from_tags(tags) == [
        {"version": "2026.Q4.3", "tag": "2026.q4.3", "why": "Latest quarterly release"},
        {"version": "2026.Q3.10", "tag": "2026.q3.10", "why": "Previous quarterly release"},
        {"version": "2026.Q1.15 LTS", "tag": "2026.q1.15-lts", "why": "Latest LTS release"},
    ]


def test_policy_new_patch_replaces_the_old_one():
    tags = _tags("2026.q4.3", "2026.q4.4", "2026.q3.10", "2026.q1.15-lts")
    assert [item["tag"] for item in lv.supported_from_tags(tags)] == ["2026.q4.4", "2026.q3.10", "2026.q1.15-lts"]


def test_policy_lts_among_the_latest_two_is_listed_once():
    tags = _tags("2027.q1.0-lts", "2026.q4.5", "2026.q3.12", "2026.q1.16-lts")
    assert lv.supported_from_tags(tags) == [
        {"version": "2027.Q1.0 LTS", "tag": "2027.q1.0-lts", "why": "Latest quarterly release"},
        {"version": "2026.Q4.5", "tag": "2026.q4.5", "why": "Previous quarterly release"},
    ]


def test_policy_without_release_tags():
    assert lv.supported_from_tags(_tags()) == []


def test_policy_on_the_current_list_is_stable():
    tags = _tags(*(item["tag"] for item in lv.SUPPORTED_VERSIONS))
    assert lv.supported_from_tags(tags) == [
        {key: item[key] for key in ("version", "tag", "why")} for item in lv.SUPPORTED_VERSIONS
    ]


RESULTS = """## Results per skill

| Skill | {v} | Known limits |
| --- | {sep} | --- |
| `page-creation` | {cells} | |
| `create-fragment` | {cells} | Needs JSON-WS |
"""


def _results(versions=None, cells="Not run yet"):
    versions = versions or [item["version"] for item in lv.SUPPORTED_VERSIONS]
    return RESULTS.format(
        v=" | ".join(versions), sep=" | ".join("---" for _ in versions), cells=" | ".join(cells for _ in versions)
    )


def test_results_table_matching_skills_and_versions():
    assert lv.results_problems(_results(), {"page-creation", "create-fragment"}) == []


def test_results_table_missing_and_unknown_skills():
    problems = lv.results_problems(_results(), {"page-creation", "liferay-objects"})
    assert any("no row for the skill 'liferay-objects'" in p for p in problems)
    assert any("'create-fragment', which is not a skill" in p for p in problems)


def test_results_table_columns_follow_supported_versions():
    problems = lv.results_problems(_results(versions=["2025.Q1.0"]), {"page-creation", "create-fragment"})
    assert any("columns are" in p for p in problems)


def test_results_table_missing():
    assert lv.results_problems("## Supported versions\n", {"x"}) == ["no '## Results per skill' section"]


BUG_FORM = ROOT / ".github" / "ISSUE_TEMPLATE" / "1-bug.yml"


def test_the_bug_form_offers_the_supported_versions(monkeypatch):
    monkeypatch.undo()  # the repository's own list, not the fixture's
    assert lv.bug_template_problems(BUG_FORM.read_text(encoding="utf-8")) == []


def test_a_stale_version_in_the_bug_form_is_found(monkeypatch):
    """#510: the form still offered 2026.Q4.2 after the list had moved to 2026.Q4.3."""
    monkeypatch.undo()
    current = lv.SUPPORTED_VERSIONS[0]["version"]
    text = BUG_FORM.read_text(encoding="utf-8").replace(f"- {current}\n", "- 2026.Q4.2\n")
    assert lv.bug_template_problems(text)


def test_a_form_without_the_dropdown_is_reported():
    assert lv.bug_template_problems("name: Bug\n") == ["no 'liferay-version' dropdown with options"]


AGENT_RESULTS = ROOT / "tests" / "agents" / "RESULTS.md"


def test_the_agent_results_table_has_the_supported_columns(monkeypatch):
    monkeypatch.undo()  # the repository's own list and table
    assert lv.agent_results_problems(AGENT_RESULTS.read_text(encoding="utf-8")) == []


def test_a_stale_column_in_the_agent_results_table_is_found(monkeypatch):
    """#624: RESULTS.md kept 2026.Q4.3 after the list had moved to 2026.Q4.4, and the release run failed at its end."""
    monkeypatch.undo()
    current = lv.SUPPORTED_VERSIONS[0]["version"]
    text = AGENT_RESULTS.read_text(encoding="utf-8").replace(f"| Agent | {current} |", "| Agent | 2026.Q4.0 |")
    assert "2026.Q4.0" in lv.agent_results_problems(text)[0]
    assert lv.agent_results_problems("# nothing\n") == ["no '| Agent |' table"]
