"""Unit tests for scripts/release.py (#569): the release script's helpers, and its candidate and gate steps on
temporary git repositories with a local bare remote (git only: no network, no GitHub, no Liferay)."""

import datetime
import importlib.util
import json
import pathlib
import subprocess

import pytest

from lda.requirements import SUPPORTED_VERSIONS, TESTED_LDM_VERSION

ROOT = pathlib.Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("release", ROOT / "scripts" / "release.py")
release = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(release)

SUPPORTED = ["2027.Q1.2", "2026.Q4.5"]


# --- helpers ---------------------------------------------------------------------------------------------------------


def test_version_must_be_x_y_z():
    assert release.valid_version("1.1.0")
    for bad in ("1.1", "v1.1.0", "1.1.0-rc.1", "", None):
        assert not release.valid_version(bad)


def test_candidates_of_a_version_in_order():
    tags = ["v1.1.0-rc.2", "v1.0.0", "v1.1.0-rc.10", "v1.1.0-rc.1", "v1.2.0-rc.1", "v1.1.0"]
    assert release.candidates(tags, "1.1.0") == [(1, "v1.1.0-rc.1"), (2, "v1.1.0-rc.2"), (10, "v1.1.0-rc.10")]
    assert release.newest_candidate(tags, "1.1.0") == "v1.1.0-rc.10"
    assert release.next_candidate(tags, "1.1.0") == "v1.1.0-rc.11"
    assert release.newest_candidate(tags, "1.3.0") is None
    assert release.next_candidate(tags, "1.3.0") == "v1.3.0-rc.1"


def test_set_version_changes_only_the_version():
    text = '{\n  "name": "lda",\n  "version": "1.1.0-dev.627",\n  "description": "x"\n}\n'
    assert release.set_version(text, "1.1.0") == text.replace("1.1.0-dev.627", "1.1.0")
    with pytest.raises(release.ReleaseError):
        release.set_version('{"name": "lda"}', "1.1.0")


def test_result_paths_and_other_changes_from_git_status():
    status = [
        " M COMPATIBILITY.md",
        " M tests/agents/RESULTS.md",
        "?? tests/agents/results/2027.q1.2.md",
        "R  tests/versions/results/old.md -> tests/versions/results/2027.q1.2.md",
        " M lib/lda/rest.py",
        "",
    ]
    assert release.result_paths(status) == [
        "COMPATIBILITY.md",
        "tests/agents/RESULTS.md",
        "tests/agents/results/2027.q1.2.md",
        "tests/versions/results/2027.q1.2.md",
    ]
    assert release.other_changes(status) == ["lib/lda/rest.py"]


def test_release_commits_are_the_changelog_and_the_suite_results():
    log = [
        "aaa test(repo): suite results of v1.1.0-rc.2",
        "bbb chore(release): 1.1.0",
        "ccc chore(release): changelog for 1.1.0",
        "ddd chore(release): bring master's history into release/1.1.0",
        "eee test(repo): suite results of v1.0.0-rc.6",
    ]
    assert release.release_commits(log, "1.1.0") == ["aaa", "ccc"]


def test_commit_message_with_and_without_issue():
    assert release.commit_message("chore(release): 1.1.0", "Body.") == "chore(release): 1.1.0\n\nBody.\n"
    assert release.commit_message("s", "b", 569).endswith("b\n\nRefs #569\n")


def test_needs_dispatch_on_a_version_stamp_commit():
    assert release.needs_dispatch("chore(release): 1.1.0-dev.626 " + release.SKIP_MARKER)
    assert not release.needs_dispatch("fix(repo): a fix (#600)")
    assert "skip ci" not in (ROOT / "scripts" / "release.py").read_text(encoding="utf-8").replace('"skip ci"', "")


# --- candidate and gate on temporary repositories --------------------------------------------------------------------


def git(cwd, *args):
    result = subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


def write(root, files):
    for path, text in files.items():
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")


def manifests(version):
    return {path: json.dumps({"name": "lda", "version": version}, indent=2) + "\n" for path in release.MANIFESTS}


