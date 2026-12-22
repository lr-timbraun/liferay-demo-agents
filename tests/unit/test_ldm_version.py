"""Unit tests for lib/lda/ldm_version.py: the LDM versions LDA supports (#209)."""

import subprocess

import pytest

from lda import ldm_version as lv
from lda.requirements import MIN_LDM_VERSION, TESTED_LDM_VERSION


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("ldm 2.27.4", (2, 27, 4)),
        ("v2.27.4", (2, 27, 4)),
        ("2.28.0\n", (2, 28, 0)),
        ("ldm 10.0.12", (10, 0, 12)),
        ("v2.27.4-pre.1", None),
        ("ldm unknown", None),
        ("", None),
        (None, None),
    ],
)
def test_parse(text, expected):
    assert lv.parse(text) == expected


def test_the_requirements_parse_and_the_minimum_is_not_above_the_tested_version():
    assert lv.MINIMUM == lv.parse(MIN_LDM_VERSION)
    assert lv.TESTED == lv.parse(TESTED_LDM_VERSION)
    assert lv.MINIMUM <= lv.TESTED


def test_assess_older_than_the_minimum_fails_with_the_update_command():
    state, message = lv.assess((lv.MINIMUM[0], lv.MINIMUM[1], lv.MINIMUM[2] - 1) if lv.MINIMUM[2] else (1, 0, 0))
    assert state == "old"
    assert "ldm upgrade -y" in message


def test_assess_between_minimum_and_tested_is_ok():
    assert lv.assess(lv.MINIMUM)[0] == "ok"
    assert lv.assess(lv.TESTED)[0] == "ok"


def test_assess_newer_than_tested_warns():
    state, message = lv.assess((lv.TESTED[0], lv.TESTED[1] + 1, 0))
    assert state == "newer"
    assert "untested" in message


def test_installed_reads_ldm_version(monkeypatch):
    monkeypatch.setattr(
        lv.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, stdout="ldm 2.27.4\n", stderr="")
    )
    assert lv.installed() == (((2, 27, 4), ""), "")


def test_installed_reads_a_pre_release(monkeypatch):
    """#501: a pre-release LDM was "unknown" for activate, resume and the preflight, while init accepted it."""
    monkeypatch.setattr(
        lv.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, stdout="ldm 2.28.1-pre.2\n", stderr="")
    )
    assert lv.installed() == (((2, 28, 1), "pre.2"), "")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("ldm 2.28.0", ((2, 28, 0), "")),
        ("v2.28.1-pre.2", ((2, 28, 1), "pre.2")),
        ("ldm unknown", None),
        (None, None),
    ],
)
def test_parse_installed(text, expected):
    assert lv.parse_installed(text) == expected


def test_a_pre_release_after_the_minimum_warns_and_one_of_the_minimum_is_too_old():
    state, message = lv.assess((lv.MINIMUM[0], lv.MINIMUM[1], lv.MINIMUM[2] + 1), "pre.2")
    assert state == "pre"
    assert "pre-release" in message
    assert lv.assess(lv.MINIMUM, "pre.3")[0] == "old"


def test_installed_without_ldm(monkeypatch):
    def missing(*args, **kwargs):
        raise FileNotFoundError("ldm")

    monkeypatch.setattr(lv.subprocess, "run", missing)
    version, reason = lv.installed()
    assert version is None
    assert "not on PATH" in reason


def test_installed_with_unreadable_output(monkeypatch):
    monkeypatch.setattr(
        lv.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, stdout="something odd\n", stderr="")
    )
    version, reason = lv.installed()
    assert version is None
    assert "something odd" in reason


def section(minimum, tested):
    return (
        "# Title\n\n## Supported LDM versions\n\n| LDM | Version | Meaning |\n| --- | --- | --- |\n"
        f"| Minimum | {minimum} | oldest |\n| Tested | {tested} | newest |\n\n## Keeping this list current\n"
    )


def test_compatibility_matches():
    assert lv.compatibility_problems(section(MIN_LDM_VERSION, TESTED_LDM_VERSION)) == []


def test_compatibility_names_a_different_version():
    problems = lv.compatibility_problems(section(MIN_LDM_VERSION, "9.9.9"))
    assert len(problems) == 1
    assert "Tested is 9.9.9" in problems[0]


def test_compatibility_without_section_or_row():
    assert lv.compatibility_problems("# Title\n") == ["no '## Supported LDM versions' section"]
    text = f"## Supported LDM versions\n\n| LDM | Version |\n| --- | --- |\n| Tested | {TESTED_LDM_VERSION} |\n"
    assert lv.compatibility_problems(text) == ["'Supported LDM versions' has no 'Minimum' row"]


def test_the_repository_compatibility_file_matches():
    from pathlib import Path

    text = (Path(__file__).resolve().parents[2] / "COMPATIBILITY.md").read_text(encoding="utf-8")
    assert lv.compatibility_problems(text) == []
