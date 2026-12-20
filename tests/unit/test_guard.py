"""Unit tests for the orchestrator's ad-hoc code warning (lib/lda/guard.py, hooks/guard.py, #407)."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from lda import guard

ROOT = Path(__file__).resolve().parents[2]
HOOK = ROOT / "hooks" / "guard.py"
PROXY = "mcp__plugin_lda_liferay-api-proxy__postToolSetToolSetNameToolInvoke"


@pytest.fixture
def workspace(tmp_path):
    (tmp_path / "ORCHESTRATOR.md").write_text("# Orchestrator\n", encoding="utf-8")
    (tmp_path / ".env").write_text("LIFERAY_HOST=https://test.demo\n", encoding="utf-8")
    return tmp_path


def bash(command, **extra):
    return {"tool_name": "Bash", "tool_input": {"command": command}, **extra}


@pytest.mark.parametrize(
    "command",
    [
        "python - <<'EOF'\nprint(1)\nEOF",
        'python -c "import lda; print(1)"',
        "python3 -c 'print(1)'",
        'py -c "print(1)"',
        "cd ws && python <<EOF\nprint(1)\nEOF",
        "python -X utf8 - <<'PY'\nprint(1)\nPY",
        "export MSYS_NO_PATHCONV=1; python.exe -c 'x'",
    ],
)
def test_inline_python_warns(workspace, command):
    text = guard.warning(bash(command), workspace)
    assert text and "inline Python code" in text and "inspect_state.py" in text


@pytest.mark.parametrize(
    "command",
    [
        "curl -sk https://test.demo/o/headless-admin-site/v1.0/sites",
        "curl -s -u x:y https://localhost/api/jsonws/user/get-current-user",
        "curl -sk https://test.demo/web/guest",
        "Invoke-RestMethod -Uri https://test.demo/o/object-admin/v1.0/object-definitions",
    ],
)
def test_http_requests_to_liferay_warn(workspace, command):
    text = guard.warning(bash(command), workspace, "https://test.demo")
    assert text and "HTTP request to Liferay" in text


def test_powershell_is_checked_too(workspace):
    data = {"tool_name": "PowerShell", "tool_input": {"command": "python -c 'print(1)'"}}
    assert guard.warning(data, workspace)


def test_the_api_proxy_warns(workspace):
    data = {"tool_name": PROXY, "tool_input": {"method": "GET", "path": "/o/headless-admin-site/v1.0/sites"}}
    assert "direct Liferay API call" in guard.warning(data, workspace)


@pytest.mark.parametrize(
    "command",
    [
        'python "C:/lda/scripts/inspect_state.py" task 3',
        'python "C:/lda/skills/create-fragment/scripts/deploy_fragments.py" liferay/fragments/acme',
        "python -m pytest tests/unit",
        "git status",
        "curl -sI https://pypi.org/simple/",
        "ls liferay/specs",
        "python script.py --check",
    ],
)
def test_ordinary_commands_pass_silently(workspace, command):
    assert guard.warning(bash(command), workspace, "https://test.demo") is None


@pytest.mark.parametrize("fields", [{"agent_id": "a1"}, {"agent_type": "lda:fragment-agent"}, {"agent_type": "fork"}])
def test_subagents_are_not_warned(workspace, fields):
    assert guard.warning(bash("python - <<'EOF'\nprint(1)\nEOF", **fields), workspace) is None


def test_nothing_outside_a_workspace(tmp_path):
    assert guard.warning(bash("python -c 'print(1)'"), tmp_path) is None


def test_an_ldm_project_with_specs_is_a_workspace(tmp_path):
    (tmp_path / "liferay" / "specs").mkdir(parents=True)
    assert guard.warning(bash("python -c 'print(1)'"), tmp_path)


def run_hook(workspace, data):
    environment = {**os.environ, "CLAUDE_PROJECT_DIR": str(workspace)}
    return subprocess.run(
        [sys.executable, str(HOOK)],
        input=json.dumps(data),
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=environment,
        timeout=60,
    )


def test_hook_prints_additional_context_without_a_decision(workspace):
    result = run_hook(workspace, bash("curl -sk https://test.demo/o/headless-admin-site/v1.0/sites"))
    assert result.returncode == 0, result.stderr
    output = json.loads(result.stdout)["hookSpecificOutput"]
    assert output["hookEventName"] == "PreToolUse"
    assert "inspect_state.py" in output["additionalContext"]
    assert "permissionDecision" not in output


def test_hook_is_silent_for_a_subagent_and_on_bad_input(workspace):
    result = run_hook(workspace, bash("python -c 'x'", agent_id="a1"))
    assert result.returncode == 0 and result.stdout == ""
    broken = subprocess.run(
        [sys.executable, str(HOOK)],
        input="not json",
        capture_output=True,
        text=True,
        env={**os.environ, "CLAUDE_PROJECT_DIR": str(workspace)},
        timeout=60,
    )
    assert broken.returncode == 0 and broken.stdout == ""


def test_the_reminder_names_the_plugins_script(workspace):
    text = guard.warning(bash("python -c 'x'"), workspace, plugin_root="C:/plugins/lda")
    assert 'python "C:/plugins/lda/scripts/inspect_state.py"' in text


def test_the_hook_names_its_own_plugin_folder(workspace):
    output = json.loads(run_hook(workspace, bash("python -c 'x'")).stdout)["hookSpecificOutput"]
    assert f"{ROOT.as_posix()}/scripts/inspect_state.py" in output["additionalContext"]