def commit(root, message, files):
    write(root, files)
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", message)
    return git(root, "rev-parse", "HEAD")


REAL_RELEASE_CHECKS = release.release_checks


@pytest.fixture(autouse=True)
def no_network_release_checks(monkeypatch):
    """--candidate compares with Docker Hub and GitHub (#623); the tests of the other steps don't."""
    monkeypatch.setattr(release, "release_checks", lambda repo, commit: None)


@pytest.fixture
def clone(tmp_path):
    """A clone whose origin is a local bare repository with master and develop (develop at 1.1.0-dev.5)."""
    remote = tmp_path / "origin.git"
    git(tmp_path, "init", "-q", "--bare", str(remote))
    work = tmp_path / "work"
    git(tmp_path, "clone", "-q", str(remote), str(work))
    # release.py's own commits (finish's cherry-picks) need an identity on runners without a global one
    git(work, "config", "user.name", "t")
    git(work, "config", "user.email", "t@example.invalid")
    git(work, "checkout", "-q", "-b", "master")
    commit(work, "chore(release): 1.0.0", {**manifests("1.0.0"), "lib/code.py": "A = 1\n"})
    git(work, "push", "-q", "origin", "master")
    git(work, "checkout", "-q", "-b", "develop")
    commit(work, "feat(repo): something", {**manifests("1.1.0-dev.5"), "lib/code.py": "A = 2\n"})
    git(work, "push", "-q", "origin", "develop")
    git(work, "fetch", "-q", "origin")
    return work


def test_candidate_cuts_the_release_branch_and_tags_the_next_candidate(clone, capsys):
    repo = release.Repo(clone, dry_run=False)
    assert release.candidate(repo, "1.1.0") == "v1.1.0-rc.1"
    develop = git(clone, "rev-parse", "origin/develop")
    assert git(clone, "ls-remote", "origin", "refs/heads/release/1.1.0").split()[0] == develop
    assert git(clone, "ls-remote", "origin", "refs/tags/v1.1.0-rc.1").split()[0] == develop
    assert "gh workflow run" not in capsys.readouterr().out  # not a version stamp commit
    git(clone, "fetch", "-q", "origin")
    with pytest.raises(release.ReleaseError, match="already v1.1.0-rc.1"):
        release.candidate(repo, "1.1.0")
    git(clone, "checkout", "-q", "-b", "fix", "origin/release/1.1.0")
    fixed = commit(clone, "fix(repo): a candidate fix", {"lib/code.py": "A = 3\n"})
    git(clone, "push", "-q", "origin", "HEAD:refs/heads/release/1.1.0")
    git(clone, "fetch", "-q", "origin")
    assert release.candidate(repo, "1.1.0") == "v1.1.0-rc.2"
    assert git(clone, "rev-parse", "v1.1.0-rc.2^{commit}") == fixed


def test_candidate_dispatches_the_release_workflow_for_a_stamp_commit(clone, capsys):
    git(clone, "checkout", "-q", "develop")
    commit(clone, "chore(release): 1.1.0-dev.6 " + release.SKIP_MARKER, manifests("1.1.0-dev.6"))
    git(clone, "push", "-q", "origin", "develop")
    git(clone, "fetch", "-q", "origin")
    release.candidate(release.Repo(clone, dry_run=True), "1.1.0")
    out = capsys.readouterr().out
    assert "dry run, not run: gh workflow run release.yml --ref release/1.1.0 -f tag=v1.1.0-rc.1" in out
    assert not git(clone, "ls-remote", "origin", "refs/heads/release/1.1.0")  # a dry run pushes nothing
    assert not git(clone, "tag", "--list", "v1.1.0-rc.1")


def test_candidate_refuses_a_version_develop_does_not_lead_to(clone):
    with pytest.raises(release.ReleaseError, match="develop doesn't lead to 1.2.0"):
        release.candidate(release.Repo(clone, dry_run=True), "1.2.0")


def remote_tag(clone, tag):
    out = git(clone, "ls-remote", "origin", f"refs/tags/{tag}")
    return out.split()[0] if out else ""


