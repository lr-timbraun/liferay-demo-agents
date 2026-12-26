#!/usr/bin/env python3
"""Release suites (#564): run both test suites on a release candidate, on every supported Liferay version.

  python tests/release_suites.py vX.Y.Z-rc.N                    Every supported version, one at a time.
  python tests/release_suites.py vX.Y.Z-rc.N --dry-run          Check the tag and print what a run would do.
  python tests/release_suites.py vX.Y.Z-rc.N --parallel 2       Up to two versions at once.
  python tests/release_suites.py vX.Y.Z-rc.N --version 2026.Q4.3   One version only.
  python tests/release_suites.py vX.Y.Z-rc.N --parallel-cases all  The agent cases of a version at once (#595).

The candidate must be a tag vX.Y.Z-rc.N on develop or on release/X.Y.Z (#569). The suites run in a checkout of the tag
outside this clone (~/lda-test-workspaces/candidates/<tag>, a git worktree; reused when it is on the tag and nothing
but the suites' outputs changed), so what they test, and record in that checkout's COMPATIBILITY.md, is exactly the
candidate. The supported versions are the candidate's (its lib/lda/requirements.py).

For each version, in order: the version test suite with --keep (tests/versions/run.py), then the agent test suite
with --reuse in the workspace it kept (tests/agents/run.py, also after a failed version suite while the workspace
exists), then `ldm down --delete`. A failed version never stops the next one. Each suite's output goes to
test-projects/release-suite-logs/ in the checkout and to this console, each line prefixed with version and suite.

--parallel N runs up to N versions at once, never more than max_running (test-projects/envs.json of this clone,
default 2) minus the Liferay containers that already run. Side by side, each version gets its own workspace
(~/lda-test-workspaces/versions-<role>) and host name (<role>.versions.demo, with the suites' microservice
subdomains), named after its role in the supported list: latest, previous or lts (#621): add them to the hosts file (CONTRIBUTING.md, "Version test suite"). One at a time, every version uses
the suites' default workspace and versions.demo.

--parallel-cases M|all is the agent suite's --parallel (tests/agents/run.py): how many agent cases of a version run
at once. Left out, the agent suite's own default applies.

Stopped with Ctrl+C, it stops the running suites, tears down the workspaces it started and removes their lock files,
and says what it could not remove. At the end it prints one summary: Pass or Fail per version and suite, durations,
the agent suite's cost, the tested commit, which versions ran at the same time, and the date until which the runs
count for the release check (scripts/release-notes.py: at most 7 days).
"""

import argparse
import ast
import contextlib
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "lib"))
from lda import ldm  # noqa: E402

TAG = re.compile(r"^v(?P<version>\d+\.\d+\.\d+)-rc\.(?P<rc>[1-9]\d*)$")
CANDIDATES = Path.home() / "lda-test-workspaces" / "candidates"
WORKSPACES = Path.home() / "lda-test-workspaces"
DEFAULT_WORKSPACE = WORKSPACES / "versions"  # the suites' default (tests/versions/run.py, WORKSPACE)
BASE_HOST = "versions.demo"  # the suites' default host (tests/versions/suite.json)
MAX_AGE_DAYS = 7  # lib/lda/suite_runs.py: how long a run counts for the release check
DEFAULT_MAX_RUNNING = 2
# What the suites may change in the checkout (tests/versions/run.py, RUN_OUTPUTS)
RUN_OUTPUTS = ("COMPATIBILITY.md", "tests/versions/results/", "tests/agents/results/", "tests/agents/RESULTS.md")
SCRIPTS, AGENTS = "Scripts", "Agents"
PASS, FAIL, NOT_RUN = "Pass", "Fail", "Not run"
COST = re.compile(r"^=== .+: \w[\w ]*, (?P<cost>\d+(?:\.\d+)?) USD\s*$")

for _stream in (sys.stdout, sys.stderr):  # UTF-8 console output, also on Windows
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)


def git(*args, cwd=REPO):
    """(exit code, stdout) of a git command."""
    result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8")
    return result.returncode, result.stdout.rstrip()  # not strip(): porcelain lines start with a space


# --- The candidate ---------------------------------------------------------------------------------------------------


def parse_tag(tag):
    """The release version X.Y.Z of a release candidate tag vX.Y.Z-rc.N, or None."""
    match = TAG.match(tag)
    return match["version"] if match else None


