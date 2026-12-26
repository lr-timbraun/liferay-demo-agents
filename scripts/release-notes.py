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
  vX.Y.Z-rc.N   a release candidate: the tagged commit is on release/X.Y.Z (or, before #569, on develop), both
                manifests say X.Y.Z-dev.<n> (the release it leads to), and the Unreleased section or changelog.d/ has entries. The notes are the Unreleased section
                with the changelog.d/ files merged in (#367).

Everything is read from the tagged (or given) commit, so the working tree doesn't matter.

  python scripts/release-notes.py <tag>                  Check the tag; print the notes.
  python scripts/release-notes.py <tag> --notes <file>   Check the tag; write the notes into <file>.
  python scripts/release-notes.py <tag> --remote <name>  Look up master, develop and release/X.Y.Z on that remote
                                                         (default origin).
  python scripts/release-notes.py --head <rev>           Check a commit before its tag exists (#562): the head of a
                                                         pull request into master, as the release vX.Y.Z its manifests
                                                         name. The same rules as for a vX.Y.Z tag, except that the
                                                         commit isn't on master yet; the tag must not exist yet and
                                                         the runs count up to 7 days before today. The Release gate
                                                         workflow runs it on every pull request into master.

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


def release_problems(
    version, manifest_versions, changelog, compatibility, supported, date, in_release, changed_since, what="tag"
):
    """(problems, changelog section) of a release X.Y.Z: the rules a vX.Y.Z tag and a pull request into master share.

    Both manifests say the version, CHANGELOG.md has a dated section with entries, and the suite gate passes
    (suite_runs.gate_problems, #189, #553). what names the checked commit in messages ("tag" or "head").
    """
    problems = []
    for path, found in manifest_versions.items():
        if found != version:
            problems.append(f"{path} has version {found!r}, the {what} says {version!r}")
    section = changelog_section(changelog, version)
    if section is None:
        problems.append(f"CHANGELOG.md has no '## [{version}] - <date>' section")
    elif not re.search(rf"^## \[{re.escape(version)}\] - \d{{4}}-\d\d-\d\d\s*$", changelog, re.M):
        problems.append(f"CHANGELOG.md's '## [{version}]' heading has no date (## [{version}] - YYYY-MM-DD)")
    elif not has_entries(section):
        problems.append(f"CHANGELOG.md's {version} section has no entries")
    if compatibility is None:
        problems.append(
            f"the {'tagged' if what == 'tag' else 'head'} commit has no COMPATIBILITY.md: no suite run is recorded"
        )
    elif not supported:
        problems.append(
            f"the {'tagged' if what == 'tag' else 'head'} commit's lib/lda/requirements.py has no SUPPORTED_VERSIONS"
        )
    else:
        problems += suite_runs.gate_problems(compatibility, supported, date, in_release, changed_since)
    return problems, section


def check_head(
    head, manifest_versions, changelog, tag_exists, compatibility, supported, date, in_release, changed_since
):
    """(problems, notes) for a commit that is to become a release, before its tag exists: the head of a pull request
    into master (#562). The version comes from the manifests; the rules are the tag's (release_problems), except that
    the commit isn't on master yet. The tag vX.Y.Z must not exist yet: a pull request into master is a new release."""
    versions = set(manifest_versions.values())
    if len(versions) != 1:
        shown = ", ".join(f"{path} says {found!r}" for path, found in manifest_versions.items())
        return [f"{head}: the manifests disagree on the version ({shown})"], None
    version = versions.pop()
    if not re.fullmatch(r"\d+\.\d+\.\d+", str(version)):
        return [
            f"{head}: the manifests say {version!r}, not a release version X.Y.Z: a pull request into master is a "
            "release (release/X.Y.Z) or a hotfix (fix/...) that sets the release version"
        ], None
    problems = []
    if tag_exists(f"v{version}"):
        problems.append(f"the tag v{version} exists already: a release or hotfix sets the next version")
    found, section = release_problems(
        version, manifest_versions, changelog, compatibility, supported, date, in_release, changed_since, "head"
    )
    return problems + found, section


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
    on_release_branch=False,
):
    """(problems, notes, prerelease) for a tag, given what the tagged commit holds and where it is.

    on_develop, on_release_branch: whether the tagged commit is on develop, or on release/X.Y.Z of the tag's version
    (#569: release candidates are tagged on the release branch; earlier ones on develop).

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
        found, section = release_problems(
            version, manifest_versions, changelog, compatibility, supported, tag_date, in_release, changed_since, "tag"
        )
        return problems + found, section, False
    if not on_develop and not on_release_branch:
        problems.append(
            f"{tag} is neither on release/{version} nor on develop: tag release candidates on release/{version}"
        )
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


def _manifests(rev):
    found = {}
    for path in MANIFESTS:
        shown = _git("show", f"{rev}:{path}")
        found[path] = json.loads(shown.stdout).get("version") if shown.returncode == 0 else None
    return found


def _show(rev, path):
    """The text of path in rev; None when rev has no such file."""
    shown = _git("show", f"{rev}:{path}")
    return shown.stdout if shown.returncode == 0 else None


def _report(problems):
    for problem in problems:
        print(f"release-notes: {problem}", file=sys.stderr)
    return 1


def _check_head(head):
    """The --head mode: check a commit that is to become a release, before its tag exists (#562)."""
    commit = _git("rev-parse", "--verify", "--quiet", f"{head}^{{commit}}").stdout.strip()
    if not commit:
        sys.exit(f"release-notes: no commit {head!r} (fetch it first)")
    requirements = _show(commit, "lib/lda/requirements.py")
    problems, _ = check_head(
        head,
        _manifests(commit),
        _show(commit, "CHANGELOG.md") or "",
        tag_exists=lambda tag: _git("rev-parse", "--verify", "--quiet", f"refs/tags/{tag}").returncode == 0,
        compatibility=_show(commit, "COMPATIBILITY.md"),
        supported=supported_labels(requirements) if requirements is not None else None,
        date=datetime.date.today(),
        in_release=lambda tested: _is_ancestor(tested, commit),
        changed_since=lambda tested: _changed_files(tested, commit),
    )
    if problems:
        return _report(problems)
    version = _manifests(commit)[MANIFESTS[0]]
    print(f"{head} ({commit[:12]}) passes the release gate as v{version}: it may be merged into master and tagged")
    return 0


def main(argv):
    parser = argparse.ArgumentParser(description="Check a release tag and write its release notes.")
    parser.add_argument("tag", nargs="?")
    parser.add_argument(
        "--head",
        metavar="REV",
        help="instead of a tag, check this commit (the head of a pull request into master) as the release its "
        "manifests name, before the tag exists",
    )
    parser.add_argument("--notes", help="write the notes into this file instead of printing them")
    parser.add_argument("--remote", default="origin", help="remote whose master and develop to check (origin)")
    args = parser.parse_args(argv)
    if bool(args.tag) == bool(args.head):
        parser.error("give either a tag or --head REV")
    if args.head:
        return _check_head(args.head)

    if _git("rev-parse", "--verify", "--quiet", f"{args.tag}^{{commit}}").returncode != 0:
        sys.exit(f"release-notes: no tag {args.tag!r} (fetch tags first)")
    manifests = _manifests(args.tag)
    changelog = _git("show", f"{args.tag}:CHANGELOG.md").stdout
    files = []
    listed = _git("ls-tree", "--name-only", f"{args.tag}", f"{changelog_files.DIRECTORY}/")
    for path in sorted(listed.stdout.split(), key=lambda p: changelog_files.sort_key(Path(p).name)):
        if path.endswith(".md") and Path(path).name != "README.md":
            files.append((Path(path).name, _git("show", f"{args.tag}:{path}").stdout))
    requirements = _show(args.tag, "lib/lda/requirements.py")
    problems, notes, prerelease = check(
        args.tag,
        manifests,
        changelog,
        on_master=_is_ancestor(args.tag, f"{args.remote}/master"),
        on_develop=_is_ancestor(args.tag, f"{args.remote}/develop"),
        on_release_branch=bool(parse_tag(args.tag))
        and _is_ancestor(args.tag, f"{args.remote}/release/{parse_tag(args.tag)[0]}"),
        files=files,
        compatibility=_show(args.tag, "COMPATIBILITY.md"),
        supported=supported_labels(requirements) if requirements is not None else None,
        tag_date=_tag_date(args.tag),
        in_release=lambda commit: _is_ancestor(commit, args.tag),
        changed_since=lambda commit: _changed_files(commit, args.tag),
    )
    if problems:
        return _report(problems)
    if args.notes:
        Path(args.notes).write_text(notes + "\n", encoding="utf-8")
        print(f"{args.tag}: {'pre-release' if prerelease else 'release'}, notes written to {args.notes}")
    else:
        print(notes)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
