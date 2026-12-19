"""Unit tests for .github/scripts/live_test_check.py: the live test a pull request needs before merging (#322)."""

import importlib.util
import os
import pathlib
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = ROOT / ".github/scripts/live_test_check.py"
TEMPLATE = (ROOT / ".github/PULL_REQUEST_TEMPLATE.md").read_text(encoding="utf-8")

_spec = importlib.util.spec_from_file_location("live_test_check", SCRIPT)
ltc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ltc)

IMPL = ["skills/page-creation/scripts/deploy_page.py", "README.md"]
DOCS = ["README.md", "CONTRIBUTING.md", "CHANGELOG.md", "tests/unit/test_x.py", ".github/workflows/audit.yml"]

EMPTY = (
    "- [ ] Live test in a test workspace\n  - What I ran:\n  - Result:\n  - Liferay version (see COMPATIBILITY.md):\n"
)


def filled(box="x", ran="deploy_page.py --file home.json", result="page renders", version="2026.Q4.2"):
    return (
        f"- [{box}] Live test in a test workspace\n  - What I ran: {ran}\n  - Result: {result}\n"
        f"  - Liferay version (see COMPATIBILITY.md): {version}\n"
    )


def in_template(section):
    """The pull request template with its Live test items replaced by section."""
    assert EMPTY in TEMPLATE
    return TEMPLATE.replace(EMPTY, section)


@pytest.mark.parametrize(
    "path",
    [
        "skills/liferay-objects/SKILL.md",
        "skills/page-creation/references/BUILTIN_CATALOG.md",
        "lib/lda/rest.py",
        "agents-src/page-assembly-agent.md",
        "profiles/claude/profile.json",
        "templates/ORCHESTRATOR.template.md",
        "scripts/scaffold-workspace.py",
        "commands/init.md",
        "hooks/compaction.py",
        "index.js",
    ],
)
def test_implementation_paths(path):
    assert ltc.implementation_paths([path]) == [path]


def test_documentation_tests_and_ci_are_exempt():
    assert ltc.implementation_paths(DOCS + ["lib/README.md", "tests/unit/fixtures/skills/x.py", ""]) == []
    assert ltc.problems("", DOCS) == []


def test_empty_template_fails_with_every_item():
    found = ltc.problems(TEMPLATE, IMPL)
    assert len(found) == 4
    assert "not ticked" in found[0]


def test_filled_template_passes():
    assert ltc.problems(in_template(filled()), IMPL) == []


def test_unticked_box_fails_even_when_filled():
    assert ltc.problems(in_template(filled(box=" ")), IMPL) == ['The "Live test" box is not ticked.']


@pytest.mark.parametrize("field", ["ran", "result", "version"])
def test_each_field_is_required(field):
    found = ltc.problems(in_template(filled(**{field: ""})), IMPL)
    assert len(found) == 1 and "is empty" in found[0]


def test_version_needs_a_number():
    found = ltc.problems(in_template(filled(version="latest")), IMPL)
    assert len(found) == 1
    assert found[0].startswith('"Liferay version" names no version number: "latest".')
    assert "not applicable: <reason>" in found[0]


@pytest.mark.parametrize(
    "version",
    [
        "not applicable: dev-setup.py never calls Liferay",
        "Not applicable : only Claude Code plugin loading was tested",
    ],
)
def test_version_not_applicable_with_a_reason_passes(version):
    assert ltc.problems(in_template(filled(version=version)), IMPL) == []


@pytest.mark.parametrize(
    "version",
    [
        "not applicable",
        "not applicable:",
        "not applicable: -",
        "not applicable (no Liferay)",
        "not applicable (Claude Code 2.1.352)",  # a digit in the reason is no version
        "n/a",
        "none",
    ],
)
def test_version_not_applicable_needs_the_form_and_a_reason(version):
    found = ltc.problems(in_template(filled(version=version)), IMPL)
    assert len(found) == 1 and "not applicable: <reason>" in found[0]


def test_html_comments_do_not_count():
    body = in_template(filled(ran="<!-- the script -->", result="<!-- ok -->"))
    assert ltc.problems(body, IMPL) == ['"What I ran" is empty.', '"Result" is empty.']


def test_answers_may_run_over_nested_lines():
    section = (
        "- [X] Live test in a test workspace\n  - What I ran:\n    - deploy_page.py --file home.json\n"
        "    - the page-assembly-agent in Claude Code\n  - Result:\n    read back through the API\n"
        "  - Liferay version (see COMPATIBILITY.md): 2026.Q3.8\n"
    )
    ticked, values = ltc.parse_live_test(in_template(section))
    assert ticked
    assert values["What I ran"] == "- deploy_page.py --file home.json - the page-assembly-agent in Claude Code"
    assert values["Result"] == "read back through the API"


def test_fields_outside_the_live_test_section_do_not_count():
    body = in_template(EMPTY.replace("[ ]", "[x]")).replace(
        "## What changed and why", "## What changed and why\n\nResult: faster pages\nWhat I ran: nothing"
    )
    assert len(ltc.problems(body, IMPL)) == 3


def test_body_without_the_section_heading_is_read_whole():
    assert ltc.problems(filled(), IMPL) == []
    assert len(ltc.problems(None, IMPL)) == 4


@pytest.mark.parametrize("head", ["develop", "release/1.0.0"])
def test_release_merges_are_exempt(head):
    assert ltc.problems(TEMPLATE, IMPL, head) == []


def test_issue_branches_are_not_exempt():
    assert ltc.problems(TEMPLATE, IMPL, "fix/41-master-page-name")


def run(body, paths, head=""):
    env = {**os.environ, "PR_BODY": body, "HEAD_REF": head}
    return subprocess.run(
        [sys.executable, str(SCRIPT)], input="\n".join(paths), env=env, capture_output=True, text=True, check=False
    )


def test_script_exit_codes():
    assert run(TEMPLATE, DOCS).returncode == 0
    failed = run(TEMPLATE, IMPL)
    assert failed.returncode == 1
    assert "::error::" in failed.stdout
    assert run(in_template(filled()), IMPL).returncode == 0
    assert run(TEMPLATE, IMPL, "release/1.0.0").returncode == 0
