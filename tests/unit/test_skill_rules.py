"""Unit tests for lib/lda/skill_rules.py: skill rules, their coverage in spec guides and script refusals (#366)."""

import json
import pathlib
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))
from lda import skill_rules  # noqa: E402

SCRIPT = """import sys

def check(data, problems, where):
    if "resources" in data:
        problems.append(f"{where}: [demo-skill.no-resources] a resources folder is not supported")
    if "name" not in data:
        problems.append(f"{where}: needs a 'name'")  # builder-only
    problems.add(where, "the type must be 'component'")
    problems.append(message)
    sys.exit(f"Error: {where} cannot be read")
"""


@pytest.fixture
def tree(tmp_path, monkeypatch):
    """A repository with one skill (demo-skill), one guide that covers it and one script."""
    monkeypatch.setattr(skill_rules, "GUIDE_SKILLS", {"DEMO_SPEC_GUIDE.md": ["demo-skill"]})
    skill = tmp_path / "skills" / "demo-skill"
    (skill / "references").mkdir(parents=True)
    (skill / "scripts").mkdir()
    (skill / "SKILL.md").write_text("# Demo\n\nNever ship image files. <!-- skill-rule demo-skill.no-resources -->\n")
    (skill / "references" / "GUIDE.md").write_text("# Reference\n")
    (skill / "scripts" / "deploy.py").write_text(SCRIPT)
    guides = tmp_path / "skills" / "spec-creation" / "references"
    guides.mkdir(parents=True)
    (guides / "DEMO_SPEC_GUIDE.md").write_text("Images are set by the page. <!-- covers demo-skill.no-resources -->\n")
    (tmp_path / "lib" / "lda").mkdir(parents=True)
    (tmp_path / "tests").mkdir()
    baseline = {"skills/demo-skill/scripts/deploy.py": ["Error: {} cannot be read", "the type must be 'component'"]}
    (tmp_path / "tests" / "skill_rule_baseline.json").write_text(json.dumps(baseline))
    return tmp_path


def messages(root):
    return [f"{where}: {msg}" for _, where, msg in skill_rules.findings(root)]


def test_refusals_are_found_with_their_ids_and_marks():
    found = skill_rules.refusals(SCRIPT)
    assert [(t, rule, builder) for _, t, rule, builder in found] == [
        ("{}: [demo-skill.no-resources] a resources folder is not supported", "demo-skill.no-resources", False),
        ("{}: needs a 'name'", None, True),
        ("the type must be 'component'", None, False),
        ("Error: {} cannot be read", None, False),
    ]


def test_builder_only_on_the_line_before_the_call_counts():
    text = "def f(problems):\n    # builder-only\n    problems.append(\n        'needs a list'\n    )\n"
    assert [builder for *_, builder in skill_rules.refusals(text)] == [True]


def test_a_consistent_tree_has_no_findings(tree):
    assert messages(tree) == []


def test_an_uncovered_rule_is_reported(tree):
    (tree / "skills/spec-creation/references/DEMO_SPEC_GUIDE.md").write_text("Images are set by the page.\n")
    assert messages(tree) == [
        "skills/demo-skill/SKILL.md:3: rule 'demo-skill.no-resources' is not covered by DEMO_SPEC_GUIDE.md "
        "(<!-- covers demo-skill.no-resources -->)"
    ]


def test_unknown_ids_in_guides_and_scripts_are_reported(tree):
    (tree / "skills/demo-skill/SKILL.md").write_text("# Demo\n")
    found = messages(tree)
    assert (
        "skills/spec-creation/references/DEMO_SPEC_GUIDE.md:1: covers unknown rule 'demo-skill.no-resources'" in found
    )
    assert "skills/demo-skill/scripts/deploy.py:5: refusal names unknown rule 'demo-skill.no-resources'" in found


def test_a_rule_id_must_start_with_its_skill_and_be_unique(tree):
    skill_md = tree / "skills/demo-skill/SKILL.md"
    skill_md.write_text(skill_md.read_text() + "Other. <!-- skill-rule other-skill.thing -->\n")
    (tree / "skills/demo-skill/references/GUIDE.md").write_text("Again. <!-- skill-rule demo-skill.no-resources -->\n")
    found = messages(tree)
    assert any("must start with its skill's folder name 'demo-skill.'" in m for m in found)
    assert any("rule 'demo-skill.no-resources' is already defined at skills/demo-skill/SKILL.md:3" in m for m in found)


