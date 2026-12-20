"""Unit tests for the flags only older releases need (#507, #533): the 2026.Q1 LTS has data sets only behind the
Data Set Manager flag (LPS-164563) and the flag it depends on (LPD-34594), and its Data Set fragment has another key;
2026.Q3 still needs LPS-164563. The
scaffold writes the flags, the preflight checks them and the page script uses that key only before the release that
no longer needs them; without a known release nothing is guessed."""

import importlib.util
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))

from lda import liferay_version  # noqa: E402
from lda.requirements import RELEASE_FLAGS, REQUIRED_FLAGS, required_flags  # noqa: E402


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


scaffold = module("scaffold_workspace", "scripts/scaffold-workspace.py")
page_api = module("page_assembly_api", "skills/page-creation/scripts/page_assembly_api.py")

LTS = liferay_version.parse("2026.q1.16-lts")
Q3 = liferay_version.parse("2026.q3.11")
Q4 = liferay_version.parse("2026.q4.3")
DATA_SET_FLAGS = {"LPS-164563", "LPD-34594"}
CMS_FLAGS = {"LPD-17564", "LPD-11235", "LPD-34594"}  # the CMS with Spaces (#524)


def test_the_lts_needs_the_cms_flags():
    assert CMS_FLAGS <= set(required_flags(LTS))


def test_the_lts_needs_the_data_set_flags():
    assert DATA_SET_FLAGS <= set(required_flags(LTS))
    assert set(REQUIRED_FLAGS) <= set(required_flags(LTS))


def test_q3_needs_the_data_set_manager_flag_only():
    # 2026.Q3.10 and Q3.11 declare feature.flag.LPS-164563=false (type release) and no longer have LPD-34594 (#533)
    assert set(required_flags(Q3)) - set(REQUIRED_FLAGS) == {"LPS-164563"}


def test_q4_needs_only_the_common_flags():
    assert required_flags(Q4) == REQUIRED_FLAGS


def test_an_unknown_release_gets_no_release_flag():
    assert required_flags(None) == REQUIRED_FLAGS


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "files").mkdir()
    return tmp_path


def properties(workspace):
    return (workspace / "files" / "portal-ext.properties").read_text(encoding="utf-8")


def test_scaffold_writes_the_data_set_flags_on_the_lts(workspace):
    changed = scaffold.ensure_feature_flags(LTS)
    text = properties(workspace)
    for flag in DATA_SET_FLAGS:
        assert f"feature.flag.{flag}=true" in text
        assert f"# {RELEASE_FLAGS[flag][0]}" in text
    assert DATA_SET_FLAGS <= set(changed)


def test_scaffold_writes_only_the_data_set_manager_flag_on_q3(workspace):
    scaffold.ensure_feature_flags(Q3)
    text = properties(workspace)
    assert "feature.flag.LPS-164563=true" in text
    assert "LPD-34594" not in text
    assert all(f"feature.flag.{flag}=true" in text for flag in REQUIRED_FLAGS)


def test_scaffold_removes_a_flag_with_its_earlier_label(workspace):
    body = "foo=bar\n# Data Set Manager (data sets before 2026.Q3)\nfeature.flag.LPS-164563=true\n"
    (workspace / "files" / "portal-ext.properties").write_text(body, encoding="utf-8")
    scaffold.ensure_feature_flags(Q4)
    text = properties(workspace)
    assert "LPS-164563" not in text
    assert "Data Set Manager" not in text
    assert "foo=bar" in text


def test_scaffold_removes_the_data_set_flags_after_an_upgrade(workspace):
    scaffold.ensure_feature_flags(LTS)
    (workspace / "files" / "portal-ext.properties").write_text(
        properties(workspace) + "web.server.protocol=https\n", encoding="utf-8"
    )
    changed = scaffold.ensure_feature_flags(Q4)
    text = properties(workspace)
    assert not any(flag in text for flag in DATA_SET_FLAGS)
    assert DATA_SET_FLAGS <= set(changed)
    assert "web.server.protocol=https" in text
    assert all(f"feature.flag.{flag}=true" in text for flag in REQUIRED_FLAGS)


def test_scaffold_round_trip_leaves_no_empty_header(workspace, capsys):
    for release in (LTS, Q4, LTS, Q4, LTS):
        scaffold.ensure_feature_flags(release)
    text = properties(workspace)
    assert text.count(scaffold.FLAG_HEADER) == 2  # the common flags' block and the release flags' block
    assert "\n\n\n" not in text
    scaffold.ensure_feature_flags(Q4)
    assert properties(workspace).count(scaffold.FLAG_HEADER) == 1
    assert "Removed feature flags this Liferay release does not need" in capsys.readouterr().out


def test_scaffold_keeps_a_header_the_user_wrote_elsewhere(workspace):
    body = "# Feature flags required by Liferay Demo Agents (LDA)\n# Note\nfoo=bar\n"
    (workspace / "files" / "portal-ext.properties").write_text(body, encoding="utf-8")
    scaffold.ensure_feature_flags(Q4)
    assert properties(workspace).startswith(body)


def test_scaffold_without_a_known_release_keeps_release_flags(workspace):
    (workspace / "files" / "portal-ext.properties").write_text("feature.flag.LPS-164563=true\n", encoding="utf-8")
    scaffold.ensure_feature_flags()
    assert "feature.flag.LPS-164563=true" in properties(workspace)


def test_scaffold_is_idempotent_on_the_lts(workspace):
    scaffold.ensure_feature_flags(LTS)
    before = properties(workspace)
    assert scaffold.ensure_feature_flags(LTS) == []
    assert properties(workspace) == before


def test_data_set_fragment_key_on_the_lts():
    assert page_api.data_set_renderer(LTS) == page_api.DATA_SET_RENDERER_BEFORE_Q2


@pytest.mark.parametrize("release", [Q3, Q4, None])
def test_data_set_fragment_key_on_newer_or_unknown_releases(release):
    assert page_api.data_set_renderer(release) == page_api.DATA_SET_RENDERER
