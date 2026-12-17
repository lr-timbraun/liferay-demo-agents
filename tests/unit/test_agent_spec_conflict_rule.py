"""Unit tests for the audit's check that every agent reports a spec-skill conflict instead of working around it (#334)."""

import importlib.util
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("dry_run_audit", ROOT / "tests" / "dry_run_audit.py")
audit = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(audit)

RULE = (
    "**Spec Conflicts Go Back to the Spec:** When your spec asks for something your skill's rules forbid, "
    "never work around the rule. Build the rest and report it: `Open:` names the spec section, what it asks "
    "and the skill rule it breaks."
)


def test_rule_is_found():
    assert audit.has_spec_conflict_rule(f"# Agent\n\n{RULE}\n")


@pytest.mark.parametrize(
    "text",
    [
        # No rule at all
        "# Agent\n\nNo conflict rule here.\n",
        # The ban without the report
        "# Agent\n\nWhen the spec asks for what the skill forbids, never work around the rule.\n",
        # The report without the ban
        "# Agent\n\n`Open:` names the spec section that is wrong.\n",
        # A workaround is asked for, not forbidden
        "# Agent\n\nWhen the spec asks for what the skill forbids, embed the image instead.\n"
        "`Open:` names the spec section.\n",
    ],
)
def test_missing_rule_is_reported(text):
    assert not audit.has_spec_conflict_rule(text)


def test_every_generated_agent_carries_the_rule():
    agents = {p.name for p in (ROOT / "agents-src").glob("*.md")}
    outputs = audit.agent_build.build_outputs()
    checked = [p for p in outputs if p.name in agents]
    assert len(checked) == 2 * len(agents)
    missing = [str(p.relative_to(ROOT)) for p in checked if not audit.has_spec_conflict_rule(outputs[p])]
    assert missing == []