def test_a_new_refusal_without_id_is_reported(tree):
    script = tree / "skills/demo-skill/scripts/deploy.py"
    script.write_text(script.read_text() + "    problems.add(where, 'the guide must allow this')\n")
    assert messages(tree) == [
        "skills/demo-skill/scripts/deploy.py:11: new refusal without a rule id: start its message with "
        "[<skill>.<rule>] (a rule the spec guide covers) or mark it '# builder-only'"
    ]


def test_a_stale_baseline_entry_is_reported(tree):
    script = tree / "skills/demo-skill/scripts/deploy.py"
    script.write_text(script.read_text().replace("problems.add(where, \"the type must be 'component'\")", "pass"))
    assert messages(tree) == [
        "tests/skill_rule_baseline.json: stale entry for skills/demo-skill/scripts/deploy.py: "
        "remove \"the type must be 'component'\""
    ]


def test_an_edited_baseline_message_counts_as_new(tree):
    script = tree / "skills/demo-skill/scripts/deploy.py"
    script.write_text(script.read_text().replace("must be 'component'", "must be 'input'"))
    found = messages(tree)
    assert any("deploy.py:8: new refusal without a rule id" in m for m in found)
    assert any("stale entry" in m for m in found)


def test_a_guide_missing_from_the_mapping_is_reported(tree):
    (tree / "skills/spec-creation/references/OTHER_SPEC_GUIDE.md").write_text("# Other\n")
    assert messages(tree) == [
        "skills/spec-creation/references/OTHER_SPEC_GUIDE.md: spec guide missing from GUIDE_SKILLS in "
        "lib/lda/skill_rules.py"
    ]


@pytest.fixture
def mapped(monkeypatch):
    monkeypatch.setattr(skill_rules, "GUIDE_SKILLS", {"DEMO_SPEC_GUIDE.md": ["demo-skill"]})


def test_an_unmarked_prose_rule_warns_when_the_guide_did_not_change(mapped):
    added = {"skills/demo-skill/references/GUIDE.md": [(7, "Never use a resources folder.")]}
    assert [where for where, _ in skill_rules.prose_warnings(added)] == ["skills/demo-skill/references/GUIDE.md:7"]


@pytest.mark.parametrize(
    "added",
    [
        # The guide changed in the same pull request
        {
            "skills/demo-skill/SKILL.md": [(3, "Never use a resources folder.")],
            "skills/spec-creation/references/DEMO_SPEC_GUIDE.md": [(1, "Images are set by the page.")],
        },
        # Marked as a rule, or as a rule of the builder alone
        {"skills/demo-skill/SKILL.md": [(3, "Never ship images. <!-- skill-rule demo-skill.no-images -->")]},
        {"skills/demo-skill/SKILL.md": [(3, "Indentation must be two spaces. <!-- builder-only -->")]},
        # Not a rule, not a skill document, or a skill that builds no spec
        {"skills/demo-skill/SKILL.md": [(3, "The script deploys the fragment.")]},
        {"skills/demo-skill/scripts/deploy.py": [(3, "# never retry")]},
        {"skills/browser-use/SKILL.md": [(3, "Never click twice.")]},
    ],
)
def test_no_prose_warning(mapped, added):
    assert skill_rules.prose_warnings(added) == []


def test_added_lines_compares_with_the_base_branch(tmp_path):
    def git(*args):
        subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)

    git("init", "-q")
    git("config", "user.email", "test@example.invalid")
    git("config", "user.name", "Test")
    doc = tmp_path / "skills" / "demo-skill" / "SKILL.md"
    doc.parent.mkdir(parents=True)
    doc.write_text("# Demo\n\nOld text.\n")
    git("add", ".")
    git("commit", "-q", "-m", "base")
    git("update-ref", "refs/remotes/origin/develop", "HEAD")
    doc.write_text("# Demo\n\nOld text.\nNever ship images.\n")
    git("commit", "-q", "-am", "change")
    assert skill_rules.added_lines(tmp_path, "develop") == {"skills/demo-skill/SKILL.md": [(4, "Never ship images.")]}
    assert skill_rules.added_lines(tmp_path, "missing") is None


def test_every_guide_is_mapped_and_every_mapped_skill_exists():
    found = [f for f in skill_rules.findings(ROOT) if "GUIDE_SKILLS" in f[2]]
    assert found == []
