"""The version test suite's logic (#78): the manifest, running its steps in order, the report and the update of
COMPATIBILITY.md. run.py is the command line around it; the agent test suite (#467) imports the same parts.

The manifest (suite.json) has three keys:

  host   the host name of the suite's workspace (hosts entries for it and its microservice subdomains are set up once)
  stage  fixture folders copied into the workspace before the steps run: {"from": <repo path>, "to": <workspace path>}
  steps  in dependency order, each:
           id           unique name
           skill        the skill folder the step tests (its row in COMPATIBILITY.md, "Results per skill")
           script       the script, relative to the repository root, run with the workspace as working directory
           args         its arguments; "{run}" becomes the run's id (its start time), for names that must be new
                        in every run, such as a snapshot's
           after        ids of the steps it needs: when one of them did not pass, the step is skipped
           check        run the script with --check first (default true; false for --new, check_page and the like)
           creates      the workspace path a scaffold step (--new) creates: when it exists, the step counts as done
                        instead of running, so the steps run again in a reused workspace (#568); the scripts still
                        refuse to overwrite a scaffold
           expect       {"fails_with": "<text>" or ["<text>", ...]}: a failure whose output contains the text (every
                        text of the list) counts as a pass: a step that stops where the deploy order says it does, or
                        whose only problem is a known bug with an issue of its own
           restart      exit code 2 asks for an LDM restart (a microservice's first deploy): the suite runs
                        `ldm stop` and `ldm run` and runs the step again
           timeout      seconds (default 600)
           unavailable  {"<year>.Q<n>": "<reason, with the skill reference that documents it>"}: on every patch of
                        that quarterly release the step is reported as not available instead of run
           note         a remark for the report

A step's status is pass, fail, skipped or not available. A skill's status in a run is the worst of its steps'.
"""

import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
if str(REPO / "lib") not in sys.path:
    sys.path.insert(0, str(REPO / "lib"))
from lda import suite_runs  # noqa: E402

MANIFEST = Path(__file__).resolve().parent / "suite.json"
RESULTS = Path(__file__).resolve().parent / "results"

PASS, FAIL, SKIPPED, UNAVAILABLE = "pass", "fail", "skipped", "not available"
# Worst first: a skill with one failing step fails.
SEVERITY = [FAIL, SKIPPED, UNAVAILABLE, PASS]
LABELS = {PASS: "Pass", FAIL: "Fail", SKIPPED: "Skipped", UNAVAILABLE: "Not available"}

STEP_KEYS = {
    "id",
    "skill",
    "script",
    "args",
    "after",
    "check",
    "creates",
    "expect",
    "restart",
    "timeout",
    "unavailable",
    "note",
}
QUARTERLY = re.compile(r"^\d{4}\.Q[1-4]$")
DEFAULT_TIMEOUT = 600
TAIL_LINES = 15


def load_manifest(path=MANIFEST):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def quarterly(version):
    """The quarterly release key of a lda.liferay_version.Version, e.g. 2026.Q1."""
    return f"{version.year}.Q{version.quarter}"


def manifest_problems(manifest, repo=REPO, supported_quarterlies=None):
    """What is wrong with a manifest: unknown keys, duplicate or unknown ids, a dependency listed after its step,
    a script or fixture folder that does not exist, and "unavailable" entries that are not a supported quarterly
    release (stale once that release is dropped). An empty list when it is valid."""
    problems = []
    if not isinstance(manifest.get("host"), str) or not manifest["host"]:
        problems.append("'host' must be a host name")
    for index, entry in enumerate(manifest.get("stage", [])):
        if set(entry) != {"from", "to"}:
            problems.append(f"stage[{index}] needs exactly 'from' and 'to'")
        elif not (repo / entry["from"]).is_dir():
            problems.append(f"stage[{index}]: {entry['from']} is not a folder of the repository")
    seen = set()
    for index, step in enumerate(manifest.get("steps", [])):
        where = f"step {step.get('id', index)}"
        unknown = set(step) - STEP_KEYS
        if unknown:
            problems.append(f"{where}: unknown keys {sorted(unknown)}")
        for key in ("id", "skill", "script"):
            if not isinstance(step.get(key), str) or not step.get(key):
                problems.append(f"{where}: '{key}' is required")
        if step.get("id") in seen:
            problems.append(f"{where}: the id is used twice")
        if isinstance(step.get("skill"), str) and not (repo / "skills" / step["skill"]).is_dir():
            problems.append(f"{where}: '{step['skill']}' is not a skill folder")
        if isinstance(step.get("script"), str) and not (repo / step["script"]).is_file():
            problems.append(f"{where}: the script {step['script']} does not exist")
        if not isinstance(step.get("args", []), list):
            problems.append(f"{where}: 'args' must be a list")
        if "creates" in step and not (isinstance(step["creates"], str) and step["creates"]):
            problems.append(f"{where}: 'creates' must be a workspace path")
        for dependency in step.get("after", []):
            if dependency not in seen:
                problems.append(f"{where}: 'after' names '{dependency}', which is not an earlier step")
        for key in step.get("unavailable", {}):
            if not QUARTERLY.match(key):
                problems.append(f"{where}: unavailable key '{key}' must be a quarterly release such as 2026.Q1")
            elif supported_quarterlies is not None and key not in supported_quarterlies:
                problems.append(f"{where}: unavailable key '{key}' is not a supported release any more; remove it")
        seen.add(step.get("id"))
    return problems


