#!/usr/bin/env python3
"""Version test suite (#78): build a fresh LDM workspace on a supported Liferay version, deploy every fixture with
its skill's script, check the key pages in a browser, take and restore a snapshot, and record the results.

  python tests/versions/run.py --version 2026.Q4.3           One supported version.
  python tests/versions/run.py --version all                 Every supported version, one after another.
  python tests/versions/run.py --version 2026.Q4.3 --keep    Leave the workspace running afterwards.
  python tests/versions/run.py --version 2026.Q4.3 --reuse   Use the kept workspace: no init (but the agent admin
                                                              and the preflight), no teardown.
  python tests/versions/run.py --version 2026.Q4.3 --steps site,object   Only these steps (no COMPATIBILITY.md update).
  python tests/versions/run.py --version 2026.Q4.3 --ldm <path to an ldm binary>   Test another LDM release.
  python tests/versions/run.py --version 2026.Q4.3 --license <activation key .xml>   Without a key in ~/.ldm/common.
  python tests/versions/run.py --version 2026.Q4.3 --workspace <dir> --host q4.versions.demo   Another workspace
                                                              and host name, for runs side by side (#564).
  python tests/versions/run.py --list                        The steps of suite.json, in order.

A run writes tests/versions/results/<tag>.md, deletes the reports of versions that are no longer supported, and
fills in the version's cells in COMPATIBILITY.md (a run with --steps writes the report only). The full output of
every command goes to test-projects/version-suite-logs/<tag>.log.

Needs LDM, Docker, Blade and Python on PATH, hosts entries for the manifest's host and its microservice subdomains
(CONTRIBUTING.md, "Version test suite"), and a free memory slot: the run refuses to start while --max-running
Liferay containers already run. Nothing leaves the machine: the workspace's credentials stay in its .env and meta.
"""

import argparse
import datetime
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import suite

sys.path.insert(0, str(suite.REPO / "lib"))
from lda import ldm, liferay_version, locks, tls  # noqa: E402
from lda import version as lda_version  # noqa: E402

LOGS = suite.REPO / "test-projects" / "version-suite-logs"
# The workspace lies outside the checkout: Claude Code refuses an agent's writes inside the plugin folder it loads
# with --plugin-dir (as a "sensitive file"), so the agent test suite (tests/agents/run.py, #467), which shares this
# workspace, could not build anything in a folder inside the clone.
WORKSPACE = Path.home() / "lda-test-workspaces" / "versions"
# Two runs in one checkout (tests/release_suites.py --parallel, #564) write COMPATIBILITY.md and RESULTS.md one at a
# time: each reads, changes and writes the whole file, so overlapping writes would lose a version's row.
RESULTS_LOCK = suite.REPO / "test-projects" / "suite-results.lock"


def results_lock(what):
    """Held while a run updates COMPATIBILITY.md or tests/agents/RESULTS.md in this checkout."""
    RESULTS_LOCK.parent.mkdir(parents=True, exist_ok=True)
    return locks.file_lock(RESULTS_LOCK, what, timeout=600, stale=600, noun="results lock")


