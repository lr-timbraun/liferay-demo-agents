"""Unit tests for the audit's check that language keys are converted only through lda.languages (#505)."""

import importlib.util
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("dry_run_audit", ROOT / "tests" / "dry_run_audit.py")
audit = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(audit)


@pytest.mark.parametrize(
    "line",
    [
        'return language.replace("-", "_")',
        "return {k.replace('-', '_'): v for k, v in value.items()}",
        'code.replace( "_" , "-" )',
    ],
)
def test_a_swap_is_found(line):
    assert audit.separator_swaps(f"x = 1\n{line}\n") == [2]


@pytest.mark.parametrize(
    "line",
    [
        'return name.upper().replace("-", "_")  # not a language key',
        "return language_id(language)",
        'slug.replace("-", " ")',
        'value.replace(".", "_")',
    ],
)
def test_other_lines_pass(line):
    assert audit.separator_swaps(line) == []


def test_the_repository_has_no_swap():
    report = audit.Report()
    audit.check_language_keys(report)
    assert report.count("ERROR") == 0
