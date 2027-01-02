"""What a compacted orchestrator session keeps, by LDA phase (#404).

Claude Code compacts a session when its context reaches the threshold (`autoCompactWindow`, written by the scaffold
from the setting orchestrator.compact_window) or when the User types /compact. The plugin's hooks (hooks/hooks.json,
hooks/compaction.py) call this module:

  PreCompact               instructions(): what the summary keeps and drops in the current phase. Claude Code adds
                           the hook's output to the summary instructions.
  SessionStart (startup,   version_note(): when the workspace's plugin-owned files come from another LDA version
   resume)                 than the running plugin (the scaffold records it in .lda-version), asks for /lda:resume.
  SessionStart (compact)   session_context(): facts read from the workspace (the project state as `set_status.py
                           --state` prints it, the open tasks, the files to read), added to the context after the
                           summary, so the orchestrator continues from facts it can check.

Sub-agents fire the same hooks; their input carries `agent_type`. They get builder instructions on PreCompact and no
added context. Outside an LDA workspace both print nothing: the plugin is enabled in every project of the user.
"""

import re
from pathlib import Path

from lda import plan_status

PLAN = Path("liferay/specs/IMPLEMENTATION_PLAN.md")
DEMO_PLAN = Path("liferay/specs/DEMO_PLAN.md")
DECISIONS = Path("liferay/specs/DECISIONS.md")
RECEIPTS = Path("tests/receipts")
REPORTS = Path("tests")

PHASES = ("planning", "specs", "build", "testing", "done")

_PHASE_RE = re.compile(r"phase\s*(?P<number>[123])\b(?P<rest>.*)", re.I)
_PLANNING_STATE_RE = re.compile(r"^## Planning State[ \t]*\n(?P<body>.*?)(?=^## |\Z)", re.M | re.S)

ALWAYS = """Always keep:
- every decision, correction and preference of the User, in their words where they matter (names, wording, brand,
  personas, what to avoid), and every question the User settled;
- every sub-agent that has not reported yet (still running, or stopped on a usage limit): its agent ID, its task
  number, its spec id and what it was asked to do; a sub-agent that has reported is never resumed;
- open problems the User has not decided yet, and what you promised the User to do next.
Always drop: tool output that is already written to a file (read the file again instead), your own reasoning about
options you did not choose, and the text of files you can read again (specs, plan, storyboard, skill files)."""

PHASE_RULES = {
    "planning": """The project is in Phase 1, planning the storyboard (DEMO_PLAN.md).
Also keep: the component and architecture decisions, what the User approved or rejected in the storyboard and why,
the input files that matter and what they are for, and the questions still open with the User.
Drop: research results and web pages (keep only the facts the storyboard uses, with their source), rejected options,
init and setup output, LDM option lists.""",
    "specs": """The project is in Phase 1, writing the specs for the tasks of IMPLEMENTATION_PLAN.md.
Also keep: the component and architecture decisions, which specs are written and which are open (by spec id), the
questions a spec fork could not answer and the User's answers to them.
Drop: research, the storyboard discussion that is now in DEMO_PLAN.md, the text of written specs, init and setup
output.""",
    "build": """The project is in Phase 2, the build: sub-agents build the tasks of IMPLEMENTATION_PLAN.md.
Also keep: the tasks In Progress with the agent ID of the sub-agent working on each one, tasks that are Blocked or
Failed with the reason in one line and who is fixing them, decisions the User made during the build, and stack
problems that are still open.
Drop: the reports of completed tasks (their status is in the plan), diagnosis details of problems that are fixed, the
planning conversation, and the text of specs and skill files.""",
    "testing": """The project is in Phase 3, testing in runs (snapshot, scene tests, restore, fixes).
Also keep: the current run's number, its snapshot name (pre_testing_state_YYYYMMDD_HHMMSS) and whether it has been
restored yet, the failing steps of the last run with the sub-agent (and its agent ID) fixing each one, the deviations
from the storyboard the User accepted, and decisions the User made during testing.
Drop: the details of earlier runs (their reports are in tests/), the reports of fixes that are verified, the build
and planning conversations.""",
    "done": """The project's tests have passed (Phase 3 complete).
Also keep: the passing run's snapshot name, the deviations the User accepted, the presenter page and artifact
status, and what the User asked for next.
Drop: the build and test details, which are in the plan and the test reports.""",
}

