"""Unit tests for the LDA update check in lib/lda/version.py (#208)."""

import pytest

from lda import version


@pytest.mark.parametrize(
    ("older", "newer"),
    [
        ("1.0.0-dev.12", "1.0.0-dev.13"),
        ("1.0.0-dev.99", "1.0.0"),
        ("0.3.4", "1.0.0-dev.1"),
        ("0.3.4", "0.3.5"),
        ("0.9.9", "0.10.0"),
        ("1.0.0-dev.9", "1.0.0-dev.10"),
    ],
)
def test_ordering(older, newer):
    assert version.parse(older) < version.parse(newer)


@pytest.mark.parametrize("text", ["", "unknown", "1.0", "1.0.0-rc.1", None])
def test_unreadable_versions(text):
    assert version.parse(text) is None


def test_v_prefix_of_release_tags():
    assert version.parse("v0.3.4") == version.parse("0.3.4")


def test_channel_follows_the_running_version():
    assert version.is_development("1.0.0-dev.316")
    assert not version.is_development("0.3.4")


def test_update_available():
    assert version.check("1.0.0-dev.300", lambda current: "1.0.0-dev.316") == ("update", "1.0.0-dev.316")


def test_current_and_ahead_count_as_current():
    assert version.check("0.3.4", lambda current: "0.3.4")[0] == "current"
    assert version.check("1.0.0-dev.317", lambda current: "1.0.0-dev.316")[0] == "current"


def test_offline_is_unknown_and_never_raises():
    def offline(current):
        raise OSError("timed out")

    assert version.check("0.3.4", offline) == ("unknown", "timed out")


@pytest.mark.parametrize("published", ["nightly", ""])
def test_unreadable_published_version_is_unknown(published):
    assert version.check("0.3.4", lambda current: published)[0] == "unknown"


def test_lines_for_people(tmp_path):
    state, line = version.check_line("0.3.3", lambda current: "0.3.4", root=tmp_path)
    assert state == "update"
    assert "LDA 0.3.4 is available (running 0.3.3)" in line
    assert "claude plugin marketplace update liferay-demo-agents" in line
    assert "claude plugin update lda@liferay-demo-agents" in line
    assert "gemini extensions update liferay-demo-agents" in line

    def offline(current):
        raise OSError("no network")

    assert "could not check for LDA updates" in version.check_line("0.3.4", offline, root=tmp_path)[1]
    assert version.check_line("0.3.4", lambda current: "0.3.4", root=tmp_path)[1] == "LDA 0.3.4 is up to date."


def test_a_git_clone_is_updated_with_git(tmp_path):
    (tmp_path / ".git").mkdir()
    assert "git pull" in version.update_hint(tmp_path)


def test_latest_reads_the_channel(monkeypatch):
    urls = []

    def fake_get(url):
        urls.append(url)
        return {"version": "1.0.0-dev.400"} if url.endswith("gemini-extension.json") else {"tag_name": "v0.3.4"}

    monkeypatch.setattr(version, "_get_json", fake_get)
    assert version.latest("1.0.0-dev.316") == "1.0.0-dev.400"
    assert version.latest("0.3.3") == "0.3.4"
    assert urls == [version.DEVELOP_MANIFEST_URL, version.LATEST_RELEASE_URL]
