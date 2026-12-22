"""Tests for skills/workspace-snapshots/scripts/snapshot.py (no LDM, no Liferay: commands are recorded)."""

import datetime
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "skills" / "workspace-snapshots" / "scripts" / "snapshot.py"
spec = importlib.util.spec_from_file_location("snapshot_cli", SCRIPT)
cli = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cli)


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "meta").write_text(json.dumps({"project_name": "demo"}), encoding="utf-8")
    return tmp_path


def write_snapshot(root, folder, name, database="true"):
    path = root / "snapshots" / folder
    path.mkdir(parents=True)
    meta = {"name": name, "includes_database": database, "timestamp": folder, "tag": "2026.q4.3"}
    (path / "meta").write_text(json.dumps(meta), encoding="utf-8")


@pytest.fixture
def commands(monkeypatch):
    """Records every command; `fail` holds the commands (as tuples of their first words) that fail."""
    calls = []
    fail = set()

    def fake_run(command, timeout=600):
        calls.append([str(part) for part in command])
        return not any(tuple(calls[-1][: len(prefix)]) == prefix for prefix in fail)

    monkeypatch.setattr(cli, "run", fake_run)
    monkeypatch.setattr(cli, "wait_reachable", lambda report, timeout=900: report.add(True, "reachable"))
    return calls, fail


PREFLIGHT_CALL = [sys.executable, str(cli.PREFLIGHT)]


def test_default_name_is_timestamped():
    assert cli.default_name(datetime.datetime(2026, 12, 11, 9, 5, 7)) == "pre_testing_state_20261211_090507"


@pytest.mark.parametrize("name", ["pre_testing_state_20261211_090507", "v1.0-a", "A"])
def test_valid_names(name):
    assert cli.NAME_RE.match(name)


@pytest.mark.parametrize("name", ["", "-x", "a b", "a/b", "../x", "x;rm", "a" * 101])
def test_invalid_names_are_refused(workspace, commands, name):
    assert cli.take(name) == 1
    assert commands[0] == []


def test_take_refuses_an_existing_name(workspace, commands):
    write_snapshot(workspace, "20261211_090507", "taken")
    assert cli.take("taken") == 1
    assert commands[0] == []


def test_take_leaves_the_restart_to_ldm_and_runs_the_preflight_again(workspace, commands, monkeypatch):
    calls, _ = commands

    def fake_take(report, name):
        write_snapshot(workspace, "20261211_090507", name)
        return report.add(True, "snapshot")

    monkeypatch.setattr(cli, "take_snapshot", fake_take)
    assert cli.take("fresh") == 0
    # LDM stops and starts Liferay itself (2.27.5 and newer); LDA waits until it is ready
    assert calls == [PREFLIGHT_CALL, ["ldm", "wait", "-y", "--timeout", str(cli.BOOT_TIMEOUT)], PREFLIGHT_CALL]


def test_take_reports_a_failed_snapshot(workspace, commands, monkeypatch, capsys):
    calls, _ = commands
    monkeypatch.setattr(cli, "take_snapshot", lambda report, name: report.add(False, "snapshot"))
    assert cli.take("fresh") == 1
    assert not any(call[:2] in (["ldm", "start"], ["ldm", "snapshot"]) for call in calls)
    assert "Snapshot failed" in capsys.readouterr().out


def test_take_snapshots_nothing_when_the_preflight_fails(workspace, commands, monkeypatch, capsys):
    calls, fail = commands
    fail.add((sys.executable,))
    taken = []
    monkeypatch.setattr(cli, "take_snapshot", lambda report, name: taken.append(name))
    assert cli.take("fresh") == 1
    assert taken == []
    assert calls == [PREFLIGHT_CALL]
    assert "No snapshot" in capsys.readouterr().out


def test_take_fails_when_the_preflight_after_the_restart_fails(workspace, commands, monkeypatch, capsys):
    calls, fail = commands
    preflights = []

    def fake_run(command, timeout=600):
        calls.append([str(part) for part in command])
        if command[0] == sys.executable:
            preflights.append(1)
            return len(preflights) == 1  # passes before the snapshot, fails after the restart
        return True

    monkeypatch.setattr(cli, "run", fake_run)
    monkeypatch.setattr(cli, "take_snapshot", lambda report, name: report.add(True, "snapshot"))
    assert cli.take("fresh") == 1
    assert len(preflights) == 2
    assert "is complete: keep it" in capsys.readouterr().out


@pytest.mark.parametrize("database", ["false", None])
def test_restore_refuses_a_snapshot_without_the_database(workspace, commands, database):
    if database:
        write_snapshot(workspace, "20261211_090507", "nodb", database)
    assert cli.restore_snapshot("nodb") == 1
    assert commands[0] == []


def test_restore_stops_restores_boots_and_runs_the_preflight(workspace, commands, monkeypatch):
    calls, _ = commands
    write_snapshot(workspace, "20261211_090507", "good")
    restored = []
    monkeypatch.setattr(cli, "restore", lambda report, name: restored.append(name) or report.add(True, "restore"))
    assert cli.restore_snapshot("good") == 0
    assert restored == ["good"]
    assert calls[0] == ["ldm", "stop", "-y"]
    assert calls[1] == ["ldm", "run", "-y"]
    assert calls[2][0] == sys.executable and calls[2][1].endswith("preflight.py")


def test_restore_stops_after_a_failed_restore(workspace, commands, monkeypatch):
    calls, _ = commands
    write_snapshot(workspace, "20261211_090507", "good")
    monkeypatch.setattr(cli, "restore", lambda report, name: report.add(False, "restore"))
    assert cli.restore_snapshot("good") == 1
    assert calls == [["ldm", "stop", "-y"]]


def test_restore_fails_when_the_preflight_fails(workspace, commands, monkeypatch):
    _, fail = commands
    fail.add((sys.executable,))
    write_snapshot(workspace, "20261211_090507", "good")
    monkeypatch.setattr(cli, "restore", lambda report, name: report.add(True, "restore"))
    assert cli.restore_snapshot("good") == 1


def test_list_marks_snapshots_without_the_database(workspace, capsys):
    write_snapshot(workspace, "20261210_120000", "first")
    write_snapshot(workspace, "20261211_120000", "second", "false")
    assert cli.list_snapshots() == 0
    out = capsys.readouterr().out.splitlines()
    assert out[1].startswith("first") and out[1].endswith("yes")
    assert out[2].startswith("second") and out[2].endswith("NO (cannot be restored)")


def test_list_without_snapshots(workspace, capsys):
    assert cli.list_snapshots() == 0
    assert "No snapshots" in capsys.readouterr().out


def test_preflight_path_exists():
    assert cli.PREFLIGHT.is_file()
