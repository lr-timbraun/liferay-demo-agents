"""Unit tests for scripts/check-ldm-releases.py, the weekly check for new LDM releases (#209)."""

import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("check_ldm", ROOT / "scripts" / "check-ldm-releases.py")
cl = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cl)

NEWER = f"v{cl.TESTED[0]}.{cl.TESTED[1] + 1}.0"


def test_current_release_exits_0(monkeypatch, tmp_path):
    monkeypatch.setattr(cl, "fetch_latest", lambda: (f"v{cl.TESTED_LDM_VERSION}", "https://example.invalid/r"))
    body = tmp_path / "issue.md"
    assert cl.main(["--issue-body", str(body)]) == 0
    assert not body.exists()


def test_newer_release_exits_2_and_writes_the_issue(monkeypatch, tmp_path):
    monkeypatch.setattr(cl, "fetch_latest", lambda: (NEWER, "https://example.invalid/r"))
    body = tmp_path / "issue.md"
    assert cl.main(["--issue-body", str(body)]) == 2
    text = body.read_text(encoding="utf-8")
    assert f"LDM released {NEWER}" in text
    assert "- [ ] Run the version test suite (#78)" in text
    assert f"set `TESTED_LDM_VERSION` to {NEWER.lstrip('v')}" in text
    assert "`MIN_LDM_VERSION`" in text


def test_older_release_counts_as_current(monkeypatch):
    monkeypatch.setattr(cl, "fetch_latest", lambda: ("v1.0.0", ""))
    assert cl.main([]) == 0


def test_unreadable_github_exits_1(monkeypatch):
    def offline():
        raise OSError("offline")

    monkeypatch.setattr(cl, "fetch_latest", offline)
    assert cl.main([]) == 1


def test_tag_without_version_exits_1(monkeypatch):
    monkeypatch.setattr(cl, "fetch_latest", lambda: ("nightly", ""))
    assert cl.main([]) == 1
