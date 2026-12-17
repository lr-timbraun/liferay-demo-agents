"""Changelog files: one file per pull request in changelog.d/, assembled into CHANGELOG.md at release time (#367).

A pull request with a user-visible change adds changelog.d/<issue>-<slug>.md instead of editing CHANGELOG.md, so
two open pull requests never change the same file. A file holds one or more Keep a Changelog sections:

    ### Fixed
    - **Short title** (`skill`): what changed for users.

scripts/changelog.py checks the files, previews the Unreleased section and, for a release, moves the entries that
are still in CHANGELOG.md's Unreleased section and every file into a dated section, then deletes the files.
"""

import re
from pathlib import Path

DIRECTORY = "changelog.d"
SECTIONS = ["Added", "Changed", "Deprecated", "Removed", "Fixed", "Security"]
FILE_NAME = re.compile(r"^[1-9]\d*-[a-z0-9]+(?:-[a-z0-9]+)*\.md$")
REPOSITORY = "https://github.com/lr-timbraun/liferay-demo-agents"


def parse_entries(lines):
    """{section: [entry, ...]} and the problems of a block of '### Section' headings and '- ' entries.

    An entry is a '- ' line with the indented or non-blank lines that continue it. Text before the first heading
    or outside an entry is a problem.
    """
    sections, problems = {}, []
    section, entry = None, None
    for number, line in enumerate(lines, 1):
        heading = re.match(r"^###\s+(.+?)\s*$", line)
        if heading:
            section, entry = heading.group(1), None
            if section not in SECTIONS:
                problems.append(f"line {number}: unknown section '{section}' (use one of {', '.join(SECTIONS)})")
            sections.setdefault(section, [])
        elif line.startswith(("- ", "* ")):
            if section is None:
                problems.append(f"line {number}: entry before the first '### <section>' heading")
                section = ""
                sections.setdefault(section, [])
            entry = "- " + line[2:].rstrip()
            sections[section].append(entry)
        elif not line.strip():
            entry = None
        elif entry is not None:
            sections[section][-1] += "\n" + line.rstrip()
        else:
            problems.append(f"line {number}: text outside an entry: {line.strip()[:60]}")
    for name, entries in sections.items():
        if not entries and name:
            problems.append(f"section '{name}' has no entries")
    return sections, problems


def check_file(name, text):
    """The problems of one changelog file."""
    problems = []
    if not FILE_NAME.match(name):
        problems.append("name it <issue number>-<slug>.md, lower case, e.g. 356-search-results.md")
    sections, found = parse_entries(text.splitlines())
    problems += found
    if not any(sections.values()):
        problems.append("no entries: add a '### <section>' heading and at least one '- ' line")
    return problems


def read_files(directory):
    """[(name, text)] of the changelog files in directory, sorted by issue number then name."""
    folder = Path(directory)
    if not folder.is_dir():
        return []
    files = [p for p in folder.iterdir() if p.is_file() and p.suffix == ".md" and p.name != "README.md"]
    return [(p.name, p.read_text(encoding="utf-8")) for p in sorted(files, key=lambda p: sort_key(p.name))]


def sort_key(name):
    match = re.match(r"^(\d+)", name)
    return (int(match.group(1)) if match else 0, name)


def unreleased_bounds(changelog):
    """(start, end) line indexes of the Unreleased section's body; ValueError when it is missing."""
    lines = changelog.splitlines()
    for start, line in enumerate(lines):
        if re.match(r"^## \[Unreleased\]\s*$", line):
            end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
            return start + 1, end
    raise ValueError("CHANGELOG.md has no '## [Unreleased]' section")


def merge(changelog, files):
    """{section: entries} of the Unreleased section plus every file, in Keep a Changelog order."""
    lines = changelog.splitlines()
    start, end = unreleased_bounds(changelog)
    body = [line for line in lines[start:end] if not re.match(r"^\[[^\]]+\]:\s", line)]
    merged, _ = parse_entries(body)
    for _, text in files:
        sections, _ = parse_entries(text.splitlines())
        for name, entries in sections.items():
            merged.setdefault(name, []).extend(entries)
    order = SECTIONS + [name for name in merged if name not in SECTIONS]
    return {name: merged[name] for name in order if merged.get(name)}


def render(sections):
    """The Markdown of {section: entries}, sections separated by a blank line."""
    return "\n\n".join(f"### {name}\n" + "\n".join(entries) for name, entries in sections.items())


def release(changelog, files, version, date):
    """CHANGELOG.md with the Unreleased entries and the files moved into a '## [version] - date' section."""
    if re.search(rf"^## \[{re.escape(version)}\]", changelog, re.M):
        raise ValueError(f"CHANGELOG.md already has a {version} section")
    sections = merge(changelog, files)
    if not sections:
        raise ValueError("nothing to release: the Unreleased section and changelog.d/ have no entries")
    lines = changelog.splitlines()
    start, end = unreleased_bounds(changelog)
    previous = re.search(r"^## \[(\d+\.\d+\.\d+)\] - \d{4}-\d\d-\d\d", changelog, re.M)
    new = lines[: start - 1] + [
        "## [Unreleased]",
        "",
        f"## [{version}] - {date}",
        "",
        *render(sections).splitlines(),
        "",
    ]
    rest = lines[end:]
    text = "\n".join(new + rest).rstrip("\n") + "\n"
    if previous:
        link = f"[{version}]: {REPOSITORY}/compare/v{previous.group(1)}...v{version}"
        first_link = re.search(r"^\[\d+\.\d+\.\d+\]: ", text, re.M)
        if first_link:
            text = text[: first_link.start()] + link + "\n" + text[first_link.start() :]
        else:
            text += "\n" + link + "\n"
    return text
