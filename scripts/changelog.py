#!/usr/bin/env python3
"""
Checks the changelog files in changelog.d/ and assembles them into CHANGELOG.md for a release (#367).

  python scripts/changelog.py --check                     Check every file in changelog.d/ (the audit runs this too).
  python scripts/changelog.py --preview                   Print the Unreleased section as it would be released.
  python scripts/changelog.py --release X.Y.Z             On the release branch: move the Unreleased entries and every
                                                          file into a "## [X.Y.Z] - <today>" section, delete the files.
  python scripts/changelog.py --release X.Y.Z --date YYYY-MM-DD

Each pull request with a user-visible change adds changelog.d/<issue>-<slug>.md with Keep a Changelog sections
(### Added, ### Changed, ### Fixed, ...) and their "- " lines, instead of editing CHANGELOG.md. Exit code 1 when a
file has a problem; --release changes nothing then.
"""

import argparse
import datetime
import re
import sys
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import changelog

ROOT = Path(__file__).resolve().parents[1]

for _stream in (sys.stdout, sys.stderr):  # UTF-8 console output, also on Windows
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")


def main(argv):
    parser = argparse.ArgumentParser(description="Check and assemble the changelog files in changelog.d/.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="check every file in changelog.d/")
    mode.add_argument("--preview", action="store_true", help="print the Unreleased section with every file merged in")
    mode.add_argument("--release", metavar="X.Y.Z", help="move everything into a dated X.Y.Z section")
    parser.add_argument("--date", help="release date (default today), YYYY-MM-DD")
    args = parser.parse_args(argv)

    folder = ROOT / changelog.DIRECTORY
    files = changelog.read_files(folder)
    problems = [f"{changelog.DIRECTORY}/{name}: {p}" for name, text in files for p in changelog.check_file(name, text)]
    if problems:
        for problem in problems:
            print(f"changelog: {problem}", file=sys.stderr)
        return 1
    path = ROOT / "CHANGELOG.md"
    text = path.read_text(encoding="utf-8")
    if args.check:
        print(f"OK: {len(files)} changelog file(s) in {changelog.DIRECTORY}/.")
        return 0
    if args.preview:
        print(changelog.render(changelog.merge(text, files)) or "(no unreleased entries)")
        return 0
    if not re.fullmatch(r"\d+\.\d+\.\d+", args.release):
        print("changelog: --release needs a version X.Y.Z", file=sys.stderr)
        return 1
    date = args.date or datetime.date.today().isoformat()
    if not re.fullmatch(r"\d{4}-\d\d-\d\d", date):
        print("changelog: --date needs YYYY-MM-DD", file=sys.stderr)
        return 1
    try:
        released = changelog.release(text, files, args.release, date)
    except ValueError as error:
        print(f"changelog: {error}", file=sys.stderr)
        return 1
    path.write_text(released, encoding="utf-8", newline="\n")
    for name, _ in files:
        (folder / name).unlink()
    print(
        f"CHANGELOG.md: section {args.release} - {date} written; {len(files)} file(s) removed from {changelog.DIRECTORY}/."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
