"""Which copy of LDA is running: the release label, the commit, and the folder it runs from.

Claude Code versions the plugin by commit SHA (plugin.json has no "version" on purpose) and names its cache folder
after it, so a cached copy's folder name is its commit. A development checkout reports its git commit.
"""
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def label():
    """The release label, e.g. 1.0.0-dev (from gemini-extension.json, which keeps it for Gemini CLI)."""
    try:
        return json.loads((ROOT / "gemini-extension.json").read_text(encoding="utf-8"))["version"]
    except (OSError, ValueError, KeyError):
        return "unknown"


def commit():
    if (ROOT / ".git").exists():
        try:
            result = subprocess.run(["git", "rev-parse", "--short=12", "HEAD"], cwd=ROOT, capture_output=True,
                                    text=True, encoding="utf-8", errors="replace", timeout=10)
            if result.returncode == 0 and result.stdout.strip():
                return result.stdout.strip()
        except (OSError, subprocess.SubprocessError):
            pass
    if re.fullmatch(r"[0-9a-f]{7,40}", ROOT.name):
        return ROOT.name
    return "unknown"


def describe():
    return f"LDA {label()} (commit {commit()}) from {ROOT}"
