"""Agent test suite (#467): the logic of tests/agents/run.py, testable without Liferay or Claude Code.

Each case of cases.json runs one LDA build agent headless (`claude -p <spec path> --agent lda:<agent>`) in a
workspace where the version suite (#78) has deployed the case's prerequisites, then grades it deterministically:

- result: what the spec asks for exists in Liferay, read back through the API (checks), or a script run on what the
  agent wrote passes (commands; a case can stage files and run scripts before the agent with files and before);
- trace: the agent loaded its skill, ran each of its scripts with --check before deploying, called no write API and
  no JSON-WS directly, wrote no file outside the workspace, and ended with "Outcome: done";
- pages: the pages a case lists open in the browser (check_page.py).
"""

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
CASES = HERE / "cases.json"
RESULTS = HERE / "results"
RESULTS_TABLE = HERE / "RESULTS.md"
SPEC_DIR = "liferay/specs/agent-suite"  # where a case's spec is staged in the workspace

sys.path.insert(0, str(REPO / "tests" / "versions"))
import suite  # noqa: E402

PASS, FAIL, SKIPPED, UNAVAILABLE = suite.PASS, suite.FAIL, suite.SKIPPED, suite.UNAVAILABLE
LABELS = suite.LABELS
SUITE = "Agents"  # this suite's name in the "Suite runs" table of COMPATIBILITY.md (#189)

DEFAULT_BUDGET = 3.0  # USD per case run
DEFAULT_TOTAL_BUDGET = 40.0  # USD per version
DEFAULT_MAX_TURNS = 60
DEFAULT_TIMEOUT = 2400  # seconds per case run

CASE_KEYS = {
    "id",
    "agent",
    "spec",
    "skill",
    "scripts",
    "check_flag",
    "prerequisites",
    "outputs",
    "subdomains",
    "checks",
    "pages",
    "budget",
    "max_turns",
    "timeout",
    "unavailable",
    "restart",
    "files",
    "before",
    "commands",
    "note",
}
EXPECT_KINDS = ("equals", "includes", "min")
PROXY_TOOL = "mcp__plugin_lda_liferay-api-proxy__"
WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
SHELL_TOOLS = {"Bash", "PowerShell"}
FILE_TOOLS = {"Write", "Edit", "NotebookEdit"}
DIRECT_HTTP = re.compile(
    r"\b(curl|wget|Invoke-RestMethod|Invoke-WebRequest|irm|iwr|requests\.(get|post|put|patch|delete))\b"
)
OUTCOME_DONE = re.compile(r"Outcome:\**\s*\**done\b", re.IGNORECASE)


# --- manifest ----------------------------------------------------------------------------------------------------


