"""Unit tests for lib/lda/plan_status.py and the demo-planning skill's set_status.py (#62)."""

import datetime
import pathlib
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))
from lda import plan_status as ps  # noqa: E402

TEMPLATE = ROOT / "skills/demo-planning/templates/IMPLEMENTATION_PLAN.template.md"
SCRIPT = ROOT / "skills/demo-planning/scripts/set_status.py"
NOW = datetime.datetime(2026, 12, 10, 14, 30)

PLAN = """# Technical Implementation Plan: Acme

## Swarm Execution HUD
```
Progress Gauge: [----------------------------------------] 0%
Task Metrics:   0 / 0 Completed | 0 Active | 0 Pending
Active Nodes:   None
Last Event:     Initialization
```

---

## 1. Sub-Agent Task Dependencies DAG

- [ ] **Task 1:** Site
  *   *Spec:* `SPEC-SITE-ACME` (`liferay/specs/sites/acme.md`)
  *   *Assigned Sub-Agent:* `administration-agent`
  *   *Dependencies:* None
  *   *Status:* Planned
- [ ] **Task 2:** Hero fragment
  *   *Spec:* `SPEC-FRAGMENT-HERO` (`liferay/specs/fragments/hero.md`)
  *   *Assigned Sub-Agent:* `fragment-agent`
  *   *Dependencies:* Task 1
  *   *Status:* Planned
- [ ] **Task 3:** Home page
  *   *Spec:* `SPEC-PAGE-HOME` (`liferay/specs/pages/home.md`)
  *   *Assigned Sub-Agent:* `page-assembly-agent`
  *   *Dependencies:* Task 2
  *   *Status:* Planned

---
*Ledger Status: Active.*
"""


def test_template_is_a_valid_plan():
    tasks = ps.parse(TEMPLATE.read_text(encoding="utf-8"))
    assert tasks  # the example's tasks, however many it has (#627)
    assert ps.problems(tasks) == []


def test_parse_reads_ids_specs_and_statuses():
    tasks = ps.parse(PLAN)
    assert [(t["id"], t["spec"], t["status"]) for t in tasks] == [
        ("1", "SPEC-SITE-ACME", "Planned"),
        ("2", "SPEC-FRAGMENT-HERO", "Planned"),
        ("3", "SPEC-PAGE-HOME", "Planned"),
    ]


def test_update_sets_status_ticks_box_and_logs():
    text, changes = ps.update(PLAN, ["2"], "completed", "deployed and verified", now=NOW)
    assert [(t["id"], old) for t, old in changes] == [("2", "Planned")]
    assert "- [x] **Task 2:** Hero fragment" in text
    task = ps.parse(text)[1]
    assert task["status"] == "Completed"
    assert "- 2026-12-10 14:30 Task 2 (SPEC-FRAGMENT-HERO): Planned -> Completed: deployed and verified" in text
    # The log section goes before the template's footer
    assert text.index("## Execution Log") < text.index("*Ledger Status")
    assert "Task Metrics:   1 / 3 Completed | 0 Active | 2 Pending" in text
    assert "Last Event:     Task 2 Completed: deployed and verified" in text


def test_update_by_spec_id_and_several_tasks():
    text, changes = ps.update(PLAN, ["Task 1", "spec-page-home"], "In Progress", now=NOW)
    assert [t["id"] for t, _ in changes] == ["1", "3"]
    assert "Active Nodes:   Task 1, Task 3" in text
    assert "Task Metrics:   0 / 3 Completed | 2 Active | 1 Pending" in text


def test_log_appends_to_existing_section():
    text, _ = ps.update(PLAN, ["1"], "Completed", "one", now=NOW)
    text, _ = ps.update(text, ["2"], "Failed", "two", now=NOW)
    log = text[text.index("## Execution Log") : text.index("*Ledger Status")]
    assert log.count("- 2026-12-10") == 2
    assert log.index("Task 1") < log.index("Task 2")
    assert text.count("## Execution Log") == 1
    assert "(0 Blocked, 1 Failed)" in text


