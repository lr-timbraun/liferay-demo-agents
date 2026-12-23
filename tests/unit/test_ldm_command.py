"""LDA starts LDM the way a terminal finds it, also when PATH holds only an ldm.cmd (#516)."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "lib"))

from lda import ldm, ldm_version  # noqa: E402

WINDOWS = sys.platform == "win32"


@pytest.fixture
def shim_only(tmp_path, monkeypatch):
    """A PATH whose only LDM is a script that prints a version: ldm.cmd on Windows (what LDM 2.28.0's upgrade leaves
    where ldm.exe was), an executable `ldm` elsewhere."""
    monkeypatch.undo()  # conftest's ldm_by_name: resolve for real
    if WINDOWS:
        shim = tmp_path / "ldm.cmd"
        shim.write_text("@echo off\r\necho ldm 2.28.0\r\n", encoding="ascii")
        system = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")
        monkeypatch.setenv("PATH", os.pathsep.join([str(tmp_path), system]))
    else:
        shim = tmp_path / "ldm"
        shim.write_text("#!/bin/sh\necho ldm 2.28.0\n", encoding="ascii")
        shim.chmod(0o755)
        monkeypatch.setenv("PATH", os.pathsep.join([str(tmp_path), "/usr/bin", "/bin"]))
    return shim


def test_the_command_resolves_ldm_like_a_terminal(shim_only):
    resolved = ldm.command("snapshot", "-y")
    assert Path(resolved[0]).resolve() == shim_only.resolve()
    assert resolved[1:] == ["snapshot", "-y"]


def test_the_resolved_command_starts(shim_only):
    result = subprocess.run(ldm.command("--version"), capture_output=True, text=True, timeout=60)
    assert result.returncode == 0
    assert "ldm 2.28.0" in result.stdout


@pytest.mark.skipif(not WINDOWS, reason="Windows only: elsewhere a plain name finds any executable")
def test_a_plain_name_does_not_start_an_ldm_cmd(shim_only):
    """Why the helper exists: Python starts a plain name without PATHEXT, so it never finds ldm.cmd."""
    with pytest.raises(FileNotFoundError):
        subprocess.run(["ldm", "--version"], capture_output=True, text=True, timeout=60)


def test_the_installed_version_is_read_through_an_ldm_cmd(shim_only):
    version, reason = ldm_version.installed()
    assert reason == ""
    assert ldm_version.label(*version) == "2.28.0"


def test_without_ldm_the_plain_name_stays(tmp_path, monkeypatch):
    monkeypatch.undo()
    monkeypatch.setenv("PATH", str(tmp_path))
    assert ldm.command("run", "-y") == ["ldm", "run", "-y"]
    assert ldm_version.installed() == (None, "ldm is not on PATH")


def _audit():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "dry_run_audit", Path(__file__).resolve().parents[1] / "dry_run_audit.py"
    )
    audit = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(audit)
    return audit


@pytest.mark.parametrize(
    ("line", "found"),
    [
        ('subprocess.run(["ldm", "--version"])', True),
        ("run(['ldm', 'stop', '-y'])", True),
        ('command = ["ldm"]', True),
        ('run(ldm.command("stop", "-y"))', False),
        ('print("ldm is not on PATH")', False),
        ('{"ldm": "h1", "liferay": "h1"}', False),
    ],
)
def test_the_audit_finds_bare_ldm_lists(line, found):
    assert bool(_audit().bare_ldm_calls(line)) is found


def test_the_repository_starts_ldm_only_through_the_helper():
    audit = _audit()
    report = audit.Report()
    audit.check_ldm_calls(report)
    assert report.count("ERROR") == 0
