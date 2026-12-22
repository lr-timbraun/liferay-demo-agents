#!/usr/bin/env python3
"""
Checks a release tag and writes its release notes (#69). The GitHub Action .github/workflows/release.yml runs it for
every pushed v* tag and publishes the GitHub Release only when it passes; maintainers can run it before pushing a tag.

  vX.Y.Z        a release: the tagged commit is on master, both manifests say X.Y.Z, CHANGELOG.md has a
                "## [X.Y.Z] - <date>" section with entries, and the "Suite runs" table of COMPATIBILITY.md has a
                passing run of the version test suite and of the agent test suite on every supported Liferay version
                (SUPPORTED_VERSIONS), at most 7 days older than the tag, on a commit in the tag's history after which
                only results and release files changed (#553), and no skill fails on a supported version (#189). The
                notes are the changelog section.
  vX.Y.Z-rc.N   a release candidate: the tagged commit is on develop, both manifests say X.Y.Z-dev.<n> (the release it
                leads to), and the Unreleased section or changelog.d/ has entries. The notes are the Unreleased section
                with the changelog.d/ files merged in (#367).

Everything is read from the tagged commit, so the working tree doesn't matter.

  python scripts/release-notes.py <tag>                  Check the tag; print the notes.
  python scripts/release-notes.py <tag> --notes <file>   Check the tag; write the notes into <file>.
  python scripts/release-notes.py <tag> --remote <name>  Look up master and develop on that remote (default origin).

Exit code 1 and one line per problem when the tag doesn't qualify.
"""

import argparse
import ast
import datetime
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import changelog as changelog_files
from lda import suite_runs

for _stream in (sys.stdout, sys.stderr):  # UTF-8 console output, also on Windows
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]

MANIFESTS = ["gemini-extension.json", ".claude-plugin/plugin.json"]
TAG_RE = re.compile(r"^v(?P<version>\d+\.\d+\.\d+)(?:-rc\.(?P<rc>[1-9]\d*))?$")


def parse_tag(tag):
    """(version, rc number or None) of a release tag; None if the tag is neither vX.Y.Z nor vX.Y.Z-rc.N."""
    match = TAG_RE.match(tag)
    if not match:
        return None
    return match["version"], int(match["rc"]) if match["rc"] else None


def changelog_section(text, name):
    """The body of the '## [name]' section of a Keep a Changelog file, without its heading; None if it's missing."""
    lines = text.splitlines()
    heading = re.compile(rf"^## \[{re.escape(name)}\](?:\s+-\s+\d{{4}}-\d\d-\d\d)?\s*$")
    for start, line in enumerate(lines):
        if heading.match(line):
            end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
            # Link definitions at the end of the file ([1.0.0]: https://...) belong to no section.
            body = [line for line in lines[start + 1 : end] if not re.match(r"^\[[^\]]+\]:\s", line)]
            return "\n".join(body).strip()
    return None


def has_entries(section):
    return bool(section) and any(line.lstrip().startswith(("- ", "* ")) for line in section.splitlines())


def supported_labels(requirements_source):
    """The version labels of SUPPORTED_VERSIONS in the text of lib/lda/requirements.py; None if it has no such list."""
    for node in ast.parse(requirements_source).body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "SUPPORTED_VERSIONS" for t in node.targets):
            return [item["version"] for item in ast.literal_eval(node.value)]
    return None


