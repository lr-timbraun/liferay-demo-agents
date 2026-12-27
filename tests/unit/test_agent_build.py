"""Unit tests for lib/lda/agent_build.py: per-agent frontmatter fields (#170)."""

import pathlib
import re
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
        tools = next((line for line in header.splitlines() if line.startswith("tools: [")), "")
        assert "Read" in tools and "Skill" in tools, path.name  # the list, in whatever order profiles/ gives
    page = outputs[next(p for p in claude if p.name == "page-assembly-agent.md")]
    assert "mcp__plugin_lda_liferay-api-proxy__*" in page.split("---")[1]


# The rules file, its rendering and the generated files (#71)

RULES = """<!-- set agent: shared split -->
<!-- example fragment glob: (such as `**/fragment.json`) -->
<!-- example fragment empty: -->

<!-- rule shared -->
Read files{{glob}} before you change them.

<!-- rule split cli=claude -->
Use Read.
<!-- rule split cli=gemini -->
Use read_file.
"""


def load(tmp_path, monkeypatch, text):
    path = tmp_path / "rules.md"
    path.write_text(text, encoding="utf-8")
    monkeypatch.setattr(ab, "RULES_PATH", path)
    return ab.load_rules()


def test_load_rules_reads_rules_sets_and_examples(tmp_path, monkeypatch):
    rules, sets, examples = load(tmp_path, monkeypatch, RULES)
    assert rules == {
        "shared": {"*": "Read files{{glob}} before you change them."},
        "split": {"claude": "Use Read.", "gemini": "Use read_file."},
    }
    assert sets == {"agent": ["shared", "split"]}
    assert examples == {"fragment": {"glob": " (such as `**/fragment.json`)", "empty": ""}}


@pytest.mark.parametrize(
    "text, message",
    [
        ("<!-- rule a cli=codex -->\nx\n", "unknown cli 'codex'"),
        ("<!-- rule a -->\nx\n<!-- rule a -->\ny\n", "rule 'a' defined twice for *"),
        ("<!-- rule a -->\nline one\nline two\n", "rule 'a' must be a single line"),
        ("<!-- rule a -->\nx\n<!-- rule a cli=claude -->\ny\n", "both a shared text and CLI variants"),
        ("<!-- rule a cli=claude -->\nx\n", "needs a variant for every CLI"),
        ("<!-- set agent: missing -->\n", "set 'agent' names unknown rule 'missing'"),
    ],
)
def test_load_rules_refuses_a_bad_rules_file(tmp_path, monkeypatch, text, message):
    with pytest.raises(ab.BuildError, match=re.escape(message)):
        load(tmp_path, monkeypatch, text)


def test_expand_numbers_the_rules_with_the_placeholder_indent_and_examples(tmp_path, monkeypatch):
    rules, sets, examples = load(tmp_path, monkeypatch, RULES)
    text = "# Agent\n  {{rules agent examples=fragment}}\nEnd"
    assert ab.expand(text, "gemini", rules, sets, examples, "a.md") == [
        "# Agent",
        "  1. Read files (such as `**/fragment.json`) before you change them.",
        "  2. Use read_file.",
        "End",
    ]
    assert ab.expand("{{rules agent examples=none}}", "claude", rules, sets, examples, "a.md") == [
        "1. Read files before you change them.",
        "2. Use Read.",
    ]


@pytest.mark.parametrize(
    "line, message",
    [
        ("{{rules other}}", "unknown rule set 'other'"),
        ("{{rules agent examples=page}}", "unknown examples flavor 'page'"),
        ("Text {{rules agent}}", "malformed rules placeholder"),
    ],
)
def test_expand_refuses_bad_placeholders(tmp_path, monkeypatch, line, message):
    rules, sets, examples = load(tmp_path, monkeypatch, RULES)
    with pytest.raises(ab.BuildError, match=re.escape(message)):
        ab.expand(line, "claude", rules, sets, examples, "a.md")


@pytest.mark.parametrize(
    "value, expected",
    [
        (True, "true"),
        (3, "3"),
        ("sonnet", "sonnet"),
        ("yes", '"yes"'),
        ("a: b", '"a: b"'),
        (["Read", "on"], '[Read, "on"]'),
    ],
)
def test_yaml_scalar(value, expected):
    assert ab.yaml_scalar(value) == expected


def test_add_frontmatter_appends_fields_before_the_closing_line():
    lines = ["---", "name: a", "---", "Body"]
    assert ab.add_frontmatter(lines, {"model": "sonnet"}, "a.md") == ["---", "name: a", "model: sonnet", "---", "Body"]
    assert ab.add_frontmatter(lines, {}, "a.md") is lines


@pytest.mark.parametrize(
    "lines, message", [(["Body"], "missing frontmatter"), (["---", "name: a", "---"], "already defines")]
)
def test_add_frontmatter_refuses(lines, message):
    with pytest.raises(ab.BuildError, match=message):
        ab.add_frontmatter(lines, {"name": "b"}, "a.md")


def test_the_committed_generated_files_are_current():
    assert ab.stale_outputs() == []