def test_publish_tag_pushes_a_tag_that_exists_only_in_the_clone(clone, capsys):
    # #634: a tag whose push failed exists locally; the next run must push it, not skip it
    develop = git(clone, "rev-parse", "origin/develop")
    git(clone, "tag", "v1.1.0", develop)
    assert release.publish_tag(release.Repo(clone, dry_run=False), "v1.1.0", develop)
    assert "exists in this clone but not on origin: pushing it" in capsys.readouterr().out
    assert remote_tag(clone, "v1.1.0") == develop


def test_publish_tag_creates_and_pushes_a_new_tag(clone, capsys):
    develop = git(clone, "rev-parse", "origin/develop")
    assert release.publish_tag(release.Repo(clone, dry_run=False), "v1.1.0", develop)
    assert "Tagging v1.1.0" in capsys.readouterr().out
    assert remote_tag(clone, "v1.1.0") == develop == git(clone, "rev-parse", "v1.1.0^{commit}")


def test_publish_tag_does_nothing_when_both_have_it(clone, capsys):
    develop = git(clone, "rev-parse", "origin/develop")
    git(clone, "tag", "-a", "-m", "annotated", "v1.1.0", develop)  # ls-remote names an annotated tag's commit by ^{}
    git(clone, "push", "-q", "origin", "v1.1.0")
    repo = release.Repo(clone, dry_run=False)
    assert repo.remote_tag_commit("v1.1.0") == develop
    assert not release.publish_tag(repo, "v1.1.0", develop)
    assert "nothing to push" in capsys.readouterr().out


def test_publish_tag_refuses_a_tag_on_another_commit(clone):
    master = git(clone, "rev-parse", "origin/master")
    develop = git(clone, "rev-parse", "origin/develop")
    git(clone, "push", "-q", "origin", f"{master}:refs/tags/v1.1.0")  # on the remote only, on another commit
    repo = release.Repo(clone, dry_run=False)
    with pytest.raises(release.ReleaseError, match="exists on origin on"):
        release.publish_tag(repo, "v1.1.0", develop)
    git(clone, "tag", "v1.2.0", master)  # in the clone only, on another commit
    with pytest.raises(release.ReleaseError, match="exists in this clone on"):
        release.publish_tag(repo, "v1.2.0", develop)
    assert not remote_tag(clone, "v1.2.0")


def test_candidate_pushes_a_candidate_whose_push_failed(clone, capsys):
    release.candidate(release.Repo(clone, dry_run=False), "1.1.0")
    head = git(clone, "rev-parse", "v1.1.0-rc.1^{commit}")
    git(clone, "push", "-q", "origin", ":refs/tags/v1.1.0-rc.1")  # as if the tag push had failed
    git(clone, "fetch", "-q", "origin")
    capsys.readouterr()
    assert release.candidate(release.Repo(clone, dry_run=False), "1.1.0") == "v1.1.0-rc.1"  # not rc.2
    assert "v1.1.0-rc.1 exists in this clone but not on origin: pushing it" in capsys.readouterr().out
    assert remote_tag(clone, "v1.1.0-rc.1") == head


class Pushes:
    """Records the remote commands of a Repo: git pushes run (into the local bare remote), gh calls are only
    recorded (no GitHub in unit tests)."""

    def __init__(self, monkeypatch):
        self.calls = []
        real = release.Repo.remote_change

        def remote_change(repo, argv, cwd=None):
            self.calls.append([str(a) for a in argv])
            return "" if argv[0] == "gh" else real(repo, argv, cwd)

        monkeypatch.setattr(release.Repo, "remote_change", remote_change)

    def git_pushes(self):
        return [call for call in self.calls if call[:2] == ["git", "push"]]


