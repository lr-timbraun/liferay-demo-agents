#!/usr/bin/env python3
"""
Stamps LDA's development version into both manifests: <next release>-dev.<n>, for example 1.0.0-dev.231, where n is
the number of the stamp commit on the branch (`git rev-list --count HEAD` plus one).

<next release> is the version before "-dev" in the manifests, as long as it is higher than the newest release tag
(vX.Y.Z). Once that version has been released (or develop carries a release version after a merge from master), it
moves on to the next minor version: after v1.0.0, develop becomes 1.1.0-dev.<n>. To plan a major or patch release
instead, set "X.Y.Z-dev" in both manifests in a pull request into develop; the audit allows raising it.

Only the GitHub Action .github/workflows/dev-version.yml runs it, after every push to develop: Claude Code and Gemini
CLI update an installed copy only when the manifest version changes, so everyone who follows develop needs a new
number per merge. Issue branches never change the version, so parallel pull requests can't conflict over it, and the
audit rejects a pull request into develop that does (except raising <next release>, see above). The release pull
request into master sets the release version; this script never runs on master.

  python scripts/stamp-dev-version.py           Write the next development version into both manifests.
  python scripts/stamp-dev-version.py --print   Only print the version it would write.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

for _stream in (sys.stdout, sys.stderr):  # UTF-8 console output, also on Windows
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
MANIFESTS = [ROOT / "gemini-extension.json", ROOT / ".claude-plugin" / "plugin.json"]


def next_commit_number():
    result = subprocess.run(["git", "rev-list", "--count", "HEAD"], cwd=ROOT, capture_output=True, text=True)
    if result.returncode != 0 or not result.stdout.strip().isdigit():
        sys.exit("stamp-dev-version: cannot count the commits (needs the full history: fetch-depth 0)")
    return int(result.stdout.strip()) + 1


def parse(version):
    """(major, minor, patch) of a version or tag such as 1.2.3, v1.2.3 or 1.2.3-dev.4; None if it isn't one."""
    m = re.match(r"^v?(\d+)\.(\d+)\.(\d+)", version)
    return tuple(int(x) for x in m.groups()) if m else None


def latest_release():
    """The highest release tag vX.Y.Z (tags with a pre-release part, such as v1.0.0-rc.1, don't count)."""
    result = subprocess.run(["git", "tag", "--list", "v*"], cwd=ROOT, capture_output=True, text=True)
    tags = [parse(t) for t in result.stdout.split() if re.fullmatch(r"v\d+\.\d+\.\d+", t)]
    return max(tags) if tags else None


def next_base(current):
    """The release develop works towards: the manifests' version, or the next minor after the newest release."""
    base = parse(current) or (0, 1, 0)
    released = latest_release()
    if released and base <= released:
        base = (released[0], released[1] + 1, 0)
    return "{}.{}.{}".format(*base)


def set_version(path, version):
    text = path.read_text(encoding="utf-8")
    if re.search(r'^(\s*)"version"\s*:\s*"[^"]*"', text, flags=re.M):
        text = re.sub(r'^(\s*)"version"\s*:\s*"[^"]*"', rf'\g<1>"version": "{version}"', text, count=1, flags=re.M)
    else:
        # Insert it after "name", keeping the file's formatting
        text = re.sub(
            r'^(\s*)("name"\s*:\s*"[^"]*",)', rf'\g<1>\g<2>\n\g<1>"version": "{version}",', text, count=1, flags=re.M
        )
    json.loads(text)
    path.write_text(text, encoding="utf-8")


def main():
    current = json.loads(MANIFESTS[0].read_text(encoding="utf-8")).get("version", "")
    version = f"{next_base(current)}-dev.{next_commit_number()}"  # also reads the older form 1.0.0-dev-205
    if "--print" in sys.argv:
        print(version)
        return
    for manifest in MANIFESTS:
        set_version(manifest, version)
    print(f"Version {version}")


if __name__ == "__main__":
    main()
