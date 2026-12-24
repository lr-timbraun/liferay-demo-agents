#!/usr/bin/env python3
"""Agent test suite (#467): run LDA's build agents headless against a live Liferay and grade what they built.

  python tests/agents/run.py --version 2026.Q4.3 --claude <path to claude>      Every case on one version.
  python tests/agents/run.py --version all --claude <path>                       Every supported version.
  python tests/agents/run.py --version 2026.Q4.3 --cases object,fragment         Only these cases.
  python tests/agents/run.py --version 2026.Q4.3 --reuse                         In the workspace the version suite
                                                                                  kept (tests/versions/run.py --keep).
  python tests/agents/run.py --version 2026.Q4.3 --runs 3 --cases fragment       Repeat a case that looks flaky.
  python tests/agents/run.py --version 2026.Q4.3 --parallel 3                     Three cases at once (#595).
  python tests/agents/run.py --version 2026.Q4.3 --parallel all                   Every case at once but those
                                                                                  marked "alone", which run last.
  python tests/agents/run.py --list                                              The cases, their agents and limits.

Each case stages its spec into liferay/specs/agent-suite/, deploys its prerequisites with the version suite's steps
(tests/versions/suite.json), runs `claude -p <spec path> --agent lda:<agent> --plugin-dir <this checkout>` from the
workspace with a cost and a turn limit, and grades the result (API checks), the trace (skill, scripts, no direct
writes) and the pages it lists. --budget sets the cost limit per case run (default: the case's, else 3 USD);
--total-budget stops a version's run when it is spent (default 40 USD) and reports the remaining cases as skipped;
it is checked as each case starts, so cases that run at once finish. --parallel runs that many cases at once, then
the cases marked "alone" in cases.json (they change the whole instance) one at a time; a case run that timed out
while others ran beside it runs again alone, and only that run counts.

A run writes tests/agents/results/<tag>.md; a run of every case also sets the version's column of
tests/agents/RESULTS.md and records the "Agents" row of COMPATIBILITY.md, Suite runs. Traces go to
test-projects/agent-suite-logs/<tag>/<case>-<run>.jsonl, the commands' output of each case run beside it in
<case>-<run>.log, the setup's and the prerequisites' in test-projects/agent-suite-logs/<tag>.log.

Needs everything the version suite needs (tests/versions/run.py), Claude Code (--claude, or `claude` on PATH) and
hosts entries for the cases' microservice subdomains (--list shows them). The run uses the version suite's workspace
and lock, so the two suites never run at once.
"""

import argparse
import copy
import datetime
import os
import shutil
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

import agents

sys.path.insert(0, str(agents.REPO / "tests" / "versions"))
sys.path.insert(0, str(agents.REPO / "lib"))
import run as versions  # noqa: E402
import suite  # noqa: E402

from lda import liferay_version, suite_runs  # noqa: E402
from lda import version as lda_version  # noqa: E402

LOGS = agents.REPO / "test-projects" / "agent-suite-logs"
DEFAULT_PARALLEL = 10  # cases at once; tests/agents/README.md, "Cases at once", says why


def find_claude(given):
    """The Claude Code executable: --claude, else `claude` on PATH; None when neither exists."""
    if given:
        return given if Path(given).is_file() else None
    return shutil.which("claude")


def preconditions(manifest, cases, args, env, workspace, claude):
    problems = versions.preconditions(
        dict(manifest, subdomains=[*manifest.get("subdomains", []), *agents.subdomains(manifest, cases)]),
        args,
        env,
        workspace,
    )
    if not claude:
        problems.append("Claude Code not found: pass --claude <path to claude>, or put `claude` on PATH")
    if agents.inside(workspace, args.plugin_dir):
        problems.append(
            f"the workspace {workspace} is inside the plugin folder {args.plugin_dir}: Claude Code refuses an agent's "
            "writes there as edits of a sensitive file. Use a workspace outside the checkout (--workspace)."
        )
    return problems


def _claude(runner, command, trace_path, timeout):
    """Runs one headless session into a trace file. Returns (parsed trace, exit code, stderr, seconds); exit code
    124 means it timed out."""
    started = time.monotonic()
    with trace_path.open("w", encoding="utf-8") as out:
        try:
            process = subprocess.run(
                command,
                cwd=runner.workspace,
                env=runner.env,
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
            )
            code, stderr = process.returncode, process.stderr or ""
        except subprocess.TimeoutExpired:
            code, stderr = 124, f"timed out after {timeout} s"
    seconds = time.monotonic() - started
    with runner.log_path.open("a", encoding="utf-8") as log:
        log.write(f"\n$ {trace_path.stem} (exit {code}, {seconds:.0f} s, trace {trace_path})\n{stderr}")
    return agents.parse_trace(trace_path.read_text(encoding="utf-8").splitlines()), code, stderr, seconds


