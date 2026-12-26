"""Unit tests for scripts/release-notes.py, which the Release workflow runs for every v* tag (#69)."""

import datetime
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

SUPPORTED = ["2027.Q1.2", "2026.Q4.5", "2026.Q1.18 LTS"]
TESTED = "abc1234"


def compatibility(cells=None, failed_skill=None):
    """A COMPATIBILITY.md whose Suite runs rows all passed on 2027-01-12, unless cells overrides (version, suite)."""
    cells = cells or {}
    rows = []
    for version in SUPPORTED:
        for suite in ("Scripts", "Agents"):
            date, lda, result = cells.get((version, suite), ("2027-01-12", f"1.0.0-dev.540 (`{TESTED}`)", "Pass"))
            rows.append(f"| {version} | {suite} | {date} | {lda} | {result} |")
    skill_cells = {version: "Pass (2027-01-12)" for version in SUPPORTED}
    skill_cells["2026.Q1.18 LTS"] = "Not available (2027-01-12)"
    if failed_skill:
        skill_cells[failed_skill] = "Fail (2027-01-12)"
    return (
        "# Supported versions\n\n## Results per skill\n\n"
        f"| Skill | {' | '.join(SUPPORTED)} | Known limits |\n| --- | --- | --- | --- | --- |\n"
        f"| `liferay-objects` | {' | '.join(skill_cells[v] for v in SUPPORTED)} | |\n\n"
        "## Suite runs\n\n| Liferay DXP | Suite | Date | LDA | Result |\n| --- | --- | --- | --- | --- |\n"
        + "\n".join(rows)
        + "\n\n## Supported LDM versions\n"
    )


RELEASE_ONLY = [
    "COMPATIBILITY.md",
    "CHANGELOG.md",
    "changelog.d/189-release-gate.md",
    "gemini-extension.json",
    ".claude-plugin/plugin.json",
    "tests/versions/results/2026.q4.5.md",
    "tests/agents/results/2026.q4.5.md",
    "tests/agents/RESULTS.md",
]


def gate(
    text=None,
    tag_date=datetime.date(2027, 1, 15),
    in_release=lambda commit: commit == TESTED,
    changed_since=lambda commit: RELEASE_ONLY,
):
    """The keyword arguments of check() for the suite gate of a release."""
    return {
        "compatibility": compatibility() if text is None else text,
        "supported": SUPPORTED,
        "tag_date": tag_date,
        "in_release": in_release,
        "changed_since": changed_since,
    }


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
    problems, notes, prerelease = rn.check("v1.0.0", MANIFESTS, CHANGELOG, on_master=True, on_develop=False, **gate())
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
    problems, _, _ = rn.check("v1.0.0", MANIFESTS, undated, on_master=True, on_develop=False, **gate())
    assert any("has no date" in p for p in problems)
    empty = CHANGELOG.replace("- A bug.", "")
    problems, _, _ = rn.check("v1.0.0", MANIFESTS, empty, on_master=True, on_develop=False, **gate())
    assert any("has no entries" in p for p in problems)


def test_release_candidate_on_develop():
    problems, notes, prerelease = rn.check("v1.1.0-rc.1", DEV, CHANGELOG, on_master=False, on_develop=True)
    assert problems == []
    assert prerelease is True
    assert notes.startswith("Release candidate 1 for LDA 1.1.0.")
    assert "- Something new." in notes


def test_release_candidate_fails_off_develop_or_for_another_version():
    problems, _, _ = rn.check("v1.2.0-rc.1", DEV, CHANGELOG, on_master=True, on_develop=False)
    assert any("neither on release/1.2.0 nor on develop" in p for p in problems)
    assert any("needs 1.2.0-dev.<n>" in p for p in problems)


def test_release_candidate_on_its_release_branch():
    """Candidates are tagged on release/X.Y.Z (#569), so develop stays open while they are tested."""
    problems, _, prerelease = rn.check(
        "v1.1.0-rc.2", DEV, CHANGELOG, on_master=False, on_develop=False, on_release_branch=True
    )
    assert problems == [] and prerelease is True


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


def release_problems(**kwargs):
    problems, _, _ = rn.check("v1.0.0", MANIFESTS, CHANGELOG, on_master=True, on_develop=False, **gate(**kwargs))
    return problems