class Runner:
    """Runs commands in the workspace and writes their full output to the run's log."""

    def __init__(self, workspace, env, log_path, host):
        self.workspace = Path(workspace)
        self.host = host
        self.env = env
        self.log_path = Path(log_path)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)

    def command(self, argv, timeout=suite.DEFAULT_TIMEOUT, cwd=None):
        """(exit code, output) of a command; a timeout or a missing program is exit 124 or 127."""
        started = time.monotonic()
        try:
            result = subprocess.run(
                [str(arg) for arg in argv],
                cwd=cwd or self.workspace,
                env=self.env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
            )
            code, output = result.returncode, (result.stdout or "") + (result.stderr or "")
        except subprocess.TimeoutExpired as error:
            code, output = 124, f"{error.output or ''}\ntimed out after {timeout} s"
        except OSError as error:
            code, output = 127, f"could not start {argv[0]}: {error}"
        with self.log_path.open("a", encoding="utf-8") as log:
            log.write(f"\n$ {' '.join(str(a) for a in argv)}  (exit {code}, {time.monotonic() - started:.0f} s)\n")
            log.write(output)
        return code, output

    def script(self, step, args):
        return self.command(
            [sys.executable, suite.REPO / step["script"], *args], timeout=step.get("timeout", suite.DEFAULT_TIMEOUT)
        )

    def exists(self, path):
        """Whether a path relative to the workspace exists (a scaffold step's "creates")."""
        return (self.workspace / path).exists()

    def restart(self):
        code, output = self.command(ldm.command("stop"), timeout=600)
        if code != 0:
            return False, output
        code, more = self.command(ldm.command("run"), timeout=1800)
        if code != 0:
            return False, output + more
        code, wait = self.wait_reachable()
        return code == 0, output + more + wait

    def wait_reachable(self, timeout=1800):
        """(0, message) once the home page answers 200 through LDM's proxy, else (1, message). `ldm run` reports Liferay
        ready before the container's health check passes, and the proxy routes to it only after that; on a fresh
        instance the first request also runs the built-in site initializers, which takes minutes (#78)."""
        url = f"https://{self.host}/"  # the home page: a guest gets 403 from the APIs
        started = time.monotonic()
        status = http_status(url, self.host)
        while status != 200 and time.monotonic() - started < timeout:
            time.sleep(10)
            status = http_status(url, self.host)
        waited = time.monotonic() - started
        message = f"{url}: HTTP {status} after {waited:.0f} s"
        with self.log_path.open("a", encoding="utf-8") as log:
            log.write(f"\n$ wait until Liferay answers  ({message})\n")
        return (0 if status == 200 else 1), message


def http_status(url, host):
    """The HTTP status of a GET without credentials, or None when nothing answers. The suite's host is the local
    LDM host, whose certificate mkcert's CA signs (lda.tls), whatever folder the runner runs in."""
    request = urllib.request.Request(url, headers={"User-Agent": "lda-version-suite"})
    try:
        with urllib.request.urlopen(request, timeout=60, context=tls.context_for(url, hosts={host})) as response:
            return response.status
    except urllib.error.HTTPError as error:
        return error.code
    except (urllib.error.URLError, OSError):
        return None


def tool_env(ldm_binary):
    """The environment for every command: with --ldm, that binary's folder comes first on PATH, so the scripts'
    lda.ldm.command() finds it as `ldm`."""
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    if ldm_binary:
        folder = Path(ldm_binary).resolve().parent
        env["PATH"] = str(folder) + os.pathsep + env.get("PATH", "")
    return env