def tail(output, lines=TAIL_LINES):
    return "\n".join(str(output or "").rstrip().splitlines()[-lines:])


def run_steps(steps, version, execute, restart=None, only=None, log=print, run_id="run", exists=None):
    """Run the manifest's steps for a Version and return one result per step, in order.

    execute(step, args) runs the step's script with these arguments and returns (exit code, output); restart() runs
    `ldm stop` and `ldm run` and returns (ok, output). Both are given by the caller, so that this logic runs without
    Liferay. With `only` (a set of ids) the other steps are reported as skipped ("not selected") and count as done
    for the selected steps that depend on them: that reruns steps in a workspace where the others already ran.
    exists(path) says whether a workspace path exists: a step whose "creates" path exists passes without running.
    """
    results = []
    status_of = {}
    key = quarterly(version)
    for step in steps:
        result = {"id": step["id"], "skill": step["skill"], "status": PASS, "detail": step.get("note", "")}
        reason = step.get("unavailable", {}).get(key)
        # With `only`, a step that was not selected counts as done: --steps reruns steps in a kept workspace
        missing = [
            dependency
            for dependency in step.get("after", [])
            if status_of.get(dependency) != PASS and not (only is not None and dependency not in only)
        ]
        if reason:
            result.update(status=UNAVAILABLE, detail=reason)
        elif only is not None and step["id"] not in only:
            result.update(status=SKIPPED, detail="not selected")
        elif missing:
            result.update(status=SKIPPED, detail="needs " + ", ".join(f"{m} ({status_of.get(m)})" for m in missing))
        elif step.get("creates") and exists is not None and exists(step["creates"]):
            # A scaffold that a run before this one created, in a reused workspace: done, and not overwritten
            result["detail"] = f"{step['creates']} exists already: not created again"
            log(f"--- {step['id']} ({step['skill']}): {result['detail']}")
        else:
            log(f"--- {step['id']} ({step['skill']})")
            result.update(_run_one(step, execute, restart, run_id))
            log(f"    {result['status']}" + (f": {result['detail'].splitlines()[-1]}" if result["detail"] else ""))
        status_of[step["id"]] = result["status"]
        results.append(result)
    return results


def _run_one(step, execute, restart, run_id="run"):
    args = [str(arg).replace("{run}", run_id) for arg in step.get("args", [])]
    if step.get("check", True):
        code, output = execute(step, [*args, "--check"])
        if code != 0:
            return {"status": FAIL, "detail": f"--check failed (exit {code}):\n{tail(output)}"}
    code, output = execute(step, args)
    restarts = 0
    while code == 2 and step.get("restart") and restart is not None and restarts < 2:
        restarts += 1
        ok, restart_output = restart()
        if not ok:
            return {"status": FAIL, "detail": f"the LDM restart it asked for failed:\n{tail(restart_output)}"}
        code, output = execute(step, args)
    if code == 0:
        return {
            "status": PASS,
            "detail": step.get("note", "") + (f" (after {restarts} LDM restart)" if restarts else ""),
        }
    expected = step.get("expect", {}).get("fails_with")
    expected = [
        str(text).replace("{run}", run_id) for text in ([expected] if isinstance(expected, str) else expected or [])
    ]
    if expected and all(text in str(output) for text in expected):
        return {"status": PASS, "detail": f"stopped as expected: {expected[-1]}"}
    return {"status": FAIL, "detail": f"exit {code}:\n{tail(output)}"}


def skill_status(results):
    """{skill: status} for the skills of these results: the worst status of the steps that ran (pass, fail or not
    available). A step skipped because another skill's step failed says nothing about this skill, so a skill is
    skipped only when none of its steps ran."""
    worst = {}
    for result in results:
        status = result["status"]
        current = worst.get(result["skill"])
        if (
            current is None
            or current == SKIPPED
            or (status != SKIPPED and SEVERITY.index(status) < SEVERITY.index(current))
        ):
            worst[result["skill"]] = status
    return worst


def skill_cell(results, skill, date):
    """The text of a skill's cell in COMPATIBILITY.md: its status and the date, and how many of its steps ran when
    some were skipped, e.g. "Pass (3 of 4 steps, 2026-12-20)"."""
    mine = [r for r in results if r["skill"] == skill]
    ran = [r for r in mine if r["status"] != SKIPPED]
    status = skill_status(mine)[skill]
    if ran and len(ran) < len(mine):
        return f"{LABELS[status]} ({len(ran)} of {len(mine)} steps, {date})"
    return f"{LABELS[status]} ({date})"


def counts(results):
    return {status: sum(1 for r in results if r["status"] == status) for status in SEVERITY}


