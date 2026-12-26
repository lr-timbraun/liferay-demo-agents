"""Unit tests for scripts/check.py (#490): every step runs, a failure is named even when a later step passes, and
the verdict and exit code follow the failures."""

import importlib.util
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("check", ROOT / "scripts/check.py")
check = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(check)


def step(name, code, text):
    return (name, [sys.executable, "-c", f"print({text!r}); raise SystemExit({code})"], False)


def test_a_failure_is_named_although_a_later_step_passes():
    lines = []
    failed = check.run([step("audit", 1, "SUMMARY: 2 error(s), 0 warning(s)"), step("lint", 0, "All checks passed!")],
                       out=lines.append)  # fmt: skip
    assert failed == ["audit"]
    assert lines[0] == "FAILED  audit (exit code 1): SUMMARY: 2 error(s), 0 warning(s)"
    assert "        | SUMMARY: 2 error(s), 0 warning(s)" in lines
    assert lines[-1] == "ok      lint: All checks passed!"


def test_every_failed_step_is_listed():
    failed = check.run([step("a", 1, "x"), step("b", 0, "OK"), step("c", 3, "y")], out=lambda _: None)
    assert failed == ["a", "c"]


def test_a_command_that_cannot_start_fails_its_step():
    failed = check.run([("missing", ["no-such-program-490"], False)], out=lambda _: None)
    assert failed == ["missing"]


def test_summary_picks_the_steps_own_result_line():
    assert check.summary("LDA 1.0\n....\n12 passed in 0.3s\n") == "12 passed in 0.3s"
    assert check.summary("=== x\nSUMMARY: 0 error(s), 0 warning(s)\n") == "SUMMARY: 0 error(s), 0 warning(s)"


def test_fast_leaves_out_only_the_unit_tests():
    full = [name for name, *_ in check.steps()]
    assert "unit tests" in full and "audit" in full
    assert [name for name, *_ in check.steps(fast=True)] == [name for name in full if name != "unit tests"]


def test_main_exits_non_zero_and_names_the_failures(monkeypatch, capsys):
    monkeypatch.setattr(check, "steps", lambda fast=False: [step("audit", 1, "bad"), step("lint", 0, "OK")])
    monkeypatch.setattr(sys, "argv", ["check.py"])
    with pytest.raises(SystemExit) as stop:
        check.main()
    assert stop.value.code == 1
    assert capsys.readouterr().out.rstrip().endswith("CHECKS FAILED: audit")


def test_steps_run_without_gits_hook_environment(monkeypatch):
    """Under the pre-push hook GIT_DIR points at the repository being pushed; no step may inherit it (#490)."""
    monkeypatch.setenv("GIT_DIR", "/repository/being/pushed/.git")
    monkeypatch.setenv("GIT_INDEX_FILE", "/repository/being/pushed/.git/index")
    lines = []
    probe = "import os; print(sorted(n for n in os.environ if n.startswith('GIT_')))"
    check.run([("env", [sys.executable, "-c", probe], False)], out=lines.append)
    assert lines == ["ok      env: []"]
