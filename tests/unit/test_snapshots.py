"""Unit tests for lib/lda/snapshots.py: consistent snapshots and restores (#57, #81, #402)."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))
from lda import snapshots as sn  # noqa: E402


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_snapshot_meta_finds_the_named_snapshot(workspace):
    for folder, name, database in (("20261210_090000", "other", "true"), ("20261210_091000", "wanted", "false")):
        (workspace / "snapshots" / folder).mkdir(parents=True)
        meta = {"name": name, "includes_database": database}
        (workspace / "snapshots" / folder / "meta").write_text(json.dumps(meta), encoding="utf-8")
    assert sn.snapshot_meta("wanted")["includes_database"] == "false"
    assert sn.snapshot_meta("missing") is None


@pytest.mark.parametrize(
    "meta, ok",
    [({"includes_database": "true"}, True), ({"includes_database": "false"}, False), ({}, False), (None, False)],
)
def test_snapshot_without_database_is_refused(meta, ok):
    assert (sn.snapshot_problem(meta) is None) is ok


def test_take_snapshot_reads_the_meta_back(workspace, monkeypatch):
    calls = []

    def fake_run(command, timeout=600):
        calls.append(command)
        (workspace / "snapshots" / "20261218_120000").mkdir(parents=True)
        meta = {"name": "fresh", "includes_database": "false"}
        (workspace / "snapshots" / "20261218_120000" / "meta").write_text(json.dumps(meta), encoding="utf-8")
        return True

    monkeypatch.setattr(sn, "run", fake_run)
    report = sn.Report()
    assert sn.take_snapshot(report, "fresh") is False
    assert calls == [["ldm", "snapshot", "-y", "--name", "fresh"]]
    assert "does not include the database" in report.failed[0][2]


@pytest.mark.parametrize(
    "meta, project, ok",
    [
        ({"search_snapshot": "acme_20261218_120000"}, {"use_shared_search": "true"}, True),
        ({"search_snapshot": None}, {"use_shared_search": "true"}, False),
        (None, {"use_shared_search": "true"}, False),
        ({"search_snapshot": None}, {}, True),
    ],
)
def test_search_problem(meta, project, ok):
    assert (sn.search_problem(meta, project) is None) is ok


def test_take_snapshot_refuses_a_snapshot_without_search(workspace, monkeypatch):
    (workspace / "meta").write_text(json.dumps({"use_shared_search": "true"}), encoding="utf-8")

    def fake_run(command, timeout=600):
        (workspace / "snapshots" / "20261218_120000").mkdir(parents=True)
        meta = {"name": "fresh", "includes_database": "true", "search_snapshot": None}
        (workspace / "snapshots" / "20261218_120000" / "meta").write_text(json.dumps(meta), encoding="utf-8")
        return True

    monkeypatch.setattr(sn, "run", fake_run)
    report = sn.Report()
    assert sn.take_snapshot(report, "fresh") is False
    assert "no search index" in report.failed[0][2]


@pytest.mark.parametrize("ok", [True, False])
def test_restore_is_ldm_restore(monkeypatch, ok):
    calls = []
    monkeypatch.setattr(sn, "run", lambda command, timeout=600: calls.append(command) or ok)
    report = sn.Report()
    assert sn.restore(report, "snap") is ok
    assert calls == [["ldm", "restore", "-y", "--name", "snap"]]


def test_wait_reachable_waits_for_the_proxy(monkeypatch):
    answers = iter([404, 404, 200])
    monkeypatch.setattr(sn, "guest_status", lambda url: next(answers))
    monkeypatch.setattr(sn.reachable.time, "sleep", lambda seconds: None)
    monkeypatch.setattr("lda.env.get_host", lambda: "https://acme.demo")
    report = sn.Report()
    assert sn.wait_reachable(report) is True


def test_wait_reachable_gives_up(monkeypatch):
    monkeypatch.setattr(sn, "guest_status", lambda url: 404)
    monkeypatch.setattr(sn.reachable.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(sn.reachable.time, "time", iter(range(0, 100000, 100)).__next__)
    monkeypatch.setattr("lda.env.get_host", lambda: "https://acme.demo")
    report = sn.Report()
    assert sn.wait_reachable(report, timeout=900) is False and "HTTP 404" in report.failed[0][2]
