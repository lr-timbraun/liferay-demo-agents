"""Which copy of LDA is running: the version, the commit, and the folder it runs from.

Releases carry their version (1.0.0); develop carries <next release>-dev.<n>, stamped after every merge by the
Development version workflow (scripts/stamp-dev-version.py).
A development checkout also reports its git commit; an installed copy has no git data, so its commit is unknown
unless its folder is named after one.

check() compares the running version with the newest published one (#208): a release with the latest GitHub Release,
a development build with the version in develop's manifests. It reads the public repository without credentials,
gives up after a few seconds and never fails a run.

  python "<extension_root>/lib/lda/version.py" --check   One line: current, update available (with the commands), or
                                                         could not check. Always exits 0.
"""

import json
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPOSITORY = "lr-timbraun/liferay-demo-agents"
LATEST_RELEASE_URL = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
DEVELOP_MANIFEST_URL = f"https://raw.githubusercontent.com/{REPOSITORY}/develop/gemini-extension.json"
TIMEOUT = 5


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


_PATTERN = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)(?:-dev\.(\d+))?$")


def parse(text):
    """A comparable key for an LDA version, or None: 1.0.0 -> (1, 0, 0, inf), 1.0.0-dev.12 -> (1, 0, 0, 12). A
    development build sorts before the release it leads to, and development builds by their number."""
    match = _PATTERN.match(str(text or "").strip())
    if not match:
        return None
    major, minor, patch, dev = match.groups()
    return (int(major), int(minor), int(patch), int(dev) if dev is not None else float("inf"))


def is_development(text):
    key = parse(text)
    return key is not None and key[3] != float("inf")


def _get_json(url):
    request = urllib.request.Request(url, headers={"User-Agent": "lda-update-check"})
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        return json.load(response)


def latest(current):
    """The newest published version for the channel of `current`: develop's manifest version for a development build,
    the latest GitHub Release otherwise. Raises OSError or ValueError when it can't be read."""
    if is_development(current):
        return _get_json(DEVELOP_MANIFEST_URL)["version"]
    return _get_json(LATEST_RELEASE_URL)["tag_name"].lstrip("v")


def check(current=None, fetch=latest):
    """("current" | "update" | "unknown", detail): detail is the newer version for "update", the reason for
    "unknown", and the running version for "current"."""
    current = current or label()
    if parse(current) is None:
        return "unknown", f"the running version '{current}' is not readable"
    try:
        newest = fetch(current)
    except (OSError, ValueError, KeyError) as error:
        return "unknown", str(error) or error.__class__.__name__
    if parse(newest) is None:
        return "unknown", f"the published version '{newest}' is not readable"
    if parse(newest) > parse(current):
        return "update", newest
    return "current", current


def update_hint(root=ROOT):
    """How to update this copy of LDA: git for a clone, the plugin commands from the README otherwise."""
    if (Path(root) / ".git").exists():
        return f"this is a git clone ({root}): run `git pull` there, then restart the CLI"
    return (
        "Claude Code: `claude plugin marketplace update liferay-demo-agents`, then "
        "`claude plugin update lda@liferay-demo-agents`, then restart Claude Code. "
        "Gemini CLI: `gemini extensions update liferay-demo-agents`, then restart Gemini CLI"
    )


def check_line(current=None, fetch=latest, root=ROOT):
    """The one-line result of check() for people: (state, line)."""
    current = current or label()
    state, detail = check(current, fetch)
    if state == "update":
        return state, f"LDA {detail} is available (running {current}). Update: {update_hint(root)}."
    if state == "unknown":
        return state, f"LDA {current}: could not check for LDA updates ({detail})."
    return state, f"LDA {current} is up to date."


if __name__ == "__main__":
    if sys.argv[1:] != ["--check"]:
        print(describe())
        sys.exit(0)
    print(check_line()[1])
    sys.exit(0)
