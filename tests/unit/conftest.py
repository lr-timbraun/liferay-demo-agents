"""Shared setup for the unit tests."""

import os

import pytest


@pytest.fixture(autouse=True)
def no_git_environment(monkeypatch):
    """Keeps every test's git commands in the test's own folder.

    Git runs hooks with GIT_DIR (and in worktrees GIT_INDEX_FILE and others) set to the repository being pushed. A test
    that runs `git init` and `git commit` in a temporary folder inherits them and changes that repository instead: under
    the pre-push hook, test_skill_rules.py committed onto the branch being pushed and wrote a test identity into the
    repository config (#490)."""
    for name in [n for n in os.environ if n.startswith("GIT_")]:
        monkeypatch.delenv(name)