def tag_problems(tag, commit, is_ancestor, remote="origin"):
    """Why tag isn't a release candidate to test: vX.Y.Z-rc.N whose commit is on develop or on release/X.Y.Z.
    is_ancestor(commit, ref) says whether the commit is in the ref's history."""
    version = parse_tag(tag)
    if not version:
        return [f"'{tag}' is not a release candidate tag: use vX.Y.Z-rc.N"]
    if not commit:
        return [f"there is no tag {tag} (git fetch --tags {remote})"]
    branches = [f"{remote}/develop", f"{remote}/release/{version}"]
    if not any(is_ancestor(commit, branch) for branch in branches):
        return [f"{tag} is neither on {branches[0]} nor on {branches[1]}: release candidates are tagged there"]
    return []


def supported_versions(requirements_source):
    """[(label, tag)] of SUPPORTED_VERSIONS in the text of a lib/lda/requirements.py, in order; [] if it has none."""
    for node in ast.parse(requirements_source).body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "SUPPORTED_VERSIONS" for t in node.targets):
            return [(item["version"], item["tag"]) for item in ast.literal_eval(node.value)]
    return []


def slug(label):
    """The short name of a version's quarterly release, for its workspace and host name: '2026.Q1.16 LTS' -> 2026q1."""
    match = re.match(r"(\d{4})\.Q([1-4])", label, re.IGNORECASE)
    return f"{match[1]}q{match[2]}" if match else re.sub(r"[^a-z0-9]", "", label.lower())


def roles(labels):
    """The side-by-side name of each supported version, by its role in the list rather than its quarterly, so that the
    hosts file stays right when the versions move on (#621): the first quarterly 'latest', the second 'previous', an
    LTS release 'lts'. Any other version keeps its quarterly's slug."""
    names, quarterlies = {}, 0
    for label in labels:
        if "lts" in label.lower():
            names[label] = "lts"
        else:
            names[label] = ("latest", "previous")[quarterlies] if quarterlies < 2 else slug(label)
            quarterlies += 1
    return names


def checkout_problems(path, commit, head, changed):
    """Why an existing checkout can't be reused: it must be on the tag's commit (head) with nothing but the suites'
    outputs changed (changed: the paths `git status` lists)."""
    if head != commit:
        return [f"{path} exists but is on {head[:12] or 'no commit'}, not on the tag's {commit[:12]}: remove it"]
    other = [p for p in changed if not p.startswith(RUN_OUTPUTS)]
    if other:
        shown = ", ".join(other[:5]) + (" ..." if len(other) > 5 else "")
        return [f"{path} has changes besides the suites' outputs ({shown}): remove it, or undo them"]
    return []


def porcelain_paths(output):
    """The paths of `git status --porcelain` output (' M path', '?? path', 'R  old -> new')."""
    paths = []
    for line in output.splitlines():
        if line.strip():
            path = line[3:].strip().strip('"')
            paths.append(path.split(" -> ", 1)[1] if " -> " in path else path)
    return paths


def status_paths(path):
    code, output = git("status", "--porcelain", cwd=path)
    return porcelain_paths(output) if code == 0 else ["?"]


def prepare_checkout(tag, commit, path, dry_run):
    """(problems, message): reuses or creates the checkout of the tag."""
    if path.exists():
        code, head = git("rev-parse", "HEAD", cwd=path)
        problems = checkout_problems(path, commit, head if code == 0 else "", status_paths(path))
        return problems, f"reusing the checkout {path}"
    if dry_run:
        return [], f"would create the checkout {path} (git worktree add --detach)"
    path.parent.mkdir(parents=True, exist_ok=True)
    code, output = git("worktree", "add", "--detach", str(path), tag)
    if code != 0:
        return [f"git worktree add {path} {tag} failed: {output}"], ""
    return [], f"created the checkout {path}"


# --- The plan --------------------------------------------------------------------------------------------------------


def max_running(envs_file):
    """max_running of test-projects/envs.json (Liferay containers that fit into Docker), else the default."""
    try:
        return int(json.loads(Path(envs_file).read_text(encoding="utf-8"))["max_running"])
    except (OSError, ValueError, KeyError, TypeError):
        return DEFAULT_MAX_RUNNING


def effective_parallel(requested, limit, running, versions):
    """(how many versions run at once, problem or None): at most what was asked for, the versions to run, and the
    free Liferay slots (limit minus the containers already running)."""
    free = limit - running
    if free < 1:
        return 0, (f"{running} Liferay containers already run and at most {limit} fit (max_running): stop one, or wait")
    return max(1, min(requested, free, versions)), None


