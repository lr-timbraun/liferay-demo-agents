"""Unit tests for tests/release_suites.py (#564): both test suites on a release candidate, version by version.

No suite runs here: the suites' processes, ldm and git are replaced by fakes."""

import datetime
import importlib.util
import json
import pathlib
import threading
import time
import types

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("release_suites", ROOT / "tests" / "release_suites.py")
rs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rs)

VERSIONS = [("2026.Q4.3", "2026.q4.3"), ("2026.Q3.11", "2026.q3.11"), ("2026.Q1.16 LTS", "2026.q1.16-lts")]


def options(**kwargs):
    defaults = {"workspace": None, "ldm": None, "license": None, "max_running": 2}
    return types.SimpleNamespace(**{**defaults, **kwargs})


def plans(tmp_path, parallel=1):
    """The plans of VERSIONS; every workspace lies in tmp_path (one per version), never in the user's home."""
    checkout = tmp_path / "checkout"
    found = []
    for label, tag in VERSIONS:
        plan = rs.plan_version(
            label, tag, checkout, parallel, options(workspace=tmp_path / f"ws-{rs.slug(label)}"), "c"
        )
        found.append(plan)
    return found


class FakeRunner:
    """Records the suites' commands; outcomes maps (label, suite) to an exit code or an exception."""

    def __init__(self, outcomes=None, workspaces=True):
        self.outcomes = outcomes or {}
        self.workspaces = workspaces
        self.calls = []
        self.stopping = threading.Event()
        self.stopped = False

    def run(self, argv, cwd, name, prefix):
        label, suite = prefix.rsplit(" ", 1)
        self.calls.append((label, suite))
        if suite == rs.SCRIPTS and self.workspaces:
            workspace = pathlib.Path(argv[argv.index("--workspace") + 1])
            workspace.mkdir(parents=True, exist_ok=True)
            (workspace / "meta").write_text("", encoding="utf-8")
        outcome = self.outcomes.get((label, suite), 0)
        if isinstance(outcome, BaseException):
            raise outcome
        lines = ["=== 2026.Q4.3: Pass, 12.50 USD"] if suite == rs.AGENTS else []
        return outcome, lines

    def stop(self):
        self.stopped = True
        self.stopping.set()


@pytest.fixture
def teardowns(monkeypatch):
    """Replaces the teardown (ldm down, folder, locks) and records it in the order of the suites' calls."""
    done = []

    def fake(plan, runner, checkout):
        done.append(plan["label"])
        if hasattr(runner, "calls"):
            runner.calls.append((plan["label"], "teardown"))
        return True, f"removed {plan['workspace']}"

    monkeypatch.setattr(rs, "teardown", fake)
    return done


# --- the candidate ---------------------------------------------------------------------------------------------------


def test_tag_must_be_a_release_candidate():
    assert rs.parse_tag("v1.1.0-rc.2") == "1.1.0"
    for bad in ("v1.1.0", "1.1.0-rc.1", "v1.1.0-rc.0", "v1.1-rc.1"):
        assert rs.parse_tag(bad) is None
        assert "is not a release candidate tag" in rs.tag_problems(bad, "abc", lambda c, r: True)[0]


def test_tag_on_develop_or_on_its_release_branch():
    on = {"origin/develop"}
    assert rs.tag_problems("v1.1.0-rc.1", "abc", lambda c, ref: ref in on) == []
    on = {"origin/release/1.1.0"}  # candidates on the release branch (#569)
    assert rs.tag_problems("v1.1.0-rc.1", "abc", lambda c, ref: ref in on) == []
    on = {"origin/release/1.2.0"}
    problems = rs.tag_problems("v1.1.0-rc.1", "abc", lambda c, ref: ref in on)
    assert problems == [
        "v1.1.0-rc.1 is neither on origin/develop nor on origin/release/1.1.0: release candidates are tagged there"
    ]
    assert "there is no tag v1.1.0-rc.1" in rs.tag_problems("v1.1.0-rc.1", "", lambda c, r: True)[0]


def test_supported_versions_come_from_the_candidates_requirements():
    source = (ROOT / "lib" / "lda" / "requirements.py").read_text(encoding="utf-8")
    found = rs.supported_versions(source)
    assert found and all(label and tag for label, tag in found)
    assert rs.supported_versions("X = 1\n") == []


def test_slug_names_the_quarterly_release():
    assert [rs.slug(label) for label, _ in VERSIONS] == ["2026q4", "2026q3", "2026q1"]


