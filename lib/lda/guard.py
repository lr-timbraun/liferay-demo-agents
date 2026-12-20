"""The orchestrator's ad-hoc code warning (hooks/guard.py, #407).

A PreToolUse hook passes each Bash, PowerShell and Liferay API proxy call of a Claude Code session here. When the
orchestrator (not a sub-agent) is about to run ad-hoc code against Liferay, `warning` returns a reminder that the
hook adds to the model's context. It never blocks: the call runs as before.
"""

import re
from pathlib import Path

# The tool of Liferay's MCP server that runs a Liferay API operation, which the proxy forwards to (#492)
PROXY_TOOL = "postToolSetToolSetNameToolInvoke"

# Python run from inline code: a heredoc or stdin (`python -`, `python - <<EOF`, `python <<EOF`), or `python -c`
_INLINE_PYTHON = re.compile(r"(?<![\w.-])(?:python3?|py)(?:\.exe)?\s+(?:-[a-zA-Z]+\s+)*(?:-c\b|-(?=\s|$|<)|<<)", re.I)
_PYTHON_HEREDOC = re.compile(r"(?<![\w.-])(?:python3?|py)(?:\.exe)?\b[^\n|;&]*<<", re.I)
_HTTP_CLIENT = re.compile(r"(?<![\w.-])(?:curl|wget|Invoke-WebRequest|Invoke-RestMethod|iwr|irm)(?:\.exe)?\b", re.I)
_LIFERAY_PATH = re.compile(r"/o/[\w-]+/v\d|/api/jsonws\b|/c/portal/")

WARNING = (
    "LDA reminder (the orchestrator is about to run {what}): don't investigate or fix in your own context. "
    "State questions (is an item deployed, which pages, fragments, items, users exist) are answered by "
    '`python "{script}" <task|site|page|space|object|library|user|microservice|refs> ...` '
    "in one short call. Everything else goes to a sub-agent (Delegate Diagnoses), and fixes go into their sources "
    "through a change file and the component's sub-agent, never as direct API calls or ad-hoc scripts: a change "
    "made outside its source is lost at the next restore. Continue only if this call is none of these."
)


def is_workspace(root):
    """An LDA workspace: the orchestrator's instructions or an LDM project with LDA's specs folder."""
    root = Path(root)
    return (root / "ORCHESTRATOR.md").is_file() or (root / "liferay" / "specs").is_dir()


def is_subagent(data):
    """Sub-agents (and forks) carry agent_id or agent_type in the hook input; the main session carries neither."""
    return bool(data.get("agent_id") or data.get("agent_type"))


def what(tool, tool_input, host=None):
    """What kind of ad-hoc call this is, or None for an ordinary one."""
    if tool.endswith(PROXY_TOOL):
        return "a direct Liferay API call"
    if tool not in ("Bash", "PowerShell"):
        return None
    command = str((tool_input or {}).get("command") or "")
    if _INLINE_PYTHON.search(command) or _PYTHON_HEREDOC.search(command):
        return "inline Python code"
    if _HTTP_CLIENT.search(command):
        target = host and host.split("://", 1)[-1].rstrip("/")
        if _LIFERAY_PATH.search(command) or (target and target in command):
            return "an HTTP request to Liferay"
    return None


def warning(data, root, host=None, plugin_root=None):
    """The reminder for this hook input, or None."""
    if is_subagent(data) or not is_workspace(root):
        return None
    kind = what(data.get("tool_name") or "", data.get("tool_input") or {}, host)
    script = (
        f"{Path(plugin_root).as_posix()}/scripts/inspect_state.py"
        if plugin_root
        else "<extension_root>/scripts/inspect_state.py"
    )
    return WARNING.format(what=kind, script=script) if kind else None
