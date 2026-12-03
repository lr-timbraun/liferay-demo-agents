#!/usr/bin/env python3
"""
Gives every development commit its own version: 1.0.0-dev-<n>, where n is the number of this commit on the branch
(the commit it describes is `git rev-list --reverse HEAD | sed -n <n>p`).

The pre-commit hook (.githooks/pre-commit) runs it and stages the result. It writes the same version into
.claude-plugin/plugin.json and gemini-extension.json. Claude Code refreshes an installed plugin only when its
version changes, so a fixed "1.0.0-dev" would keep every install on an old copy. Release versions (without "-dev")
are left alone. A commit cannot contain its own commit id, hence the counter.

  python scripts/stamp-dev-version.py           Stamp the version for the commit being made.
  python scripts/stamp-dev-version.py --print   Only print the version the next commit would get.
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
    return (int(result.stdout.strip()) if result.returncode == 0 and result.stdout.strip().isdigit() else 0) + 1


def set_version(path, version):
    text = path.read_text(encoding="utf-8")
    if re.search(r'^(\s*)"version"\s*:\s*"[^"]*"', text, flags=re.M):
        text = re.sub(r'^(\s*)"version"\s*:\s*"[^"]*"', rf'\g<1>"version": "{version}"', text, count=1, flags=re.M)
    else:
        # Insert it after "name", keeping the file's formatting
        text = re.sub(r'^(\s*)("name"\s*:\s*"[^"]*",)', rf'\g<1>\g<2>\n\g<1>"version": "{version}",', text, count=1, flags=re.M)
    json.loads(text)
    path.write_text(text, encoding="utf-8")


def main():
    current = json.loads(MANIFESTS[0].read_text(encoding="utf-8")).get("version", "")
    if "-dev" not in current:
        return  # a release version: leave it as it is
    base = re.sub(r"-\d+$", "", current)
    version = f"{base}-{next_commit_number()}"
    if "--print" in sys.argv:
        print(version)
        return
    for manifest in MANIFESTS:
        set_version(manifest, version)
    print(f"Version {version}")


if __name__ == "__main__":
    main()
