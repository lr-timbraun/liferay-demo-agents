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


@pytest.fixture(autouse=True)
def ldm_by_name(monkeypatch):
    """Lets lda.ldm.command() name LDM as plain `ldm`, whatever this machine has installed, so tests compare argument
    lists without the local install path. test_ldm_command.py undoes it to test the resolution itself (#516)."""
    import sys
    from pathlib import Path

    lib = str(Path(__file__).resolve().parents[2] / "lib")
    if lib not in sys.path:
        sys.path.insert(0, lib)
    from lda import ldm

    which = ldm.shutil.which
    monkeypatch.setattr(
        ldm.shutil, "which", lambda name, *args, **kwargs: None if name == "ldm" else which(name, *args, **kwargs)
    )