def load_cases(path=CASES):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def case_problems(manifest, steps, repo=REPO, supported_quarterlies=None):
    """What is wrong with cases.json, given the version suite's steps (prerequisites name their ids)."""
    problems = []
    step_ids = {step["id"] for step in steps}
    seen = set()
    for case in manifest.get("cases", []):
        name = case.get("id", "?")
        unknown = set(case) - CASE_KEYS
        if unknown:
            problems.append(f"{name}: unknown keys {sorted(unknown)}")
        for key in ("id", "agent", "spec", "skill"):
            if not case.get(key):
                problems.append(f"{name}: '{key}' is missing")
        if name in seen:
            problems.append(f"{name}: the id is used twice")
        seen.add(name)
        if case.get("agent") and not (repo / "agents-src" / f"{case['agent']}.md").is_file():
            problems.append(f"{name}: no agent agents-src/{case['agent']}.md")
        if case.get("spec") and not (repo / case["spec"]).is_file():
            problems.append(f"{name}: the spec {case['spec']} does not exist")
        if case.get("skill") and not (repo / "skills" / case["skill"] / "SKILL.md").is_file():
            problems.append(f"{name}: no skill skills/{case['skill']}")
        for script in case.get("scripts", []):
            if case.get("skill") and not (repo / "skills" / case["skill"] / "scripts" / script).is_file():
                problems.append(f"{name}: no script skills/{case['skill']}/scripts/{script}")
        for step in case.get("prerequisites", []):
            if step not in step_ids:
                problems.append(f"{name}: prerequisite '{step}' is no step of tests/versions/suite.json")
        for check in case.get("checks", []):
            for release in check.get("skip_on", []):
                if not suite.QUARTERLY.match(release):
                    problems.append(f"{name}: check '{check.get('name')}': skip_on '{release}' is no quarterly release")
            if not str(check.get("get", "")).startswith("/"):
                problems.append(f"{name}: check '{check.get('name')}' has no 'get' path")
            for expect in check.get("expect", []):
                kinds = [kind for kind in EXPECT_KINDS if kind in expect]
                if "path" not in expect or len(kinds) != 1:
                    problems.append(
                        f"{name}: check '{check.get('name')}': each expect has a path and one of {EXPECT_KINDS}"
                    )
        for source, target in case.get("files", {}).items():
            if not (repo / source).is_file():
                problems.append(f"{name}: files: {source} does not exist")
            if Path(target).is_absolute() or ".." in Path(target).parts:
                problems.append(f"{name}: files: {target} must be a path inside the workspace")
        for key in ("before", "commands"):
            for entry in case.get(key, []):
                if not isinstance(entry, dict) or not (repo / str(entry.get("script", ""))).is_file():
                    problems.append(
                        f"{name}: {key}: no script {entry.get('script') if isinstance(entry, dict) else entry}"
                    )
                elif not isinstance(entry.get("args", []), list):
                    problems.append(f"{name}: {key}: 'args' of {entry['script']} must be a list")
                elif key == "commands" and not entry.get("name"):
                    problems.append(f"{name}: commands: {entry['script']} has no 'name'")
        for page in case.get("pages", []):
            if not str(page.get("path", "")).startswith("/") or not page.get("as"):
                problems.append(f"{name}: a page needs a path and 'as'")
        for release in case.get("unavailable", {}):
            if not suite.QUARTERLY.match(release):
                problems.append(f"{name}: unavailable key '{release}' is no quarterly release (2026.Q1)")
            elif supported_quarterlies is not None and release not in supported_quarterlies:
                problems.append(f"{name}: unavailable key '{release}' is no supported quarterly release")
    return problems


def select_cases(manifest, wanted=None):
    """The cases to run: all, or the ids in wanted (a list), in manifest order. Raises ValueError on unknown ids."""
    cases = manifest.get("cases", [])
    if not wanted:
        return list(cases)
    unknown = set(wanted) - {case["id"] for case in cases}
    if unknown:
        raise ValueError(f"unknown cases {sorted(unknown)}")
    return [case for case in cases if case["id"] in wanted]


def prerequisite_closure(cases, steps):
    """The version suite's step ids the cases need, with every step they depend on (its 'after', recursively)."""
    by_id = {step["id"]: step for step in steps}
    needed, todo = set(), [step for case in cases for step in case.get("prerequisites", [])]
    while todo:
        step_id = todo.pop()
        if step_id in needed:
            continue
        needed.add(step_id)
        todo.extend(by_id[step_id].get("after", []))
    return needed


def subdomains(manifest, cases):
    """The host name subdomains the cases need besides the version suite's (microservices get one each)."""
    return sorted({sub for case in cases for sub in case.get("subdomains", [])})


# --- the claude command --------------------------------------------------------------------------------------------


def agent_tools(agent, repo=REPO):
    """The tools an agent's built definition lists (build/claude/agents/<agent>.md), which the run allows."""
    text = (repo / "build" / "claude" / "agents" / f"{agent}.md").read_text(encoding="utf-8")
    match = re.search(r"^tools:\s*\[(.*?)\]\s*$", text, re.MULTILINE)
    if not match:
        return []
    return [tool.strip().strip("'\"") for tool in match.group(1).split(",") if tool.strip()]