def released(clone, fix=False, develop_has_fix=False):
    """A release 1.1.0 merged into master the way release.py makes it: release/1.1.0 from develop (with a candidate
    fix when fix), rc.1 on its head, then the suite results, the version and the changelog. Returns the merge commit."""
    git(clone, "checkout", "-q", "-b", "release/1.1.0", "origin/develop")
    if fix:
        fixed = commit(clone, "fix(repo): a candidate fix (#9)", {"lib/code.py": "A = 3\n"})
    git(clone, "tag", "v1.1.0-rc.1")
    commit(clone, "test(repo): suite results of v1.1.0-rc.1", {"tests/agents/RESULTS.md": "| Pass |\n"})
    commit(clone, "chore(release): 1.1.0", manifests("1.1.0"))
    commit(clone, "chore(release): changelog for 1.1.0", {"CHANGELOG.md": "## 1.1.0\n"})
    git(clone, "push", "-q", "origin", "release/1.1.0", "v1.1.0-rc.1")
    if develop_has_fix:  # the fix's own pull request into develop: another commit, the same change
        git(clone, "checkout", "-q", "develop")
        git(clone, "cherry-pick", fixed)
        git(clone, "push", "-q", "origin", "develop")
    git(clone, "checkout", "-q", "master")
    git(clone, "merge", "-q", "--no-ff", "-m", "chore(release): 1.1.0 (#1)", "release/1.1.0")
    git(clone, "push", "-q", "origin", "master")
    git(clone, "fetch", "-q", "origin")
    return git(clone, "rev-parse", "HEAD")


def test_finish_pushes_a_release_tag_that_exists_only_in_the_clone(clone, monkeypatch):
    merge = released(clone)
    git(clone, "tag", "v1.1.0", merge)  # the earlier run's push failed
    pushes = Pushes(monkeypatch)
    release.finish(release.Repo(clone, dry_run=False), "1.1.0", merge_commit=merge)
    assert remote_tag(clone, "v1.1.0") == merge
    assert ["git", "push", "origin", "refs/tags/v1.1.0"] in pushes.calls
    assert any(call[:3] == ["gh", "pr", "create"] for call in pushes.calls)


def test_finish_refuses_before_tagging_while_a_release_fix_is_missing_on_develop(clone, monkeypatch):
    # #635: the fix went into release/1.1.0, its pull request into develop isn't merged
    merge = released(clone, fix=True)
    pushes = Pushes(monkeypatch)
    with pytest.raises(release.ReleaseError, match=r"isn't on develop yet: \w{12} fix\(repo\): a candidate fix \(#9\)"):
        release.finish(release.Repo(clone, dry_run=False), "1.1.0", merge_commit=merge)
    assert not pushes.calls
    assert not remote_tag(clone, "v1.1.0")
    assert not git(clone, "tag", "--list", "v1.1.0")


def test_finish_goes_on_when_the_fix_reached_develop_as_another_commit(clone, monkeypatch, capsys):
    merge = released(clone, fix=True, develop_has_fix=True)
    Pushes(monkeypatch)
    release.finish(release.Repo(clone, dry_run=False), "1.1.0", merge_commit=merge)
    assert "Every fix on release/1.1.0 is on develop" in capsys.readouterr().out
    assert remote_tag(clone, "v1.1.0") == merge


def test_finish_tags_only_after_the_cherry_picks_applied(clone, monkeypatch):
    merge = released(clone)
    git(clone, "checkout", "-q", "develop")  # develop changed the results file the release commits change too
    commit(clone, "test(repo): other results", {"tests/agents/RESULTS.md": "| Fail |\n"})
    git(clone, "push", "-q", "origin", "develop")
    git(clone, "fetch", "-q", "origin")
    pushes = Pushes(monkeypatch)
    with pytest.raises(release.ReleaseError, match="conflicts, so nothing was tagged"):
        release.finish(release.Repo(clone, dry_run=False), "1.1.0", merge_commit=merge)
    assert not pushes.calls
    assert not remote_tag(clone, "v1.1.0")