def test_completed_task_reopened_unticks_box():
    text, _ = ps.update(PLAN, ["1"], "Completed", now=NOW)
    text, _ = ps.update(text, ["1"], "Failed", now=NOW)
    assert "- [ ] **Task 1:** Site" in text


@pytest.mark.parametrize(
    ("refs", "status", "expected"),
    [(["9"], "Completed", "unknown task '9'"), (["1"], "Done", "unknown status 'Done'")],
)
def test_bad_task_or_status_raises(refs, status, expected):
    with pytest.raises(ps.PlanError, match=expected):
        ps.update(PLAN, refs, status)


def test_plan_problems():
    broken = PLAN.replace("  *   *Status:* Planned\n- [ ] **Task 2:**", "- [ ] **Task 2:**", 1)
    broken = broken.replace("**Task 3:**", "**Task 2:**")
    found = ps.problems(ps.parse(broken))
    assert any("Task 1 has no '*Status:*' line" in p for p in found)
    assert any("Task 2 appears more than once" in p for p in found)
    assert ps.problems(ps.parse("# Empty plan\n"))


def run(tmp_path, *args):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args], cwd=tmp_path, capture_output=True, text=True, encoding="utf-8"
    )


@pytest.fixture
def workspace(tmp_path):
    plan = tmp_path / "liferay" / "specs" / "IMPLEMENTATION_PLAN.md"
    plan.parent.mkdir(parents=True)
    plan.write_text(PLAN, encoding="utf-8")
    return tmp_path, plan


def test_script_updates_and_prints(workspace):
    root, plan = workspace
    result = run(root, "SPEC-FRAGMENT-HERO", "Completed", "deployed and verified")
    assert result.returncode == 0, result.stderr
    assert "Task 2 (SPEC-FRAGMENT-HERO): Planned -> Completed" in result.stdout
    assert "Progress: 1 / 3 Completed, 2 Planned" in result.stdout
    assert "*Status:* Completed" in plan.read_text(encoding="utf-8")


@pytest.mark.parametrize("args", [("7", "Completed"), ("1", "Finished"), ("1,7", "Completed")])
def test_script_refuses_and_leaves_file_unchanged(workspace, args):
    root, plan = workspace
    result = run(root, *args)
    assert result.returncode != 0
    assert "unchanged" in result.stderr
    assert plan.read_text(encoding="utf-8") == PLAN
    assert list(plan.parent.iterdir()) == [plan]


def test_script_check(workspace):
    root, _ = workspace
    result = run(root, "--check")
    assert result.returncode == 0, result.stderr
    assert "OK, 3 tasks: 0 / 3 Completed, 3 Planned" in result.stdout


def test_status_with_notes_is_read_and_moved_to_the_log():
    plan = PLAN.replace("*Status:* Planned", "*Status:* Completed (deployed and verified, id 4711)", 1)
    plan = plan.replace("  *   *Status:* Planned\n- [ ] **Task 3:**", "  *   *Status:* Stage 1 done\n- [ ] **Task 3:**")
    tasks = ps.parse(plan)
    assert len(ps.problems(tasks)) == 2
    assert ps.counts(tasks)["Completed"] == 1
    text, changes = ps.update(plan, ["1", "2"], "Failed", "broke", now=NOW)
    assert [old for _, old in changes] == ["Completed", "Stage 1 done"]
    assert (
        "Task 1 (SPEC-SITE-ACME): Completed -> Failed: broke (was: Completed (deployed and verified, id 4711))" in text
    )
    assert "Task 2 (SPEC-FRAGMENT-HERO): Stage 1 done -> Failed: broke" in text
    assert ps.problems(ps.parse(text)) == []


def test_status_spelling_is_forgiving():
    assert ps.normalize_status("in_progress") == "In Progress"
    assert ps.current_status("in progress since 10:00") == "In Progress"
    assert ps.current_status("Completedness") is None