def running_liferay_containers():
    """Names of running containers whose image is Liferay DXP or Portal."""
    try:
        result = subprocess.run(
            ["docker", "ps", "--format", "{{.Names}}\t{{.Image}}"], capture_output=True, text=True, timeout=30
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    names = []
    for line in result.stdout.splitlines():
        name, _, image = line.partition("\t")
        if re.match(r"(docker\.io/)?liferay/(dxp|portal)", image):
            names.append(name)
    return names


def preconditions(manifest, args, env, workspace):
    """Problems that stop a run before it changes anything."""
    problems = []
    for tool in ("ldm", "docker", "blade"):
        if not shutil.which(tool, path=env.get("PATH")):
            problems.append(f"'{tool}' is not on PATH")
    for name in [manifest["host"], *(f"{sub}.{manifest['host']}" for sub in manifest.get("subdomains", []))]:
        try:
            socket.gethostbyname(name)
        except OSError:
            problems.append(f"the host name {name} does not resolve: add it to the hosts file (CONTRIBUTING.md)")
    running = running_liferay_containers()
    if running is None:
        problems.append("Docker does not answer: start Docker")
    else:
        others = [name for name in running if not (args.reuse and name.startswith(workspace.name))]
        if len(others) >= args.max_running:
            problems.append(
                f"{len(others)} Liferay containers already run ({', '.join(others)}); at most {args.max_running} "
                "fit into Docker's memory. Stop one, or pass --max-running."
            )
    changed = [] if args.steps else uncommitted_changes()
    if changed:
        problems.append(
            "a full run records the commit it tested (COMPATIBILITY.md, Suite runs), but these files have uncommitted "
            f"changes: {', '.join(changed[:5])}{' ...' if len(changed) > 5 else ''}. Commit them, or run with --steps."
        )
    if not args.license and not common_license():
        problems.append(
            "no DXP license: pass --license <activation key .xml>, or put the key into LDM's common folder "
            f"({LDM_COMMON}), from where LDM copies it into every project. Without one, every page redirects to "
            "license activation and the browser checks fail."
        )
    if workspace.exists() and not args.reuse:
        problems.append(f"{workspace} exists: remove it, or pass --reuse to run in it")
    if args.reuse and not (workspace / "meta").is_file():
        problems.append(f"--reuse: {workspace} is not an LDM project")
    return problems


LDM_COMMON = Path.home() / ".ldm" / "common"


def common_license():
    """A DXP activation key in LDM's global common folder, which LDM copies into every project it starts."""
    keys = sorted(LDM_COMMON.glob("activation-key*.xml")) if LDM_COMMON.is_dir() else []
    return keys[0] if keys else None


def install_license(runner, license_file):
    """(0, message): copies the activation key into the workspace's osgi/modules, where Liferay picks it up at start
    and, in a running instance, within seconds. Without --license, LDM's common folder provides it."""
    if not license_file:
        return 0, f"from LDM's common folder ({common_license()})"
    target = runner.workspace / "osgi" / "modules"
    target.mkdir(parents=True, exist_ok=True)
    shutil.copy2(license_file, target / Path(license_file).name)
    return 0, f"copied into {target.relative_to(runner.workspace)}"


def ldm_version(runner):
    code, output = runner.command(ldm.command("--version"), timeout=60, cwd=suite.REPO)
    match = re.search(r"\d+\.\d+\.\d+", output)
    return match.group(0) if code == 0 and match else None


def setup(runner, version, manifest, args):
    """Create (unless --reuse), start and check the workspace, then stage the fixtures. Returns the results; a
    failed step ends the setup."""
    host = manifest["host"]
    python = sys.executable
    steps = []
    if not args.reuse:
        runner.workspace.mkdir(parents=True)
        steps += [
            ("ldm-init", ldm.command("init", ".", "--tag", version.tag, "--host-name", host, "-y"), 900),
            (
                "blade-init",
                [shutil.which("blade", path=runner.env.get("PATH")) or "blade", "init", "-v", version.blade, "liferay"],
                600,
            ),
            (
                "scaffold",
                [
                    python,
                    suite.REPO / "scripts" / "scaffold-workspace.py",
                    "--mode",
                    "init",
                    "--host",
                    f"https://{host}",
                ],
                300,
            ),
            ("license", lambda: install_license(runner, args.license), None),
            ("ldm-run", ldm.command("run"), 1800),
        ]
    else:
        steps.append(("license", lambda: install_license(runner, args.license), None))
    steps += [
        # provision-agent-admin.py waits until Liferay answers through LDM's proxy (#523)
        ("agent-admin", [python, suite.REPO / "scripts" / "provision-agent-admin.py"], 600),
    ]
    if args.reuse:
        # A kept workspace was restarted since its microservices were deployed: LDM broke their routes (#158),
        # which the preflight reports. Repair them first, as the preflight says.
        deploy = suite.REPO / "skills" / "liferay-microservices" / "scripts" / "deploy_microservice.py"
        for project in sorted(runner.workspace.glob("liferay/client-extensions/*/LCP.json")):
            folder = project.parent.relative_to(runner.workspace).as_posix()
            steps.append((f"repair-{project.parent.name}", [python, deploy, folder, "--verify"], 900))
    steps.append(("preflight", [python, suite.REPO / "scripts" / "preflight.py"], 600))
    results = []
    for name, argv, timeout in steps:
        print(f"--- {name}")
        code, output = argv() if callable(argv) else runner.command(argv, timeout=timeout)
        status = suite.PASS if code == 0 else suite.FAIL
        results.append(
            {
                "id": name,
                "skill": "workspace",
                "status": status,
                "detail": "" if code == 0 else f"exit {code}:\n{suite.tail(output)}",
            }
        )
        print(f"    {status}")
        if code != 0:
            return results
    for entry in manifest.get("stage", []):
        shutil.copytree(suite.REPO / entry["from"], runner.workspace / entry["to"], dirs_exist_ok=True)
    results.append({"id": "stage-fixtures", "skill": "workspace", "status": suite.PASS, "detail": ""})
    return results


def teardown(runner):
    print("--- teardown")
    # From the parent folder: LDM refuses to delete the folder it runs in ("Safety Violation")
    code, output = runner.command(
        ldm.command("down", "-y", "--delete", runner.workspace.name), timeout=900, cwd=runner.workspace.parent
    )
    if runner.workspace.exists():
        shutil.rmtree(runner.workspace, ignore_errors=True)
    if code != 0 or runner.workspace.exists():
        print(f"    could not remove the workspace cleanly (exit {code}):\n{suite.tail(output)}")


# What a run may change in the checkout; anything else uncommitted means the tested commit is not what ran
# (the agent test suite, tests/agents/run.py, shares this check)
RUN_OUTPUTS = ("COMPATIBILITY.md", "tests/versions/results/", "tests/agents/results/", "tests/agents/RESULTS.md")


def git_head():
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=suite.REPO, capture_output=True, text=True, encoding="utf-8", timeout=30
    )
    return result.stdout.strip() if result.returncode == 0 else "unknown"