def plan_version(label, tag, checkout, parallel, args, claude, name=None):
    """What one version runs: its workspace, host name and the three commands, in order. name: its side-by-side
    name (roles()); the quarterly's slug when left out."""
    side_by_side = parallel > 1
    name = name or slug(label)
    base = Path(args.workspace) if args.workspace else None
    if side_by_side:
        workspace = (base.parent if base else WORKSPACES) / f"versions-{name}"
    else:
        workspace = base or DEFAULT_WORKSPACE
    host = f"{name}.{BASE_HOST}" if side_by_side else None
    common = ["--version", tag, "--workspace", str(workspace), "--max-running", str(args.max_running)]
    if host:
        common += ["--host", host]
    if args.ldm:
        common += ["--ldm", args.ldm]
    scripts = [sys.executable, str(checkout / "tests" / "versions" / "run.py"), *common, "--keep"]
    if args.license:
        scripts += ["--license", args.license]
    agents = [sys.executable, str(checkout / "tests" / "agents" / "run.py"), *common, "--reuse"]
    agents += ["--claude", claude or "claude"]
    if getattr(args, "parallel_cases", None):
        agents += ["--parallel", args.parallel_cases]
    if args.license:
        agents += ["--license", args.license]
    return {
        "label": label,
        "tag": tag,
        "workspace": workspace,
        "host": host,
        "scripts": scripts,
        "agents": agents,
        "teardown": ldm.command("down", "-y", "--delete", workspace.name),
    }


def hosts_for(plan, subdomains):
    """The host names a version's run needs in the hosts file."""
    host = plan["host"] or BASE_HOST
    return [host, *(f"{sub}.{host}" for sub in subdomains)]


def subdomains_of(read):
    """The microservice subdomains both suites use: suite.json's and the agent cases' (cases.json). read(path) is the
    text of a file of the candidate."""
    found = []
    for path, key in (("tests/versions/suite.json", None), ("tests/agents/cases.json", "cases")):
        try:
            data = json.loads(read(path))
        except ValueError:
            continue
        for item in data.get(key, []) if key else [data]:
            found += [sub for sub in item.get("subdomains", []) if sub not in found]
    return found


# --- Running ---------------------------------------------------------------------------------------------------------


class Runner:
    """Starts the suites' processes, writes their output to a log and the console, and stops them on request."""

    def __init__(self, log_dir, echo=print):
        self.log_dir = Path(log_dir)
        self.echo = echo
        self.processes = set()
        self.lock = threading.Lock()
        self.stopping = threading.Event()

    def run(self, argv, cwd, name, prefix):
        """(exit code, output lines) of a command; its lines go to log_dir/<name>.log and, prefixed, to the console."""
        if self.stopping.is_set():
            return 130, []
        self.log_dir.mkdir(parents=True, exist_ok=True)
        lines = []
        env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
        with (self.log_dir / f"{name}.log").open("a", encoding="utf-8") as log:
            log.write(f"$ {' '.join(str(a) for a in argv)}\n")
            try:
                process = subprocess.Popen(
                    [str(a) for a in argv],
                    cwd=cwd,
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                )
            except OSError as error:
                log.write(f"could not start: {error}\n")
                return 127, [f"could not start {argv[0]}: {error}"]
            with self.lock:
                self.processes.add(process)
            try:
                for line in process.stdout:
                    line = line.rstrip("\n")
                    lines.append(line)
                    log.write(line + "\n")
                    self.echo(f"[{prefix}] {line}")
                code = process.wait()
            finally:
                with self.lock:
                    self.processes.discard(process)
        return code, lines

    def stop(self):
        """Stops every running suite and lets no new command start."""
        self.stopping.set()
        with self.lock:
            running = list(self.processes)
        for process in running:
            with contextlib.suppress(OSError):
                process.terminate()
        for process in running:
            try:
                process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                with contextlib.suppress(OSError):
                    process.kill()


def agent_cost(lines):
    """The cost in USD the agent suite printed on its last line (=== <version>: <result>, <cost> USD), or None."""
    for line in reversed(lines):
        match = COST.match(line.strip())
        if match:
            return float(match["cost"])
    return None


def lock_files(checkout, workspace):
    """The lock files the suites hold for a workspace (tests/versions/run.py, acquire_lock)."""
    return [checkout / "test-projects" / "version-suite-logs" / f"{workspace.name}.lock"]