def test_release_refused_without_any_recorded_suite_run():
    problems, _, _ = rn.check("v1.0.0", MANIFESTS, CHANGELOG, on_master=True, on_develop=False)
    assert problems == ["the tagged commit has no COMPATIBILITY.md: no suite run is recorded"]
    problems = release_problems(text="# Supported versions\n")
    assert problems == ["COMPATIBILITY.md has no '## Suite runs' table: no suite run is recorded"]


def test_release_refused_for_a_supported_version_without_a_run():
    problems = release_problems(text=compatibility({("2026.Q4.5", "Agents"): ("", "", "Not run yet")}))
    assert problems == ["no recorded run of the Agents suite on 2026.Q4.5"]
    missing_row = compatibility().replace("| 2027.Q1.2 | Scripts |", "| 2026.Q3.9 | Scripts |")
    assert release_problems(text=missing_row) == ["no recorded run of the Scripts suite on 2027.Q1.2"]


def test_release_refused_for_an_outdated_run():
    old = ("2027-01-07", f"1.0.0-dev.530 (`{TESTED}`)", "Pass")
    problems = release_problems(text=compatibility({("2027.Q1.2", "Scripts"): old}))
    assert len(problems) == 1
    assert "Scripts suite on 2027.Q1.2 is from 2027-01-07, more than 7 days before the tag (2027-01-15)" in problems[0]
    seven_days = ("2027-01-08", f"1.0.0-dev.530 (`{TESTED}`)", "Pass")
    assert release_problems(text=compatibility({("2027.Q1.2", "Scripts"): seven_days})) == []


def test_release_refused_for_a_failed_run():
    failed = ("2027-01-12", f"1.0.0-dev.540 (`{TESTED}`)", "Fail")
    problems = release_problems(text=compatibility({("2026.Q1.18 LTS", "Agents"): failed}))
    assert problems == ["the last run of the Agents suite on 2026.Q1.18 LTS (2027-01-12) did not pass: Fail"]


def test_release_refused_for_a_failed_skill():
    problems = release_problems(text=compatibility(failed_skill="2026.Q4.5"))
    assert len(problems) == 1
    assert "'Results per skill' says liferay-objects failed on 2026.Q4.5" in problems[0]


def test_skill_not_available_is_no_failure():
    assert "Not available" in compatibility()
    assert release_problems() == []


def test_release_refused_for_a_run_on_a_commit_outside_the_release():
    problems = release_problems(in_release=lambda commit: False)
    assert len(problems) == 6
    assert "tested commit abc1234, which is not part of the release" in problems[0]


def test_release_candidate_needs_no_suite_runs():
    problems, _, _ = rn.check("v1.1.0-rc.1", DEV, CHANGELOG, on_master=False, on_develop=True)
    assert problems == []


def test_supported_labels_from_requirements_source():
    source = 'X = 1\nSUPPORTED_VERSIONS = [\n    {"version": "2027.Q1.2", "tag": "2027.q1.2", "why": "Latest"},\n]\n'
    assert rn.supported_labels(source) == ["2027.Q1.2"]
    assert rn.supported_labels("X = 1\n") is None
    assert rn.supported_labels((ROOT / "lib" / "lda" / "requirements.py").read_text(encoding="utf-8"))


def test_release_with_only_results_and_release_files_after_the_runs_passes():
    assert release_problems(changed_since=lambda commit: RELEASE_ONLY) == []


def test_release_refused_when_code_changed_after_the_tested_commit():
    changed = [*RELEASE_ONLY, "skills/liferay-objects/scripts/deploy_entries.py", "lib/lda/rest.py"]
    problems = release_problems(changed_since=lambda commit: changed)
    assert len(problems) == 6  # every run tested the old code
    assert "tested commit abc1234, but the release changes code after it" in problems[0]
    assert "skills/liferay-objects/scripts/deploy_entries.py, lib/lda/rest.py" in problems[0]
    assert "run the suite again" in problems[0]


def test_a_commit_outside_the_release_is_reported_before_its_changes():
    problems = release_problems(in_release=lambda commit: False, changed_since=lambda commit: ["lib/lda/rest.py"])
    assert all("not part of the release" in p for p in problems)


# --head: a pull request into master, checked before its tag exists (#562)