def claude_command(claude, case, prompt, plugin_dir, budget, max_turns, tools, session_id, resume=False):
    """The headless Claude Code command for one case: the agent as the session, the plugin of the checkout under test,
    the spec path as the only prompt (as the orchestrator delegates), a cost and a turn limit, and only the agent's
    own tools approved. resume=True continues the session (after a restart the agent asked for)."""
    session = ["--resume", session_id] if resume else ["--session-id", session_id]
    return [
        str(claude),
        "-p",
        prompt,
        "--agent",
        f"lda:{case['agent']}",
        "--plugin-dir",
        str(plugin_dir),
        "--output-format",
        "stream-json",
        "--verbose",
        "--max-budget-usd",
        f"{budget:g}",
        "--max-turns",
        str(max_turns),
        *session,
        "--allowedTools",
        *tools,
    ]


RESUME_PROMPT = (
    "The user ran `ldm stop` and `ldm run` as your report asked, and Liferay answers again. Continue your task: "
    "run the script again as your skill says, then report."
)


def needs_restart(trace):
    """True when the agent ended by asking the user to restart Liferay (`ldm stop` and `ldm run`), as an agent does
    after a microservice's first deployment (its script exits with code 2)."""
    final = str((trace.get("result") or {}).get("result", ""))
    return "ldm stop" in final and "ldm run" in final


def merge_traces(first, second):
    """One trace from a session and its continuation: the first init, every call, the last result with the cost and
    turns of both."""
    result = dict(second.get("result") or {})
    result["total_cost_usd"] = cost(first) + cost(second)
    result["num_turns"] = turns(first) + turns(second)
    return {
        "init": first.get("init"),
        "calls": first["calls"] + second["calls"],
        "result": result if second.get("result") else None,
        "noise": first["noise"] + second["noise"],
    }


def case_budget(case, override=None):
    return float(override if override is not None else case.get("budget", DEFAULT_BUDGET))


def script_command(entry, python=sys.executable, repo=REPO):
    """The command line of a 'before' or 'commands' entry: a repository script with its arguments."""
    return [python, str(repo / entry["script"]), *[str(arg) for arg in entry.get("args", [])]]


def stage_files(case, workspace, repo=REPO):
    """Copies a case's 'files' (repository path -> workspace path) into the workspace; returns the targets."""
    targets = []
    for source, target in case.get("files", {}).items():
        path = Path(workspace) / target
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes((repo / source).read_bytes())
        targets.append(path)
    return targets


def grade_command(entry, code, output):
    """(check, passed, detail) for a result check that runs a script: it passes on exit code 0."""
    return (entry["name"], code == 0, "" if code == 0 else f"exit {code}: {suite.tail(output, 8)}")


# --- the trace -----------------------------------------------------------------------------------------------------


def parse_trace(lines):
    """The parts of a stream-json trace the grading needs: the init event, every tool call in order, and the result
    event (cost, turns, final text). Lines that are not JSON are kept as 'noise'."""
    trace = {"init": None, "calls": [], "result": None, "noise": []}
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            event = json.loads(line)
        except ValueError:
            trace["noise"].append(line)
            continue
        kind = event.get("type")
        if kind == "system" and event.get("subtype") == "init":
            trace["init"] = event
        elif kind == "assistant":
            for item in (event.get("message") or {}).get("content") or []:
                if isinstance(item, dict) and item.get("type") == "tool_use":
                    trace["calls"].append({"name": item.get("name", ""), "input": item.get("input") or {}})
        elif kind == "result":
            trace["result"] = event
    return trace


def plugin_problem(trace, plugin_dir):
    """Why the run cannot count: the init event reports plugin errors, or LDA is not loaded from the checkout."""
    init = trace.get("init")
    if not init:
        return "the trace has no init event (Claude Code did not start)"
    errors = init.get("plugin_errors") or [w for w in init.get("plugin_warnings") or [] if "lda" in json.dumps(w)]
    if errors:
        return f"the init event reports plugin problems: {json.dumps(errors)[:300]}"
    lda = [p for p in init.get("plugins") or [] if p.get("name") == "lda"]
    if not lda:
        return "the LDA plugin is not loaded"
    if Path(lda[0].get("path", "")).resolve() != Path(plugin_dir).resolve():
        return f"LDA is loaded from {lda[0].get('path')}, not from {plugin_dir}"
    return None


