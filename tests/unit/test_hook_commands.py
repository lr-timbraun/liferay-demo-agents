"""The plugin's hook commands as Claude Code runs them (#421).

Claude Code runs each command of hooks/hooks.json through the OS's shell: sh on macOS and Linux, Git Bash on Windows,
with ${CLAUDE_PLUGIN_ROOT} set to the plugin's folder and the hook input as JSON on stdin. These tests run the
commands exactly as written, with the `python` on the PATH (which /lda:init requires), so a path, quoting or shell
difference fails here on the OS it breaks, instead of silently in a user's session. CI runs them on Linux, macOS and
Windows.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HOOKS = json.loads((ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]

PLAN = """# Implementation Plan

## Project State

**Phase:** Phase 2 in progress: build
**Next action:** Continue Phase 2

**Handoff Notes:**
- None

---

## Tasks

- [ ] **Task 1:** Hero fragment
  * *Spec:* `SPEC-FRAGMENT-HERO`
  * *Status:* In Progress
"""


# What each command's output must show for a workspace in the build phase without a version stamp, by event and matcher
def _context(out):
    return json.loads(out)["hookSpecificOutput"]["additionalContext"]


EXPECTED = {
    ("PreCompact", ""): lambda out: "Phase 2, the build" in out,
    ("SessionStart", "compact"): lambda out: (
        "Task 1 (SPEC-FRAGMENT-HERO)" in _context(out) and f"is {ROOT.as_posix()}." in _context(out)
    ),
    ("SessionStart", "startup|resume"): lambda out: (
        "/lda:resume" in _context(out) and f"is {ROOT.as_posix()}." in _context(out)
    ),
    ("PreToolUse", "Bash|PowerShell|mcp__plugin_lda_liferay-api-proxy__postToolSetToolSetNameToolInvoke"): lambda out: (
        f"{ROOT.as_posix()}/scripts/inspect_state.py" in _context(out)
    ),
    ("PreToolUse", "Agent"): lambda out: json.loads(out)["hookSpecificOutput"]["permissionDecision"] == "deny",
}


def shell():
    """The shell Claude Code runs hook commands with: Git Bash on Windows, sh elsewhere. None when missing."""
    if sys.platform != "win32":
        return [shutil.which("sh") or "/bin/sh", "-c"]
    # Claude Code uses Git Bash (CLAUDE_CODE_GIT_BASH_PATH, else Git's own bash), never WSL's bash.exe
    candidates = [os.environ.get("CLAUDE_CODE_GIT_BASH_PATH", "")]
    git = shutil.which("git")
    if git:
        for parent in Path(git).resolve().parents:
            candidates += [str(parent / "bin" / "bash.exe"), str(parent / "usr" / "bin" / "bash.exe")]
    found = next((c for c in candidates if c and Path(c).is_file()), None)
    return [found, "-c"] if found else None


def commands():
    """(event, matcher, command) for every command hook in hooks.json."""
    found = []
    for event, groups in HOOKS.items():
        for group in groups:
            for hook in group["hooks"]:
                if hook["type"] == "command":
                    found.append((event, group.get("matcher", ""), hook["command"]))
    return found


@pytest.fixture
def workspace(tmp_path):
    (tmp_path / "ORCHESTRATOR.md").write_text("# Orchestrator\n", encoding="utf-8")
    specs = tmp_path / "liferay" / "specs"
    specs.mkdir(parents=True)
    (specs / "IMPLEMENTATION_PLAN.md").write_text(PLAN, encoding="utf-8")
    return tmp_path


def run(command, workspace, event, matcher=""):
    runner = shell()
    if runner is None:
        pytest.skip("no Git Bash found: Claude Code needs it on Windows to run hooks")
    if shutil.which("python") is None:
        pytest.skip("no `python` on the PATH (LDA requires it; /lda:init checks it)")
    environment = {**os.environ, "CLAUDE_PLUGIN_ROOT": str(ROOT), "CLAUDE_PROJECT_DIR": str(workspace)}
    data = {
        "session_id": "test",
        "cwd": str(workspace),
        "hook_event_name": event,
        "trigger": "auto",
        "source": "compact",
        "tool_name": "Bash",
        "tool_input": {"command": "python - <<'EOF'\nprint(1)\nEOF"},
    }
    if matcher == "Agent":
        data["tool_name"] = "Agent"
        data["tool_input"] = {"subagent_type": "general-purpose", "prompt": "Run the full storyboard test."}
    return subprocess.run(
        [*runner, command],
        input=json.dumps(data),
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=environment,
        timeout=60,
    )


def test_every_hook_command_has_an_expectation():
    found = {(event, matcher) for event, matcher, _ in commands()}
    assert found == set(EXPECTED), "a new hook command needs an expectation in EXPECTED"


@pytest.mark.parametrize("event,matcher,command", commands())
def test_hook_command_runs_through_the_shell(workspace, event, matcher, command):
    result = run(command, workspace, event, matcher)
    assert result.returncode == 0, result.stderr
    assert EXPECTED[event, matcher](result.stdout), f"{event} printed: {result.stdout!r} {result.stderr!r}"


def test_a_broken_command_fails(workspace):
    event, matcher, command = next(
        c for c in commands() if "hooks/compaction.py" in c[2]
    )  # hooks.json's order may change
    broken = command.replace("hooks/compaction.py", "hooks/missing.py")
    assert broken != command
    result = run(broken, workspace, event)
    assert result.returncode != 0 or not EXPECTED[event, matcher](result.stdout)
