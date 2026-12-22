"""Unit tests for the changelog files in changelog.d/ and their assembly into CHANGELOG.md (#367)."""

import importlib.util
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))

from lda import changelog as cl  # noqa: E402

_spec = importlib.util.spec_from_file_location("release_notes", ROOT / "scripts" / "release-notes.py")
rn = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rn)

CHANGELOG = """# Changelog

Intro.

## [Unreleased]

### Added
- **Old entry** (`skill`): still in CHANGELOG.md.

### Fixed
- An old fix
  that continues on a second line.

## [1.0.0] - 2027-01-15

### Fixed
- A bug.

[1.0.0]: https://github.com/lr-timbraun/liferay-demo-agents/compare/v0.3.3...v1.0.0
"""


def test_valid_file():
    assert cl.check_file("356-search-results.md", "### Fixed\n- **Search** (`init`): works.\n") == []


def test_file_with_two_sections_and_continuation():
    sections, problems = cl.parse_entries(["### Added", "- One", "  more text", "", "### Fixed", "- Two"])
    assert problems == []
    assert sections == {"Added": ["- One\n  more text"], "Fixed": ["- Two"]}


def test_bad_file_names():
    for name in ("search.md", "356_search.md", "356-Search.md", "0-x.md", "356-search.txt"):
        assert cl.check_file(name, "### Fixed\n- x\n"), name


def test_unknown_section_and_missing_entries():
    assert any("unknown section 'Fixes'" in p for p in cl.check_file("1-a.md", "### Fixes\n- x\n"))
    assert any("no entries" in p for p in cl.check_file("1-a.md", "### Fixed\n"))
    assert any("before the first" in p for p in cl.check_file("1-a.md", "- x\n"))
    assert any("outside an entry" in p for p in cl.check_file("1-a.md", "### Fixed\nloose text\n"))


def test_merge_keeps_old_entries_first_and_section_order():
    files = [("367-b.md", "### Fixed\n- From 367.\n"), ("12-a.md", "### Changed\n- From 12.\n### Added\n- New.\n")]
    merged = cl.merge(CHANGELOG, sorted(files, key=lambda f: cl.sort_key(f[0])))
    assert list(merged) == ["Added", "Changed", "Fixed"]
    assert merged["Added"] == ["- **Old entry** (`skill`): still in CHANGELOG.md.", "- New."]
    assert merged["Fixed"][0] == "- An old fix\n  that continues on a second line."
    assert merged["Fixed"][1] == "- From 367."


def test_release_moves_everything_into_a_dated_section():
    files = [("367-b.md", "### Fixed\n- From 367.\n")]
    text = cl.release(CHANGELOG, files, "1.1.0", "2027-02-01")
    unreleased = rn.changelog_section(text, "Unreleased")
    assert unreleased == ""
    section = rn.changelog_section(text, "1.1.0")
    assert "- **Old entry**" in section and "- From 367." in section
    assert section.index("### Added") < section.index("### Fixed")
    assert "[1.1.0]: https://github.com/lr-timbraun/liferay-demo-agents/compare/v1.0.0...v1.1.0\n[1.0.0]:" in text
    assert rn.changelog_section(text, "1.0.0") == "### Fixed\n- A bug."
    manifests = {"gemini-extension.json": "1.1.0", ".claude-plugin/plugin.json": "1.1.0"}
    problems, notes, _ = rn.check("v1.1.0", manifests, text, on_master=True, on_develop=True)
    # Only the suite gate (#189) is left: this test gives no COMPATIBILITY.md.
    assert problems == ["the tagged commit has no COMPATIBILITY.md: no suite run is recorded"]
    assert "- From 367." in notes


def test_release_refuses_an_existing_version_and_nothing_to_release():
    try:
        cl.release(CHANGELOG, [], "1.0.0", "2027-02-01")
        raise AssertionError("expected ValueError")
    except ValueError as error:
        assert "already has" in str(error)
    empty = cl.release(CHANGELOG, [], "1.1.0", "2027-02-01")  # the old Unreleased entries alone are enough
    bare = empty.replace(rn.changelog_section(empty, "1.1.0"), "")
    bare = bare.replace("## [1.1.0] - 2027-02-01\n", "")
    try:
        cl.release(bare, [], "1.2.0", "2027-03-01")
        raise AssertionError("expected ValueError")
    except ValueError as error:
        assert "nothing to release" in str(error)


def test_read_files_skips_the_readme_and_sorts_by_issue(tmp_path):
    for name in ("README.md", "100-b.md", "9-a.md"):
        (tmp_path / name).write_text("### Fixed\n- x\n", encoding="utf-8")
    assert [name for name, _ in cl.read_files(tmp_path)] == ["9-a.md", "100-b.md"]
    assert cl.read_files(tmp_path / "missing") == []