def run_case_once(runner, case, run_number, args, claude, trace_dir, client, say=print, name=None):
    """One headless run of a case's agent, graded. Returns the run's record: its status, grades, cost, turns,
    seconds, wall-clock 'started' and 'ended', and 'timed_out' when a session hit the case's timeout. runner is the
    case run's own (its commands go to the case run's log); name is the trace's file name without suffix."""
    started = time.time()
    record = _run_case_once(runner, case, run_number, args, claude, trace_dir, client, say, name)
    record["started"], record["ended"] = started, time.time()
    return record


def _run_case_once(runner, case, run_number, args, claude, trace_dir, client, say, name):
    name = name or f"{case['id']}-{run_number}"
    budget = agents.case_budget(case, args.budget)
    max_turns = case.get("max_turns", agents.DEFAULT_MAX_TURNS)
    tools = agents.agent_tools(case["agent"])
    timeout = case.get("timeout", agents.DEFAULT_TIMEOUT)
    session = str(uuid.uuid4())
    problem = prepare_case(runner, case)
    if problem:
        # The case's own setup failed: no agent ran, so nothing can be graded
        return {
            "trace": "",
            "cost": 0.0,
            "turns": 0,
            "seconds": 0,
            "grades": [],
            "problem": problem,
            "status": agents.FAIL,
            "timed_out": False,
        }
    spec_path = f"{agents.SPEC_DIR}/{case['id']}.md"
    command = agents.claude_command(claude, case, spec_path, args.plugin_dir, budget, max_turns, tools, session)
    trace_path = trace_dir / f"{name}.jsonl"
    trace, code, stderr, seconds = _claude(runner, command, trace_path, timeout)
    timed_out = code == 124
    if case.get("restart") and agents.needs_restart(trace) and not agents.plugin_problem(trace, args.plugin_dir):
        # The agent asked the user to restart Liferay (a microservice's first deployment): do it and let it go on
        say(f"    {case['id']}: the agent asked for a restart: ldm stop, ldm run, then the session continues")
        restarted, output = runner.restart()
        if not restarted:
            stderr += f"\nthe restart failed:\n{suite.tail(output)}"
        else:
            left = max(budget - agents.cost(trace), 0.1)
            command = agents.claude_command(
                claude, case, agents.RESUME_PROMPT, args.plugin_dir, left, max_turns, tools, session, resume=True
            )
            second, code, more, extra = _claude(runner, command, trace_dir / f"{name}-resumed.jsonl", timeout)
            timed_out = timed_out or code == 124
            trace, stderr, seconds = agents.merge_traces(trace, second), stderr + more, seconds + extra
    record = {
        "trace": str(trace_path),
        "cost": agents.cost(trace),
        "turns": agents.turns(trace),
        "seconds": seconds,
        "grades": [],
        "problem": None,
        "timed_out": timed_out,
    }
    problem = agents.plugin_problem(trace, args.plugin_dir)
    if problem:
        record["problem"] = problem
        record["status"] = agents.FAIL
        record["fatal"] = True
        return record
    record["problem"] = agents.end_problem(trace) or (
        f"claude exited {code}: {suite.tail(stderr, 3)}" if code else None
    )
    grades = agents.grade_trace(trace, case, runner.workspace)
    version = runner.version
    grades += [agents.grade_check(client.get, check) for check in agents.checks_for(case, version)]
    for entry in agents.checks_for(case, version, "commands"):
        code, output = runner.command(agents.script_command(entry), timeout=900)
        grades.append(agents.grade_command(entry, code, output))
    for page in case.get("pages", []):
        code, output = runner.command(
            [
                sys.executable,
                agents.REPO / "skills" / "browser-use" / "scripts" / "check_page.py",
                page["path"],
                "--as",
                page["as"],
            ],
            timeout=600,
        )
        # check_page.py exits 1 for findings too; only a page that does not open fails the case
        opened = "ERROR" not in output and "shows no" not in output and code in (0, 1)
        grades.append((f"page {page['path']} opens as {page['as']}", opened, "" if opened else suite.tail(output, 5)))
    record["grades"] = grades
    record["status"] = agents.run_status(grades, record["problem"])
    return record


