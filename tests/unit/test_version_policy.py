"""The audit's version policy for pull requests into develop: planning the next release (#617)."""

import importlib.util
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("dry_run_audit", ROOT / "tests" / "dry_run_audit.py")
audit = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(audit)


@pytest.mark.parametrize(
    ("before", "now", "released", "ok"),
    [
        ("1.1.0-dev.642", "1.0.1-dev", "1.0.0", True),  # a patch release of develop's fixes after v1.0.0
        ("1.1.0-dev.642", "2.0.0-dev", "1.0.0", True),  # a major release
        ("1.0.1-dev.650", "1.1.0-dev", "1.0.0", True),  # back to the next minor
        ("1.1.0-dev.642", "1.0.0-dev", "1.0.0", False),  # not above the latest release
        ("1.1.0-dev.642", "0.9.0-dev", "1.0.0", False),
        ("1.1.0-dev.642", "1.0.1", "1.0.0", False),  # a release version, only on the way into master
        ("1.1.0-dev.642", "1.0.1-dev.5", "1.0.0", False),  # the number is the Action's
        ("1.1.0-dev.642", "1.0.1-dev", None, False),  # without master's version: only above develop's plan
        ("1.1.0-dev.642", "2.0.0-dev", None, True),
    ],
)
def test_planned_release(before, now, released, ok):
    assert audit.planned_release_ok(before, now, released) is ok
