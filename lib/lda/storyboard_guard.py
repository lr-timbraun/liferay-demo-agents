"""Storyboard tests only through test-agents and run_tests.py (hooks/storyboard_guard.py, #409).

A PreToolUse hook passes each Agent tool call of a Claude Code session here. A delegation to an agent that is not one
of LDA's (general-purpose, a fork, none named) whose prompt is a storyboard or scene test or asks for browser
automation code is denied, with a reason that names the way LDA tests a storyboard. Delegations to LDA's agents, and
any other delegation (research that reads a web page included), pass.
"""

import re
from pathlib import Path

# A test of the demo: a verb of testing near the storyboard, a scene or the demo flow
_TEST_VERB = r"(?:test|tests|testing|run|runs|running|click(?:s|ing)?\s+through|walk(?:s|ing)?\s+through|verif(?:y|ies|ying)|exercis(?:e|es|ing)|replay)"
_DEMO_OBJECT = r"(?:storyboard|demo\s+flow|demo\s+script|scenes?(?:\s+\d+)?|DEMO_PLAN\.md)"
_STORYBOARD_TEST = re.compile(
    rf"\b{_TEST_VERB}\b[^.\n]{{0,60}}\b{_DEMO_OBJECT}|\b{_DEMO_OBJECT}\b[^.\n]{{0,40}}\b(?:test|tests|testing|run|click-through|walkthrough)\b",
    re.I,
)
_SCENE_FILE = re.compile(
    r"liferay/tests/scene-\d+\.json|\bscene-\d{2}\.json|\brun_tests\.py\b|\bdraft_tests\.py\b", re.I
)
_BROWSER_CODE = re.compile(
    r"\b(?:write|writes|writing|create|build|generate|code|script|use|using)\b[^.\n]{0,40}\b(?:playwright|selenium|puppeteer)\b"
    r"|\b(?:playwright|selenium|puppeteer)\b[^.\n]{0,40}\b(?:script|code|test|tests|automation)\b",
    re.I,
)

REASON = (
    "LDA: storyboard tests never go to a general-purpose or other non-LDA agent, and nobody writes browser code for "
    "them. An authoring run (draft_tests.py --check lists a missing or out-of-date scene file) delegates one "
    "lda:test-agent task per scene, exactly 'SCENE <N>' with its scene file liferay/tests/scene-<NN>.json "
    "(ORCHESTRATOR.md, Phase 3, step 2); a scripted run is run_tests.py, which needs no agent. When the scripts lack "
    "something a scene needs, the test-agent writes a feedback file and reports it Open: tell the User what is missing "
    "and continue with the other scenes. If this delegation is not a storyboard test (for example research that reads "
    "a web page), say so in the prompt without asking it to test the storyboard or a scene."
)


def is_workspace(root):
    root = Path(root)
    return (root / "ORCHESTRATOR.md").is_file() or (root / "liferay" / "specs").is_dir()


def is_lda_agent(subagent_type):
    name = (subagent_type or "").strip()
    return name.startswith("lda:") or name.endswith("-agent") and ":" not in name and name != "general-purpose"


def what(prompt, planning=False):
    """Which kind of storyboard test the prompt asks for, or None. While the storyboard is planned (planning=True),
    research about it is common and nothing can be tested yet, so only scene files and browser code count."""
    text = prompt or ""
    if _SCENE_FILE.search(text):
        return "a scene test file or test script"
    if _BROWSER_CODE.search(text):
        return "browser automation code"
    if not planning and _STORYBOARD_TEST.search(text):
        return "a storyboard test"
    return None


def denial(data, root):
    """The reason to deny this Agent call, or None to let it pass."""
    if data.get("tool_name") != "Agent" or not is_workspace(root):
        return None
    tool_input = data.get("tool_input") or {}
    if is_lda_agent(tool_input.get("subagent_type")):
        return None
    from lda import compaction

    planning = compaction.phase(root) in ("planning", "specs")
    kind = what(f"{tool_input.get('description') or ''}\n{tool_input.get('prompt') or ''}", planning)
    return f"{REASON} (This delegation asks for {kind}.)" if kind else None
