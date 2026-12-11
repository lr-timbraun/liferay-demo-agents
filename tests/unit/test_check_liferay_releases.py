"""Unit tests for scripts/check-liferay-releases.py, the weekly check for new Liferay releases (#80)."""

import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("check_releases", ROOT / "scripts" / "check-liferay-releases.py")
cr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cr)

CURRENT = [
    {"version": "2026.Q4.3", "tag": "2026.q4.3", "why": "Latest quarterly release"},
    {"version": "2026.Q3.10", "tag": "2026.q3.10", "why": "Previous quarterly release"},
    {"version": "2026.Q1.15 LTS", "tag": "2026.q1.15-lts", "why": "Latest LTS release"},
]
WANTED = [
    {"version": "2026.Q4.4", "tag": "2026.q4.4", "why": "Latest quarterly release"},
    {"version": "2026.Q3.10", "tag": "2026.q3.10", "why": "Previous quarterly release"},
    {"version": "2026.Q1.15 LTS", "tag": "2026.q1.15-lts", "why": "Latest LTS release"},
]


def test_issue_body_names_new_and_dropped_versions_and_the_checklist():
    body = cr.issue_body(CURRENT, WANTED, "2026-12-14")
    assert "checked 2026-12-14" in body
    assert "New:\n- 2026.Q4.4\n" in body
    assert "Drop out:\n- 2026.Q4.3\n" in body
    assert "- [ ] Update `SUPPORTED_VERSIONS`" in body
    assert "- [ ] Run the version test suite (#78)" in body
    assert "`liferay/dxp:2026.q4.4`" in body


def test_issue_body_without_dropped_versions():
    body = cr.issue_body(CURRENT[:2], CURRENT, "2026-12-14")
    assert "New:\n- 2026.Q1.15 LTS\n" in body
    assert "Drop out:" not in body
