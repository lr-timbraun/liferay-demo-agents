"""Unit tests for the audit's check that every agent forbids reading the workspace .env file (#290)."""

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
        "- **Credential Protection (The .env Ban):** You are STRICTLY FORBIDDEN from reading, parsing, or opening the local `.env` file.",
        "- You MUST NOT read or parse the local `.env` file directly.",
        "- You MUST NOT read or parse the local `.env` file or the users files.",
    ],
)
def test_rule_is_found(line):
    assert audit.has_env_rule(f"# Agent\n\n{line}\n")


@pytest.mark.parametrize(
    "text",
    [
        "# Agent\n\nThe script reads credentials from `.env` through lda.env.\n",
        "# Agent\n\nYou are forbidden from editing other folders.\nThe `.env` file holds the host.\n",
        "# Agent\n\nNo credential rule here.\n",
    ],
)
def test_missing_rule_is_reported(text):
    assert not audit.has_env_rule(text)


def test_every_agent_carries_the_rule():
    missing = [
        p.name for p in sorted((ROOT / "agents-src").glob("*.md")) if not audit.has_env_rule(p.read_text("utf-8"))
    ]
    assert missing == []


def test_key_variables_rule():
    assert audit.has_key_variables_rule(
        "- Never read, print or echo the API key environment variables (`GEMINI_API_KEY`) or the global settings file "
        "`~/.lda/settings.properties` either."
    )
    assert not audit.has_key_variables_rule("- Never read, print or echo the API key environment variables (`X`).")
    assert not audit.has_key_variables_rule("- Never read the `.env` file.")
    sources = [*sorted((ROOT / "agents-src").glob("*.md")), ROOT / "templates" / "ORCHESTRATOR.template.md"]
    missing = [p.name for p in sources if not audit.has_key_variables_rule(p.read_text("utf-8"))]
    assert missing == []
