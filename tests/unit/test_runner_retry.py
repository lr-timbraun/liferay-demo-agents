"""Unit tests for .github/scripts/runner_retry.py: rerun an Audit run only when GitHub found no runner (#611).

The jobs and annotations have the shape of the REST API's answers for Audit run 51081862561 (attempt 1), where
unit-tests (macos-latest) was cancelled after 15 minutes in the queue.
"""

import importlib.util
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("runner_retry", ROOT / ".github/scripts/runner_retry.py")
rr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rr)

MACOS = 157728793859
NOT_ACQUIRED = [
    {
        "annotation_level": "failure",
        "message": "The job was not acquired by Runner of type hosted even after multiple attempts",
    },
    {
        "annotation_level": "notice",
        "message": "Due to capacity constraints, jobs targeting macOS arm64 runners may experience longer queue times.",
    },
]
USER_CANCEL = [{"annotation_level": "failure", "message": "The run was canceled by @someone."}]
STEPS = [
    {"name": "Set up job", "status": "completed", "conclusion": "success", "started_at": "2026-12-22T14:26:02Z"},
    {"name": "Run unit tests", "status": "completed", "conclusion": "success", "started_at": "2026-12-22T14:26:30Z"},
]


def job(name, conclusion="success", runner="GitHub Actions 1000002911", steps=STEPS, job_id=None):
    return {
        "id": job_id or hash(name),
        "name": name,
        "status": "completed",
        "conclusion": conclusion,
        "runner_name": runner,
        "started_at": "2026-12-22T14:25:55Z",  # set even for a job no runner took
        "steps": steps,
    }


def lost_macos():
    return job("unit-tests (macos-latest)", "cancelled", runner="", steps=[], job_id=MACOS)


OTHERS = {
    "audit": "audit",
    "lint": "lint",
    "ubuntu": "unit-tests (ubuntu-latest)",
    "windows": "unit-tests (windows-latest)",
}


def others(**conclusions):
    """The run's other jobs, successful unless conclusions says otherwise (key: audit, lint, ubuntu, windows)."""
    return [job(name, conclusions.get(key, "success")) for key, name in OTHERS.items()]


def decide(jobs, annotations=None, attempt=1, run=None):
    run = run or {"status": "completed", "run_attempt": attempt}
    return rr.decide(run, attempt, jobs, {MACOS: NOT_ACQUIRED} if annotations is None else annotations)


def test_runner_not_acquired_is_rerun():
    rerun, reason = decide([*others(), lost_macos()])
    assert rerun, reason
    assert "unit-tests (macos-latest)" in reason


def test_cancel_by_a_user_is_not_rerun():
    # A queued job a user cancels has no runner and no step either; only the annotation differs.
    rerun, reason = decide([*others(), lost_macos()], annotations={MACOS: USER_CANCEL})
    assert not rerun
    assert "no job lost its runner" in reason


def test_cancel_without_annotations_is_not_rerun():
    assert not decide([*others(), lost_macos()], annotations={})[0]


def test_cancel_after_a_step_started_is_not_rerun():
    started = job("unit-tests (macos-latest)", "cancelled", runner="", steps=STEPS[:1], job_id=MACOS)
    assert not decide([*others(), started])[0]


def test_failing_test_is_not_rerun():
    failed = job("unit-tests (macos-latest)", "failure", job_id=MACOS)
    rerun, reason = decide([*others(), failed])
    assert not rerun
    assert "no job lost its runner" in reason


def test_lost_runner_next_to_a_real_failure_is_not_rerun():
    rerun, reason = decide([*others(ubuntu="failure"), lost_macos()])
    assert not rerun
    assert "unit-tests (ubuntu-latest) did not succeed" in reason


def test_all_green_needs_nothing():
    assert decide([*others(), job("unit-tests (macos-latest)")]) == (False, "every job passed")


def test_skipped_jobs_count_as_fine():
    assert decide([*others(lint="skipped"), lost_macos()])[0]


@pytest.mark.parametrize(("attempt", "rerun"), [(1, True), (2, True), (3, True), (4, False), (5, False)])
def test_at_most_three_automatic_reruns(attempt, rerun):
    result, reason = decide([*others(), lost_macos()], attempt=attempt)
    assert result is rerun
    if not rerun:
        assert "rerun it by hand" in reason


@pytest.mark.parametrize(
    "run", [{"status": "completed", "run_attempt": 2}, {"status": "in_progress", "run_attempt": 1}]
)
def test_attempt_that_is_no_longer_current_is_left_alone(run):
    rerun, reason = decide([*others(), lost_macos()], run=run)
    assert not rerun
    assert "no longer current" in reason


def test_main_writes_the_output(monkeypatch, tmp_path, capsys):
    out = tmp_path / "out"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    run = {"status": "completed", "run_attempt": 1}
    monkeypatch.setattr(
        rr, "fetch", lambda repo, run_id, attempt: (run, [*others(), lost_macos()], {MACOS: NOT_ACQUIRED})
    )
    assert rr.main(["--run", "51081862561", "--attempt", "1", "--repo", "owner/name"]) == 0
    assert out.read_text(encoding="utf-8") == "rerun=true\n"
    assert "Run 51081862561 attempt 1: rerun:" in capsys.readouterr().out
