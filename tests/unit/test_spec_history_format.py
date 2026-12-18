"""Every spec template ends with the History format of skills/spec-creation/SKILL.md, section 5 (#406): entries with a
`###` heading per version, not the old one-line table."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TEMPLATES = sorted((ROOT / "skills" / "spec-creation" / "templates").glob("*.template.md"))
ENTRY = re.compile(r"^### v\d+\.\d+ \((YYYY-MM-DD|\d{4}-\d{2}-\d{2}), [^,)]+(, change \d{2})?\)$", re.M)


def test_there_are_templates():
    assert len(TEMPLATES) >= 16


@pytest.mark.parametrize("path", TEMPLATES, ids=lambda p: p.name)
def test_history_is_a_list_of_entries(path):
    text = path.read_text(encoding="utf-8")
    assert "\n## History\n" in text, "missing ## History"
    history = text.split("\n## History\n", 1)[1]
    assert "| Revision |" not in history, "the old History table"
    assert ENTRY.search(history), "no '### v1.0 (YYYY-MM-DD, Orchestrator)' entry"
    assert "Initial specification." in history


def test_skill_documents_the_entry_format():
    skill = (ROOT / "skills" / "spec-creation" / "SKILL.md").read_text(encoding="utf-8")
    indented = re.compile(ENTRY.pattern.replace("^###", r"^\s*###"), re.M)
    assert indented.search(skill)
    for field in ("Changed:", "Why:", "Verified:", "Supersedes:", "Cause:"):
        assert field in skill
