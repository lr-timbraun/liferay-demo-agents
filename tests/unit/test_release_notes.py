"""Unit tests for scripts/release-notes.py, which the Release workflow runs for every v* tag (#69)."""

import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("release_notes", ROOT / "scripts" / "release-notes.py")
rn = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rn)

CHANGELOG = """# Changelog

## [Unreleased]

### Added

- Something new.

## [1.0.0] - 2027-01-15

### Fixed

- A bug.

## [0.3.3] - 2026-12-07

### Changed

- Older.

[1.0.0]: https://example.com/compare
"""
MANIFESTS = {"gemini-extension.json": "1.0.0", ".claude-plugin/plugin.json": "1.0.0"}
DEV = {"gemini-extension.json": "1.1.0-dev.300", ".claude-plugin/plugin.json": "1.1.0-dev.300"}


def test_parse_tag():
    assert rn.parse_tag("v1.0.0") == ("1.0.0", None)
    assert rn.parse_tag("v1.1.0-rc.2") == ("1.1.0", 2)
    for bad in ("1.0.0", "v1.0", "v1.0.0-beta.1", "v1.0.0-rc.0", "v1.0.0-rc"):
        assert rn.parse_tag(bad) is None


def test_changelog_section_stops_at_next_heading_and_drops_link_definitions():
    assert rn.changelog_section(CHANGELOG, "1.0.0") == "### Fixed\n\n- A bug."
    assert rn.changelog_section(CHANGELOG, "0.3.3") == "### Changed\n\n- Older."
    assert rn.changelog_section(CHANGELOG, "Unreleased") == "### Added\n\n- Something new."
    assert rn.changelog_section(CHANGELOG, "2.0.0") is None


def test_release_passes_with_matching_manifests_on_master():
    problems, notes, prerelease = rn.check("v1.0.0", MANIFESTS, CHANGELOG, on_master=True, on_develop=False)
    assert problems == []
    assert notes == "### Fixed\n\n- A bug."
    assert prerelease is False


def test_release_fails_off_master_with_wrong_manifest_and_missing_section():
    problems, _, _ = rn.check(
        "v2.0.0", {**MANIFESTS, "gemini-extension.json": "2.0.0"}, CHANGELOG, on_master=False, on_develop=True
    )
    assert any("not on master" in p for p in problems)
    assert any(".claude-plugin/plugin.json has version '1.0.0'" in p for p in problems)
    assert any("no '## [2.0.0] - <date>' section" in p for p in problems)
    assert not any("gemini-extension.json has" in p for p in problems)


def test_release_needs_a_dated_section_with_entries():
    undated = CHANGELOG.replace("## [1.0.0] - 2027-01-15", "## [1.0.0]")
    problems, _, _ = rn.check("v1.0.0", MANIFESTS, undated, on_master=True, on_develop=False)
    assert any("has no date" in p for p in problems)
    empty = CHANGELOG.replace("- A bug.", "")
    problems, _, _ = rn.check("v1.0.0", MANIFESTS, empty, on_master=True, on_develop=False)
    assert any("has no entries" in p for p in problems)


def test_release_candidate_on_develop():
    problems, notes, prerelease = rn.check("v1.1.0-rc.1", DEV, CHANGELOG, on_master=False, on_develop=True)
    assert problems == []
    assert prerelease is True
    assert notes.startswith("Release candidate 1 for LDA 1.1.0.")
    assert "- Something new." in notes


def test_release_candidate_fails_off_develop_or_for_another_version():
    problems, _, _ = rn.check("v1.2.0-rc.1", DEV, CHANGELOG, on_master=True, on_develop=False)
    assert any("not on develop" in p for p in problems)
    assert any("needs 1.2.0-dev.<n>" in p for p in problems)


def test_release_candidate_needs_unreleased_entries():
    empty = CHANGELOG.replace("- Something new.", "")
    problems, _, _ = rn.check("v1.1.0-rc.1", DEV, empty, on_master=False, on_develop=True)
    assert problems == ["CHANGELOG.md's Unreleased section and changelog.d/ have no entries"]


def test_release_candidate_notes_include_changelog_files():
    empty = CHANGELOG.replace("- Something new.", "")
    files = [("367-changelog-files.md", "### Fixed\n- From a file.\n")]
    problems, notes, _ = rn.check("v1.1.0-rc.1", DEV, empty, on_master=False, on_develop=True, files=files)
    assert problems == []
    assert "### Fixed\n- From a file." in notes


def test_not_a_release_tag():
    problems, notes, _ = rn.check("v1.0", MANIFESTS, CHANGELOG, on_master=True, on_develop=True)
    assert problems and notes is None