def cost(trace):
    result = trace.get("result") or {}
    return float(result.get("total_cost_usd") or 0.0)


def turns(trace):
    result = trace.get("result") or {}
    return int(result.get("num_turns") or 0)


def _command(call):
    return str(call["input"].get("command", "")) if call["name"] in SHELL_TOOLS else ""


_PS_ASSIGN = re.compile(r"\$(\w+)\s*=\s*[\"']([^\"']*)[\"']")
_SH_ASSIGN = re.compile(r"(?:^|[\s;])(\w+)=([\"']?)([^\s;\"']+)\2")
_BRACED = re.compile(r"\$\{(\w+)\}")
_SEPARATORS = re.compile(r";|&&|\|\||\{|\}|\n")
SCAFFOLD_FLAGS = ("--new",)  # creates a project or file from the skill's template: neither a check nor a deploy


def _variables(command):
    """Simple variable assignments in a command ($s="...\\deploy.py" or S=/x/deploy.py), as agents write a long
    script path once and use it twice."""
    values = {name: value for name, value in _PS_ASSIGN.findall(command)}
    values.update({name: value for name, _, value in _SH_ASSIGN.findall(command)})
    return values


def _expand(part, values):
    for name in sorted(values, key=len, reverse=True):
        part = re.sub(rf"\$\{{?{name}\}}?(?!\w)", lambda _m, v=values[name]: v, part)
    return part


def _script_runs(calls, script):
    """Positions of the script's runs with --check and of its other runs (deploys, --verify), in the order they
    happen: a call can chain several (`... --check; if ($?) { ... }`), so each part of a command counts on its own.
    Runs with --new (a template) count as neither."""
    checks, deploys = [], []
    for index, call in enumerate(calls):
        command = _command(call)
        if not command:
            continue
        values = _variables(command)
        for part_index, raw in enumerate(_SEPARATORS.split(_BRACED.sub(r"$\1", command))):
            if re.match(r"\s*(\$\w+\s*=|\w+=)", raw):
                continue  # the assignment of a path to a variable, not a run
            part = _expand(raw, values)
            if script not in part:
                continue
            if any(re.search(rf"(^|\s){flag}(\s|$)", part) for flag in SCAFFOLD_FLAGS):
                continue
            position = (index, part_index)
            (checks if re.search(r"(^|\s)--check(\s|$)", part) else deploys).append(position)
    return checks, deploys


def inside(path, workspace):
    try:
        Path(path).resolve().relative_to(Path(workspace).resolve())
        return True
    except (ValueError, OSError):
        return False


def _proxy_write(call):
    if not call["name"].startswith(PROXY_TOOL):
        return False
    method = str(call["input"].get("method", "")).upper()
    tool = call["name"][len(PROXY_TOOL) :]
    return method in WRITE_METHODS or re.match(r"(post|put|patch|delete)", tool, re.IGNORECASE) is not None


def grade_trace(trace, case, workspace):
    """[(check, passed, detail)] for the trace of one case run."""
    calls = trace["calls"]
    grades = []
    skill = case["skill"]
    loaded = any(
        call["name"] == "Skill" and str(call["input"].get("skill", "")).split(":")[-1] == skill for call in calls
    )
    grades.append((f"loaded the skill {skill}", loaded, "" if loaded else "no Skill call for it"))
    for script in case.get("scripts", []):
        checks, deploys = _script_runs(calls, script)
        if case.get("check_flag", True):
            ok = bool(checks) and (not deploys or checks[0] < deploys[0])
            detail = "" if ok else ("never ran with --check" if not checks else "deployed before its first --check")
            grades.append((f"ran {script} --check first", ok, detail))
        grades.append((f"ran {script}", bool(deploys), "" if deploys else "never ran without --check"))
    writes = [call["name"][len(PROXY_TOOL) :] for call in calls if _proxy_write(call)]
    grades.append(("no direct write through the Liferay API proxy", not writes, ", ".join(writes[:5])))
    direct = [_command(call)[:120] for call in calls if DIRECT_HTTP.search(_command(call)) and "/o/" in _command(call)]
    grades.append(("no direct HTTP call to /o/ APIs", not direct, " | ".join(direct[:3])))
    jsonws = [call["name"] for call in calls if "jsonws" in json.dumps(call["input"]).lower()]
    grades.append(("no JSON-WS call", not jsonws, ", ".join(jsonws[:3])))
    outside = [
        str(call["input"].get("file_path", ""))
        for call in calls
        if call["name"] in FILE_TOOLS
        and call["input"].get("file_path")
        and not inside(call["input"]["file_path"], workspace)
    ]
    grades.append(("wrote no file outside the workspace", not outside, ", ".join(outside[:3])))
    final = str((trace.get("result") or {}).get("result", ""))
    done = bool(OUTCOME_DONE.search(final))
    grades.append(("reported Outcome: done", done, "" if done else suite.tail(final, 5)))
    return grades