def test_spec_shared_by_two_tasks_needs_the_task_number():
    plan = PLAN.replace("SPEC-PAGE-HOME", "SPEC-FRAGMENT-HERO")
    assert ps.problems(ps.parse(plan)) == []
    with pytest.raises(ps.PlanError, match="belongs to tasks 2, 3; give the task number"):
        ps.update(plan, ["SPEC-FRAGMENT-HERO"], "Completed")
    text, _ = ps.update(plan, ["3"], "Completed", now=NOW)
    assert ps.parse(text)[2]["status"] == "Completed"


# Project state in the plan (#188)


def test_template_has_the_default_state():
    state = ps.read_state(TEMPLATE.read_text(encoding="utf-8"))
    assert state["phase"] == ps.DEFAULT_PHASE and state["notes"] == []
    assert state["next"].strip()  # the example's first next action, whatever its wording


def test_set_state_creates_the_section_before_the_hud_and_logs():
    text, entries = ps.set_state(PLAN, "Phase 2 in progress: build", "Build task 2", ["Use the dark logo"], now=NOW)
    assert text.index("## Project State") < text.index("## Swarm Execution HUD")
    assert ps.read_state(text) == {
        "phase": "Phase 2 in progress: build",
        "next": "Build task 2",
        "notes": ["Use the dark logo"],
    }
    assert entries == [
        "- 2026-12-10 14:30 Handoff note added: Use the dark logo",
        "- 2026-12-10 14:30 Phase: Phase 2 in progress: build",
        "- 2026-12-10 14:30 Next action: Build task 2",
    ]
    assert "## Execution Log" in text and entries[0] in text
    assert [(t["id"], t["status"]) for t in ps.parse(text)] == [(t["id"], t["status"]) for t in ps.parse(PLAN)]


def test_set_state_replaces_the_section_and_drops_notes():
    text, _ = ps.set_state(PLAN, "P1", "N1", ["a", "b", "c"], now=NOW)
    text, entries = ps.set_state(text, next_action="N2", drop_notes=[1, 3], now=NOW)
    assert text.count("## Project State") == 1
    assert ps.read_state(text) == {"phase": "P1", "next": "N2", "notes": ["b"]}
    assert entries == [
        "- 2026-12-10 14:30 Handoff note removed: c",
        "- 2026-12-10 14:30 Handoff note removed: a",
        "- 2026-12-10 14:30 Next action: N2",
    ]


def test_set_state_unchanged_values_are_not_logged():
    text, _ = ps.set_state(PLAN, "P1", "N1", now=NOW)
    again, entries = ps.set_state(text, "P1", "N1", now=NOW)
    assert entries == [] and again == text


def test_set_state_unknown_note_raises():
    text, _ = ps.set_state(PLAN, "P1", "N1", ["a"], now=NOW)
    with pytest.raises(ps.PlanError, match="no handoff note 2"):
        ps.set_state(text, drop_notes=[2], now=NOW)


def test_script_task_update_and_state_together(workspace):
    root, plan = workspace
    result = run(root, "1", "Completed", "--phase", "Phase 2 in progress: build", "--next", "Build task 2")
    assert result.returncode == 0, result.stderr
    assert "Task 1 (SPEC-SITE-ACME): Planned -> Completed" in result.stdout
    assert "Next action: Build task 2" in result.stdout
    assert "Progress: 1 / 3 Completed, 2 Planned" in result.stdout
    text = plan.read_text(encoding="utf-8")
    assert ps.read_state(text)["phase"] == "Phase 2 in progress: build"
    assert ps.parse(text)[0]["status"] == "Completed"


def test_script_note_and_drop_note(workspace):
    root, plan = workspace
    assert run(root, "--note", "first", "--note", "second").returncode == 0
    result = run(root, "--drop-note", "1")
    assert result.returncode == 0, result.stderr
    assert "  1. second" in result.stdout
    before = plan.read_text(encoding="utf-8")
    result = run(root, "--drop-note", "5")
    assert result.returncode != 0 and "unchanged" in result.stderr
    assert plan.read_text(encoding="utf-8") == before