def check(
    tag,
    manifest_versions,
    changelog,
    on_master,
    on_develop,
    files=(),
    compatibility=None,
    supported=None,
    tag_date=None,
    in_release=None,
    changed_since=None,
):
    """(problems, notes, prerelease) for a tag, given what the tagged commit holds and where it is.

    files: [(name, text)] of the tagged commit's changelog.d/ files, merged into a release candidate's notes.
    compatibility, supported, tag_date, in_release, changed_since: for a release, the tagged commit's COMPATIBILITY.md,
    its supported version labels, the tag's date, a function that says whether a commit is in the tag's history and one
    that lists the paths that differ between a commit and the tag (the suite gate).
    """
    parsed = parse_tag(tag)
    if not parsed:
        return [f"'{tag}' is not a release tag: use vX.Y.Z or vX.Y.Z-rc.N"], None, False
    version, rc = parsed
    problems = []
    if rc is None:
        if not on_master:
            problems.append(f"{tag} is not on master: tag the merge commit of the release pull request")
        for path, found in manifest_versions.items():
            if found != version:
                problems.append(f"{path} has version {found!r}, the tag says {version!r}")
        section = changelog_section(changelog, version)
        if section is None:
            problems.append(f"CHANGELOG.md has no '## [{version}] - <date>' section")
        elif not re.search(rf"^## \[{re.escape(version)}\] - \d{{4}}-\d\d-\d\d\s*$", changelog, re.M):
            problems.append(f"CHANGELOG.md's '## [{version}]' heading has no date (## [{version}] - YYYY-MM-DD)")
        elif not has_entries(section):
            problems.append(f"CHANGELOG.md's {version} section has no entries")
        if compatibility is None:
            problems.append("the tagged commit has no COMPATIBILITY.md: no suite run is recorded")
        elif not supported:
            problems.append("the tagged commit's lib/lda/requirements.py has no SUPPORTED_VERSIONS")
        else:
            problems += suite_runs.gate_problems(compatibility, supported, tag_date, in_release, changed_since)
        return problems, section, False
    if not on_develop:
        problems.append(f"{tag} is not on develop: release candidates are tagged on develop")
    for path, found in manifest_versions.items():
        if not re.fullmatch(rf"{re.escape(version)}-dev(\.\d+)?", str(found)):
            problems.append(f"{path} has version {found!r}; a release candidate for {version} needs {version}-dev.<n>")
    try:
        section = changelog_files.render(changelog_files.merge(changelog, list(files)))
    except ValueError:
        section = None
    if not has_entries(section):
        problems.append("CHANGELOG.md's Unreleased section and changelog.d/ have no entries")
    notes = f"Release candidate {rc} for LDA {version}. Not a release: install it only to test.\n\n{section or ''}"
    return problems, notes.strip(), True


def _git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)


def _is_ancestor(tag, branch):
    return _git("merge-base", "--is-ancestor", f"{tag}^{{commit}}", branch).returncode == 0


def _changed_files(commit, tag):
    """The paths that differ between a tested commit and the tag (#553)."""
    return _git("diff", "--name-only", commit, f"{tag}^{{commit}}").stdout.split()


def _tag_date(tag):
    """The tag's date: when an annotated tag was made, or the date of a lightweight tag's commit."""
    shown = _git("for-each-ref", "--format=%(creatordate:short)", f"refs/tags/{tag}").stdout.strip()
    return datetime.date.fromisoformat(shown) if shown else datetime.date.today()


def main(argv):
    parser = argparse.ArgumentParser(description="Check a release tag and write its release notes.")
    parser.add_argument("tag")
    parser.add_argument("--notes", help="write the notes into this file instead of printing them")
    parser.add_argument("--remote", default="origin", help="remote whose master and develop to check (origin)")
    args = parser.parse_args(argv)

    if _git("rev-parse", "--verify", "--quiet", f"{args.tag}^{{commit}}").returncode != 0:
        sys.exit(f"release-notes: no tag {args.tag!r} (fetch tags first)")
    manifests = {}
    for path in MANIFESTS:
        shown = _git("show", f"{args.tag}:{path}")
        manifests[path] = json.loads(shown.stdout).get("version") if shown.returncode == 0 else None
    changelog = _git("show", f"{args.tag}:CHANGELOG.md").stdout
    files = []
    listed = _git("ls-tree", "--name-only", f"{args.tag}", f"{changelog_files.DIRECTORY}/")
    for path in sorted(listed.stdout.split(), key=lambda p: changelog_files.sort_key(Path(p).name)):
        if path.endswith(".md") and Path(path).name != "README.md":
            files.append((Path(path).name, _git("show", f"{args.tag}:{path}").stdout))
    compatibility = _git("show", f"{args.tag}:COMPATIBILITY.md")
    requirements = _git("show", f"{args.tag}:lib/lda/requirements.py")
    problems, notes, prerelease = check(
        args.tag,
        manifests,
        changelog,
        on_master=_is_ancestor(args.tag, f"{args.remote}/master"),
        on_develop=_is_ancestor(args.tag, f"{args.remote}/develop"),
        files=files,
        compatibility=compatibility.stdout if compatibility.returncode == 0 else None,
        supported=supported_labels(requirements.stdout) if requirements.returncode == 0 else None,
        tag_date=_tag_date(args.tag),
        in_release=lambda commit: _is_ancestor(commit, args.tag),
        changed_since=lambda commit: _changed_files(commit, args.tag),
    )
    if problems:
        for problem in problems:
            print(f"release-notes: {problem}", file=sys.stderr)
        return 1
    if args.notes:
        Path(args.notes).write_text(notes + "\n", encoding="utf-8")
        print(f"{args.tag}: {'pre-release' if prerelease else 'release'}, notes written to {args.notes}")
    else:
        print(notes)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
