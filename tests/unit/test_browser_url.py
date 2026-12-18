"""lda.browser.url() recovers page paths Git Bash rewrote into Windows paths through its install folder (#434)."""

import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))
from lda.browser import unmangle, url  # noqa: E402

HOST = "https://test.demo"


@pytest.mark.parametrize(
    "mangled",
    [
        "C:/Program Files/Git/web/acme/claims",
        "C:\\Program Files\\Git\\web\\acme\\claims",
        "C:/Users/someone/AppData/Local/Programs/Git/web/acme/claims",
        "D:/tools/PortableGit/web/acme/claims",
    ],
)
def test_rewritten_path_is_recovered(mangled, capsys):
    assert url(mangled, HOST) == HOST + "/web/acme/claims"
    assert "MSYS_NO_PATHCONV=1" in capsys.readouterr().err


def test_rewritten_root_is_recovered():
    assert unmangle("C:/Program Files/Git/") == "/"
    assert unmangle("C:/Program Files/Git") == "/"


@pytest.mark.parametrize(
    "path, expected",
    [
        ("/web/acme/claims", HOST + "/web/acme/claims"),
        ("web/acme/claims", HOST + "/web/acme/claims"),
        ("/web/github/docs", HOST + "/web/github/docs"),
        ("https://other.demo/web/acme", "https://other.demo/web/acme"),
    ],
)
def test_other_paths_are_unchanged(path, expected, capsys):
    assert url(path, HOST) == expected
    assert capsys.readouterr().err == ""


def test_folder_that_only_starts_with_git_is_not_taken():
    assert unmangle("C:/Projects/Github/web/acme") is None
