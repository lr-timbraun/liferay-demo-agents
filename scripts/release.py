#!/usr/bin/env python3
"""
Makes an LDA release from its release candidates (#569): the mechanical steps of CONTRIBUTING.md, "Versions, changelog
and releases". For the maintainer: it creates tags, which only the maintainer may push.

  python scripts/release.py X.Y.Z --candidate    Cut release/X.Y.Z from develop (the first time) and tag the next
                                                 candidate vX.Y.Z-rc.N on its head; push both and publish the
                                                 candidate's pre-release.
  python scripts/release.py X.Y.Z                Prepare the release from the last candidate: in a worktree of
                                                 release/X.Y.Z, commit the candidate's suite results (from the
                                                 checkout tests/release_suites.py ran in), set X.Y.Z in both
                                                 manifests, release the changelog (its own commit), merge master
                                                 with -X ours; check that only results, changelog and version differ
                                                 from the candidate and that the release gate passes; run
                                                 scripts/check.py, push, and open the pull request into master.
  python scripts/release.py X.Y.Z --finish       After that pull request is merged: tag vX.Y.Z on its merge commit
                                                 and push the tag (the Release workflow publishes the release), then
                                                 open the pull request that brings the changelog and the suite results
                                                 to develop.

Options: --dry-run does the local work (in a worktree) and checks, but pushes nothing, tags nothing and opens no pull
request; it prints those commands instead. --issue N adds "Refs #N" to commits and pull requests. --results <dir> is
the candidate's suite checkout (default: tests/release_suites.py's). --merge-commit <sha> names the merge commit for
--finish instead of looking up the pull request. --repo <dir> runs on another clone (default: this one).
Tags are checked on the remote, not only in the clone: a tag whose push failed is pushed on the next run (#634).
The release and --finish refuse while a fix on the release branch isn't on develop (#635; --skip-fix-check). Every
push runs the pre-push checks with their output shown; --candidate pushes a new branch and its tag at once (#636).
--candidate first compares the candidate's supported Liferay versions with today's releases and refuses when they are
out of date (#623); --skip-release-checks goes on without it.

The maintainer merges the two pull requests; nothing else is done by hand. Patch releases (fix/* into master) don't use
this script: they have no candidate (CONTRIBUTING.md).
"""

import argparse
import ast
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import suite_runs

for _stream in (sys.stdout, sys.stderr):  # UTF-8 console output, also on Windows
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
MANIFESTS = ["gemini-extension.json", ".claude-plugin/plugin.json"]
CANDIDATES = Path.home() / "lda-test-workspaces" / "candidates"  # tests/release_suites.py's checkouts
# The files the suites write (tests/versions/run.py, RUN_OUTPUTS)
RUN_OUTPUTS = ("COMPATIBILITY.md", "tests/versions/results/", "tests/agents/results/", "tests/agents/RESULTS.md")
SKIP_MARKER = "[" + "skip ci" + "]"  # GitHub's marker; spelled in two parts so this file never carries it whole