def test_script_state_without_section(workspace):
    root, _ = workspace
    result = run(root, "--state")
    assert result.returncode == 0, result.stderr
    assert "Phase: (not recorded)" in result.stdout
    assert "Progress: 0 / 3 Completed, 3 Planned" in result.stdout


def test_script_state_names_the_decisions_brief(workspace):
    root, plan = workspace
    assert "Decisions brief" not in run(root, "--state").stdout
    (plan.parent / "DECISIONS.md").write_text("# Decisions\n", encoding="utf-8")
    result = run(root, "--state")
    assert result.returncode == 0, result.stderr
    assert "Decisions brief: liferay/specs/DECISIONS.md" in result.stdout


def _status(text, task):
    block = text.split(f"**Task {task}:**", 1)[1]
    return block.split("*Status:* ", 1)[1].split("\n", 1)[0]


def test_script_several_changes_in_one_call(workspace):
    root, plan = workspace
    result = run(
        root,
        "--set", "1", "Completed", "deployed and verified",
        "--set", "SPEC-FRAGMENT-HERO", "Failed", "deploy script: key exists",
        "--set", "3", "In Progress",
    )  # fmt: skip
    assert result.returncode == 0, result.stderr
    text = plan.read_text(encoding="utf-8")
    assert (_status(text, 1), _status(text, 2), _status(text, 3)) == ("Completed", "Failed", "In Progress")
    assert "- [x] **Task 1:**" in text and "- [ ] **Task 2:**" in text
    log = text.split("## Execution Log", 1)[1]
    assert "Task 1 (SPEC-SITE-ACME): Planned -> Completed" in log and "deployed and verified" in log
    assert "Task 2 (SPEC-FRAGMENT-HERO): Planned -> Failed" in log and "deploy script: key exists" in log
    assert "Task 3 (SPEC-PAGE-HOME): Planned -> In Progress" in log
    assert "Progress: 1 / 3 Completed, 1 In Progress, 1 Failed" in result.stdout


def test_script_set_with_comma_list_and_positional(workspace):
    root, plan = workspace
    result = run(root, "3", "In Progress", "--set", "1,2", "Completed", "built")
    assert result.returncode == 0, result.stderr
    text = plan.read_text(encoding="utf-8")
    assert (_status(text, 1), _status(text, 2), _status(text, 3)) == ("Completed", "Completed", "In Progress")


@pytest.mark.parametrize(
    "bad",
    [("7", "Completed"), ("2", "Finished"), ("1,9", "Completed")],
)
def test_script_one_invalid_change_changes_nothing(workspace, bad):
    root, plan = workspace
    result = run(root, "--set", "1", "Completed", "ok", "--set", *bad, "--set", "3", "In Progress")
    assert result.returncode != 0
    assert "unchanged" in result.stderr
    assert plan.read_text(encoding="utf-8") == PLAN
    assert list(plan.parent.iterdir()) == [plan]


def test_script_refuses_a_task_changed_twice(workspace):
    root, plan = workspace
    result = run(root, "--set", "1", "Completed", "--set", "Task 1", "Failed")
    assert result.returncode != 0
    assert "changed twice" in result.stderr
    assert plan.read_text(encoding="utf-8") == PLAN


@pytest.mark.parametrize("values", [("1",), ("1", "Completed", "msg", "extra")])
def test_script_set_needs_two_or_three_values(workspace, values):
    root, plan = workspace
    result = run(root, "--set", *values)
    assert result.returncode != 0
    assert "--set takes <task> <status> [message]" in result.stderr
    assert plan.read_text(encoding="utf-8") == PLAN


def test_script_set_and_state_together(workspace):
    root, plan = workspace
    result = run(
        root,
        "--set", "1", "Completed", "--set", "2", "Completed",
        "--phase", "Phase 2 complete: built", "--next", "Start Phase 3: testing",
    )  # fmt: skip
    assert result.returncode == 0, result.stderr
    text = plan.read_text(encoding="utf-8")
    assert "**Phase:** Phase 2 complete: built" in text
    assert (_status(text, 1), _status(text, 2)) == ("Completed", "Completed")