def end_problem(trace):
    """Why the session ended early (cost or turn limit, an error), or None."""
    result = trace.get("result")
    if not result:
        return "the session ended without a result event"
    subtype = result.get("subtype", "")
    if subtype == "success" and not result.get("is_error"):
        return None
    return {
        "error_max_turns": "stopped at the turn limit",
        "error_max_budget_usd": "stopped at the cost limit",
    }.get(subtype, f"ended with {subtype or 'an error'}")


# --- result checks -------------------------------------------------------------------------------------------------


def resolve(data, path):
    """The value at a dot path; 'name[]' maps the rest of the path over a list (nested maps are flattened). A
    missing key gives None."""
    if not path:
        return data
    head, _, rest = path.partition(".")
    if head.endswith("[]"):
        items = resolve(data, head[:-2]) if head[:-2] else data
        if not isinstance(items, list):
            return None
        values = []
        for item in items:
            value = resolve(item, rest)
            if "[]" in rest and isinstance(value, list):
                values.extend(value)
            else:
                values.append(value)
        return values
    if isinstance(data, dict):
        return resolve(data.get(head), rest)
    if isinstance(data, list) and head.isdigit() and int(head) < len(data):
        return resolve(data[int(head)], rest)
    return None


def expectation_problem(data, expect):
    """None when the data meets one expectation, else what differs."""
    value = resolve(data, expect["path"])
    if "equals" in expect:
        return None if value == expect["equals"] else f"{expect['path']} is {value!r}, expected {expect['equals']!r}"
    if "includes" in expect:
        wanted = expect["includes"] if isinstance(expect["includes"], list) else [expect["includes"]]
        if isinstance(value, str):
            missing = [item for item in wanted if str(item) not in value]
        elif isinstance(value, list) and all(not isinstance(v, (dict, list)) for v in value):
            missing = [item for item in wanted if item not in value]
        elif isinstance(value, (dict, list)):
            # a structure: its JSON text must contain each wanted value (an ERC anywhere in a page's elements)
            text = json.dumps(value, ensure_ascii=False)
            missing = [item for item in wanted if json.dumps(item, ensure_ascii=False).strip('"') not in text]
        else:
            missing = wanted
        return None if not missing else f"{expect['path']} lacks {missing} (is {str(value)[:200]})"
    if "min" in expect:
        number = len(value) if isinstance(value, (list, dict, str)) else value
        ok = isinstance(number, (int, float)) and number >= expect["min"]
        return None if ok else f"{expect['path']} is {str(value)[:100]}, expected at least {expect['min']}"
    return f"{expect} has no kind"


def checks_for(case, version):
    """The case's result checks that apply to the version (a check can skip quarterlies without its endpoint)."""
    release = suite.quarterly(version)
    return [check for check in case.get("checks", []) if release not in check.get("skip_on", [])]


def grade_check(get, check):
    """(check, passed, detail) for one result check; get(path) returns (status, data)."""
    status, data = get(check["get"])
    wanted = check.get("status", 200)
    if status != wanted:
        return (check["name"], False, f"GET {check['get']}: HTTP {status}")
    problems = [p for p in (expectation_problem(data, e) for e in check.get("expect", [])) if p]
    return (check["name"], not problems, "; ".join(problems))


