#!/usr/bin/env python3
"""
Compares the Liferay versions LDA supports (SUPPORTED_VERSIONS in lib/lda/requirements.py) with what the policy in
COMPATIBILITY.md asks for, given the release tags of the liferay/dxp image on Docker Hub (#80). The GitHub Action
.github/workflows/liferay-releases.yml runs it weekly and opens or updates an issue when they differ.

  python scripts/check-liferay-releases.py                        Print the comparison.
  python scripts/check-liferay-releases.py --issue-body <file>    Also write the issue text when the list differs.

Exit code 0 when the list is current, 2 when it differs, 1 when Docker Hub can't be read.
"""

import argparse
import datetime
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

for _stream in (sys.stdout, sys.stderr):  # UTF-8 console output, also on Windows
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda.liferay_version import supported_from_tags  # noqa: E402
from lda.requirements import SUPPORTED_VERSIONS  # noqa: E402

TAGS_URL = "https://hub.docker.com/v2/repositories/liferay/dxp/tags"
ISSUE_TITLE = "Liferay releases changed the supported versions"


def fetch_tags(years):
    """Every liferay/dxp tag that starts with '<year>.q' for the given years. Docker Hub filters by substring, so
    the nightlies (thousands of tags) are never downloaded."""
    tags = []
    for year in years:
        url = f"{TAGS_URL}?{urllib.parse.urlencode({'name': f'{year}.q', 'page_size': 100})}"
        while url:
            request = urllib.request.Request(url, headers={"User-Agent": "lda-release-check"})
            with urllib.request.urlopen(request, timeout=30) as response:
                page = json.load(response)
            tags += [item["name"] for item in page.get("results", [])]
            url = page.get("next")
    return tags


def describe(entries):
    return [f"{item['version']} (`liferay/dxp:{item['tag']}`, {item['why'].lower()})" for item in entries]


def issue_body(current, wanted, today):
    current_tags = {item["tag"] for item in current}
    wanted_tags = {item["tag"] for item in wanted}
    added = [item for item in wanted if item["tag"] not in current_tags]
    dropped = [item for item in current if item["tag"] not in wanted_tags]
    lines = [
        "**Problem**",
        f"Liferay's releases on Docker Hub (checked {today}) change the versions LDA supports by the policy in "
        "`COMPATIBILITY.md`: the newest patch of the latest two quarterly releases, plus the latest LTS release.",
        "",
        "Supported by the policy now:",
        *(f"- {line}" for line in describe(wanted)),
        "",
        "Listed in `lib/lda/requirements.py` (`SUPPORTED_VERSIONS`):",
        *(f"- {line}" for line in describe(current)),
        "",
    ]
    if added:
        lines += ["New:", *(f"- {item['version']}" for item in added), ""]
    if dropped:
        lines += ["Drop out:", *(f"- {item['version']}" for item in dropped), ""]
    lines += [
        "**What to do**",
        "- [ ] Update `SUPPORTED_VERSIONS` in `lib/lda/requirements.py` and the tables of `COMPATIBILITY.md` "
        '(the supported versions, the columns of "Results per skill" and the rows of "Suite runs", "Not run yet" '
        "in new ones) and the Liferay versions of the bug report form (`.github/ISSUE_TEMPLATE/1-bug.yml`), in one pull request; the "
        "audit checks that they agree.",
        "- [ ] Run the version test suite (#78) and the agent test suite (#467) on the new versions; they record "
        "their results in `COMPATIBILITY.md`.",
        "- [ ] Open an issue for every failure.",
        "",
        "**Done when**",
        "The weekly check (`.github/workflows/liferay-releases.yml`) finds the list current. This issue was opened "
        "by that check; it updates this text while the issue is open.",
    ]
    return "\n".join(lines) + "\n"


def main(argv):
    parser = argparse.ArgumentParser(description="Check whether new Liferay releases change the supported versions.")
    parser.add_argument("--issue-body", help="write the issue text into this file when the list differs")
    args = parser.parse_args(argv)

    today = datetime.date.today()
    try:
        tags = fetch_tags([today.year - 1, today.year, today.year + 1])
    except OSError as error:
        print(f"check-liferay-releases: can't read the liferay/dxp tags from Docker Hub: {error}", file=sys.stderr)
        return 1
    wanted = supported_from_tags(tags)
    if not wanted:
        print("check-liferay-releases: Docker Hub returned no release tags; not comparing", file=sys.stderr)
        return 1
    current = [{key: item[key] for key in ("version", "tag", "why")} for item in SUPPORTED_VERSIONS]
    print("Supported by the policy:", ", ".join(item["version"] for item in wanted))
    print("Listed in SUPPORTED_VERSIONS:", ", ".join(item["version"] for item in current))
    if [item["tag"] for item in wanted] == [item["tag"] for item in current]:
        print("The list is current.")
        return 0
    print("The list differs.")
    if args.issue_body:
        Path(args.issue_body).write_text(issue_body(current, wanted, today.isoformat()), encoding="utf-8")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
