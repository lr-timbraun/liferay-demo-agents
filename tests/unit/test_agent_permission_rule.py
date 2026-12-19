"""Unit tests for the audit's check that every agent and the orchestrator set permissions as rules (#327)."""

import importlib.util
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("dry_run_audit", ROOT / "tests" / "dry_run_audit.py")
audit = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(audit)

AGENT_RULE = (
    "- **Permissions as Rules:** Permissions are set as rules, never per item. You never grant permissions on "
    "single items (a content item, an object entry), unless its own file says so. A permission problem goes back "
    "to the spec that owns the rule."
)
ORCHESTRATOR_RULE = (
    "A permission problem found in testing goes back to the role, Space, content or object spec that owns the "
    "rule. Never to a direct grant on single items through the API proxy or a script."
)


@pytest.mark.parametrize("text", [AGENT_RULE, ORCHESTRATOR_RULE])
def test_rule_is_found(text):
    assert audit.has_permission_rule(f"# Agent\n\n{text}\n")


@pytest.mark.parametrize(
    "text",
    [
        # No rule at all
        "# Agent\n\nNo permission rule here.\n",
        # The ban without the way back to the spec
        "# Agent\n\nYou never grant permissions on single items.\n",
        # The way back to the spec without the ban
        "# Agent\n\nA permission problem goes back to the spec that owns the rule.\n",
        # Grants on single items are allowed, not forbidden
        "# Agent\n\nGrant VIEW on single items through the API proxy.\n"
        "A permission problem goes back to the spec that owns the rule.\n",
    ],
)
def test_missing_rule_is_reported(text):
    assert not audit.has_permission_rule(text)


def test_every_agent_and_the_orchestrator_carry_the_rule():
    files = [*sorted((ROOT / "agents-src").glob("*.md")), ROOT / "templates" / "ORCHESTRATOR.template.md"]
    missing = [p.name for p in files if not audit.has_permission_rule(p.read_text("utf-8"))]
    assert missing == []
