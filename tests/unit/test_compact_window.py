"""Unit tests for the orchestrator's compaction threshold (orchestrator.compact_window, #404): the setting, and the
one key LDA owns in the workspace's .claude/settings.local.json (lib/lda/claude_settings.py)."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from lda import claude_settings, settings

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "settings.py"

USER_FILE = {
    "permissions": {"allow": ["Bash(ldm status:*)", "Read(//c/x/**)"], "deny": []},
    "enableAllProjectMcpServers": True,
    "zLast": {"nested": [1, 2, 3]},
}


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("LDA_HOME", str(tmp_path / "global"))
    monkeypatch.delenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", raising=False)
    settings.ensure_workspace_file()
    return tmp_path


def run(*args):
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, env={**os.environ})


def local(workspace):
    return workspace / ".claude" / "settings.local.json"


@pytest.mark.parametrize(
    "value,expected", [("auto", None), ("AUTO", None), ("150000", 150000), ("250_000", 250000), ("1000000", 1000000)]
)
def test_valid_values(value, expected):
    assert settings.compact_window_value(value) == expected


@pytest.mark.parametrize("value", ["149999", "100000", "1000001", "250k", "-200000", "", "abc"])
def test_invalid_values_are_refused(value):
    with pytest.raises(ValueError):
        settings.compact_window_value(value)
    assert settings.validate_set(settings.COMPACT_WINDOW, value or " ")


DEFAULT = settings.find(settings.COMPACT_WINDOW).default  # the setting's default, whatever it is tuned to (#627)


def test_the_default_is_the_settings_default(workspace):
    settings.compact_window_value(DEFAULT)  # a valid value: raises otherwise
    assert settings.choice(settings.COMPACT_WINDOW) == (DEFAULT, "default")


def test_merge_into_a_missing_file(workspace):
    assert claude_settings.apply_compact_window(250000, local(workspace)) == "added"
    assert json.loads(local(workspace).read_text(encoding="utf-8")) == {"autoCompactWindow": 250000}


def test_merge_into_an_empty_file(workspace):
    local(workspace).parent.mkdir()
    local(workspace).write_text("", encoding="utf-8")
    assert claude_settings.apply_compact_window(250000, local(workspace)) == "added"
    assert json.loads(local(workspace).read_text(encoding="utf-8")) == {"autoCompactWindow": 250000}


def test_merge_keeps_permissions_and_order(workspace):
    local(workspace).parent.mkdir()
    local(workspace).write_text(json.dumps(USER_FILE, indent=2), encoding="utf-8")
    assert claude_settings.apply_compact_window(300000, local(workspace)) == "added"
    data = json.loads(local(workspace).read_text(encoding="utf-8"))
    assert list(data) == [*USER_FILE, "autoCompactWindow"]
    assert {k: v for k, v in data.items() if k != "autoCompactWindow"} == USER_FILE
    assert claude_settings.apply_compact_window(200000, local(workspace)) == "changed"
    data = json.loads(local(workspace).read_text(encoding="utf-8"))
    assert list(data) == [*USER_FILE, "autoCompactWindow"] and data["autoCompactWindow"] == 200000


def test_unchanged_value_does_not_rewrite(workspace):
    local(workspace).parent.mkdir()
    text = '{"permissions": {"allow": []},   "autoCompactWindow": 250000}'
    local(workspace).write_text(text, encoding="utf-8")
    assert claude_settings.apply_compact_window(250000, local(workspace)) == "unchanged"
    assert local(workspace).read_text(encoding="utf-8") == text


def test_auto_removes_the_key(workspace):
    local(workspace).parent.mkdir()
    local(workspace).write_text(json.dumps({**USER_FILE, "autoCompactWindow": 250000}), encoding="utf-8")
    assert claude_settings.apply_compact_window(None, local(workspace)) == "removed"
    assert json.loads(local(workspace).read_text(encoding="utf-8")) == USER_FILE
    assert claude_settings.apply_compact_window(None, local(workspace)) == "unchanged"


@pytest.mark.parametrize("text", ['{"permissions": {"allow": [}', "[1, 2]", "not json"])
def test_invalid_json_is_refused_and_unchanged(workspace, text):
    local(workspace).parent.mkdir()
    local(workspace).write_text(text, encoding="utf-8")
    with pytest.raises(claude_settings.SettingsFileError):
        claude_settings.apply_compact_window(250000, local(workspace))
    assert local(workspace).read_text(encoding="utf-8") == text


def test_sync_writes_the_resolved_value(workspace):
    local(workspace).parent.mkdir()
    local(workspace).write_text(json.dumps(USER_FILE), encoding="utf-8")
    assert settings.sync_compact_window() == (DEFAULT, "default", "added")
    settings.write_workspace(settings.COMPACT_WINDOW, "auto")
    assert settings.sync_compact_window() == ("auto", "workspace", "removed")
    assert json.loads(local(workspace).read_text(encoding="utf-8")) == USER_FILE


def test_set_through_the_script(workspace):
    local(workspace).parent.mkdir()
    local(workspace).write_text(json.dumps(USER_FILE), encoding="utf-8")
    result = run("set", settings.COMPACT_WINDOW, "180_000")
    assert result.returncode == 0, result.stdout + result.stderr
    assert settings.read_workspace()[settings.COMPACT_WINDOW] == "180000"
    data = json.loads(local(workspace).read_text(encoding="utf-8"))
    assert data["autoCompactWindow"] == 180000
    assert data["permissions"] == USER_FILE["permissions"]
    assert run("check", "orchestrator").returncode == 0
    result = run("set", settings.COMPACT_WINDOW, "auto")
    assert result.returncode == 0
    assert "autoCompactWindow" not in json.loads(local(workspace).read_text(encoding="utf-8"))


def test_set_refuses_low_values_and_changes_nothing(workspace):
    result = run("set", settings.COMPACT_WINDOW, "120000")
    assert result.returncode == 1
    assert "thrashing" in result.stdout
    assert settings.COMPACT_WINDOW not in settings.read_workspace()
    assert not local(workspace).exists()


def test_set_refuses_invalid_json_and_changes_nothing(workspace):
    local(workspace).parent.mkdir()
    local(workspace).write_text("{broken", encoding="utf-8")
    result = run("set", settings.COMPACT_WINDOW, "200000")
    assert result.returncode == 1
    assert "not valid JSON" in result.stdout
    assert settings.COMPACT_WINDOW not in settings.read_workspace()
    assert local(workspace).read_text(encoding="utf-8") == "{broken"


def test_set_global_applies_to_the_current_workspace(workspace):
    result = run("set", "--global", settings.COMPACT_WINDOW, "400000")
    assert result.returncode == 0, result.stdout + result.stderr
    assert json.loads(local(workspace).read_text(encoding="utf-8"))["autoCompactWindow"] == 400000


def test_check_reports_a_mismatch(workspace):
    local(workspace).parent.mkdir()
    local(workspace).write_text('{"autoCompactWindow": 500000}', encoding="utf-8")
    result = run("check", "orchestrator")
    assert result.returncode == 1
    assert "autoCompactWindow=500000" in result.stdout


def test_show_lists_the_setting(workspace):
    result = run("show")
    assert result.returncode == 0
    assert "orchestrator.compact_window" in result.stdout and f"{DEFAULT} (default)" in result.stdout