def head_problems(manifests=MANIFESTS, changelog=CHANGELOG, tag_exists=lambda tag: False, **kwargs):
    """check_head() of a release head 1.0.0 on 2027-01-15, with the suite gate's arguments from gate(kwargs)."""
    arguments = gate(**kwargs)
    problems, _ = rn.check_head(
        "HEAD",
        manifests,
        changelog,
        tag_exists=tag_exists,
        compatibility=arguments["compatibility"],
        supported=arguments["supported"],
        date=arguments["tag_date"],
        in_release=arguments["in_release"],
        changed_since=arguments["changed_since"],
    )
    return problems


def test_head_with_current_runs_and_only_release_files_after_them_passes():
    assert head_problems() == []
    problems, section = rn.check_head(
        "HEAD", MANIFESTS, CHANGELOG, lambda tag: False, compatibility(), SUPPORTED, datetime.date(2027, 1, 15),
        lambda commit: True, lambda commit: RELEASE_ONLY,
    )  # fmt: skip
    assert (problems, section) == ([], "### Fixed\n\n- A bug.")


def test_head_refused_when_code_changed_after_the_tested_commit():
    changed = [*RELEASE_ONLY, "lib/lda/rest.py"]
    problems = head_problems(changed_since=lambda commit: changed)
    assert len(problems) == 6
    assert all("the release changes code after it (lib/lda/rest.py)" in p for p in problems)


def test_head_refused_for_a_missing_or_failing_run():
    missing = compatibility({("2026.Q4.5", "Agents"): ("", "", "Not run yet")})
    assert head_problems(text=missing) == ["no recorded run of the Agents suite on 2026.Q4.5"]
    failed = compatibility({("2027.Q1.2", "Scripts"): ("2027-01-12", f"1.0.0-dev.540 (`{TESTED}`)", "Fail")})
    assert head_problems(text=failed) == [
        "the last run of the Scripts suite on 2027.Q1.2 (2027-01-12) did not pass: Fail"
    ]
    old = compatibility({("2027.Q1.2", "Scripts"): ("2027-01-01", f"1.0.0-dev.530 (`{TESTED}`)", "Pass")})
    assert "more than 7 days before" in head_problems(text=old)[0]
    assert head_problems(text="# Supported versions\n") == [
        "COMPATIBILITY.md has no '## Suite runs' table: no suite run is recorded"
    ]
    problems, _ = rn.check_head(
        "HEAD", MANIFESTS, CHANGELOG, lambda tag: False, None, SUPPORTED, datetime.date(2027, 1, 15),
        lambda commit: True, lambda commit: [],
    )  # fmt: skip
    assert problems == ["the head commit has no COMPATIBILITY.md: no suite run is recorded"]


def test_head_needs_a_release_version_in_both_manifests():
    problems = head_problems(manifests=DEV)
    assert len(problems) == 1
    assert "the manifests say '1.1.0-dev.300', not a release version X.Y.Z" in problems[0]
    problems = head_problems(manifests={**MANIFESTS, "gemini-extension.json": "1.0.1"})
    assert len(problems) == 1 and "the manifests disagree on the version" in problems[0]


def test_head_needs_a_new_tag_and_a_dated_changelog_section():
    problems = head_problems(tag_exists=lambda tag: tag == "v1.0.0")
    assert problems == ["the tag v1.0.0 exists already: a release or hotfix sets the next version"]
    undated = CHANGELOG.replace("## [1.0.0] - 2027-01-15", "## [1.0.0]")
    assert any("has no date" in p for p in head_problems(changelog=undated))


def test_head_and_tag_apply_the_same_suite_gate():
    """The pull request check and the tag check never disagree on the suites (#562): same problems for the same
    COMPATIBILITY.md and changes, patch releases included."""
    patch = {path: "1.0.1" for path in MANIFESTS}
    changelog = CHANGELOG.replace(
        "## [Unreleased]", "## [Unreleased]\n\n## [1.0.1] - 2027-01-16\n\n### Fixed\n\n- Hot."
    )
    cases = [
        {},
        {"text": compatibility({("2026.Q4.5", "Agents"): ("", "", "Not run yet")})},
        {"changed_since": lambda commit: ["skills/x/scripts/deploy.py"]},
        {"in_release": lambda commit: False},
        {"text": compatibility(failed_skill="2026.Q4.5")},
    ]
    for case in cases:
        tag, _, _ = rn.check("v1.0.1", patch, changelog, on_master=True, on_develop=False, **gate(**case))
        assert head_problems(manifests=patch, changelog=changelog, **case) == tag