def prepare_case(runner, case):
    """Stages the case's files and runs its 'before' scripts in the workspace (every run starts from them).
    Returns a problem, or None."""
    agents.stage_files(case, runner.workspace)
    for entry in case.get("before", []):
        code, output = runner.command(agents.script_command(entry), timeout=600)
        if code:
            return f"setup {entry['script']} exited {code}: {suite.tail(output, 3)}"
    return None


def run_cases(runner, cases, args, claude, version, console=None):
    """Runs every case (args.runs times each), args.width cases at once (#595), until the total budget is spent.
    Returns (the case records in the cases' order, the cost, whether the plugin did not load as tested)."""
    from lda.rest import Liferay  # reads the workspace's .env: import once the workspace is the working directory

    os.chdir(runner.workspace)
    client = Liferay()  # one request per call, no shared connection: safe in every case's thread
    trace_dir = LOGS / version.tag
    trace_dir.mkdir(parents=True, exist_ok=True)
    console = console or agents.Console()
    lock = threading.Lock()
    state = {"spent": 0.0, "fatal": False}
    width = getattr(args, "width", 1)
    if width > 1:
        console.say(f"--- cases: up to {width} at once; those marked 'alone' afterwards, one at a time")

    def run_case(case, previous, beside):
        if previous is None:
            record = {"id": case["id"], "agent": case["agent"], "runs": [], "reason": None, "load_timeouts": []}
            unavailable = case.get("unavailable", {}).get(suite.quarterly(version))
            if unavailable:
                record["status"], record["reason"] = agents.UNAVAILABLE, unavailable
                console.say(f"--- {case['id']}: not available ({unavailable})")
                return record
            numbers = list(range(1, args.runs + 1))
        else:
            # Again, alone: each run that timed out while other cases ran beside it
            record = previous
            numbers = [index + 1 for index, run in enumerate(record["runs"]) if run.get("load_timeout")]
        for number in numbers:
            with lock:
                if state["fatal"]:
                    record["reason"] = "not run: an earlier case showed that the plugin did not load as tested"
                    break
                if state["spent"] >= args.total_budget:
                    record["reason"] = f"the total budget of {args.total_budget:g} USD was spent"
                    break
            again = previous is not None
            name = f"{case['id']}-{number}" + ("-alone" if again else "")
            console.say(f"--- {case['id']} ({case['agent']}), run {number}" + (", again alone" if again else ""))
            case_runner = copy.copy(runner)
            case_runner.log_path = trace_dir / f"{name}.log"
            case_runner.log_path.write_text(f"{case['id']}, run {number}, {version.label}\n", encoding="utf-8")
            run = run_case_once(case_runner, case, number, args, claude, trace_dir, client, console.say, name)
            run["log"] = str(case_runner.log_path)
            # A timeout while other cases ran beside it may be the load, not the agent: it runs again alone
            run["load_timeout"] = beside and run["timed_out"] and not run.get("fatal")
            with lock:
                state["spent"] += run["cost"]
                state["fatal"] = state["fatal"] or bool(run.get("fatal"))
            if again:
                record["load_timeouts"].append(record["runs"][number - 1])
                record["runs"][number - 1] = run
            else:
                record["runs"].append(run)
            failed = [grade for grade, ok, _ in run["grades"] if not ok]
            lines = [
                f"    {case['id']}: {suite.LABELS[run['status']]}: {run['turns']} turns, {run['seconds']:.0f} s, "
                f"{run['cost']:.2f} USD"
                + (f"; {run['problem']}" if run["problem"] else "")
                + (f"; failed: {', '.join(failed)}" if failed else "")
            ]
            if run["load_timeout"]:
                lines.append(f"    {case['id']}: timed out while other cases ran beside it: it runs again alone")
            if run.get("fatal"):
                lines.append("    the plugin did not load as tested: no further case starts")
            console.say(*lines)
            if run.get("fatal"):
                break
        record["status"] = agents.case_status(record["runs"]) if record["runs"] else agents.SKIPPED
        return record

    def rerun_alone(record):
        return not state["fatal"] and any(run.get("load_timeout") for run in record.get("runs", []))

    records = agents.run_scheduled(cases, width, run_case, rerun_alone)
    return records, state["spent"], state["fatal"]


