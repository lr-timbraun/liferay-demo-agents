"""Unit tests for lib/lda/version.py: which copy of LDA runs (label, commit, update hint); the update check itself is
in test_lda_update_check.py (#71)."""

import json
import pathlib
import subprocess
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "lib"))
from lda import version  # noqa: E402


@pytest.fixture
def copy_of_lda(tmp_path, monkeypatch):
    """An installed copy without git data, named after its commit like the plugin cache."""
    root = tmp_path / "0123456789ab"
    root.mkdir()
    (root / "gemini-extension.json").write_text(json.dumps({"version": "1.0.0-dev.7"}), encoding="utf-8")
    monkeypatch.setattr(version, "ROOT", root)
    return root


def test_label_reads_the_manifest_version(copy_of_lda):
    assert version.label() == "1.0.0-dev.7"


@pytest.mark.parametrize("content", [None, "not json", "{}"])
def test_label_is_unknown_without_a_readable_manifest(copy_of_lda, content):
    manifest = copy_of_lda / "gemini-extension.json"
    manifest.unlink()
    if content is not None:
        manifest.write_text(content, encoding="utf-8")
    assert version.label() == "unknown"


def test_an_installed_copy_takes_its_commit_from_its_folder_name(copy_of_lda):
    assert version.commit() == "0123456789ab"
    assert version.describe() == f"LDA 1.0.0-dev.7 (commit 0123456789ab) from {copy_of_lda}"


def test_a_folder_not_named_after_a_commit_has_an_unknown_commit(tmp_path, monkeypatch):
    monkeypatch.setattr(version, "ROOT", tmp_path / "lda")
    assert version.commit() == "unknown"


def test_a_clone_asks_git_for_its_commit(copy_of_lda, monkeypatch):
    (copy_of_lda / ".git").mkdir()
    calls = []

    def run(args, **kwargs):
        calls.append((args, kwargs["cwd"]))
        return subprocess.CompletedProcess(args, 0, stdout="fedcba987654\n")

    monkeypatch.setattr(version.subprocess, "run", run)
    assert version.commit() == "fedcba987654"
    assert calls == [(["git", "rev-parse", "--short=12", "HEAD"], copy_of_lda)]


@pytest.mark.parametrize(
    "outcome",
    [subprocess.CompletedProcess([], 128, stdout=""), OSError("git not found"), subprocess.TimeoutExpired("git", 10)],
)
def test_a_clone_where_git_fails_falls_back_to_the_folder_name(copy_of_lda, monkeypatch, outcome):
    (copy_of_lda / ".git").mkdir()

    def run(args, **kwargs):
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(version.subprocess, "run", run)
    assert version.commit() == "0123456789ab"


def test_the_update_hint_depends_on_how_lda_is_installed(tmp_path):
    assert "claude plugin update" in version.update_hint(tmp_path)
    (tmp_path / ".git").mkdir()
    assert version.update_hint(tmp_path).startswith(f"this is a git clone ({tmp_path}): run `git pull`")


def test_check_line(tmp_path):
    state, line = version.check_line("1.0.0", lambda current: "1.0.1", root=tmp_path)
    assert state == "update"
    assert line.startswith("LDA 1.0.1 is available (running 1.0.0). Update: Claude Code:")
    assert version.check_line("1.0.1", lambda current: "1.0.1", root=tmp_path) == (
        "current",
        "LDA 1.0.1 is up to date.",
    )

    def offline(current):
        raise OSError("offline")

    assert version.check_line("1.0.1", offline, root=tmp_path) == (
        "unknown",
        "LDA 1.0.1: could not check for LDA updates (offline).",
    )


def test_the_running_and_published_versions_must_be_readable():
    assert version.check("garbage", lambda current: "1.0.0") == (
        "unknown",
        "the running version 'garbage' is not readable",
    )
    assert version.check("1.0.0", lambda current: "garbage") == (
        "unknown",
        "the published version 'garbage' is not readable",
    )