def teardown(plan, runner, checkout):
    """(ok, message): removes a version's workspace (ldm down --delete, then the folder) and the suites' locks.
    Runs also after a stop: it doesn't use the runner's stop flag."""
    workspace = plan["workspace"]
    notes = []
    if workspace.exists():
        try:
            result = subprocess.run(
                [str(a) for a in plan["teardown"]],
                cwd=workspace.parent,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=900,
            )
            code = result.returncode
        except (OSError, subprocess.SubprocessError) as error:
            code = f"could not run ldm down: {error}"
        if workspace.exists():
            shutil.rmtree(workspace, ignore_errors=True)
        if workspace.exists():
            notes.append(f"remove {workspace} by hand (ldm down -y --delete {workspace.name}, exit {code})")
    for lock in lock_files(checkout, workspace):
        if lock.exists():
            with contextlib.suppress(OSError):
                lock.unlink()
            if lock.exists():
                notes.append(f"delete the lock file {lock}")
    return (not notes), "; ".join(notes) or f"removed {workspace}"


def run_version(plan, runner, checkout, clock=time.monotonic, now=datetime.datetime.now):
    """Runs one version: version suite with --keep, agent suite with --reuse (when the workspace exists), teardown.
    Returns its result."""
    result = {"label": plan["label"], "started": now(), "suites": {}}
    for suite, key in ((SCRIPTS, "scripts"), (AGENTS, "agents")):
        if suite == AGENTS and not (plan["workspace"] / "meta").is_file():
            result["suites"][suite] = {"status": NOT_RUN, "seconds": 0, "note": "the workspace is not up"}
            continue
        if runner.stopping.is_set():
            result["suites"][suite] = {"status": NOT_RUN, "seconds": 0, "note": "stopped"}
            continue
        started = clock()
        code, lines = runner.run(plan[key], checkout, f"{plan['tag']}-{suite.lower()}", f"{plan['label']} {suite}")
        entry = {"status": PASS if code == 0 else FAIL, "seconds": clock() - started, "exit": code}
        if suite == AGENTS:
            entry["cost"] = agent_cost(lines)
        if runner.stopping.is_set():
            entry["status"], entry["note"] = NOT_RUN, "stopped"
        result["suites"][suite] = entry
    result["teardown"] = teardown(plan, runner, checkout)
    result["ended"] = now()
    return result


def run_all(plans, runner, checkout, parallel, run=run_version):
    """Runs every version, up to parallel at once. On Ctrl+C: stops the suites and tears down every workspace a
    started version left. Returns (results, stopped)."""
    results, started = {}, []

    def one(plan):
        started.append(plan)
        results[plan["label"]] = run(plan, runner, checkout)

    stopped = False
    try:
        if parallel == 1:
            for plan in plans:
                if runner.stopping.is_set():
                    break
                one(plan)
        else:
            with ThreadPoolExecutor(max_workers=parallel) as pool:
                futures = [pool.submit(one, plan) for plan in plans]
                while not all(f.done() for f in futures):
                    time.sleep(1)  # wakes up for Ctrl+C, which a blocking wait on Windows would not
                for future in futures:
                    future.result()
    except KeyboardInterrupt:
        stopped = True
        print("\nStopped: stopping the suites and removing the workspaces they started ...")
        runner.stop()
    if stopped:
        for plan in started:
            ok, message = teardown(plan, runner, checkout)
            entry = results.setdefault(plan["label"], {"label": plan["label"], "suites": {}})
            entry["teardown"] = (ok, message)
            print(f"  {plan['label']}: {message}")
    return [results[p["label"]] for p in plans if p["label"] in results], stopped


# --- The summary -----------------------------------------------------------------------------------------------------


def _duration(seconds):
    minutes = round(seconds / 60)
    return f"{minutes // 60} h {minutes % 60:02d} min" if minutes >= 60 else f"{minutes} min"


def overlaps(results):
    """[(label, label)] of versions whose runs overlapped in time."""
    timed = [r for r in results if r.get("started") and r.get("ended")]
    pairs = []
    for i, a in enumerate(timed):
        for b in timed[i + 1 :]:
            if a["started"] < b["ended"] and b["started"] < a["ended"]:
                pairs.append((a["label"], b["label"]))
    return pairs


