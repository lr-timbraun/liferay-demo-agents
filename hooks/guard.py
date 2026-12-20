#!/usr/bin/env python3
"""
Claude Code hook that warns the orchestrator about ad-hoc code (#407), registered in hooks/hooks.json:

  python "${CLAUDE_PLUGIN_ROOT}/hooks/guard.py"    PreToolUse (Bash, PowerShell, the API proxy's
                                                    postToolSetToolSetNameToolInvoke): when the orchestrator, not a
                                                    sub-agent, runs inline Python, calls the Liferay API or sends
                                                    an HTTP request to Liferay, adds a reminder of the inspect
                                                    script, Delegate Diagnoses and fixes in their sources.

Claude Code passes the hook input as JSON on stdin; the workspace is $CLAUDE_PROJECT_DIR (else the input's `cwd`). The
logic is in lib/lda/guard.py. The hook never blocks and never changes the permission decision: it prints the reminder
as additionalContext or nothing, and exits 0 on any error. Outside an LDA workspace it prints nothing.
"""

import json
import os
import sys
from pathlib import Path

os.environ.setdefault("LDA_QUIET", "1")  # no version line on the hook's stderr
sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))


def host(root):
    """The workspace's Liferay host, through lda.env (the hook uses only the host name, never a credential)."""
    if not (root / ".env").is_file():
        return None
    from lda import env

    os.chdir(root)
    return env.get_host(check=False)  # compares host names only, sends nothing


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        data = json.loads(sys.stdin.read() or "{}")
        from lda import guard

        root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or ".")
        plugin = os.environ.get("CLAUDE_PLUGIN_ROOT") or str(Path(__file__).resolve().parents[1])
        text = guard.warning(data, root, host(root), plugin)
        if text:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": text}}))
    except Exception:  # noqa: BLE001 - a hook error must never stop a tool call
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