def uncommitted_changes():
    """Paths with uncommitted changes in the checkout, other than the run's own outputs."""
    result = subprocess.run(
        ["git", "status", "--porcelain"], cwd=suite.REPO, capture_output=True, text=True, encoding="utf-8", timeout=30
    )
    paths = [line[3:].strip().strip('"') for line in result.stdout.splitlines() if line.strip()]
    return [path for path in paths if not path.startswith(RUN_OUTPUTS)]


def acquire_lock(workspace):
    """The lock file of a workspace, created; None when another run holds it. Two runs in one workspace take
    snapshots and restart Liferay under each other (seen in #78)."""
    lock = LOGS / f"{workspace.name}.lock"
    lock.parent.mkdir(parents=True, exist_ok=True)
    try:
        handle = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        return None
    os.write(handle, f"{os.getpid()} {datetime.datetime.now().isoformat()}\n".encode())
    os.close(handle)
    return lock


def run_version(version, manifest, args, env):
    workspace = Path(args.workspace).resolve()
    problems = preconditions(manifest, args, env, workspace)
    lock = None if problems else acquire_lock(workspace)
    if not problems and lock is None:
        problems.append(
            f"another run uses {workspace} ({LOGS / (workspace.name + '.lock')}); wait for it, or delete the lock "
            "file if no run is left"
        )
    if problems:
        print(f"{version.label}: not started:\n  - " + "\n  - ".join(problems))
        return 1
    try:
        return _run_version(version, manifest, args, env, workspace)
    finally:
        lock.unlink(missing_ok=True)


def _run_version(version, manifest, args, env, workspace):
    date = datetime.date.today().isoformat()
    log_path = LOGS / f"{version.tag}.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text(f"Version test suite, {version.label}, {date}\n", encoding="utf-8")
    # The LDA version and commit this run tests, read before anything runs (the release gate checks the commit)
    tested_version, tested_commit = lda_version.label(), git_head()
    runner = Runner(workspace, env, log_path, manifest["host"])
    ldm_release = ldm_version(runner)
    print(f"=== {version.label} with LDM {ldm_release or 'unknown'} in {workspace} (log: {log_path})")

    setup_results = setup(runner, version, manifest, args)
    results = []
    if all(r["status"] == suite.PASS for r in setup_results):
        only = set(args.steps.split(",")) if args.steps else None
        run_id = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        results = suite.run_steps(
            manifest["steps"],
            version,
            runner.script,
            runner.restart,
            only=only,
            run_id=run_id,
            exists=runner.exists,
        )
    if not args.keep and not args.reuse and workspace.exists():
        teardown(runner)

    report = suite.render_report(version, ldm_release, date, setup_results, results, manifest["host"])
    path = suite.report_path(version)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(report, encoding="utf-8")
    for stale in suite.stale_reports(liferay_version.supported()):
        stale.unlink()
        print(f"Removed {stale.relative_to(suite.REPO)}: its version is no longer supported.")
    print(f"Report: {path.relative_to(suite.REPO)}")
    if not args.steps:
        compatibility = suite.REPO / "COMPATIBILITY.md"
        with results_lock(f"the version suite on {version.label}"):
            text = compatibility.read_text(encoding="utf-8")
            if results:
                text = suite.update_compatibility(text, version, date, ldm_release, results)
            text = suite.record_run(text, version, date, tested_version, tested_commit, setup_results, results)
            compatibility.write_text(text, encoding="utf-8")
        outcome = suite.run_result(setup_results, results)
        print(
            f"COMPATIBILITY.md: recorded {version.label} {suite.SUITE}: {outcome} ({tested_version}, {tested_commit})"
        )
    if ldm_release and suite.counts(results)[suite.FAIL] == 0 and results:
        tested = liferay_version_tuple(ldm_release) > liferay_version_tuple(_tested_ldm())
        if tested:
            print(
                f"LDM {ldm_release} is newer than TESTED_LDM_VERSION and this run passed: raise it in its own pull request."
            )
    failed = [r for r in [*setup_results, *results] if r["status"] == suite.FAIL]
    print(f"=== {version.label}: {suite.summary([*setup_results, *results])}")
    return 1 if failed or not results else 0


