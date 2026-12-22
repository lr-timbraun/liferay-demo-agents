#!/usr/bin/env python3
"""
Claude Code hook for phase-aware compaction (#404), registered in hooks/hooks.json:

  python "${CLAUDE_PLUGIN_ROOT}/hooks/compaction.py" pre-compact     PreCompact: prints what the summary keeps and drops
                                                                    in the current LDA phase.
  python "${CLAUDE_PLUGIN_ROOT}/hooks/compaction.py" session-start   SessionStart (matcher compact): adds the project
                                                                    state read from the workspace to the context.
  python "${CLAUDE_PLUGIN_ROOT}/hooks/compaction.py" session-open    SessionStart (matcher startup|resume): asks for
                                                                    /lda:resume when the workspace's files come from
                                                                    another LDA version than the running plugin.
  Both SessionStart events also name <extension_root>, the plugin's folder, in an LDA workspace.

Claude Code passes the hook input as JSON on stdin; the workspace is $CLAUDE_PROJECT_DIR (else the input's `cwd`). The logic is in lib/lda/compaction.py.
The hook never fails a compaction: on any error it prints nothing and exits 0. Outside an LDA workspace it prints
nothing, because the plugin's hooks run in every project.
"""

import json
import os
import sys
from pathlib import Path

os.environ.setdefault("LDA_QUIET", "1")  # no version line on the hook's stderr
sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))


def main():
    event = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        data = json.loads(sys.stdin.read() or "{}")
        from lda import compaction

        # The project folder Claude Code was started in; the session's cwd may have moved into a subfolder
        root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or ".")
        agent_type = data.get("agent_type")
        if event == "pre-compact":
            text = compaction.instructions(root, agent_type)
            if text:
                print(text)
        elif event in ("session-open", "session-start"):
            from lda import version

            if event == "session-open":
                text = compaction.version_note(root, version.label(), agent_type)
            else:
                text = compaction.session_context(root, agent_type)
            plugin = os.environ.get("CLAUDE_PLUGIN_ROOT") or str(Path(__file__).resolve().parents[1])
            text = "\n\n".join(t for t in (text, compaction.extension_root_note(root, plugin, agent_type)) if t)
            if text:
                print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}))
    except Exception:  # noqa: BLE001 - a hook error must never block a compaction
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
