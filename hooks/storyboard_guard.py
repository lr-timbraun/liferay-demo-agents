#!/usr/bin/env python3
"""
Claude Code hook that keeps storyboard tests with test-agents and run_tests.py (#409), registered in hooks/hooks.json:

  python "${CLAUDE_PLUGIN_ROOT}/hooks/storyboard_guard.py"    PreToolUse (Agent): denies a delegation to an agent that is
                                                         not one of LDA's when its prompt is a storyboard or scene
                                                         test or asks for browser automation code, and says how LDA
                                                         tests a storyboard instead.

Claude Code passes the hook input as JSON on stdin; the workspace is $CLAUDE_PROJECT_DIR (else the input's `cwd`). The
logic is in lib/lda/storyboard_guard.py. Any other Agent call passes without output; on any error the hook prints nothing
and exits 0, so it never blocks by accident. Outside an LDA workspace it prints nothing.
"""

import json
import os
import sys
from pathlib import Path

os.environ.setdefault("LDA_QUIET", "1")  # no version line on the hook's stderr
sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        data = json.loads(sys.stdin.read() or "{}")
        from lda import storyboard_guard

        root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or ".")
        reason = storyboard_guard.denial(data, root)
        if reason:
            output = {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": reason}
            print(json.dumps({"hookSpecificOutput": output}))
    except Exception:  # noqa: BLE001 - a hook error must never block a delegation
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