def test_existing_checkout_is_reused_only_on_the_tag_with_only_suite_outputs_changed():
    outputs = ["COMPATIBILITY.md", "tests/versions/results/2026.q4.3.md", "tests/agents/RESULTS.md"]
    assert rs.checkout_problems("c", "abc123", "abc123", outputs) == []
    assert "not on the tag's abc123" in rs.checkout_problems("c", "abc123", "def456", [])[0]
    assert (
        "changes besides the suites' outputs (lib/lda/rest.py)"
        in rs.checkout_problems("c", "abc123", "abc123", ["lib/lda/rest.py"])[0]
    )


# --- the plan --------------------------------------------------------------------------------------------------------


def test_parallel_never_exceeds_the_free_liferay_slots():
    assert rs.effective_parallel(1, 2, 0, 3) == (1, None)
    assert rs.effective_parallel(2, 2, 0, 3) == (2, None)
    assert rs.effective_parallel(3, 2, 0, 3) == (2, None)  # max_running
    assert rs.effective_parallel(2, 2, 1, 3) == (1, None)  # one Liferay runs already
    assert rs.effective_parallel(4, 4, 0, 1) == (1, None)  # one version only
    parallel, problem = rs.effective_parallel(2, 2, 2, 3)
    assert parallel == 0 and "2 Liferay containers already run and at most 2 fit" in problem


def test_max_running_from_envs_json(tmp_path):
    envs = tmp_path / "envs.json"
    envs.write_text(json.dumps({"max_running": 3}), encoding="utf-8")
    assert rs.max_running(envs) == 3
    assert rs.max_running(tmp_path / "missing.json") == rs.DEFAULT_MAX_RUNNING


def test_one_at_a_time_keeps_the_suites_default_workspace_and_host(tmp_path):
    plan = rs.plan_version("2026.Q4.3", "2026.q4.3", tmp_path, 1, options(), "claude")
    assert plan["workspace"] == rs.DEFAULT_WORKSPACE and plan["host"] is None
    assert "--host" not in plan["scripts"] and "--host" not in plan["agents"]
    assert plan["scripts"][-1] == "--keep" and "--reuse" in plan["agents"]
    assert plan["agents"][plan["agents"].index("--claude") + 1] == "claude"
    assert str(tmp_path / "tests" / "versions" / "run.py") in plan["scripts"]
    assert str(tmp_path / "tests" / "agents" / "run.py") in plan["agents"]
    assert plan["teardown"][-4:] == ["down", "-y", "--delete", "versions"]
    assert rs.hosts_for(plan, ["acmeclaimsactions"]) == ["versions.demo", "acmeclaimsactions.versions.demo"]


def test_side_by_side_names_are_roles_not_quarterlies():
    """#621: the hosts file keeps working when the supported versions move on."""
    assert rs.roles(label for label, _ in VERSIONS) == {
        "2026.Q4.3": "latest",
        "2026.Q3.11": "previous",
        "2026.Q1.16 LTS": "lts",
    }
    assert rs.roles(["2027.Q1.2", "2026.Q4.9", "2027.Q1.0 LTS"]) == {
        "2027.Q1.2": "latest",
        "2026.Q4.9": "previous",
        "2027.Q1.0 LTS": "lts",
    }
    assert rs.roles(["2026.Q4.3", "2026.Q3.11", "2026.Q2.5"])["2026.Q2.5"] == "2026q2"


def test_side_by_side_versions_get_their_own_workspace_and_host(tmp_path):
    plan = rs.plan_version("2026.Q1.16 LTS", "2026.q1.16-lts", tmp_path, 2, options(license="key.xml"), "c", "lts")
    assert plan["workspace"].name == "versions-lts"
    assert plan["host"] == "lts.versions.demo"
    for command in (plan["scripts"], plan["agents"]):
        assert command[command.index("--host") + 1] == "lts.versions.demo"
        assert command[command.index("--workspace") + 1] == str(plan["workspace"])
        assert command[command.index("--version") + 1] == "2026.q1.16-lts"
        assert command[command.index("--license") + 1] == "key.xml"
    assert rs.hosts_for(plan, ["agtclaimtriage"]) == ["lts.versions.demo", "agtclaimtriage.lts.versions.demo"]


def test_subdomains_of_both_suites():
    files = {
        "tests/versions/suite.json": json.dumps({"subdomains": ["acmeclaimsactions"]}),
        "tests/agents/cases.json": json.dumps({"cases": [{"subdomains": ["agtclaimtriage"]}, {"id": "x"}]}),
    }
    assert rs.subdomains_of(files.get) == ["acmeclaimsactions", "agtclaimtriage"]
    assert rs.subdomains_of(lambda path: (ROOT / path).read_text(encoding="utf-8"))


def test_host_option_of_a_candidates_suite():
    assert rs.has_host_option((ROOT / "tests" / "versions" / "run.py").read_text(encoding="utf-8"))
    assert not rs.has_host_option('parser.add_argument("--host-name")\n["--host", f"https://{host}"]')


