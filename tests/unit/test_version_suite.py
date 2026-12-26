"""The version test suite's logic (tests/versions/suite.py, #78): manifest checks, step order and skipping, the
report, the COMPATIBILITY.md update and the removal of reports of dropped versions."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))
sys.path.insert(0, str(ROOT / "tests" / "versions"))

import suite  # noqa: E402

from lda import liferay_version, requirements  # noqa: E402

Q4 = liferay_version.parse("2026.q4.3")
LTS = liferay_version.parse("2026.q1.16-lts")


def step(step_id, skill="liferay-objects", **extra):
    return {"id": step_id, "skill": skill, "script": "skills/liferay-objects/scripts/deploy_entries.py", **extra}


def fake(codes):
    """An execute() that answers from {(id, '--check' in args): exit code} and records the calls."""
    calls = []

    def execute(item, args):
        calls.append((item["id"], list(args)))
        code = codes.get((item["id"], "--check" in args), 0)
        return (code, codes.get((item["id"], "output"), "")) if isinstance(code, int) else code

    return execute, calls


def run(steps, version=Q4, codes=None, **kwargs):
    execute, calls = fake(codes or {})
    return suite.run_steps(steps, version, execute, log=lambda *_: None, **kwargs), calls


def test_the_manifest_is_valid():
    supported = {suite.quarterly(v) for v in liferay_version.supported()}
    assert suite.manifest_problems(suite.load_manifest(), supported_quarterlies=supported) == []


def test_every_fixture_folder_is_staged():
    staged = {entry["from"] for entry in suite.load_manifest()["stage"]}
    folders = {f"tests/fixtures/{p.name}" for p in (ROOT / "tests" / "fixtures").iterdir() if p.is_dir()}
    assert folders - staged == set()


def test_manifest_problems_find_order_ids_and_paths():
    manifest = {
        "host": "versions.demo",
        "stage": [{"from": "tests/no-such-folder", "to": "x"}],
        "steps": [
            step("a", after=["b"]),
            step("b"),
            step("b"),
            step("c", skill="no-such-skill", script="skills/x/y.py", colour="red"),
        ],
    }
    problems = "\n".join(suite.manifest_problems(manifest))
    assert "tests/no-such-folder" in problems
    assert "'after' names 'b', which is not an earlier step" in problems
    assert "the id is used twice" in problems
    assert "'no-such-skill' is not a skill folder" in problems
    assert "skills/x/y.py does not exist" in problems
    assert "unknown keys ['colour']" in problems


def test_unavailable_is_keyed_by_a_supported_quarterly_release():
    manifest = {"host": "h", "steps": [step("a", unavailable={"2026.q1.16": "x", "2025.Q1": "y"})]}
    problems = "\n".join(suite.manifest_problems(manifest, supported_quarterlies={"2026.Q1", "2026.Q4"}))
    assert "unavailable key '2026.q1.16' must be a quarterly release" in problems
    assert "unavailable key '2025.Q1' is not a supported release any more" in problems


def test_a_deploy_step_runs_check_first_then_the_deploy():
    results, calls = run([step("a", args=["f.json"])])
    assert calls == [("a", ["f.json", "--check"]), ("a", ["f.json"])]
    assert results[0]["status"] == suite.PASS


def test_check_false_runs_only_the_command():
    _, calls = run([step("a", args=["--new", "x"], check=False)])
    assert calls == [("a", ["--new", "x"])]


def test_a_failed_check_fails_without_deploying():
    results, calls = run([step("a")], codes={("a", True): 1, ("a", "output"): "bad field"})
    assert calls == [("a", ["--check"])]
    assert results[0]["status"] == suite.FAIL
    assert "bad field" in results[0]["detail"]


def test_dependents_of_a_failed_step_are_skipped():
    results, calls = run([step("a"), step("b", after=["a"]), step("c")], codes={("a", False): 1})
    assert [r["status"] for r in results] == [suite.FAIL, suite.SKIPPED, suite.PASS]
    assert "needs a (fail)" in results[1]["detail"]
    assert all(call[0] != "b" for call in calls)


def test_unavailable_on_every_patch_of_the_quarterly_release():
    steps = [step("a", unavailable={"2026.Q1": "no design libraries (#506)"}), step("b", after=["a"])]
    results, calls = run(steps, version=LTS)
    assert [r["status"] for r in results] == [suite.UNAVAILABLE, suite.SKIPPED]
    assert results[0]["detail"] == "no design libraries (#506)"
    assert calls == []
    results, _ = run(steps, version=Q4)
    assert [r["status"] for r in results] == [suite.PASS, suite.PASS]


def test_an_expected_failure_counts_as_a_pass_only_with_its_text():
    expect = {"fails_with": "do not exist in the CMS"}
    results, _ = run(
        [step("a", expect=expect)], codes={("a", False): 1, ("a", "output"): "categories x do not exist in the CMS"}
    )
    assert results[0]["status"] == suite.PASS
    results, _ = run([step("a", expect=expect)], codes={("a", False): 1, ("a", "output"): "HTTP 500"})
    assert results[0]["status"] == suite.FAIL


def test_restart_on_exit_2_then_run_again():
    answers = iter([(0, ""), (2, "needs a restart"), (0, "deployed")])
    calls = []

    def execute(item, args):
        calls.append(args)
        return next(answers)

    restarts = []
    results = suite.run_steps(
        [step("ms", restart=True)], Q4, execute, restart=lambda: restarts.append(1) or (True, ""), log=lambda *_: None
    )
    assert results[0]["status"] == suite.PASS
    assert len(restarts) == 1
    assert "after 1 LDM restart" in results[0]["detail"]


def test_exit_2_without_restart_fails():
    results, _ = run([step("ms")], codes={("ms", False): 2})
    assert results[0]["status"] == suite.FAIL


def test_only_runs_the_selected_steps_and_counts_the_others_as_done():
    results, calls = run([step("a"), step("b"), step("c", after=["b"])], only={"a", "c"})
    assert [r["status"] for r in results] == [suite.PASS, suite.SKIPPED, suite.PASS]
    assert results[1]["detail"] == "not selected"
    assert {call[0] for call in calls} == {"a", "c"}


def test_a_scaffold_whose_folder_exists_counts_as_done_without_running():
    steps = [step("new", creates="liferay/x", check=False), step("deploy", after=["new"])]
    results, calls = run(steps, exists=lambda path: path == "liferay/x")
    assert [r["status"] for r in results] == [suite.PASS, suite.PASS]
    assert "liferay/x exists already" in results[0]["detail"]
    assert [call[0] for call in calls] == ["deploy", "deploy"]


def test_a_scaffold_whose_folder_is_missing_runs():
    results, calls = run([step("new", creates="liferay/x", check=False)], exists=lambda path: False)
    assert results[0]["status"] == suite.PASS
    assert calls == [("new", [])]


def test_every_scaffold_step_names_the_folder_it_creates():
    for entry in suite.load_manifest()["steps"]:
        if "--new" in entry.get("args", []):
            assert entry.get("creates"), f"{entry['id']} runs --new without 'creates'"


def test_a_selected_dependency_that_fails_still_skips():
    results, _ = run([step("a"), step("b", after=["a"])], only={"a", "b"}, codes={("a", False): 1})
    assert [r["status"] for r in results] == [suite.FAIL, suite.SKIPPED]


def test_expect_with_a_list_needs_every_text():
    expect = {"fails_with": ["Not ready: 1 problem(s)", "LDA #158"]}
    only_routes = "Not ready: 1 problem(s):\n  - routes (LDM bug, LDA #158)"
    two_problems = "Not ready: 2 problem(s):\n  - routes (LDM bug, LDA #158)\n  - search"
    results, _ = run([step("s", expect=expect)], codes={("s", False): 1, ("s", "output"): only_routes})
    assert results[0]["status"] == suite.PASS
    results, _ = run([step("s", expect=expect)], codes={("s", False): 1, ("s", "output"): two_problems})
    assert results[0]["status"] == suite.FAIL


def test_a_skill_takes_the_worst_status_of_its_steps():
    results = [
        {"id": "a", "skill": "x", "status": suite.PASS},
        {"id": "b", "skill": "x", "status": suite.UNAVAILABLE},
        {"id": "c", "skill": "y", "status": suite.PASS},
        {"id": "d", "skill": "y", "status": suite.FAIL},
    ]
    assert suite.skill_status(results) == {"x": suite.UNAVAILABLE, "y": suite.FAIL}


def test_a_skill_with_skipped_steps_shows_the_steps_that_ran():
    results = [
        {"id": "take", "skill": "workspace-snapshots", "status": suite.PASS},
        {"id": "restore", "skill": "workspace-snapshots", "status": suite.PASS},
        {"id": "page", "skill": "workspace-snapshots", "status": suite.SKIPPED},
        {"id": "menu", "skill": "space-site-management", "status": suite.SKIPPED},
    ]
    assert suite.skill_status(results) == {"workspace-snapshots": suite.PASS, "space-site-management": suite.SKIPPED}
    assert suite.skill_cell(results, "workspace-snapshots", "2026-12-20") == "Pass (2 of 3 steps, 2026-12-20)"
    assert suite.skill_cell(results, "space-site-management", "2026-12-20") == "Skipped (2026-12-20)"


RESULTS = [
    {"id": "site", "skill": "space-site-management", "status": suite.PASS, "detail": ""},
    {"id": "object", "skill": "liferay-objects", "status": suite.FAIL, "detail": "exit 1:\nHTTP 400 | bad"},
]


def test_the_report_names_versions_and_failures():
    setup = [{"id": "ldm-init", "skill": "workspace", "status": suite.PASS, "detail": ""}]
    report = suite.render_report(Q4, "2.28.0", "2026-12-20", setup, RESULTS, "versions.demo")
    assert "# Version test suite: 2026.Q4.3" in report
    assert "- LDM: 2.28.0" in report
    assert "| `liferay-objects` | Fail |" in report
    assert "| object | `liferay-objects` | Fail | exit 1: |" in report
    assert "### object" in report and "HTTP 400 | bad" in report


def without_results(text):
    """COMPATIBILITY.md with every skill cell reset to "Not run yet": the repository's copy holds whatever the last
    committed run wrote (#585)."""
    return re.sub(r"(?:Pass|Fail|Not available) \(\d{4}-\d\d-\d\d\)", "Not run yet", text)


def test_compatibility_gets_the_versions_cells_only():
    text = without_results((ROOT / "COMPATIBILITY.md").read_text(encoding="utf-8"))
    # The repository's table: its columns are the supported versions, whichever patch is current (#616).
    latest = liferay_version.parse(requirements.SUPPORTED_VERSIONS[0]["tag"])
    updated = suite.update_compatibility(text, latest, "2026-12-20", "2.28.0", RESULTS)
    lines = updated.splitlines()
    objects = next(line for line in lines if line.startswith("| `liferay-objects`"))
    assert objects.split("|")[2].strip() == "Fail (2026-12-20)"
    assert objects.split("|")[3].strip() == "Not run yet"
    sites = next(line for line in lines if line.startswith("| `space-site-management`"))
    assert sites.split("|")[2].strip() == "Pass (2026-12-20)"
    assert "2026-12-20 (LDM 2.28.0)" not in updated
    row = next(line for line in lines if line.startswith(f"| {latest.label} |"))
    assert row.split("|")[4].strip() == "2026-12-20, LDM 2.28.0: 1 pass, 1 fail"
    untouched = next(line for line in lines if line.startswith("| `workspace-snapshots`"))
    assert untouched == next(line for line in text.splitlines() if line.startswith("| `workspace-snapshots`"))
    assert "|  |" not in updated  # empty cells keep the table's "| |"
    # still what the audit accepts
    skills = {p.parent.parent.name for p in (ROOT / "skills").glob("*/scripts/*.py")} - liferay_version.LOCAL_SKILLS
    assert liferay_version.results_problems(updated, skills) == []
    assert liferay_version.compatibility_problems(updated) == []


def test_reports_of_dropped_versions_are_stale(tmp_path):
    for name in ("2026.q4.3.md", "2026.q3.10.md", "2026.q1.15-lts.md", "README.md"):
        (tmp_path / name).write_text("x", encoding="utf-8")
    stale = [p.name for p in suite.stale_reports([Q4, LTS], tmp_path)]
    assert stale == ["2026.q1.15-lts.md", "2026.q3.10.md"]


def test_run_placeholder_names_a_new_snapshot_per_run():
    execute, calls = fake({})
    suite.run_steps(
        [step("s", args=["take", "--name", "suite_{run}"], check=False)],
        Q4,
        execute,
        log=lambda *_: None,
        run_id="20261220_1900",
    )
    assert calls == [("s", ["take", "--name", "suite_20261220_1900"])]


def test_expect_texts_take_the_run_id():
    expect = {"fails_with": ["The snapshot s_{run} is complete"]}
    execute, _ = fake({("s", False): 1, ("s", "output"): "The snapshot s_7 is complete: keep it"})
    results = suite.run_steps([step("s", expect=expect, check=False)], Q4, execute, log=lambda *_: None, run_id="7")
    assert results[0]["status"] == suite.PASS
    results = suite.run_steps([step("s", expect=expect, check=False)], Q4, execute, log=lambda *_: None, run_id="8")
    assert results[0]["status"] == suite.FAIL


def test_a_second_run_in_the_same_workspace_is_refused(tmp_path, monkeypatch):
    import run

    monkeypatch.setattr(run, "LOGS", tmp_path)
    lock = run.acquire_lock(tmp_path / "versions")
    assert lock is not None
    assert run.acquire_lock(tmp_path / "versions") is None
    lock.unlink()
    assert run.acquire_lock(tmp_path / "versions") is not None


def test_a_full_run_is_recorded_in_suite_runs():
    text = (ROOT / "COMPATIBILITY.md").read_text(encoding="utf-8")
    setup = [{"id": "ldm-init", "skill": "workspace", "status": suite.PASS, "detail": ""}]
    passed = [{"id": "a", "skill": "x", "status": suite.PASS}, {"id": "b", "skill": "x", "status": suite.UNAVAILABLE}]
    lts = next(v for v in liferay_version.supported() if v.lts)  # the file's row, whatever the LTS is now (#627)
    updated = suite.record_run(text, lts, "2026-12-20", "1.0.0-dev.570", "0123456789abcdef", setup, passed)
    row = next(line for line in updated.splitlines() if line.startswith(f"| {lts.label} | Scripts |"))
    assert row == f"| {lts.label} | Scripts | 2026-12-20 | 1.0.0-dev.570 (`0123456789ab`) | Pass |"
    assert next(line for line in updated.splitlines() if line.startswith(f"| {lts.label} | Agents |")) == next(
        line for line in text.splitlines() if line.startswith(f"| {lts.label} | Agents |")
    )


def test_a_failed_step_or_setup_makes_the_run_fail():
    setup_ok = [{"id": "ldm-init", "skill": "workspace", "status": suite.PASS}]
    setup_failed = [{"id": "ldm-init", "skill": "workspace", "status": suite.FAIL}]
    one_failed = [{"id": "a", "skill": "x", "status": suite.PASS}, {"id": "b", "skill": "x", "status": suite.FAIL}]
    assert suite.run_result(setup_ok, one_failed) == "Fail"
    assert suite.run_result(setup_failed, []) == "Fail"
    assert suite.run_result(setup_ok, [{"id": "a", "skill": "x", "status": suite.SKIPPED}]) == "Pass"
