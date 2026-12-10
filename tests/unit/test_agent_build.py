"""Unit tests for lib/lda/agent_build.py: per-agent frontmatter fields (#170)."""

import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "lib"))
from lda import agent_build as ab  # noqa: E402

DEFAULTS = {"omitClaudeMd": True, "tools": ["Read", "Bash"]}


def test_agent_fields_replace_and_extend():
    assert ab.agent_fields(DEFAULTS, {}, "p") == DEFAULTS
    assert ab.agent_fields(DEFAULTS, {"model": "sonnet", "add": {"tools": ["WebFetch"]}}, "p") == {
        "omitClaudeMd": True,
        "tools": ["Read", "Bash", "WebFetch"],
        "model": "sonnet",
    }
    assert ab.agent_fields(DEFAULTS, {"tools": ["Read"]}, "p")["tools"] == ["Read"]
    assert DEFAULTS["tools"] == ["Read", "Bash"]


@pytest.mark.parametrize("add", [{"tools": ["Bash"]}, {"tools": "WebFetch"}, {"omitClaudeMd": ["x"]}])
def test_agent_fields_refuse_bad_additions(add):
    with pytest.raises(ab.BuildError):
        ab.agent_fields(DEFAULTS, {"add": add}, "p")


def test_generated_claude_agents_list_their_tools():
    outputs = ab.build_outputs()
    claude = [p for p in outputs if p.parent.as_posix().endswith("build/claude/agents")]
    assert claude
    for path in claude:
        header = outputs[path].split("---")[1]
        assert "\ntools: [Read, Write, Edit, Glob, Grep, Bash, PowerShell, Skill" in header, path.name
    page = outputs[next(p for p in claude if p.name == "page-assembly-agent.md")]
    assert "mcp__plugin_lda_liferay-api-proxy__*" in page.split("---")[1]