# --- running ---------------------------------------------------------------------------------------------------------


def test_each_version_runs_version_suite_then_agent_suite_then_teardown(tmp_path, teardowns):
    runner = FakeRunner()
    results, stopped = rs.run_all(plans(tmp_path), runner, tmp_path, 1)
    assert not stopped
    expected = [(label, step) for label, _ in VERSIONS for step in (rs.SCRIPTS, rs.AGENTS, "teardown")]
    assert runner.calls == expected
    assert [r["label"] for r in results] == [label for label, _ in VERSIONS]
    assert all(r["suites"][rs.AGENTS]["cost"] == 12.5 for r in results)


def test_a_failed_version_doesnt_stop_the_next(tmp_path, teardowns):
    runner = FakeRunner({("2026.Q4.3", rs.SCRIPTS): 1, ("2026.Q3.11", rs.AGENTS): 1})
    results, _ = rs.run_all(plans(tmp_path), runner, tmp_path, 1)
    status = {(r["label"], s): r["suites"][s]["status"] for r in results for s in (rs.SCRIPTS, rs.AGENTS)}
    assert status[("2026.Q4.3", rs.SCRIPTS)] == rs.FAIL
    assert status[("2026.Q4.3", rs.AGENTS)] == rs.PASS  # the workspace was up: the agent suite still ran
    assert status[("2026.Q3.11", rs.AGENTS)] == rs.FAIL
    assert status[("2026.Q1.16 LTS", rs.SCRIPTS)] == status[("2026.Q1.16 LTS", rs.AGENTS)] == rs.PASS
    assert teardowns == [label for label, _ in VERSIONS]


def test_no_agent_suite_when_the_workspace_never_came_up(tmp_path, teardowns):
    runner = FakeRunner({("2026.Q4.3", rs.SCRIPTS): 1}, workspaces=False)
    result = rs.run_version(plans(tmp_path)[0], runner, tmp_path)
    assert runner.calls == [("2026.Q4.3", rs.SCRIPTS), ("2026.Q4.3", "teardown")]
    assert result["suites"][rs.AGENTS] == {"status": rs.NOT_RUN, "seconds": 0, "note": "the workspace is not up"}


def test_stopping_tears_down_what_ran_and_starts_nothing_else(tmp_path, teardowns):
    runner = FakeRunner({("2026.Q3.11", rs.AGENTS): KeyboardInterrupt()})
    results, stopped = rs.run_all(plans(tmp_path), runner, tmp_path, 1)
    assert stopped and runner.stopped
    assert ("2026.Q1.16 LTS", rs.SCRIPTS) not in runner.calls
    assert teardowns == ["2026.Q4.3", "2026.Q4.3", "2026.Q3.11"]  # the stop cleans up every version it started
    assert [r["label"] for r in results] == ["2026.Q4.3", "2026.Q3.11"]
    assert "Stopped before the end" in rs.summary("v1.1.0-rc.1", "abc123", results, stopped)


def test_parallel_runs_at_most_n_versions_at_once(tmp_path):
    active, peak, lock = [0], [0], threading.Lock()

    def run(plan, runner, checkout):
        with lock:
            active[0] += 1
            peak[0] = max(peak[0], active[0])
        time.sleep(0.2)
        with lock:
            active[0] -= 1
        return {"label": plan["label"], "suites": {}}

    many = plans(tmp_path, parallel=2) + plans(tmp_path, parallel=2)
    for index, plan in enumerate(many):
        plan["label"] += f" #{index}"
    results, stopped = rs.run_all(many, FakeRunner(), tmp_path, 2, run=run)
    assert not stopped and len(results) == 6
    assert peak[0] == 2