def summary(tag, commit, results, stopped=False):
    """The run's summary as text."""
    lines = [f"Release suites on {tag} (commit {commit[:12]})", ""]
    for result in results:
        lines.append(f"{result['label']}:")
        for suite in (SCRIPTS, AGENTS):
            entry = result["suites"].get(suite)
            if not entry:
                lines.append(f"  {suite:<8} {NOT_RUN}")
                continue
            text = f"  {suite:<8} {entry['status']}"
            if entry.get("seconds"):
                text += f", {_duration(entry['seconds'])}"
            if entry.get("cost") is not None:
                text += f", {entry['cost']:.2f} USD"
            if entry.get("note"):
                text += f" ({entry['note']})"
            lines.append(text)
        ok, message = result.get("teardown", (True, ""))
        if not ok:
            lines.append(f"  cleanup: {message}")
    costs = [e["cost"] for r in results for e in r["suites"].values() if e.get("cost") is not None]
    if costs:
        lines.append(f"Agent suite cost: {sum(costs):.2f} USD")
    pairs = overlaps(results)
    lines.append(
        "Ran at the same time: " + ", ".join(f"{a} and {b}" for a, b in pairs) if pairs else "One version at a time."
    )
    starts = [r["started"] for r in results if r.get("started")]
    passed = results and all(r["suites"].get(s, {}).get("status") == PASS for r in results for s in (SCRIPTS, AGENTS))
    if stopped:
        lines.append("Stopped before the end: the runs don't count for the release check.")
    elif starts and passed:
        until = min(starts).date() + datetime.timedelta(days=MAX_AGE_DAYS)
        lines.append(f"Every suite passed. The runs count for the release check until {until.isoformat()}.")
    else:
        lines.append("Not every suite passed: fix the failures and test the next candidate.")
    return "\n".join(lines)


# --- Command line ----------------------------------------------------------------------------------------------------