def liferay_version_tuple(text):
    return tuple(int(part) for part in re.findall(r"\d+", str(text))[:3])


def _tested_ldm():
    from lda.requirements import TESTED_LDM_VERSION

    return TESTED_LDM_VERSION


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--version", help="a supported version (2026.Q4.3, 2026.q4.3) or 'all'")
    parser.add_argument("--workspace", default=str(WORKSPACE), help=f"the workspace folder (default {WORKSPACE})")
    parser.add_argument("--host", help="the workspace's host name instead of suite.json's (one per parallel run)")
    parser.add_argument("--keep", action="store_true", help="leave the workspace running afterwards")
    parser.add_argument("--reuse", action="store_true", help="run in an existing workspace: no init and no teardown")
    parser.add_argument("--steps", help="only these step ids, comma-separated (the report only, no COMPATIBILITY.md)")
    parser.add_argument("--ldm", help="the ldm binary to use instead of the one on PATH")
    parser.add_argument("--license", help="the DXP activation key (.xml), unless LDM's common folder has one")
    parser.add_argument(
        "--max-running", type=int, default=2, help="Liferay containers that fit into Docker (default 2)"
    )
    parser.add_argument("--list", action="store_true", help="list the steps and exit")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(line_buffering=True)  # progress shows while a run's output goes to a file

    manifest = suite.load_manifest()
    if args.host:
        manifest = dict(manifest, host=args.host)
    supported = liferay_version.supported()
    problems = suite.manifest_problems(manifest, supported_quarterlies={suite.quarterly(v) for v in supported})
    if problems:
        print("suite.json:\n  - " + "\n  - ".join(problems))
        return 1
    if args.list:
        for step in manifest["steps"]:
            after = f"  after {', '.join(step['after'])}" if step.get("after") else ""
            print(f"{step['id']:<22} {step['skill']:<28}{after}")
        return 0
    if not args.version:
        parser.error("--version is required")
    if args.version.lower() == "all":
        if args.keep or args.reuse:
            parser.error("--keep and --reuse work with one version only")
        versions = supported
    else:
        wanted = liferay_version.parse(args.version)
        if not liferay_version.is_supported(wanted):
            parser.error(f"'{args.version}' is not a supported version: {liferay_version.supported_labels()}")
        versions = [next(v for v in supported if v.key == wanted.key)]
    if args.license and not Path(args.license).is_file():
        parser.error(f"--license: {args.license} is not a file")
    if args.ldm and not Path(args.ldm).is_file():
        parser.error(f"--ldm: {args.ldm} is not a file")
    if args.steps:
        unknown = set(args.steps.split(",")) - {step["id"] for step in manifest["steps"]}
        if unknown:
            parser.error(f"--steps: unknown ids {sorted(unknown)} (see --list)")

    env = tool_env(args.ldm)
    os.environ["PATH"] = env["PATH"]  # lda.ldm.command() resolves ldm on this process's PATH
    exit_code = 0
    for version in versions:
        exit_code = max(exit_code, run_version(version, manifest, args, env))
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