def summary(results):
    numbers = counts(results)
    return ", ".join(f"{numbers[s]} {s}" for s in (PASS, FAIL, SKIPPED, UNAVAILABLE) if numbers[s])


def render_report(version, ldm_version, date, setup, results, host):
    """The Markdown report of one run: header, the workspace setup, then one row per step with its error tail."""
    lines = [
        f"# Version test suite: {version.label}",
        "",
        f"- Date: {date}",
        f"- Liferay: {version.label} (`liferay/dxp:{version.tag}`)",
        f"- LDM: {ldm_version or 'unknown'}",
        f"- Host: `{host}`",
        f"- Steps: {summary(results) if results else 'none ran'}",
        "",
        "Written by `tests/versions/run.py` (#78). Each step ran its skill's script with the fixtures in "
        "`tests/fixtures/` from the workspace root; deploy steps ran `--check` first.",
        "",
        "## Workspace",
        "",
        "| Step | Status | Detail |",
        "| --- | --- | --- |",
    ]
    lines += [_row(r) for r in setup]
    if results:
        lines += ["", "## Skills", "", "| Skill | Status |", "| --- | --- |"]
        for skill, status in sorted(skill_status(results).items()):
            lines.append(f"| `{skill}` | {LABELS[status]} |")
        lines += ["", "## Steps", "", "| Step | Skill | Status | Detail |", "| --- | --- | --- | --- |"]
        lines += [_row(r, skill=True) for r in results]
    failures = [r for r in [*setup, *results] if r["status"] == FAIL]
    if failures:
        lines += ["", "## Failures"]
        for result in failures:
            lines += ["", f"### {result['id']}", "", "```text", result["detail"], "```"]
    return "\n".join(lines) + "\n"


def _cell(text):
    first = str(text or "").strip().splitlines()
    return (first[0] if first else "").replace("|", "\\|")


def _row(result, skill=False):
    middle = f" `{result['skill']}` |" if skill else ""
    return f"| {result['id']} |{middle} {LABELS[result['status']]} | {_cell(result['detail'])} |"


def _split(line):
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _join(cells):
    return "|" + "|".join(f" {cell} " if cell else " " for cell in cells) + "|"


def _section(text, title):
    match = re.search(rf"^## {re.escape(title)}\s*$(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    if not match:
        raise ValueError(f"COMPATIBILITY.md has no '## {title}' section")
    return match.start(1), match.end(1)


def update_compatibility(text, version, date, ldm_version, results):
    """COMPATIBILITY.md with this run's results: the version's cell in every skill row of "Results per skill" the
    run covered, and its "Last full test run" in "Supported versions". Rows of skills the run did not cover keep
    their cells."""
    statuses = skill_status(results)
    start, end = _section(text, "Results per skill")
    body = text[start:end].splitlines(keepends=True)
    column = None
    for index, line in enumerate(body):
        if not line.strip().startswith("|"):
            continue
        cells = _split(line)
        if column is None:
            if version.label not in cells:
                raise ValueError(f"'Results per skill' has no column for {version.label}")
            column = cells.index(version.label)
            continue
        skill = cells[0].strip("`")
        if skill in statuses and len(cells) > column:
            cells[column] = skill_cell(results, skill, date)
            body[index] = _join(cells) + ("\n" if line.endswith("\n") else "")
    text = text[:start] + "".join(body) + text[end:]

    start, end = _section(text, "Supported versions")
    body = text[start:end].splitlines(keepends=True)
    column = None
    for index, line in enumerate(body):
        if not line.strip().startswith("|"):
            continue
        cells = _split(line)
        if column is None:
            column = cells.index("Last full test run")
            continue
        if cells[0] == version.label:
            cells[column] = f"{date}, LDM {ldm_version or 'unknown'}: {summary(results)}"
            body[index] = _join(cells) + ("\n" if line.endswith("\n") else "")
    return text[:start] + "".join(body) + text[end:]


SUITE = "Scripts"  # this suite's name in the "Suite runs" table of COMPATIBILITY.md (#189)


def run_result(setup, results):
    """Pass when nothing failed, in the workspace setup or a step; a step that is not available is no failure. A run
    whose steps never started (setup failed) is a Fail."""
    if not results or any(r["status"] == FAIL for r in [*setup, *results]):
        return suite_runs.FAIL
    return suite_runs.PASS


def record_run(text, version, date, lda_version, commit, setup, results):
    """COMPATIBILITY.md with this full run in "Suite runs", the table the release gate reads (#189): the version's
    "Scripts" row gets the date, the LDA version and commit that ran, and Pass or Fail."""
    return suite_runs.record(text, version.label, SUITE, date, lda_version, commit, run_result(setup, results))


def report_path(version, results_dir=RESULTS):
    return Path(results_dir) / f"{version.tag}.md"


def stale_reports(supported, results_dir=RESULTS):
    """Report files of versions that are no longer supported: one file per supported version is kept."""
    keep = {f"{version.tag}.md" for version in supported}
    return sorted(path for path in Path(results_dir).glob("*.md") if path.name not in keep and path.name != "README.md")