def _release_notes():
    """scripts/release-notes.py as a module: its release gate (check_head) is the one a pull request into master and
    the tag pass (#562)."""
    spec = importlib.util.spec_from_file_location("release_notes", Path(__file__).with_name("release-notes.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ReleaseError(Exception):
    """A step failed or a check refused: the message says why and what to do."""


# --- Pure helpers (unit-tested) --------------------------------------------------------------------------------------


def valid_version(version):
    return re.fullmatch(r"\d+\.\d+\.\d+", version or "") is not None


def candidates(tags, version):
    """[(n, tag)] of the release candidates vX.Y.Z-rc.N among tags, by N."""
    found = []
    for tag in tags:
        match = re.fullmatch(rf"v{re.escape(version)}-rc\.([1-9]\d*)", tag.strip())
        if match:
            found.append((int(match[1]), tag.strip()))
    return sorted(found)


def newest_candidate(tags, version):
    found = candidates(tags, version)
    return found[-1][1] if found else None


def next_candidate(tags, version):
    found = candidates(tags, version)
    return f"v{version}-rc.{found[-1][0] + 1 if found else 1}"


def set_version(manifest_text, version):
    """A manifest's JSON text with its "version" set, everything else unchanged. Raises ReleaseError without one."""
    text, count = re.subn(r'("version"\s*:\s*")[^"]*(")', rf"\g<1>{version}\g<2>", manifest_text, count=1)
    if not count:
        raise ReleaseError('a manifest has no "version"')  # builder-only
    return text


def _status_path(line):
    """The path of a `git status --porcelain` line (the new one of a rename)."""
    path = line[3:].strip().strip('"')
    return path.split(" -> ", 1)[1] if " -> " in path else path


def result_paths(status_lines):
    """The suites' output files among `git status --porcelain` lines (what a suite run changed)."""
    return [_status_path(line) for line in status_lines if line.strip() and _status_path(line).startswith(RUN_OUTPUTS)]


def other_changes(status_lines):
    """Changed paths that are not the suites' outputs: the checkout is no longer the candidate."""
    return [
        _status_path(line) for line in status_lines if line.strip() and not _status_path(line).startswith(RUN_OUTPUTS)
    ]


def commit_message(summary, body, issue=None):
    footer = f"\n\nRefs #{issue}" if issue else ""
    return f"{summary}\n\n{body}{footer}\n"


def release_commits(log_lines, version):
    """The hashes of the commits that the release branch adds and develop needs too (the changelog and the suite results),
    oldest first, from `git log --reverse --format=%H %s` lines."""
    wanted = (f"chore(release): changelog for {version}", f"test(repo): suite results of v{version}-rc.")
    picked = []
    for line in log_lines:
        sha, _, subject = line.partition(" ")
        if subject.startswith(wanted):
            picked.append(sha)
    return picked


def needs_dispatch(commit_message_text):
    """Whether a tag on this commit starts no push workflow: the commit's message carries the skip marker (#561)."""
    return SKIP_MARKER in commit_message_text


# --- Git -------------------------------------------------------------------------------------------------------------


class Repo:
    """Runs git and other commands in a clone; with dry_run, remote-changing commands are printed instead."""

    def __init__(self, path, dry_run, remote="origin"):
        self.path = Path(path).resolve()
        self.dry_run = dry_run
        self.remote = remote

    def git(self, *args, cwd=None, check=True):
        result = subprocess.run(
            ["git", *args], cwd=cwd or self.path, capture_output=True, text=True, encoding="utf-8", errors="replace"
        )
        if check and result.returncode != 0:
            raise ReleaseError(f"git {' '.join(args)} failed:\n{(result.stdout + result.stderr).strip()}")
        return result.stdout.rstrip()  # not strip(): porcelain lines start with a space

    def ok(self, *args, cwd=None):
        return subprocess.run(["git", *args], cwd=cwd or self.path, capture_output=True).returncode == 0

    def remote_change(self, argv, cwd=None):
        """Runs a command that changes something outside this clone (push, tag push, pull request, workflow run)."""
        shown = " ".join(str(a) for a in argv)
        if self.dry_run:
            print(f"  dry run, not run: {shown}")
            return ""
        print(f"  $ {shown}")
        if [str(a) for a in argv[:2]] == ["git", "push"]:
            # The pre-push hook runs scripts/check.py (about 2 minutes): show its output instead of capturing it, so
            # the script never looks hung (#636). The hook checks this clone's checkout, not the pushed commits.
            print(f"  the pre-push checks run in {self.path} (about 2 minutes)", flush=True)
            if subprocess.run([str(a) for a in argv], cwd=cwd or self.path).returncode != 0:
                raise ReleaseError(f"{shown} failed (its output is above)")
            return ""
        result = subprocess.run(
            [str(a) for a in argv], cwd=cwd or self.path, capture_output=True, text=True, encoding="utf-8"
        )
        if result.returncode != 0:
            raise ReleaseError(f"{shown} failed:\n{(result.stdout + result.stderr).strip()}")
        return result.stdout.rstrip()  # not strip(): porcelain lines start with a space

    def commit_of(self, ref):
        return self.git("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}", check=False)

    def tags(self):
        return self.git("tag", "--list", "v*").split()

    def remote_tag_commit(self, tag):
        """The commit tag names on the remote, or "" when the remote has no such tag (#634). An annotated tag's line
        ends in ^{}: the commit it points to, not the tag object."""
        out = self.git("ls-remote", "--tags", self.remote, f"refs/tags/{tag}", f"refs/tags/{tag}^{{}}")
        refs = dict(reversed(line.split("\t", 1)) for line in out.splitlines() if "\t" in line)
        return refs.get(f"refs/tags/{tag}^{{}}") or refs.get(f"refs/tags/{tag}", "")

    def worktree(self, name, branch, start):
        """A fresh worktree worktrees/<name> on a new local branch from start."""
        path = self.path / "worktrees" / name
        if path.exists():
            raise ReleaseError(f"{path} exists from an earlier run: remove it (git worktree remove --force {path})")
        self.git("worktree", "add", "-B", branch, str(path), start)
        return path


def _python(script, *args, cwd):
    result = subprocess.run(
        [sys.executable, str(Path(cwd) / script), *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8"
    )
    return result.returncode, (result.stdout + result.stderr).strip()


def publish_tag(repo, tag, commit, also=()):
    """Makes tag name commit in this clone and on the remote (#634). The local clone alone doesn't say whether a tag
    was published: a tag is created before its push, and the push can fail (ruleset, network, hook). Returns whether
    the tag was pushed now, so that the caller knows a push workflow starts. also: more refspecs for the same push
    (the release branch a candidate cuts), so that the pre-push checks run once (#636)."""
    local = repo.commit_of(tag)
    remote = repo.remote_tag_commit(tag)
    for where, found in (("in this clone", local), (f"on {repo.remote}", remote)):
        if found and found != commit:
            raise ReleaseError(f"{tag} exists {where} on {found[:12]}, not {commit[:12]}: find out why before going on")
    if remote:
        print(f"{tag} is on {repo.remote} already ({commit[:12]}): nothing to push")
        if also:
            repo.remote_change(["git", "push", repo.remote, *also])
        return False
    if local:
        print(f"{tag} exists in this clone but not on {repo.remote}: pushing it")
    else:
        print(f"Tagging {tag} on {commit[:12]}")
        if not repo.dry_run:
            repo.git("tag", tag, commit)
    repo.remote_change(["git", "push", repo.remote, *also, f"refs/tags/{tag}"])
    return True


def is_release_commit(subject):
    """A commit the release process makes itself (version, changelog, suite results, master's history), not a fix."""
    return subject.startswith(("chore(release):", "test(repo): suite results of "))


def missing_fixes(repo, release_head, master):
    """'<sha> <subject>' of the fixes on the release branch whose change isn't on develop (#635). A fix for a
    candidate's finding goes into release/X.Y.Z first and into develop by a second pull request; until that one is
    merged, the release's commits may not apply to develop, and develop lacks the fix. Compared by patch id (git
    cherry); commits from master (as it was before the release merge: master's history merged into the release
    branch, and any hotfix) don't count."""
    develop = f"{repo.remote}/develop"
    base = repo.git("merge-base", release_head, develop)
    exclude = [f"^{master}"] if master and repo.commit_of(master) else []
    fixes = {}
    for line in repo.git("log", "--no-merges", "--format=%H %s", f"{base}..{release_head}", *exclude).splitlines():
        sha, _, subject = line.partition(" ")
        if not is_release_commit(subject):
            fixes[sha] = subject
    missing = [line[2:] for line in repo.git("cherry", develop, release_head, base).splitlines() if line[:2] == "+ "]
    return [f"{sha[:12]} {fixes[sha]}" for sha in missing if sha in fixes]


def check_fixes_on_develop(repo, release_head, version, master):
    missing = missing_fixes(repo, release_head, master)
    if missing:
        raise ReleaseError(
            f"release/{version} has fixes whose change isn't on develop yet: {'; '.join(missing)}. Merge their pull "
            "requests into develop first (CONTRIBUTING.md, Release candidates); --skip-fix-check when a fix reached "
            "develop in another form"
        )
    print(f"Every fix on release/{version} is on develop")


def _script(name):
    """scripts/<name>.py as a module (check-liferay-releases, check-ldm-releases)."""
    module_name = name.replace("-", "_")  # not a language key
    spec = importlib.util.spec_from_file_location(module_name, Path(__file__).with_name(f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def requirements_at(repo, commit):
    """SUPPORTED_VERSIONS and TESTED_LDM_VERSION as lib/lda/requirements.py names them in commit: the candidate's
    lists, not this checkout's."""
    tree = ast.parse(repo.git("show", f"{commit}:lib/lda/requirements.py"))
    found = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            if node.targets[0].id in ("SUPPORTED_VERSIONS", "TESTED_LDM_VERSION"):
                found[node.targets[0].id] = ast.literal_eval(node.value)
    return found["SUPPORTED_VERSIONS"], found["TESTED_LDM_VERSION"]


def _check_issues(repo):
    """'#N (title)' of the open issues the release checks opened (label release-check), or [] when gh can't say."""
    listed = subprocess.run(
        ["gh", "issue", "list", "--state", "open", "--label", "release-check", "--json", "number,title"],
        cwd=repo.path,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if listed.returncode != 0:
        return []
    return [f"#{item['number']} ({item['title']})" for item in json.loads(listed.stdout or "[]")]


def release_checks(repo, commit, liferay_tags=None, ldm_latest=None):
    """Before a candidate (#623): the supported Liferay versions in commit must be the ones the policy asks for today
    (scripts/check-liferay-releases.py), or the candidate would be tested on outdated patches; a newer LDM release
    than the tested one is only a warning, because the release run tests it (scripts/check-ldm-releases.py).
    liferay_tags() and ldm_latest() read Docker Hub and GitHub; tests pass their own."""
    from lda.ldm_version import label, parse
    from lda.liferay_version import supported_from_tags

    if liferay_tags is None or ldm_latest is None:
        import datetime

        year = datetime.date.today().year
        liferay_tags = liferay_tags or (
            lambda: _script("check-liferay-releases").fetch_tags([year - 1, year, year + 1])
        )
        ldm_latest = ldm_latest or (lambda: _script("check-ldm-releases").fetch_latest()[0])
    supported, tested_ldm = requirements_at(repo, commit)
    try:
        wanted = supported_from_tags(liferay_tags())
        latest = parse(ldm_latest())
    except (OSError, ValueError) as error:
        raise ReleaseError(
            f"can't run the release checks ({error}): retry, or pass --skip-release-checks to go on without them"
        ) from error
    if not wanted:
        raise ReleaseError("Docker Hub returned no Liferay release tags: retry, or pass --skip-release-checks")
    issues = _check_issues(repo)
    named = f" Open release check issues: {', '.join(issues)}." if issues else ""
    have = [item["tag"] for item in supported]
    if [item["tag"] for item in wanted] != have:
        raise ReleaseError(
            f"the supported Liferay versions in {commit[:12]} ({', '.join(i['version'] for i in supported)}) are not "
            f"the ones the policy asks for today ({', '.join(i['version'] for i in wanted)}).{named} Update them first "
            "(CONTRIBUTING.md, Release candidates, step 1): python scripts/check-liferay-releases.py shows the list."
        )
    print(f"Release checks: the supported Liferay versions are current ({', '.join(have)})")
    if latest and latest > parse(tested_ldm):
        print(
            f"  warning: LDM {label(latest)} is newer than the tested {tested_ldm}; run the suites with it, and raise "
            f"TESTED_LDM_VERSION after they pass.{named}"
        )
    else:
        print(f"Release checks: LDM {tested_ldm} is the latest release")


# --- The modes -------------------------------------------------------------------------------------------------------


def candidate(repo, version, issue=None, run_checks=True):
    """--candidate: cut release/X.Y.Z if it doesn't exist and tag the next candidate on its head."""
    branch = f"release/{version}"
    remote_branch = f"{repo.remote}/{branch}"
    head = repo.commit_of(remote_branch)
    cut = []
    if head and run_checks:
        release_checks(repo, head)
    if not head:
        head = repo.commit_of(f"{repo.remote}/develop")
        if not head:
            raise ReleaseError(f"no {repo.remote}/develop: fetch first")
        manifest = json.loads(repo.git("show", f"{head}:{MANIFESTS[1]}"))
        if not str(manifest.get("version", "")).startswith(f"{version}-dev"):
            raise ReleaseError(
                f"develop's manifests say {manifest.get('version')!r}, not {version}-dev.<n>: develop doesn't lead to "
                f"{version}. To plan it, set '{version}-dev' in both manifests in a pull request into develop."
            )
        if run_checks:
            release_checks(repo, head)
        print(f"Cutting {branch} from {repo.remote}/develop ({head[:12]}): pushed with the tag below")
        cut = [f"{head}:refs/heads/{branch}"]
    tags = repo.tags()
    on_head = [tag for _, tag in candidates(tags, version) if repo.commit_of(tag) == head]
    if on_head and repo.remote_tag_commit(on_head[-1]) == head:
        raise ReleaseError(f"the head of {branch} ({head[:12]}) is already {on_head[-1]}: merge a fix first")
    # a candidate tag on the head that never reached the remote (a failed push) is pushed, not replaced (#634)
    tag = on_head[-1] if on_head else next_candidate(tags, version)
    pushed = publish_tag(repo, tag, head, also=cut)
    if pushed and needs_dispatch(repo.git("log", "-1", "--format=%B", head)):
        print("The tagged commit is a version stamp commit, whose marker starts no workflow: starting it by hand")
        repo.remote_change(["gh", "workflow", "run", "release.yml", "--ref", branch, "-f", f"tag={tag}"])
    print(
        f"\nNext: python tests/release_suites.py {tag}. Fixes for findings go into {branch} (pull requests), then "
        f"into develop; then python scripts/release.py {version} --candidate for the next candidate."
    )
    return tag


def prepare(repo, version, results=None, issue=None, run_checks=True, fix_check=True):
    """The default mode: the release branch, ready to merge into master, and its pull request."""
    branch = f"release/{version}"
    head = repo.commit_of(f"{repo.remote}/{branch}")
    if not head:
        raise ReleaseError(f"no {repo.remote}/{branch}: cut it with --candidate first (and git fetch)")
    tag = newest_candidate(repo.tags(), version)
    if not tag:
        raise ReleaseError(f"no candidate v{version}-rc.N: tag one with --candidate")
    if repo.commit_of(tag) != head:
        raise ReleaseError(
            f"the newest candidate {tag} ({repo.commit_of(tag)[:12]}) is not the head of {branch} ({head[:12]}): "
            f"something was merged after it; tag the next candidate (--candidate) and test it"
        )
    if repo.commit_of(f"v{version}"):
        raise ReleaseError(f"the tag v{version} exists already")
    if fix_check:
        check_fixes_on_develop(repo, head, version, f"{repo.remote}/master")

    results = Path(results) if results else CANDIDATES / tag
    if not (results / ".git").exists():
        raise ReleaseError(f"no checkout {results}: run python tests/release_suites.py {tag}, or pass --results")
    if repo.git("rev-parse", "HEAD", cwd=results) != head:
        raise ReleaseError(f"{results} is not on {tag}: its suite results are not the candidate's")
    status = repo.git("status", "--porcelain", cwd=results).splitlines()
    changed = result_paths(status)
    if other_changes(status):
        raise ReleaseError(f"{results} has changes besides suite results: {', '.join(other_changes(status)[:5])}")
    if not changed:
        raise ReleaseError(f"{results} has no suite results: run python tests/release_suites.py {tag}")

    work = repo.worktree(f"release-{version}", branch, head)
    print(f"Release branch in {work}, from {tag}")
    for path in changed:
        source, target = results / path, work / path
        if source.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
        elif target.exists():
            target.unlink()
    repo.git("add", "-A", "--", *changed, cwd=work)
    repo.git(
        "commit",
        "-q",
        "-m",
        commit_message(
            f"test(repo): suite results of {tag}",
            f"The version test suite and the agent test suite on every supported version, on {tag}.",
            issue,
        ),
        cwd=work,
    )
    for path in MANIFESTS:
        file = work / path
        file.write_text(set_version(file.read_text(encoding="utf-8"), version), encoding="utf-8", newline="")
    repo.git("add", *MANIFESTS, cwd=work)
    repo.git(
        "commit", "-q", "-m", commit_message(f"chore(release): {version}", "Set the release version.", issue), cwd=work
    )
    code, output = _python("scripts/changelog.py", "--release", version, cwd=work)
    if code:
        raise ReleaseError(f"scripts/changelog.py --release {version} failed:\n{output}")
    repo.git("add", "-A", "--", "CHANGELOG.md", "changelog.d", cwd=work)
    repo.git(
        "commit",
        "-q",
        "-m",
        commit_message(
            f"chore(release): changelog for {version}",
            "Move the Unreleased entries and changelog.d/ into the dated release section.",
            issue,
        ),
        cwd=work,
    )
    master = f"{repo.remote}/master"
    if repo.commit_of(master) and not repo.ok("merge-base", "--is-ancestor", master, "HEAD", cwd=work):
        # master holds the previous release's merge commit and any hotfix, which develop lacks; everything on master
        # is on develop in its newest form, so conflicts keep the release branch's side
        repo.git(
            "merge",
            "-q",
            "-X",
            "ours",
            "--no-edit",
            "-m",
            commit_message(
                f"chore(release): bring master's history into {branch}", "Merge master with -X ours.", issue
            ),
            master,
            cwd=work,
        )
    problems = gate(repo, work, version, head)
    if problems:
        raise ReleaseError(
            "the release branch does not pass:\n  - " + "\n  - ".join(problems) + f"\n(the branch is in {work})"
        )
    print(f"The release branch passes the release gate as v{version}; only release files differ from {tag}.")
    if run_checks:
        code, output = _python("scripts/check.py", cwd=work)
        print(output.splitlines()[-1] if output else "")
        if code:
            raise ReleaseError(f"scripts/check.py failed in {work}:\n{output[-2000:]}")
    repo.remote_change(["git", "push", repo.remote, f"HEAD:refs/heads/{branch}"], cwd=work)
    body = (
        f"The release {version}, from the release candidate {tag}: the candidate's suite results, the version and the "
        f"changelog, and master's history merged in. Nothing else differs from {tag}.\n\n"
        "Merge it with a merge commit, then run `python scripts/release.py "
        f"{version} --finish`." + (f"\n\nRefs #{issue}" if issue else "")
    )
    repo.remote_change(
        [
            "gh",
            "pr",
            "create",
            "--base",
            "master",
            "--head",
            branch,
            "--title",
            f"chore(release): {version}",
            "--body",
            body,
        ],
        cwd=work,
    )
    print(f"\nNext: review and merge the pull request into master, then python scripts/release.py {version} --finish")
    return work


def gate(repo, work, version, candidate_commit):
    """Why the release branch in work may not go into master: code that differs from the candidate, or the release
    gate (release-notes.py's check_head, the rule the pull request's release-gate check and the tag apply)."""
    import datetime

    changed = repo.git("diff", "--name-only", candidate_commit, "HEAD", cwd=work).split()
    problems = [f"{path} differs from the candidate" for path in suite_runs.untested_changes(changed)]
    notes = _release_notes()

    def show(path):
        result = subprocess.run(
            ["git", "show", f"HEAD:{path}"], cwd=work, capture_output=True, text=True, encoding="utf-8"
        )
        return result.stdout if result.returncode == 0 else None

    manifests = {path: json.loads(show(path) or "{}").get("version") for path in MANIFESTS}
    requirements = show("lib/lda/requirements.py")
    found, _ = notes.check_head(
        "the release branch",
        manifests,
        show("CHANGELOG.md") or "",
        tag_exists=lambda tag: bool(repo.commit_of(tag)),
        compatibility=show("COMPATIBILITY.md"),
        supported=notes.supported_labels(requirements) if requirements else None,
        date=datetime.date.today(),
        in_release=lambda commit: repo.ok("merge-base", "--is-ancestor", commit, "HEAD", cwd=work),
        changed_since=lambda commit: repo.git("diff", "--name-only", commit, "HEAD", cwd=work).split(),
    )
    return problems + found


def finish(repo, version, merge_commit=None, issue=None, fix_check=True):
    """--finish: tag the merge commit and bring the changelog and suite results to develop."""
    branch = f"release/{version}"
    tag = f"v{version}"
    if not merge_commit:
        listed = subprocess.run(
            ["gh", "pr", "list", "--base", "master", "--head", branch, "--state", "merged", "--json", "mergeCommit"],
            cwd=repo.path,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        merged = json.loads(listed.stdout or "[]") if listed.returncode == 0 else []
        if not merged:
            raise ReleaseError(f"no merged pull request from {branch} into master (or pass --merge-commit)")
        merge_commit = merged[0]["mergeCommit"]["oid"]
    merge = repo.commit_of(merge_commit)
    if not merge:
        raise ReleaseError(f"no commit {merge_commit}: git fetch first")
    if not repo.ok("merge-base", "--is-ancestor", merge, f"{repo.remote}/master"):
        raise ReleaseError(f"{merge[:12]} is not on {repo.remote}/master")
    parents = repo.git("rev-list", "--parents", "-n", "1", merge).split()[1:]
    if len(parents) != 2:
        raise ReleaseError(f"{merge[:12]} is not a merge commit: merge the release pull request with a merge commit")
    for path in MANIFESTS:
        found = json.loads(repo.git("show", f"{merge}:{path}")).get("version")
        if found != version:
            raise ReleaseError(f"{merge[:12]}'s {path} says {found!r}, not {version}")
    if fix_check:
        check_fixes_on_develop(repo, parents[1], version, parents[0])  # master before the release merge
    rc = newest_candidate(repo.tags(), version)
    if not rc:
        raise ReleaseError(f"no candidate v{version}-rc.N to find the release commits from")
    # --first-parent: the release branch's own commits, not master's history that its merge brought in
    log = repo.git("log", "--first-parent", "--reverse", "--format=%H %s", f"{rc}..{parents[1]}").splitlines()
    picks = release_commits(log, version)
    if not picks:
        raise ReleaseError(f"found no changelog or suite results commit between {rc} and the release branch")
    work_branch = f"chore/{issue}-release-{version}-to-develop" if issue else f"chore/release-{version}-to-develop"
    work = repo.worktree(f"release-{version}-develop", work_branch, f"{repo.remote}/develop")
    for sha in picks:
        if not repo.ok("cherry-pick", "-x", sha, cwd=work):
            raise ReleaseError(
                f"cherry-picking {sha[:12]} onto develop conflicts, so nothing was tagged. Usually a fix's pull "
                f"request into develop isn't merged yet: merge it, remove {work} (git worktree remove --force) and run "
                "--finish again"
            )
    print(f"Cherry-picked {len(picks)} commit(s) onto develop in {work}")
    # the tag only after the cherry-picks applied: a conflict stops the release before anything is published (#635)
    publish_tag(repo, tag, merge)
    repo.remote_change(["git", "push", "-u", repo.remote, f"HEAD:refs/heads/{work_branch}"], cwd=work)
    body = (
        f"Brings the {version} changelog section and the suite results of the release to develop, cherry-picked from "
        f"the release branch (never the version: develop's next stamp moves on by itself now that {tag} exists)."
        + (f"\n\nRefs #{issue}" if issue else "")
    )
    repo.remote_change(
        [
            "gh",
            "pr",
            "create",
            "--base",
            "develop",
            "--head",
            work_branch,
            "--title",
            f"chore(release): bring the {version} changelog and suite results to develop",
            "--body",
            body,
        ],
        cwd=work,
    )
    print(
        f"\nNext: merge that pull request. The Release workflow publishes {tag}; check it with gh release view {tag}."
    )
    return work


def checkout_version(path):
    """(X, Y, Z) of the version the clone at path has checked out (its manifest), or None."""
    try:
        found = json.loads((Path(path) / MANIFESTS[1]).read_text(encoding="utf-8")).get("version", "")
    except (OSError, ValueError):
        return None
    match = re.match(r"(\d+)\.(\d+)\.(\d+)", str(found))
    return tuple(int(n) for n in match.groups()) if match else None


def main(argv=None):
    parser = argparse.ArgumentParser(description="Make an LDA release from its release candidates (#569).")
    parser.add_argument("version", help="the release, X.Y.Z")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--candidate", action="store_true", help="cut release/X.Y.Z if needed and tag the next candidate")
    mode.add_argument("--finish", action="store_true", help="tag the merged release and bring its changelog to develop")
    parser.add_argument("--dry-run", action="store_true", help="push, tag and open nothing; print those commands")
    parser.add_argument("--issue", type=int, help="the release's issue, for Refs lines")
    parser.add_argument("--results", help="the candidate's suite checkout (default: tests/release_suites.py's)")
    parser.add_argument("--merge-commit", help="--finish: the release pull request's merge commit")
    parser.add_argument("--repo", default=str(ROOT), help="the clone to work in (default: this one)")
    parser.add_argument("--remote", default="origin")
    parser.add_argument("--skip-checks", action="store_true", help="don't run scripts/check.py on the release branch")
    parser.add_argument(
        "--skip-fix-check",
        action="store_true",
        help="prepare and --finish: don't refuse release fixes whose change isn't on develop by patch id",
    )
    parser.add_argument(
        "--skip-release-checks",
        action="store_true",
        help="--candidate: don't compare the supported Liferay and tested LDM versions with today's releases",
    )
    args = parser.parse_args(argv)
    if not valid_version(args.version):
        parser.error("the version must be X.Y.Z")
    repo = Repo(args.repo, args.dry_run, args.remote)
    checked_out = checkout_version(repo.path)
    if checked_out and checked_out < tuple(int(n) for n in args.version.split(".")):
        print(
            f"warning: {repo.path} has {'.'.join(map(str, checked_out))} checked out; the pre-push hook checks that "
            f"checkout, not the pushed {args.version} commits. Check out develop or release/{args.version} (#636)."
        )
    try:
        repo.git("fetch", "-q", "--tags", args.remote)
        if args.candidate:
            if args.skip_release_checks:
                print("warning: --skip-release-checks: the supported Liferay versions were not compared with today's")
            candidate(repo, args.version, args.issue, run_checks=not args.skip_release_checks)
        elif args.finish:
            finish(repo, args.version, args.merge_commit, args.issue, fix_check=not args.skip_fix_check)
        else:
            prepare(
                repo,
                args.version,
                args.results,
                args.issue,
                run_checks=not args.skip_checks,
                fix_check=not args.skip_fix_check,
            )
    except ReleaseError as error:
        print(f"release: {error}", file=sys.stderr)
        return 1
    if args.dry_run:
        print("\nDry run: nothing was pushed, tagged or opened. Remove its worktrees with git worktree remove --force.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