BUILDER = """You are a sub-agent building one component. Keep: your task and its spec path, the component's folder
and files, the commands you ran and the one that failed with its error lines, the fix attempts so far and what each
changed, and what remains before you can report. Drop: skill and reference text you can read again, full command
output that worked, and file contents you can read again."""

SECTION = {
    "planning": "Phase 1: Demo Planning & Technical Preparation",
    "specs": "Phase 1: Demo Planning & Technical Preparation (step 5, the specs)",
    "build": "Phase 2: Implementation",
    "testing": "Phase 3: Testing",
    "done": "Phase 3: Testing (step 7)",
}

# Phase Entry Steps of ORCHESTRATOR.md, named after a compaction when the previous phase is complete and this one has
# not started yet (a transition in the same session, #405)
ENTRY = {
    "build": "the preflight (scripts/preflight.py in the LDA plugin's folder) must pass before the first delegation",
    "testing": "the preflight, then draft_tests.py --check (browser-use skill), then Phase 3 step 1 (the snapshot)",
}

# The LDA version that last refreshed the workspace's plugin-owned files (written by the scaffold, #405)
VERSION_STAMP = Path(".lda-version")


def is_workspace(root):
    """True when root is an LDA workspace: it has the orchestrator file or the specs folder."""
    root = Path(root)
    return (root / "ORCHESTRATOR.md").is_file() or (root / "liferay" / "specs").is_dir()


def _read(path):
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


def phase_from_text(phase_text, has_plan):
    """The phase a recorded phase text names. "Phase N complete" means the session continues with the next phase.
    None when the text names no phase."""
    match = _PHASE_RE.search(phase_text or "")
    if not match:
        return None
    number, complete = int(match["number"]), "complete" in match["rest"].lower()
    if number == 1:
        if complete:
            return "build"
        return "specs" if has_plan else "planning"
    if number == 2:
        return "testing" if complete else "build"
    return "done" if complete else "testing"


def transition_pending(root):
    """True when the recorded phase is "Phase N complete": the next phase has not started yet."""
    state = plan_status.read_state(_read(Path(root) / PLAN)) or {}
    return bool(re.search(r"phase\s*[12]\b.*complete", state.get("phase", ""), re.I))


def phase(root):
    """The project's phase: planning, specs, build, testing or done (see PHASES)."""
    root = Path(root)
    plan_text = _read(root / PLAN)
    if plan_text:
        state = plan_status.read_state(plan_text) or {}
        found = phase_from_text(state.get("phase", ""), True)
        if found:
            return found
        # No phase recorded: the tasks tell whether the build has started
        counts = plan_status.counts(plan_status.parse(plan_text))
        started = counts["Completed"] + counts["In Progress"] + counts["Blocked"] + counts["Failed"]
        return "build" if started else "specs"
    match = _PLANNING_STATE_RE.search(_read(root / DEMO_PLAN))
    if match:
        field = re.search(r"^\*\*Phase:\*\*(?P<value>.*)$", match["body"], re.M)
        found = phase_from_text(field["value"] if field else "", False)
        if found:
            return found
    return "planning"


def instructions(root, agent_type=None):
    """The PreCompact output: what the summary keeps and drops. "" outside an LDA workspace."""
    if agent_type:
        return BUILDER
    if not is_workspace(root):
        return ""
    current = phase(root)
    return f"LDA orchestrator session. {PHASE_RULES[current]}\n{ALWAYS}"


def _newest(paths):
    paths = sorted(paths, key=lambda p: p.name)
    return paths[-1] if paths else None