def stage_specs(runner, cases):
    target = runner.workspace / agents.SPEC_DIR
    target.mkdir(parents=True, exist_ok=True)
    for case in cases:
        shutil.copy2(agents.REPO / case["spec"], target / f"{case['id']}.md")


def run_version(version, manifest, steps_manifest, cases, args, env, claude):
    workspace = Path(args.workspace).resolve()
    problems = preconditions(steps_manifest, cases, args, env, workspace, claude)
    if not args.cases and args.budget is None:  # a full run records its results in RESULTS.md at the end (#624)
        try:
            agents.update_results_table(agents.RESULTS_TABLE.read_text(encoding="utf-8"), version, "", [])
        except ValueError as error:
            problems.append(f"{error}: add the column first (COMPATIBILITY.md, 'Keeping this list current')")
    lock = None if problems else versions.acquire_lock(workspace)
    if not problems and lock is None:
        problems.append(f"another run uses {workspace}; wait for it, or delete its lock file if no run is left")
    if problems:
        print(f"{version.label}: not started:\n  - " + "\n  - ".join(problems))
        return 1
    cwd = os.getcwd()
    try:
        return _run_version(version, steps_manifest, cases, args, env, claude, workspace)
    finally:
        os.chdir(cwd)
        lock.unlink(missing_ok=True)


