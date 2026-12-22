"""Unit tests for lib/lda/registry.py: the swarm registry built from agents-src (#71)."""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "lib"))
from lda import registry  # noqa: E402

AGENT = """\ufeff---
name: example-agent
description: 'Builds one example | with a pipe'
tools: Read
---

# Example

## Skills Portfolio
- `liferay-content`: CMS content
* spec-creation

Text after the list ends it.
- not-a-skill
"""


def test_read_agent_takes_name_description_and_skills(tmp_path):
    path = tmp_path / "example.md"
    path.write_text(AGENT, encoding="utf-8")
    assert registry.read_agent(path) == (
        "example-agent",
        "Builds one example | with a pipe",
        ["liferay-content", "spec-creation"],
    )


def test_read_agent_without_frontmatter_or_skills_uses_the_file_name(tmp_path):
    path = tmp_path / "bare-agent.md"
    path.write_text("# Bare\n\nNo skills here.\n", encoding="utf-8")
    assert registry.read_agent(path) == ("bare-agent", "", [])


def test_render_escapes_pipes_and_lists_skills(tmp_path, monkeypatch):
    (tmp_path / "example.md").write_text(AGENT, encoding="utf-8")
    monkeypatch.setattr(registry, "AGENTS_DIR", tmp_path)
    rendered = registry.render()
    assert rendered.startswith(registry.HEADER)
    assert rendered.endswith(
        "| `example-agent` | Builds one example / with a pipe | `liferay-content`, `spec-creation` |\n"
    )


def test_every_agent_source_names_skills_that_exist():
    skills_dir = registry.EXTENSION_ROOT / "skills"
    for path in sorted(registry.AGENTS_DIR.glob("*.md")):
        name, description, skills = registry.read_agent(path)
        assert description, f"{path.name}: no description"
        assert skills, f"{path.name}: no Skills Portfolio"
        missing = [s for s in skills if not (skills_dir / s / "SKILL.md").exists()]
        assert not missing, f"{name}: unknown skills {missing}"


def test_the_committed_registry_is_up_to_date():
    assert registry.REGISTRY_PATH.read_text(encoding="utf-8") == registry.render()