def session_context(root, agent_type=None):
    """The SessionStart output after a compaction: facts from the workspace, never claims of the hook's own. "" for
    sub-agents and outside an LDA workspace."""
    root = Path(root)
    if agent_type or not is_workspace(root):
        return ""
    current = phase(root)
    lines = ["LDA project state after the compaction, read from the workspace files:"]
    plan_text = _read(root / PLAN)
    if plan_text:
        lines.append(f"From {PLAN.as_posix()} (what `set_status.py --state` prints):")
        lines += ["  " + line for line in plan_status.format_state(plan_text).splitlines()]
        tasks = plan_status.parse(plan_text)
        open_tasks = [
            t for t in tasks if plan_status.current_status(t["status"] or "") in ("In Progress", "Blocked", "Failed")
        ]
        for task in open_tasks:
            spec = f" ({task['spec']})" if task["spec"] else ""
            lines.append(f"  Task {task['id']}{spec}: {plan_status.current_status(task['status'])} - {task['title']}")
    else:
        lines.append(f"No {PLAN.as_posix()} yet.")
        if (root / DEMO_PLAN).is_file():
            lines.append(f"The storyboard and its Planning State are in {DEMO_PLAN.as_posix()}.")
    files = [p.as_posix() for p in (DEMO_PLAN, PLAN, DECISIONS) if (root / p).is_file()]
    if files:
        lines.append("Files to read again when you need their content: " + ", ".join(files) + ".")
    if current in ("testing", "done"):
        receipts = _newest(p for p in (root / RECEIPTS).glob("*") if p.is_dir()) if (root / RECEIPTS).is_dir() else None
        report = _newest((root / REPORTS).glob("TEST_REPORT_*.md")) if (root / REPORTS).is_dir() else None
        if receipts:
            lines.append(f"Newest test run receipts: {receipts.relative_to(root).as_posix()}/")
        if report:
            lines.append(f"Newest test report: {report.relative_to(root).as_posix()}")
    if current in ENTRY and transition_pending(root):
        lines.append(
            f"The previous phase is complete and the next one has not started: run its entry steps first (Phase "
            f"Entry Steps in ORCHESTRATOR.md: {ENTRY[current]}), then confirm the next action with the User."
        )
    lines.append(
        f'Phase: {current}. Continue with the section "{SECTION[current]}" of ORCHESTRATOR.md; the agent IDs of '
        "running sub-agents are in the summary above."
    )
    return "\n".join(lines)


def write_version_stamp(version, root="."):
    """Records the LDA version that refreshed the workspace's plugin-owned files. True when it changed."""
    path = Path(root) / VERSION_STAMP
    if _read(path).strip() == version:
        return False
    path.write_text(version + "\n", encoding="utf-8")
    return True


def version_note(root, plugin_version, agent_type=None):
    """The SessionStart note when a session opens in a workspace whose plugin-owned files come from another LDA
    version than the running plugin (an update since the last /lda:init, /lda:activate or /lda:resume). "" when they
    match, for sub-agents, outside an LDA workspace and when either version is unknown."""
    root = Path(root)
    if agent_type or not is_workspace(root) or not plugin_version or plugin_version == "unknown":
        return ""
    stamp = _read(root / VERSION_STAMP).strip()
    if stamp == plugin_version:
        return ""
    written = f"LDA {stamp}" if stamp else "an older LDA version that did not record it"
    return (
        f"The LDA plugin running now is {plugin_version}, but this workspace's orchestrator files were written by "
        f"{written}. Before anything else, tell the User and ask them to run /lda:resume: it refreshes those files "
        "and checks the instance. Until then the rules you loaded may not match the plugin's scripts."
    )


def extension_root_note(root, plugin_root, agent_type=None):
    """The SessionStart line that names `<extension_root>`, the plugin's folder, so the orchestrator can run the
    plugin's scripts (preflight, inspect_state) before it has loaded a skill. "" for sub-agents and outside a
    workspace."""
    if agent_type or not plugin_root or not is_workspace(Path(root)):
        return ""
    return f"<extension_root> in ORCHESTRATOR.md, the LDA plugin's folder, is {Path(plugin_root).as_posix()}."