def test_prepare_refuses_while_a_release_fix_is_missing_on_develop(clone):
    git(clone, "checkout", "-q", "-b", "release/1.1.0", "origin/develop")
    commit(clone, "fix(repo): a candidate fix (#9)", {"lib/code.py": "A = 3\n"})
    git(clone, "tag", "v1.1.0-rc.1")
    git(clone, "push", "-q", "origin", "release/1.1.0", "v1.1.0-rc.1")
    git(clone, "fetch", "-q", "origin")
    with pytest.raises(release.ReleaseError, match="isn't on develop yet"):
        release.prepare(release.Repo(clone, dry_run=True), "1.1.0")


def test_candidate_pushes_the_new_branch_and_its_tag_in_one_push(clone, monkeypatch, capsys):
    # #636: every push runs the pre-push checks (about 2 minutes); a new candidate pushes once, and says so
    pushes = Pushes(monkeypatch)
    release.candidate(release.Repo(clone, dry_run=False), "1.1.0")
    develop = git(clone, "rev-parse", "origin/develop")
    assert pushes.git_pushes() == [
        ["git", "push", "origin", f"{develop}:refs/heads/release/1.1.0", "refs/tags/v1.1.0-rc.1"]
    ]
    assert "the pre-push checks run in" in capsys.readouterr().out
    assert git(clone, "ls-remote", "origin", "refs/heads/release/1.1.0").split()[0] == develop


def test_a_failed_push_is_reported(clone, monkeypatch):
    repo = release.Repo(clone, dry_run=False)
    with pytest.raises(release.ReleaseError, match="its output is above"):
        repo.remote_change(["git", "push", "origin", "refs/tags/no-such-tag"])


def test_main_warns_when_the_clone_checks_out_an_older_version(clone, capsys):
    git(clone, "checkout", "-q", "master")  # 1.0.0
    assert release.checkout_version(clone) == (1, 0, 0)
    release.main(["1.1.0", "--candidate", "--dry-run", "--repo", str(clone)])
    assert "has 1.0.0 checked out; the pre-push hook checks that checkout" in capsys.readouterr().out
    git(clone, "checkout", "-q", "develop")  # 1.1.0-dev.5 leads to the release: no warning
    release.main(["1.1.0", "--candidate", "--dry-run", "--repo", str(clone)])
    assert "checked out" not in capsys.readouterr().out


def compatibility(commit_sha, date):
    rows = "\n".join(
        f"| {version} | {suite} | {date} | 1.1.0-dev.5 (`{commit_sha[:12]}`) | Pass |"
        for version in SUPPORTED
        for suite in ("Scripts", "Agents")
    )
    return (
        "# Supported versions\n\n## Suite runs\n\n| Liferay DXP | Suite | Date | LDA | Result |\n"
        f"| --- | --- | --- | --- | --- |\n{rows}\n"
    )


def test_gate_passes_release_files_only_and_refuses_code_after_the_candidate(clone):
    requirements = "SUPPORTED_VERSIONS = [" + ", ".join(f'{{"version": "{v}"}}' for v in SUPPORTED) + "]\n"
    candidate_sha = commit(clone, "feat(repo): candidate", {"lib/lda/requirements.py": requirements})
    today = datetime.date.today().isoformat()
    commit(clone, "test(repo): suite results of v1.1.0-rc.1", {"COMPATIBILITY.md": compatibility(candidate_sha, today)})
    commit(clone, "chore(release): 1.1.0", manifests("1.1.0"))
    commit(
        clone,
        "chore(release): changelog for 1.1.0",
        {"CHANGELOG.md": f"# Changelog\n\n## [Unreleased]\n\n## [1.1.0] - {today}\n\n### Added\n\n- A feature.\n"},
    )
    repo = release.Repo(clone, dry_run=True)
    assert release.gate(repo, clone, "1.1.0", candidate_sha) == []
    commit(clone, "fix(repo): late change", {"lib/code.py": "A = 4\n"})
    problems = release.gate(repo, clone, "1.1.0", candidate_sha)
    assert problems[0] == "lib/code.py differs from the candidate"
    assert any("the release changes code after it (lib/code.py)" in p for p in problems)


# --- release checks before a candidate (#623) -------------------------------------------------------------------------

LIFERAY_TAGS = [item["tag"] for item in SUPPORTED_VERSIONS]


