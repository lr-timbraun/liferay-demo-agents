"""Unit tests for lib/lda/snapshots.py: consistent snapshots and restores (#57, #81, #186, #187)."""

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


def test_ldm_services():
    assert sn.ldm_services({"project_name": "acme", "db_container_name": "acme-db"}) == ("acme", "liferay", "acme-db")


RESTORE_OUTPUT = (
    "\x1b[0;32m\u2705  + Database restored successfully.\x1b[0m\n"
    "\u26a0\ufe0f  Search restore finished, but 2 index(es) cannot answer a search: ldm-acme-1-commerce-ml-forecast, "
    "ldm-acme-0.\n"
    "\x1b[1;31m\u274c  Restore finished, but 2 search index(es) cannot answer a search, so the project would boot "
    "with empty search-backed lists.\x1b[0m\n"
)


def test_probed_indexes_from_ldm_output():
    assert sn.probed_indexes(RESTORE_OUTPUT) == ["ldm-acme-1-commerce-ml-forecast", "ldm-acme-0"]


@pytest.mark.parametrize(
    "output",
    [
        RESTORE_OUTPUT.replace("Database restored successfully", "Database restore failed"),
        RESTORE_OUTPUT + "\u274c  Could not restore the document library.\n",
        "\u274c  Snapshot not found.\n",
    ],
)
def test_other_restore_failures_are_not_accepted(output):
    assert sn.probed_indexes(output) is None


def test_restore_accepts_the_false_probe_when_indexes_answer(monkeypatch):
    monkeypatch.setattr(sn, "capture", lambda command, timeout=600: (3, RESTORE_OUTPUT))
    monkeypatch.setattr(sn, "search_container", lambda meta: "search")
    monkeypatch.setattr(sn, "index_answers", lambda container, index: True)
    report = sn.Report()
    assert sn.restore(report, "pre_upgrade_2026_q4_1_20261210_213250") is True
    assert not report.failed


def test_restore_fails_when_an_index_does_not_answer(monkeypatch):
    monkeypatch.setattr(sn, "capture", lambda command, timeout=600: (3, RESTORE_OUTPUT))
    monkeypatch.setattr(sn, "search_container", lambda meta: "search")
    monkeypatch.setattr(sn, "index_answers", lambda container, index: index != "ldm-acme-0")
    monkeypatch.setattr(sn.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(sn.time, "time", iter(range(0, 10000, 50)).__next__)
    report = sn.Report()
    assert sn.restore(report, "pre_upgrade_2026_q4_1_20261210_213250") is False
    assert "ldm-acme-0" in report.failed[0][2]


def test_restore_fails_on_other_errors(monkeypatch):
    monkeypatch.setattr(sn, "capture", lambda command, timeout=600: (1, "\u274c  Snapshot not found.\n"))
    report = sn.Report()
    assert sn.restore(report, "missing") is False


def test_wait_reachable_waits_for_the_proxy(monkeypatch):
    answers = iter([404, 404, 200])
    monkeypatch.setattr(sn, "guest_status", lambda url: next(answers))
    monkeypatch.setattr(sn.time, "sleep", lambda seconds: None)
    monkeypatch.setattr("lda.env.get_host", lambda: "https://acme.demo")
    report = sn.Report()
    assert sn.wait_reachable(report) is True


def test_wait_reachable_gives_up(monkeypatch):
    monkeypatch.setattr(sn, "guest_status", lambda url: 404)
    monkeypatch.setattr(sn.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(sn.time, "time", iter(range(0, 100000, 100)).__next__)
    monkeypatch.setattr("lda.env.get_host", lambda: "https://acme.demo")
    report = sn.Report()
    assert sn.wait_reachable(report, timeout=900) is False and "HTTP 404" in report.failed[0][2]