def _run_version(version, steps_manifest, cases, args, env, claude, workspace):
    date = datetime.date.today().isoformat()
    log_path = LOGS / f"{version.tag}.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text(f"Agent test suite, {version.label}, {date}\n", encoding="utf-8")
    tested_version, tested_commit = lda_version.label(), versions.git_head()
    runner = versions.Runner(workspace, env, log_path, steps_manifest["host"])
    runner.version = version
    ldm_release = versions.ldm_version(runner)
    print(f"=== {version.label} with LDM {ldm_release or 'unknown'} in {workspace} (log: {log_path})")

    setup_results = versions.setup(runner, version, steps_manifest, args)
    records, spent, fatal, cases_seconds = [], 0.0, False, None
    if all(r["status"] == suite.PASS for r in setup_results):
        needed = agents.prerequisite_closure(cases, steps_manifest["steps"])
        run_id = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        print(f"--- prerequisites: {len(needed)} steps")
        prerequisites = suite.run_steps(
            steps_manifest["steps"],
            version,
            runner.script,
            runner.restart,
            only=needed,
            run_id=run_id,
            exists=runner.exists,
        )
        failed = [r for r in prerequisites if r["status"] == suite.FAIL]
        setup_results += [dict(r, id=f"prerequisite {r['id']}") for r in failed]
        if not failed:
            stage_specs(runner, cases)
            started = time.monotonic()
            records, spent, fatal = run_cases(runner, cases, args, claude, version)
            cases_seconds = time.monotonic() - started
            print(f"--- cases: {cases_seconds:.0f} s")
    if not args.keep and not args.reuse and workspace.exists():
        os.chdir(agents.REPO)
        versions.teardown(runner)

    report = agents.render_report(
        version,
        ldm_release,
        date,
        setup_results,
        records,
        spent,
        args.plugin_dir,
        width=getattr(args, "width", 1),
        cases_seconds=cases_seconds,
    )
    path = agents.report_path(version)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(report, encoding="utf-8")
    print(f"Report: {path.relative_to(agents.REPO)}")
    full = not args.cases and args.budget is None and not fatal
    if not records:
        print("No case ran: the workspace setup or a prerequisite failed (see the report).")
    if full:
        with versions.results_lock(f"the agent suite on {version.label}"):
            table = agents.RESULTS_TABLE.read_text(encoding="utf-8")
            table = agents.update_results_table(table, version, date, records)
            agents.RESULTS_TABLE.write_text(table, encoding="utf-8")
            compatibility = agents.REPO / "COMPATIBILITY.md"
            outcome = agents.run_result(setup_results, records)
            text = suite_runs.record(
                compatibility.read_text(encoding="utf-8"),
                version.label,
                agents.SUITE,
                date,
                tested_version,
                tested_commit,
                outcome,
            )
            compatibility.write_text(text, encoding="utf-8")
        print(
            f"COMPATIBILITY.md: recorded {version.label} {agents.SUITE}: {outcome} ({tested_version}, {tested_commit})"
        )
    outcome = agents.run_result(setup_results, records)
    print(f"=== {version.label}: {outcome}, {spent:.2f} USD")
    return 0 if outcome == "Pass" else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--version", help="a supported version (2026.Q4.3, 2026.q4.3) or 'all'")
    parser.add_argument(
        "--cases", help="only these case ids, comma-separated (no RESULTS.md or COMPATIBILITY.md update)"
    )
    parser.add_argument("--runs", type=int, default=1, help="runs per case (default 1)")
    parser.add_argument(
        "--parallel",
        default=str(DEFAULT_PARALLEL),
        help=f"cases at once, or 'all': every case not marked 'alone' at once (default {DEFAULT_PARALLEL})",
    )
    parser.add_argument("--budget", type=float, help="cost limit per case run in USD (default: the case's, else 3)")
    parser.add_argument(
        "--total-budget",
        type=float,
        default=agents.DEFAULT_TOTAL_BUDGET,
        help="cost limit per version in USD (default 40)",
    )
    parser.add_argument("--claude", help="the Claude Code executable (default: `claude` on PATH)")
    parser.add_argument("--plugin-dir", default=str(agents.REPO), help="the LDA checkout to test (default: this one)")
    parser.add_argument(
        "--workspace", default=str(versions.WORKSPACE), help=f"the workspace folder (default {versions.WORKSPACE})"
    )
    parser.add_argument("--host", help="the workspace's host name instead of suite.json's (one per parallel run)")
    parser.add_argument("--keep", action="store_true", help="leave the workspace running afterwards")
    parser.add_argument("--reuse", action="store_true", help="run in an existing workspace: no init and no teardown")
    parser.add_argument("--ldm", help="the ldm binary to use instead of the one on PATH")
    parser.add_argument("--license", help="the DXP activation key (.xml), unless LDM's common folder has one")
    parser.add_argument(
        "--max-running", type=int, default=2, help="Liferay containers that fit into Docker (default 2)"
    )
    parser.add_argument("--list", action="store_true", help="list the cases and exit")
    args = parser.parse_args(argv)
    args.steps = args.cases  # the version suite's preconditions: a partial run may have uncommitted changes
    sys.stdout.reconfigure(line_buffering=True)

    steps_manifest = suite.load_manifest()
    if args.host:
        steps_manifest = dict(steps_manifest, host=args.host)
    manifest = agents.load_cases()
    supported = liferay_version.supported()
    quarterlies = {suite.quarterly(v) for v in supported}
    problems = agents.case_problems(manifest, steps_manifest["steps"], supported_quarterlies=quarterlies)
    if problems:
        print("cases.json:\n  - " + "\n  - ".join(problems))
        return 1
    if args.list:
        for case in manifest["cases"]:
            print(
                f"{case['id']:<16} {case['agent']:<22} {agents.case_budget(case):>4g} USD {case.get('max_turns', agents.DEFAULT_MAX_TURNS):>4} turns"
                f"  needs {', '.join(case.get('prerequisites', [])) or '-'}"
                + ("  (runs alone)" if case.get("alone") else "")
            )
        subs = agents.subdomains(manifest, manifest["cases"])
        if subs:
            host = steps_manifest["host"]
            print(f"hosts entries besides the version suite's: {', '.join(f'{sub}.{host}' for sub in subs)}")
        return 0
    if not args.version:
        parser.error("--version is required")
    if args.runs < 1:
        parser.error("--runs must be at least 1")
    try:
        cases = agents.select_cases(manifest, args.cases.split(",") if args.cases else None)
    except ValueError as error:
        parser.error(f"--cases: {error}")
    try:
        args.width = agents.parallel_width(args.parallel, cases)
    except ValueError as error:
        parser.error(f"--parallel: {error}")
    if args.version.lower() == "all":
        if args.keep or args.reuse:
            parser.error("--keep and --reuse work with one version only")
        selected = supported
    else:
        wanted = liferay_version.parse(args.version)
        if not liferay_version.is_supported(wanted):
            parser.error(f"'{args.version}' is not a supported version: {liferay_version.supported_labels()}")
        selected = [next(v for v in supported if v.key == wanted.key)]
    if args.license and not Path(args.license).is_file():
        parser.error(f"--license: {args.license} is not a file")
    claude = find_claude(args.claude)
    args.plugin_dir = str(Path(args.plugin_dir).resolve())

    env = versions.tool_env(args.ldm)
    os.environ["PATH"] = env["PATH"]
    exit_code = 0
    for version in selected:
        exit_code = max(exit_code, run_version(version, manifest, steps_manifest, cases, args, env, claude))
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
