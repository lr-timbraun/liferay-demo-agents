"""Fails a pull request that changes the implementation without a filled-in live test (#322).

Used by .github/workflows/live-test.yml. The pull request body comes from the environment variable PR_BODY,
the changed file paths (one per line) from standard input, the source branch from HEAD_REF.

A pull request changes the implementation when one of its files is under IMPLEMENTATION_DIRS or is one of
IMPLEMENTATION_FILES (CONTRIBUTING.md, "Live verification"). It then needs, in the "Live test" section of the
pull request template, the ticked box and the fields "What I ran", "Result" and "Liferay version" filled in.
"Liferay version" names a version number, or, for a change whose test never calls Liferay (#453), reads
"not applicable: <reason>"; "not applicable" without a reason fails.
Pull requests from develop or release/* only carry changes that were tested in their own pull requests.
"""

import os
import re
import sys

IMPLEMENTATION_DIRS = (
    "skills/",
    "lib/lda/",
    "agents-src/",
    "profiles/",
    "templates/",
    "scripts/",
    "commands/",
    "hooks/",
)
IMPLEMENTATION_FILES = ("index.js",)
EXEMPT_HEADS = re.compile(r"^(develop|release/.+)$")

FIELDS = {
    "What I ran": re.compile(r"^what i ran\b[^:]*:(.*)$", re.IGNORECASE),
    "Result": re.compile(r"^result\b[^:]*:(.*)$", re.IGNORECASE),
    "Liferay version": re.compile(r"^liferay version\b[^:]*:(.*)$", re.IGNORECASE),
}
BOX = re.compile(r"^[-*+]\s*\[([ xX])\]\s*live test\b", re.IGNORECASE)
BULLET = re.compile(r"^[-*+]\s+")
COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
SECTION = re.compile(r"^##\s+live test\s*$", re.IGNORECASE)
VERSION = re.compile(r"\d")
NOT_APPLICABLE = re.compile(r"^not applicable\b(?:\s*:\s*(?P<reason>.*))?", re.IGNORECASE)
MIN_REASON = 10  # characters: enough for a short reason, not for a placeholder such as "-" or "n/a"

# Pull request descriptions and paths may hold any characters; a Windows console would fail on them.
for _stream in (sys.stdin, sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")


def implementation_paths(paths):
    """The changed paths that count as implementation."""
    found = []
    for path in paths:
        path = path.strip().replace("\\", "/")
        if path and (path.startswith(IMPLEMENTATION_DIRS) or path in IMPLEMENTATION_FILES):
            found.append(path)
    return found


def _indent(line):
    return len(line) - len(line.lstrip())


def _section(lines):
    """The lines of the "## Live test" section, or all lines when the body has no such heading."""
    start = next((i for i, line in enumerate(lines) if SECTION.match(line.strip())), None)
    if start is None:
        return lines
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    return lines[start + 1 : end]


def parse_live_test(body):
    """(ticked, {field: value}) from the pull request body; HTML comments are ignored.

    A field's value is the rest of its line plus the lines below it that are indented deeper than the field,
    so answers may run over several lines or be a nested list.
    """
    lines = _section(COMMENT.sub("", body or "").splitlines())
    ticked = False
    values = {}
    for i, line in enumerate(lines):
        text = BULLET.sub("", line.strip(), count=1)
        box = BOX.match(line.strip())
        if box:
            ticked = ticked or box.group(1) in "xX"
            continue
        for name, pattern in FIELDS.items():
            match = pattern.match(text)
            if not match or name in values:
                continue
            parts = [match.group(1).strip()]
            for following in lines[i + 1 :]:
                if not following.strip():
                    continue
                if _indent(following) <= _indent(line):
                    break
                parts.append(following.strip())
            values[name] = " ".join(p for p in parts if p).strip()
    return ticked, values


def _version_problems(value):
    """Messages for a "Liferay version" value: a version number, or "not applicable: <reason>"."""
    not_applicable = NOT_APPLICABLE.match(value)
    if not_applicable:
        if len((not_applicable.group("reason") or "").strip()) >= MIN_REASON:
            return []
        return [
            f'"Liferay version" is "{value}": say why no Liferay was involved, as "not applicable: <reason>" '
            "(for example: not applicable: dev-setup.py never calls Liferay)."
        ]
    if not VERSION.search(value):
        return [
            f'"Liferay version" names no version number: "{value}". If the test never called Liferay, write '
            '"not applicable: <reason>".'
        ]
    return []


def problems(body, paths, head_ref=""):
    """What is missing, as messages; empty when the pull request may be merged as far as this check goes."""
    if EXEMPT_HEADS.match(head_ref or ""):
        return []
    if not implementation_paths(paths):
        return []
    ticked, values = parse_live_test(body)
    found = []
    if not ticked:
        found.append('The "Live test" box is not ticked.')
    for name in FIELDS:
        value = values.get(name, "")
        if not value:
            found.append(f'"{name}" is empty.')
        elif name == "Liferay version":
            found.extend(_version_problems(value))
    return found


def main():
    paths = sys.stdin.read().splitlines()
    head_ref = os.environ.get("HEAD_REF", "")
    if EXEMPT_HEADS.match(head_ref):
        print(f"Pull request from {head_ref}: its changes were live-tested in their own pull requests.")
        return 0
    changed = implementation_paths(paths)
    if not changed:
        print("No implementation change (only documentation, tests or CI): no live test required.")
        return 0
    print("Implementation changes:")
    for path in changed[:20]:
        print(f"  {path}")
    if len(changed) > 20:
        print(f"  ... and {len(changed) - 20} more")
    missing = problems(os.environ.get("PR_BODY", ""), paths, head_ref)
    if not missing:
        print("Live test reported.")
        return 0
    for message in missing:
        print(f"::error::{message}")
    print(
        "::error::A pull request that changes the implementation needs a live test before it is merged: tick the box "
        'in the "Live test" section of the description and fill in What I ran, Result and Liferay version '
        '(CONTRIBUTING.md, "Live verification"). Keep the pull request a draft until then.'
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
