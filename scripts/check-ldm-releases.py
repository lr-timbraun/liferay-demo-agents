#!/usr/bin/env python3
"""
Compares LDM's latest release on GitHub with the LDM version LDA was tested with (TESTED_LDM_VERSION in
lib/lda/requirements.py; policy in COMPATIBILITY.md, "Supported LDM versions"; #209). Pre-releases don't count. The
GitHub Action .github/workflows/ldm-releases.yml runs it daily and opens or updates an issue when LDM released a
newer version.

  python scripts/check-ldm-releases.py                        Print the comparison.
  python scripts/check-ldm-releases.py --issue-body <file>    Also write the issue text when LDM released a newer one.

Exit code 0 when the tested version is current, 2 when LDM released a newer one, 1 when GitHub can't be read.
A GITHUB_TOKEN or GH_TOKEN in the environment raises GitHub's rate limit; none is needed.
"""

import argparse
import datetime
import json
import os
import sys
import urllib.request
from pathlib import Path

for _stream in (sys.stdout, sys.stderr):  # UTF-8 console output, also on Windows
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda.ldm_version import TESTED, label, parse  # noqa: E402
from lda.requirements import MIN_LDM_VERSION, TESTED_LDM_VERSION  # noqa: E402

REPOSITORY = "peterrichards-lr/liferay-docker-manager"
LATEST_URL = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
ISSUE_TITLE = "New LDM release: test LDA on it"


def fetch_latest():
    """The latest LDM release (GitHub's 'latest' is never a pre-release or a draft): (tag, URL)."""
    headers = {"User-Agent": "lda-release-check", "Accept": "application/vnd.github+json"}
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    with urllib.request.urlopen(urllib.request.Request(LATEST_URL, headers=headers), timeout=30) as response:
        release = json.load(response)
    return release.get("tag_name", ""), release.get("html_url", "")


def issue_body(latest, url, today):
    lines = [
        "**Problem**",
        f"LDM released {latest} (checked {today}: {url}). LDA was tested with LDM {TESTED_LDM_VERSION} "
        f"(`TESTED_LDM_VERSION` in `lib/lda/requirements.py`), so the preflight and `/lda:init` warn on the new "
        'release as untested. By the policy in `COMPATIBILITY.md` ("Supported LDM versions"), it is supported once '
        "a test run passes on it.",
        "",
        "**What to do**",
        f"- [ ] Run the version test suite (#78) with LDM {latest} on a supported Liferay version, and record the "
        "LDM version in the results.",
        "- [ ] Open an issue for every failure.",
        f'- [ ] When it passes: set `TESTED_LDM_VERSION` to {latest.lstrip("v")} and the "Tested" row of '
        "`COMPATIBILITY.md` in one pull request; the audit checks that they agree.",
        f'- [ ] Check the LDM issues LDA works around (Area "Upstream: LDM"): when {latest} fixes one, raise '
        f"`MIN_LDM_VERSION` (now {MIN_LDM_VERSION}) to it and remove the workaround.",
        "",
        "**Done when**",
        "The daily check (`.github/workflows/ldm-releases.yml`) finds the tested LDM version current. This issue "
        "was opened by that check; it updates this text while the issue is open.",
    ]
    return "\n".join(lines) + "\n"


def main(argv):
    parser = argparse.ArgumentParser(description="Check whether LDM released a version newer than the tested one.")
    parser.add_argument("--issue-body", help="write the issue text into this file when LDM released a newer version")
    args = parser.parse_args(argv)

    try:
        tag, url = fetch_latest()
    except (OSError, ValueError) as error:
        print(f"check-ldm-releases: can't read LDM's latest release from GitHub: {error}", file=sys.stderr)
        return 1
    latest = parse(tag)
    if latest is None:
        print(f"check-ldm-releases: LDM's latest release has no version in its tag ({tag!r})", file=sys.stderr)
        return 1
    print(f"LDM's latest release: {label(latest)}; tested with: {TESTED_LDM_VERSION}")
    if latest <= TESTED:
        print("The tested LDM version is current.")
        return 0
    print("LDM released a newer version.")
    if args.issue_body:
        Path(args.issue_body).write_text(
            issue_body(f"v{label(latest)}", url, datetime.date.today().isoformat()), encoding="utf-8"
        )
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