def test_teardown_removes_workspace_and_lock(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(
        rs.subprocess, "run", lambda argv, **kw: calls.append((argv, kw["cwd"])) or types.SimpleNamespace(returncode=0)
    )
    workspace = tmp_path / "versions"
    (workspace / "liferay").mkdir(parents=True)
    lock = tmp_path / "checkout" / "test-projects" / "version-suite-logs" / "versions.lock"
    lock.parent.mkdir(parents=True)
    lock.write_text("1 now", encoding="utf-8")
    plan = {"workspace": workspace, "teardown": ["ldm", "down", "-y", "--delete", "versions"]}
    ok, message = rs.teardown(plan, FakeRunner(), tmp_path / "checkout")
    assert ok and not workspace.exists() and not lock.exists()
    assert calls == [(["ldm", "down", "-y", "--delete", "versions"], tmp_path)]


# --- the summary -----------------------------------------------------------------------------------------------------


def result(label, start, end, scripts=rs.PASS, agents=rs.PASS, cost=10.0):
    return {
        "label": label,
        "started": start,
        "ended": end,
        "suites": {
            rs.SCRIPTS: {"status": scripts, "seconds": 35 * 60},
            rs.AGENTS: {"status": agents, "seconds": 125 * 60, "cost": cost},
        },
        "teardown": (True, ""),
    }


def test_summary_of_a_passing_run_says_until_when_it_counts():
    day = datetime.datetime(2027, 1, 10, 9, 0)
    results = [
        result("2026.Q4.3", day, day + datetime.timedelta(hours=3)),
        result("2026.Q3.11", day + datetime.timedelta(hours=3), day + datetime.timedelta(hours=26), cost=12.25),
    ]
    text = rs.summary("v1.1.0-rc.2", "abcdef1234567890", results)
    assert "Release suites on v1.1.0-rc.2 (commit abcdef123456)" in text
    assert "  Scripts  Pass, 35 min" in text
    assert "  Agents   Pass, 2 h 05 min, 10.00 USD" in text
    assert "Agent suite cost: 22.25 USD" in text
    assert "One version at a time." in text
    assert "The runs count for the release check until 2027-01-17." in text


def test_summary_names_failures_and_versions_that_ran_at_the_same_time():
    day = datetime.datetime(2027, 1, 10, 9, 0)
    results = [
        result("2026.Q4.3", day, day + datetime.timedelta(hours=3), agents=rs.FAIL),
        result("2026.Q3.11", day + datetime.timedelta(hours=1), day + datetime.timedelta(hours=4)),
    ]
    text = rs.summary("v1.1.0-rc.2", "abc", results)
    assert "Ran at the same time: 2026.Q4.3 and 2026.Q3.11" in text
    assert "Not every suite passed" in text and "count for the release check until" not in text


def test_agent_cost_from_the_agent_suites_last_line():
    assert rs.agent_cost(["--- object", "=== 2026.Q1.16 LTS: Pass, 31.42 USD"]) == 31.42
    assert rs.agent_cost(["=== 2026.Q4.3: Fail, 3 USD", "Report: x"]) == 3.0
    assert rs.agent_cost(["nothing"]) is None


def test_runner_logs_and_echoes_a_real_process(tmp_path):
    echoed = []
    runner = rs.Runner(tmp_path / "logs", echo=echoed.append)
    code, lines = runner.run(
        [rs.sys.executable, "-c", "print('--- step'); print('=== 2026.Q4.3: Pass, 1.50 USD'); raise SystemExit(3)"],
        tmp_path,
        "v1.1.0-rc.1-agents",
        "2026.Q4.3 Agents",
    )
    assert code == 3 and rs.agent_cost(lines) == 1.5
    assert echoed == ["[2026.Q4.3 Agents] --- step", "[2026.Q4.3 Agents] === 2026.Q4.3: Pass, 1.50 USD"]
    assert "=== 2026.Q4.3: Pass" in (tmp_path / "logs" / "v1.1.0-rc.1-agents.log").read_text(encoding="utf-8")
    runner.stop()
    assert runner.run([rs.sys.executable, "-c", "print(1)"], tmp_path, "x", "y") == (130, [])


def test_status_paths_keep_the_first_lines_leading_space(tmp_path):
    """git status --porcelain starts a modified file's line with a space; stripping the output cut the first path."""
    assert rs.porcelain_paths(" M COMPATIBILITY.md\n?? tests/agents/results/x.md\nR  a.md -> b.md") == [
        "COMPATIBILITY.md",
        "tests/agents/results/x.md",
        "b.md",
    ]
    subprocess = rs.subprocess
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / "COMPATIBILITY.md").write_text("a\n", encoding="utf-8")
    git = ["git", "-C", str(tmp_path), "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    subprocess.run([*git, "add", "."], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "init"], check=True)
    (tmp_path / "COMPATIBILITY.md").write_text("b\n", encoding="utf-8")
    assert rs.status_paths(tmp_path) == ["COMPATIBILITY.md"]


def test_agent_cases_at_once_are_passed_to_the_agent_suite_only(tmp_path):
    plan = rs.plan_version("2026.Q4.3", "2026.q4.3", tmp_path, 1, options(parallel_cases="all"), "claude")
    assert plan["agents"][plan["agents"].index("--parallel") + 1] == "all"
    assert "--parallel" not in plan["scripts"]
    plain = rs.plan_version("2026.Q4.3", "2026.q4.3", tmp_path, 1, options(), "claude")
    assert "--parallel" not in plain["agents"]


def test_parallel_option_of_a_candidates_agent_suite():
    assert rs.has_option((ROOT / "tests" / "agents" / "run.py").read_text(encoding="utf-8"), "--parallel")
    assert not rs.has_option('parser.add_argument("--parallel-cases")', "--parallel")
