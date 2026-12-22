"""Unit tests for lib/lda/suite_runs.py: the Suite runs table of COMPATIBILITY.md that the release gate reads (#189)."""

import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))
from lda import requirements, suite_runs  # noqa: E402

SUPPORTED = ["2027.Q1.2", "2026.Q1.18 LTS"]
EMPTY = """# Supported versions

## Suite runs

| Liferay DXP | Suite | Date | LDA | Result |
| --- | --- | --- | --- | --- |
| 2027.Q1.2 | Scripts | | | Not run yet |
| 2027.Q1.2 | Agents | | | Not run yet |
| 2026.Q1.18 LTS | Scripts | | | Not run yet |
| 2026.Q1.18 LTS | Agents | | | Not run yet |

## Supported LDM versions
"""


def test_the_repository_table_matches_the_supported_versions():
    text = (ROOT / "COMPATIBILITY.md").read_text(encoding="utf-8")
    assert suite_runs.problems(text, [item["version"] for item in requirements.SUPPORTED_VERSIONS]) == []


def test_an_empty_table_has_no_problems():
    assert suite_runs.problems(EMPTY, SUPPORTED) == []


def test_record_fills_in_one_row_and_keeps_the_rest():
    text = suite_runs.record(EMPTY, "2026.Q1.18 LTS", "Agents", "2027-01-12", "1.0.0-dev.540", "abc1234def5678", "Pass")
    assert "| 2026.Q1.18 LTS | Agents | 2027-01-12 | 1.0.0-dev.540 (`abc1234def56`) | Pass |" in text
    assert "| 2026.Q1.18 LTS | Scripts | | | Not run yet |" in text
    assert text.endswith("## Supported LDM versions\n")
    assert suite_runs.problems(text, SUPPORTED) == []
    row = next(r for r in suite_runs.rows(text) if r["suite"] == "Agents" and r["version"] == "2026.Q1.18 LTS")
    assert (row["lda_version"], row["commit"], row["result"]) == ("1.0.0-dev.540", "abc1234def56", "Pass")
    again = suite_runs.record(text, "2026.Q1.18 LTS", "Agents", "2027-01-14", "1.0.0-dev.541", "fff0000", "Fail")
    assert "| 2026.Q1.18 LTS | Agents | 2027-01-14 | 1.0.0-dev.541 (`fff0000`) | Fail |" in again


def test_record_refuses_unknown_rows_and_values():
    with pytest.raises(ValueError, match="no row for 2026.Q4.5 Scripts"):
        suite_runs.record(EMPTY, "2026.Q4.5", "Scripts", "2027-01-12", "1.0.0", "abc1234", "Pass")
    with pytest.raises(ValueError):
        suite_runs.record(EMPTY, "2027.Q1.2", "Browser", "2027-01-12", "1.0.0", "abc1234", "Pass")
    with pytest.raises(ValueError):
        suite_runs.record(EMPTY, "2027.Q1.2", "Scripts", "2027-01-12", "1.0.0", "abc1234", "Not available")


def test_problems_name_missing_or_extra_rows():
    problems = suite_runs.problems(EMPTY, ["2027.Q1.3", "2026.Q1.18 LTS"])
    assert len(problems) == 1
    assert "expected one per supported version and suite" in problems[0]
    assert "2027.Q1.3 Scripts" in problems[0]


def test_problems_name_cells_the_gate_cannot_read():
    text = EMPTY.replace(
        "| 2027.Q1.2 | Scripts | | | Not run yet |", "| 2027.Q1.2 | Scripts | 12.1.2027 | 1.0.0 | Pass |"
    )
    text = text.replace("| 2027.Q1.2 | Agents | | | Not run yet |", "| 2027.Q1.2 | Agents | | | Passed |")
    problems = suite_runs.problems(text, SUPPORTED)
    assert any("date '12.1.2027'" in p for p in problems)
    assert any("LDA cell '1.0.0'" in p for p in problems)
    assert any("result 'Passed'" in p for p in problems)


def test_problems_without_section_or_with_other_columns():
    assert suite_runs.problems("# Nothing\n", SUPPORTED) == ["no '## Suite runs' section"]
    other = EMPTY.replace("| Liferay DXP | Suite | Date | LDA | Result |", "| Liferay DXP | Suite | Result |")
    assert "columns are" in suite_runs.problems(other, SUPPORTED)[0]
