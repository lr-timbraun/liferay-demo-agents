#!/usr/bin/env python3
"""
Stamps LDA's development version into both manifests: <next release>-dev.<n>, for example 1.0.0-dev.231, where n is
the number of the stamp commit on the branch (`git rev-list --count HEAD` plus one).

Only the GitHub Action .github/workflows/dev-version.yml runs it, after every push to develop: Claude Code and Gemini
CLI update an installed copy only when the manifest version changes, so everyone who follows develop needs a new
number per merge. Issue branches never change the version, so parallel pull requests can't conflict over it, and the
audit rejects a pull request into develop that does. Release versions (without "-dev") are left alone; the release
pull request into master sets them.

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
        print(f"Version {current} is a release version; left as it is")
        return
    base = current.split("-dev", 1)[0]  # also reads the older form 1.0.0-dev-205
    version = f"{base}-dev.{next_commit_number()}"
    if "--print" in sys.argv:
        print(version)
        return
    for manifest in MANIFESTS:
        set_version(manifest, version)
    print(f"Version {version}")


if __name__ == "__main__":
    main()