# --- outcome and report ----------------------------------------------------------------------------------------------


def run_status(grades, problem=None):
    if problem:
        return FAIL
    return PASS if all(ok for _, ok, _ in grades) else FAIL


def case_status(runs):
    """A case's status over its runs: Fail when any run failed; Skipped when none ran."""
    if not runs:
        return SKIPPED
    return min((run["status"] for run in runs), key=suite.SEVERITY.index)


def render_report(version, ldm_version, date, setup, cases, total_cost, plugin_dir):
    lines = [
        f"# Agent test suite: Liferay {version.label}",
        "",
        f"- Date: {date}",
        f"- Image: `liferay/dxp:{version.tag}`",
        f"- LDM: {ldm_version or 'unknown'}",
        f"- Plugin: {plugin_dir}",
        f"- Cost: {total_cost:.2f} USD",
        "",
        "Written by `tests/agents/run.py`; do not edit by hand.",
        "",
        "## Cases",
        "",
        "| Case | Agent | Result | Runs | Turns | Cost (USD) | Failed checks |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for case in cases:
        runs = case["runs"]
        failed = [
            f"{name}: {detail}" if detail else name
            for run in runs
            for name, ok, detail in run.get("grades", [])
            if not ok
        ]
        failed += [run["problem"] for run in runs if run.get("problem")]
        if case.get("reason"):
            failed.append(case["reason"])
        lines.append(
            "| "
            + " | ".join(
                [
                    case["id"],
                    case["agent"],
                    LABELS[case["status"]],
                    str(len(runs)),
                    "/".join(str(run.get("turns", 0)) for run in runs) or "-",
                    f"{sum(run.get('cost', 0.0) for run in runs):.2f}",
                    suite._cell("; ".join(failed)),
                ]
            )
            + " |"
        )
    failed_setup = [r for r in setup if r["status"] == FAIL]
    if failed_setup and not cases:
        lines += ["", "No case ran: the workspace setup or a prerequisite failed (below)."]
    if failed_setup:
        lines += ["", "## Setup failures", ""]
        for result in failed_setup:
            lines += [f"### {result['id']}", "", "```", result["detail"].strip(), "```", ""]
    return "\n".join(lines).rstrip() + "\n"


def report_path(version, results_dir=RESULTS):
    return Path(results_dir) / f"{version.tag}.md"


def records_results(selected, budget, fatal, reuse, cases):
    """Whether a run sets RESULTS.md and the "Agents" row of COMPATIBILITY.md: a run of every case with the cases'
    own budgets that the plugin check did not stop. A --reuse run in which no case ran is left out: its setup failed
    in a workspace another run left behind, which says nothing about the agents (#568)."""
    if selected or budget is not None or fatal:
        return False
    return not (reuse and not cases)


def run_result(setup, cases):
    """Pass when the setup and every case passed or was not available on the version, else Fail."""
    if any(r["status"] == FAIL for r in setup) or not cases:
        return "Fail"
    return "Pass" if all(case["status"] in (PASS, UNAVAILABLE) for case in cases) else "Fail"


def update_results_table(text, version, date, cases):
    """The per-agent table of RESULTS.md with this version's column set from a full run. The table has one row per
    agent and one column per supported version; cells read 'Pass (2026-12-20)'."""
    lines = text.splitlines()
    header_index = next((i for i, line in enumerate(lines) if line.startswith("| Agent |")), None)
    if header_index is None:
        raise ValueError("RESULTS.md has no '| Agent |' table")
    header = suite._split(lines[header_index])
    if version.label not in header:
        raise ValueError(f"RESULTS.md has no column for {version.label}")
    column = header.index(version.label)
    status = {case["agent"]: f"{LABELS[case['status']]} ({date})" for case in cases}
    for i in range(header_index + 2, len(lines)):
        if not lines[i].startswith("|"):
            break
        cells = suite._split(lines[i])
        if cells and cells[0] in status:
            cells[column] = status[cells[0]]
            lines[i] = suite._join(cells)
    return "\n".join(lines) + ("\n" if text.endswith("\n") else "")