def running_liferay_containers():
    """How many Liferay DXP or Portal containers run; None when Docker doesn't answer."""
    try:
        result = subprocess.run(["docker", "ps", "--format", "{{.Image}}"], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    return sum(1 for image in result.stdout.splitlines() if re.match(r"(docker\.io/)?liferay/(dxp|portal)", image))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("tag", help="the release candidate, vX.Y.Z-rc.N")
    parser.add_argument("--parallel", type=int, default=1, help="versions at once (default 1)")
    parser.add_argument(
        "--parallel-cases", help="agent cases of a version at once, or 'all' (the agent suite's --parallel)"
    )
    parser.add_argument("--version", help="one supported version only (2026.Q4.3)")
    parser.add_argument("--dry-run", action="store_true", help="check the tag and print what a run would do")
    parser.add_argument("--claude", help="the Claude Code executable (default: `claude` on PATH)")
    parser.add_argument("--license", help="the DXP activation key (.xml), unless LDM's common folder has one")
    parser.add_argument("--ldm", help="the ldm binary to use instead of the one on PATH")
    parser.add_argument("--checkout", help=f"the candidate's checkout (default {CANDIDATES}/<tag>)")
    parser.add_argument(
        "--workspace", help=f"the workspace (default {DEFAULT_WORKSPACE}); side by side, versions-<role> next to it"
    )
    parser.add_argument("--remote", default="origin", help="the remote whose develop and release branches to check")
    args = parser.parse_args(argv)
    if args.parallel < 1:
        parser.error("--parallel must be at least 1")
    if args.parallel_cases is not None and not re.fullmatch(r"all|[1-9]\d*", args.parallel_cases.strip().lower()):
        parser.error("--parallel-cases must be a number of at least 1, or 'all'")
    if args.parallel_cases is not None:
        args.parallel_cases = args.parallel_cases.strip().lower()

    code, commit = git("rev-parse", "--verify", "--quiet", f"{args.tag}^{{commit}}")
    problems = tag_problems(
        args.tag,
        commit if code == 0 else "",
        lambda c, ref: git("merge-base", "--is-ancestor", c, ref)[0] == 0,
        args.remote,
    )
    if problems:
        print("release-suites: " + "\nrelease-suites: ".join(problems), file=sys.stderr)
        return 1
    checkout = Path(args.checkout or CANDIDATES / args.tag).resolve()
    problems, message = prepare_checkout(args.tag, commit, checkout, args.dry_run)
    if problems:
        print("release-suites: " + "\nrelease-suites: ".join(problems), file=sys.stderr)
        return 1
    print(f"{args.tag} (commit {commit[:12]}): {message}")

    code, requirements = git("show", f"{commit}:lib/lda/requirements.py")
    versions = supported_versions(requirements) if code == 0 else []
    names = roles(label for label, _ in versions)  # before --version picks one: the role is in the whole list
    if args.version:
        wanted = slug(args.version), re.sub(r"\D", "", args.version)
        versions = [(label, tag) for label, tag in versions if (slug(label), re.sub(r"\D", "", label)) == wanted]
        if not versions:
            parser.error(f"--version: {args.version} is not supported by {args.tag}")
    if not versions:
        print(f"release-suites: {args.tag} names no supported versions", file=sys.stderr)
        return 1

    args.max_running = max_running(REPO / "test-projects" / "envs.json")
    running = running_liferay_containers()
    parallel, problem = effective_parallel(args.parallel, args.max_running, running or 0, len(versions))
    if running is None and not args.dry_run:
        problem = "Docker does not answer: start Docker"
    if problem and args.dry_run:
        print(f"Now a run would refuse to start: {problem}. The plan below assumes the slots are free.")
        parallel, problem = effective_parallel(args.parallel, args.max_running, 0, len(versions))
    if problem:
        print(f"release-suites: {problem}", file=sys.stderr)
        return 1
    claude = args.claude or shutil.which("claude")
    if not claude and not args.dry_run:
        print("release-suites: Claude Code not found: pass --claude <path>, or put `claude` on PATH", file=sys.stderr)
        return 1
    if parallel > 1 and not has_host_option(_text(checkout / "tests/versions/run.py", commit, "tests/versions/run.py")):
        problem = f"{args.tag}'s suites have no --host option, which side-by-side runs need: use --parallel 1"
        if not args.dry_run:
            print(f"release-suites: {problem}", file=sys.stderr)
            return 1
        print(f"Now a run would refuse to start: {problem}.")

    agents_run = _text(checkout / "tests/agents/run.py", commit, "tests/agents/run.py")
    if args.parallel_cases and not has_option(agents_run, "--parallel"):
        problem = f"{args.tag}'s agent suite has no --parallel option: leave out --parallel-cases"
        if not args.dry_run:
            print(f"release-suites: {problem}", file=sys.stderr)
            return 1
        print(f"Now a run would refuse to start: {problem}.")

    plans = [plan_version(label, tag, checkout, parallel, args, claude, names[label]) for label, tag in versions]
    print(
        f"Versions: {', '.join(label for label, _ in versions)}; {parallel} at a time "
        f"(asked {args.parallel}, max_running {args.max_running}, {running if running is not None else '?'} running)"
    )
    busy = [p["workspace"] for p in plans if p["workspace"].exists()]
    if busy and not args.dry_run:
        print(f"release-suites: these workspaces exist from an earlier run, remove them: {busy}", file=sys.stderr)
        return 1
    subdomains = subdomains_of(lambda path: _text(checkout / path, commit, path))
    if args.dry_run:
        for plan in plans:
            print(f"\n{plan['label']}: workspace {plan['workspace']}, hosts {', '.join(hosts_for(plan, subdomains))}")
            for step in ("scripts", "agents", "teardown"):
                cwd = checkout if step != "teardown" else plan["workspace"].parent
                print(f"  {step:<9} (in {cwd}) {' '.join(str(a) for a in plan[step])}")
        print("\nDry run: nothing was started.")
        return 0

    runner = Runner(checkout / "test-projects" / "release-suite-logs")
    results, stopped = run_all(plans, runner, checkout, parallel)
    print("\n" + summary(args.tag, commit, results, stopped))
    ok = not stopped and all(r["suites"].get(s, {}).get("status") == PASS for r in results for s in (SCRIPTS, AGENTS))
    return 0 if ok else 1


def has_host_option(run_py):
    """Whether a version suite's run.py takes --host (from #564 on): older candidates run only one at a time."""
    return has_option(run_py, "--host")


def has_option(run_py, option):
    """Whether a suite's run.py takes an option (an older candidate's may not)."""
    return re.search(rf"""add_argument\(\s*["']{re.escape(option)}["']""", run_py) is not None


def _text(path, commit, repo_path):
    """A file of the candidate: from its checkout, else from the tag's commit (a dry run creates no checkout)."""
    if path.is_file():
        return path.read_text(encoding="utf-8")
    code, text = git("show", f"{commit}:{repo_path}")
    return text if code == 0 else ""


if __name__ == "__main__":
    sys.exit(main())