def newer_patch(tag):
    """The next patch of a tag such as 2026.q4.4: 2026.q4.5."""
    head, patch = tag.rsplit(".", 1)
    return f"{head}.{int(patch) + 1}"


@pytest.fixture
def requirements_clone(clone):
    """The clone, with develop's head naming this repository's SUPPORTED_VERSIONS and TESTED_LDM_VERSION."""
    git(clone, "checkout", "-q", "develop")
    text = (ROOT / "lib" / "lda" / "requirements.py").read_text(encoding="utf-8")
    head = commit(clone, "feat(repo): requirements", {"lib/lda/requirements.py": text})
    return clone, head


def checks(clone, head, monkeypatch, tags=LIFERAY_TAGS, ldm=None, issues=()):
    monkeypatch.setattr(release, "_check_issues", lambda repo: list(issues))
    latest = ldm or TESTED_LDM_VERSION
    return REAL_RELEASE_CHECKS(release.Repo(clone, dry_run=True), head, lambda: tags, lambda: f"v{latest}")


def test_release_checks_pass_when_the_versions_are_current(requirements_clone, monkeypatch, capsys):
    checks(*requirements_clone, monkeypatch)
    out = capsys.readouterr().out
    assert "supported Liferay versions are current" in out
    assert "warning" not in out


def test_release_checks_refuse_outdated_liferay_versions_and_name_the_issue(requirements_clone, monkeypatch):
    tags = [*LIFERAY_TAGS, newer_patch(LIFERAY_TAGS[0])]
    issue = "#700 (Liferay releases changed the supported versions)"
    with pytest.raises(release.ReleaseError, match="not the ones the policy asks for today") as error:
        checks(*requirements_clone, monkeypatch, tags=tags, issues=[issue])
    assert issue in str(error.value)
    assert "Release candidates, step 1" in str(error.value)


def test_release_checks_read_the_candidate_commit_not_the_checkout(requirements_clone, monkeypatch):
    clone, _ = requirements_clone
    outdated = (
        (ROOT / "lib" / "lda" / "requirements.py")
        .read_text(encoding="utf-8")
        .replace(f'"tag": "{LIFERAY_TAGS[0]}"', f'"tag": "{newer_patch(LIFERAY_TAGS[0])}"')
    )
    head = commit(clone, "feat(repo): other requirements", {"lib/lda/requirements.py": outdated})
    with pytest.raises(release.ReleaseError, match="not the ones the policy asks"):
        checks(clone, head, monkeypatch)


def test_release_checks_only_warn_on_a_newer_ldm_release(requirements_clone, monkeypatch, capsys):
    major, minor, patch = TESTED_LDM_VERSION.split(".")[:3]
    checks(*requirements_clone, monkeypatch, ldm=f"{major}.{minor}.{int(patch) + 1}", issues=["#701 (New LDM release)"])
    out = capsys.readouterr().out
    assert "warning: LDM" in out
    assert "#701" in out


def test_release_checks_refuse_when_the_releases_cant_be_read(requirements_clone, monkeypatch):
    def offline():
        raise OSError("no network")

    monkeypatch.setattr(release, "_check_issues", lambda repo: [])
    clone, head = requirements_clone
    with pytest.raises(release.ReleaseError, match="--skip-release-checks"):
        REAL_RELEASE_CHECKS(release.Repo(clone, dry_run=True), head, offline, lambda: "v9.9.9")


def test_candidate_runs_the_release_checks_before_cutting_the_branch(clone, monkeypatch):
    def refuse(repo, commit):
        raise release.ReleaseError("outdated")

    monkeypatch.setattr(release, "release_checks", refuse)
    with pytest.raises(release.ReleaseError, match="outdated"):
        release.candidate(release.Repo(clone, dry_run=False), "1.1.0")
    assert not git(clone, "ls-remote", "origin", "refs/heads/release/1.1.0")
    release.candidate(release.Repo(clone, dry_run=False), "1.1.0", run_checks=False)
    assert git(clone, "ls-remote", "origin", "refs/heads/release/1.1.0")
