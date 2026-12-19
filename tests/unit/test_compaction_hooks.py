"""Unit tests for the phase-aware compaction hooks (lib/lda/compaction.py, hooks/compaction.py, #404)."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from lda import compaction

ROOT = Path(__file__).resolve().parents[2]
HOOK = ROOT / "hooks" / "compaction.py"

PLAN = """# Implementation Plan

## Project State

**Phase:** {phase}
**Next action:** Continue Phase 2: tasks 2-3 are open

**Handoff Notes:**
- The User wants the hero in German first

---

## Swarm Execution HUD
```text
```

## Tasks

- [x] **Task 1:** Site and Spaces
  * *Spec:* `SPEC-SITE-ACME`
  * *Status:* Completed
- [ ] **Task 2:** Hero fragment
  * *Spec:* `SPEC-FRAGMENT-HERO`
  * *Status:* In Progress
- [ ] **Task 3:** Claim object
  * *Spec:* `SPEC-OBJECT-CLAIM`
  * *Status:* Failed
- [ ] **Task 4:** Home page
  * *Spec:* `SPEC-PAGE-HOME`
  * *Status:* Planned
"""


def workspace(tmp_path, phase=None, plan=True, demo_state=None):
    specs = tmp_path / "liferay" / "specs"
    specs.mkdir(parents=True)
    (tmp_path / "ORCHESTRATOR.md").write_text("# Orchestrator\n", encoding="utf-8")
    if plan:
        text = PLAN.format(phase=phase or "")
        if phase is None:
            text = text.replace("**Phase:** \n", "")
        (specs / "IMPLEMENTATION_PLAN.md").write_text(text, encoding="utf-8")
    if demo_state is not None:
        (specs / "DEMO_PLAN.md").write_text(
            f"# Demo\n\n## Planning State\n\n**Phase:** {demo_state}\n**Next action:** x\n\n## 1. Scene\n",
            encoding="utf-8",
        )
    return tmp_path


@pytest.mark.parametrize(
    "text,has_plan,expected",
    [
        ("Phase 1 in progress: planning", False, "planning"),
        ("Phase 1 in progress: storyboard drafted, awaiting the User's review", False, "planning"),
        ("Phase 1 in progress: writing specs", True, "specs"),
        ("Phase 1 complete: 34 specs written", True, "build"),
        ("Phase 2 in progress: build", True, "build"),
        ("phase 2 complete: built", True, "testing"),
        ("Phase 3 in progress: run 2", True, "testing"),
        ("Phase 3 complete: tested", True, "done"),
        ("something else", True, None),
        ("", True, None),
    ],
)
def test_phase_from_text(text, has_plan, expected):
    assert compaction.phase_from_text(text, has_plan) == expected


def test_phase_from_the_plan(tmp_path):
    assert compaction.phase(workspace(tmp_path, "Phase 2 in progress: build")) == "build"


def test_phase_falls_back_to_the_tasks(tmp_path):
    # No phase recorded, but tasks have started: the build is running
    assert compaction.phase(workspace(tmp_path, None)) == "build"


def test_phase_without_started_tasks_is_specs(tmp_path):
    root = workspace(tmp_path, None)
    plan = root / "liferay/specs/IMPLEMENTATION_PLAN.md"
    text = plan.read_text(encoding="utf-8")
    for status in ("Completed", "In Progress", "Failed"):
        text = text.replace(f"*Status:* {status}", "*Status:* Planned")
    plan.write_text(text, encoding="utf-8")
    assert compaction.phase(root) == "specs"


def test_phase_from_the_planning_state(tmp_path):
    root = workspace(tmp_path, plan=False, demo_state="Phase 1 in progress: storyboard drafted")
    assert compaction.phase(root) == "planning"


def test_phase_without_any_file_is_planning(tmp_path):
    assert compaction.phase(workspace(tmp_path, plan=False)) == "planning"


@pytest.mark.parametrize(
    "phase,expected",
    [
        ("Phase 1 in progress: planning", "research"),
        ("Phase 1 in progress: specs", "which specs are written"),
        ("Phase 2 in progress: build", "agent ID of the sub-agent working on each one"),
        ("Phase 3 in progress: testing", "snapshot name"),
        ("Phase 3 complete: tested", "passing run's snapshot name"),
    ],
)
def test_instructions_per_phase(tmp_path, phase, expected):
    text = compaction.instructions(workspace(tmp_path, phase, plan="Phase 1 in progress: planning" != phase))
    assert expected in text
    assert "agent ID" in text  # every phase keeps the running sub-agents
    assert "decision" in text


def test_sub_agents_get_builder_instructions(tmp_path):
    text = compaction.instructions(workspace(tmp_path, "Phase 2 in progress: build"), agent_type="fragment-agent")
    assert text == compaction.BUILDER
    assert "spec path" in text


def test_nothing_outside_a_workspace(tmp_path):
    assert compaction.instructions(tmp_path) == ""
    assert compaction.session_context(tmp_path) == ""


def test_session_context_holds_the_facts(tmp_path):
    root = workspace(tmp_path, "Phase 2 in progress: build")
    (root / "liferay/specs/DECISIONS.md").write_text("# Decisions\n", encoding="utf-8")
    text = compaction.session_context(root)
    assert "Phase: Phase 2 in progress: build" in text
    assert "Next action: Continue Phase 2: tasks 2-3 are open" in text
    assert "1. The User wants the hero in German first" in text
    assert "Progress: 1 / 4 Completed, 1 Planned, 1 In Progress, 1 Failed" in text
    assert "Task 2 (SPEC-FRAGMENT-HERO): In Progress" in text
    assert "Task 3 (SPEC-OBJECT-CLAIM): Failed" in text
    assert "Task 4" not in text and "Task 1 " not in text
    assert "liferay/specs/DECISIONS.md" in text
    assert '"Phase 2: Implementation"' in text


def test_session_context_in_testing_names_the_newest_run(tmp_path):
    root = workspace(tmp_path, "Phase 3 in progress: testing")
    for name in ("20261201_100000", "20261202_090000"):
        (root / "tests/receipts" / name).mkdir(parents=True)
        (root / "tests" / f"TEST_REPORT_{name}.md").write_text("x", encoding="utf-8")
    text = compaction.session_context(root)
    assert "tests/receipts/20261202_090000/" in text
    assert "tests/TEST_REPORT_20261202_090000.md" in text


def test_session_context_before_the_plan(tmp_path):
    root = workspace(tmp_path, plan=False, demo_state="Phase 1 in progress: storyboard drafted")
    text = compaction.session_context(root)
    assert "No liferay/specs/IMPLEMENTATION_PLAN.md yet" in text
    assert "liferay/specs/DEMO_PLAN.md" in text


def test_sub_agents_get_no_session_context(tmp_path):
    assert compaction.session_context(workspace(tmp_path, "Phase 2 in progress: build"), agent_type="x") == ""


def run_hook(event, data, project_dir=None):
    environment = {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}
    if project_dir:
        environment["CLAUDE_PROJECT_DIR"] = str(project_dir)
    return subprocess.run(
        [sys.executable, str(HOOK), event], input=json.dumps(data), capture_output=True, text=True, env=environment
    )


def test_hook_pre_compact_prints_instructions(tmp_path):
    root = workspace(tmp_path, "Phase 2 in progress: build")
    result = run_hook("pre-compact", {"cwd": str(root), "trigger": "auto"})
    assert result.returncode == 0
    assert "Phase 2, the build" in result.stdout


def test_hook_session_start_prints_additional_context(tmp_path):
    root = workspace(tmp_path, "Phase 2 in progress: build")
    result = run_hook("session-start", {"cwd": str(root / "liferay"), "source": "compact"}, project_dir=root)
    assert result.returncode == 0
    output = json.loads(result.stdout)["hookSpecificOutput"]
    assert output["hookEventName"] == "SessionStart"
    assert "Task 2 (SPEC-FRAGMENT-HERO)" in output["additionalContext"]


def test_hook_for_a_sub_agent(tmp_path):
    root = workspace(tmp_path, "Phase 2 in progress: build")
    data = {"cwd": str(root), "agent_type": "object-agent", "agent_id": "a1"}
    assert run_hook("session-start", data).stdout == ""
    assert "spec path" in run_hook("pre-compact", data).stdout


def test_hook_is_silent_outside_a_workspace_and_on_bad_input(tmp_path):
    assert run_hook("pre-compact", {"cwd": str(tmp_path)}).stdout == ""
    result = subprocess.run(
        [sys.executable, str(HOOK), "pre-compact"], input="{not json", capture_output=True, text=True
    )
    assert result.returncode == 0 and result.stdout == ""


# --- phase transitions and the version stamp (#405) ---------------------------------------------------------------


@pytest.mark.parametrize(
    "phase,expected",
    [
        ("Phase 1 complete: 12 specs written", "the preflight (scripts/preflight.py"),
        ("Phase 2 complete: built", "draft_tests.py --check"),
    ],
)
def test_entry_steps_when_a_transition_is_pending(tmp_path, phase, expected):
    text = compaction.session_context(workspace(tmp_path, phase))
    assert "run its entry steps first" in text
    assert expected in text
    assert "confirm the next action with the User" in text


@pytest.mark.parametrize(
    "phase", ["Phase 1 in progress: writing specs", "Phase 2 in progress: build", "Phase 3 complete: tested"]
)
def test_no_entry_steps_during_a_phase(tmp_path, phase):
    assert "entry steps" not in compaction.session_context(workspace(tmp_path, phase))


def test_specs_phase_points_to_the_spec_step(tmp_path):
    text = compaction.session_context(workspace(tmp_path, "Phase 1 in progress: writing specs"))
    assert "(step 5, the specs)" in text


def test_version_stamp_is_written_once(tmp_path):
    assert compaction.write_version_stamp("1.2.3", tmp_path) is True
    assert (tmp_path / ".lda-version").read_text(encoding="utf-8") == "1.2.3\n"
    assert compaction.write_version_stamp("1.2.3", tmp_path) is False
    assert compaction.write_version_stamp("1.2.4", tmp_path) is True


def test_version_note(tmp_path):
    root = workspace(tmp_path, "Phase 2 in progress: build")
    assert "an older LDA version" in compaction.version_note(root, "1.2.3")
    compaction.write_version_stamp("1.2.3", root)
    assert compaction.version_note(root, "1.2.3") == ""
    note = compaction.version_note(root, "1.3.0")
    assert "1.3.0" in note and "LDA 1.2.3" in note and "/lda:resume" in note
    assert compaction.version_note(root, "1.3.0", agent_type="object-agent") == ""
    assert compaction.version_note(root, "unknown") == ""


def test_version_note_outside_a_workspace(tmp_path):
    assert compaction.version_note(tmp_path, "1.2.3") == ""


def test_hook_session_open(tmp_path):
    root = workspace(tmp_path, "Phase 2 in progress: build")
    (root / ".lda-version").write_text("0.0.1\n", encoding="utf-8")
    result = run_hook("session-open", {"cwd": str(root), "source": "startup"}, project_dir=root)
    assert result.returncode == 0
    assert "LDA 0.0.1" in json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]


def test_extension_root_note(tmp_path):
    from lda import compaction as c

    (tmp_path / "ORCHESTRATOR.md").write_text("# O\n", encoding="utf-8")
    assert c.extension_root_note(tmp_path, "C:/plugins/lda") == (
        "<extension_root> in ORCHESTRATOR.md, the LDA plugin's folder, is C:/plugins/lda."
    )
    assert c.extension_root_note(tmp_path, "C:/plugins/lda", agent_type="lda:fragment-agent") == ""
    assert c.extension_root_note(tmp_path / "elsewhere", "C:/plugins/lda") == ""
