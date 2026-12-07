"""Which copy of LDA is running: the version, the commit, and the folder it runs from.

Releases carry their version (1.0.0); develop carries <next release>-dev.<n>, stamped after every merge by the
Development version workflow (scripts/stamp-dev-version.py).
A development checkout also reports its git commit; an installed copy has no git data, so its commit is unknown
unless its folder is named after one.
"""

import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def label():
    """The version, e.g. 1.0.0 or 1.0.0-dev.231 (the same in gemini-extension.json and plugin.json)."""
    try:
        return json.loads((ROOT / "gemini-extension.json").read_text(encoding="utf-8"))["version"]
    except (OSError, ValueError, KeyError):
        return "unknown"


def commit():
    if (ROOT / ".git").exists():
        try:
            result = subprocess.run(
                ["git", "rev-parse", "--short=12", "HEAD"],
                cwd=ROOT,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=10,
            )
            if result.returncode == 0 and result.stdout.strip():
                return result.stdout.strip()
        except (OSError, subprocess.SubprocessError):
            pass
    if re.fullmatch(r"[0-9a-f]{7,40}", ROOT.name):
        return ROOT.name
    return "unknown"


def describe():
    return f"LDA {label()} (commit {commit()}) from {ROOT}"
