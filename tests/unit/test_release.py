"""Unit tests for scripts/release.py (#569): the release script's helpers, and its candidate and gate steps on
temporary git repositories with a local bare remote (git only: no network, no GitHub, no Liferay)."""

import datetime
import importlib.util
import json
import pathlib
import subprocess

import pytest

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


@pytest.fixture
def clone(tmp_path):
    """A clone whose origin is a local bare repository with master and develop (develop at 1.1.0-dev.5)."""
    remote = tmp_path / "origin.git"
    git(tmp_path, "init", "-q", "--bare", str(remote))
    work = tmp_path / "work"
    git(tmp_path, "clone", "-q", str(remote), str(work))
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


def test_finish_pushes_a_release_tag_that_exists_only_in_the_clone(clone):
    git(clone, "checkout", "-q", "-b", "release/1.1.0", "origin/develop")
    commit(clone, "chore(release): 1.1.0", manifests("1.1.0"))
    git(clone, "checkout", "-q", "master")
    git(clone, "merge", "-q", "--no-ff", "-m", "chore(release): 1.1.0 (#1)", "release/1.1.0")
    git(clone, "push", "-q", "origin", "master")
    git(clone, "fetch", "-q", "origin")
    merge = git(clone, "rev-parse", "HEAD")
    git(clone, "tag", "v1.1.0", merge)  # the earlier run's push failed
    # finish stops later (this repository has no candidate tag), after the tag step
    with pytest.raises(release.ReleaseError, match="no candidate"):
        release.finish(release.Repo(clone, dry_run=False), "1.1.0", merge_commit=merge)
    assert remote_tag(clone, "v1.1.0") == merge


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
