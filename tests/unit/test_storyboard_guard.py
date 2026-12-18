"""Unit tests for the storyboard test guard (lib/lda/storyboard_guard.py, hooks/storyboard_guard.py, #409)."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from lda import storyboard_guard

ROOT = Path(__file__).resolve().parents[2]
HOOK = ROOT / "hooks" / "storyboard_guard.py"

TESTING_PLAN = "# Plan\n\n## Project State\n\n**Phase:** Phase 3 in progress: testing\n**Next action:** Run the tests\n"
PLANNING_PLAN = "# Plan\n\n## Project State\n\n**Phase:** Phase 1 in progress: writing specs\n**Next action:** Specs\n"


def workspace_at(tmp_path, plan):
    (tmp_path / "ORCHESTRATOR.md").write_text("# Orchestrator\n", encoding="utf-8")
    specs = tmp_path / "liferay" / "specs"
    specs.mkdir(parents=True)
    (specs / "IMPLEMENTATION_PLAN.md").write_text(plan, encoding="utf-8")
    return tmp_path


@pytest.fixture
def workspace(tmp_path):
    return workspace_at(tmp_path, TESTING_PLAN)


def agent(prompt, subagent_type="general-purpose", description=""):
    data = {"tool_name": "Agent", "tool_input": {"prompt": prompt, "description": description}}
    if subagent_type is not None:
        data["tool_input"]["subagent_type"] = subagent_type
    return data


BLOCKED = [
    "Run the full storyboard test against https://test.demo and report every failing step.",
    "Click through the storyboard in liferay/specs/DEMO_PLAN.md as the presenter and take screenshots.",
    "Test scene 3 of the demo: log in as Ann and submit a claim.",
    "Verify the demo flow end to end in a headless browser.",
    "Write a Playwright script that logs in and checks the dashboard.",
    "Use Playwright to automate the claim submission and screenshot each step.",
    "Complete liferay/tests/scene-02.json so that every step runs.",
    "Run python skills/browser-use/scripts/run_tests.py and summarize the failures.",
    "Storyboard test run 2: replay all scenes and collect the receipts.",
]

ALLOWED = [
    "Research the prospect's website https://example.com and summarize their products, tone and colors.",
    "Read https://docs.liferay.com/some/page and tell me how fragment configuration works.",
    "Use the browser-use skill's read_page.py to read the prospect's careers page and list the job families.",
    "Find three competitor portals and describe their navigation.",
    "Summarize the decisions in liferay/specs/DECISIONS.md for the handoff.",
]


@pytest.mark.parametrize("prompt", BLOCKED)
@pytest.mark.parametrize("subagent_type", ["general-purpose", None, "fork", "claude", "Explore"])
def test_storyboard_tests_by_other_agents_are_denied(workspace, prompt, subagent_type):
    reason = storyboard_guard.denial(agent(prompt, subagent_type), workspace)
    assert reason and "lda:test-agent" in reason and "SCENE <N>" in reason and "run_tests.py" in reason


@pytest.mark.parametrize("prompt", ALLOWED)
def test_research_and_other_delegations_pass(workspace, prompt):
    assert storyboard_guard.denial(agent(prompt), workspace) is None


@pytest.mark.parametrize("subagent_type", ["lda:test-agent", "lda:fragment-agent", "test-agent"])
def test_lda_agents_are_never_denied(workspace, subagent_type):
    data = agent(
        "SCENE 2\nScene file: liferay/tests/scene-02.json\nStoryboard: liferay/specs/DEMO_PLAN.md", subagent_type
    )
    assert storyboard_guard.denial(data, workspace) is None


def test_the_description_counts_too(workspace):
    assert storyboard_guard.denial(agent("Go.", description="Run storyboard test"), workspace)


def test_while_planning_only_scene_files_and_browser_code_count(tmp_path):
    root = workspace_at(tmp_path, PLANNING_PLAN)
    research = "Research the prospect so we can run a strong storyboard: what scenes would impress their CIO?"
    assert storyboard_guard.denial(agent(research), root) is None
    assert storyboard_guard.denial(agent("Write a Playwright script for the login."), root)


def test_nothing_outside_a_workspace_or_for_other_tools(tmp_path, workspace):
    assert storyboard_guard.denial(agent(BLOCKED[0]), tmp_path / "elsewhere") is None
    assert storyboard_guard.denial({"tool_name": "Bash", "tool_input": {"command": BLOCKED[0]}}, workspace) is None


def run_hook(workspace, data, stdin=None):
    return subprocess.run(
        [sys.executable, str(HOOK)],
        input=stdin if stdin is not None else json.dumps(data),
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, "CLAUDE_PROJECT_DIR": str(workspace)},
        timeout=60,
    )


def test_hook_denies_with_the_reason(workspace):
    result = run_hook(workspace, agent(BLOCKED[0]))
    assert result.returncode == 0, result.stderr
    output = json.loads(result.stdout)["hookSpecificOutput"]
    assert output["hookEventName"] == "PreToolUse" and output["permissionDecision"] == "deny"
    assert "lda:test-agent" in output["permissionDecisionReason"]


def test_hook_is_silent_for_allowed_calls_and_bad_input(workspace):
    assert run_hook(workspace, agent(ALLOWED[0])).stdout == ""
    broken = run_hook(workspace, None, stdin="not json")
    assert broken.returncode == 0 and broken.stdout == ""
