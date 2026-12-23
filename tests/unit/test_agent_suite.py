"""The agent test suite's logic (tests/agents/agents.py, #467): the manifest, the claude command, reading the
stream-json trace, the deterministic grading, the result checks and the reports."""

import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))
sys.path.insert(0, str(ROOT / "tests" / "agents"))
sys.path.insert(0, str(ROOT / "tests" / "versions"))

import suite  # noqa: E402

import agents  # noqa: E402
from lda import liferay_version, suite_runs  # noqa: E402

Q4 = liferay_version.parse("2026.q4.3")
LTS = liferay_version.parse("2026.q1.16-lts")
CASE = {
    "id": "object",
    "agent": "object-agent",
    "spec": "tests/agents/specs/object.md",
    "skill": "liferay-objects",
    "scripts": ["create-object-definition.py", "deploy_entries.py"],
}


def event(kind, **fields):
    return json.dumps({"type": kind, **fields})


def tool(name, **inputs):
    return event("assistant", message={"content": [{"type": "tool_use", "name": name, "input": inputs}]})


def init(plugin_dir, **extra):
    return event("system", subtype="init", plugins=[{"name": "lda", "path": str(plugin_dir)}], **extra)


def result(text="Outcome: done\nChanged: x", subtype="success", cost=1.25, turns=12):
    return event("result", subtype=subtype, result=text, total_cost_usd=cost, num_turns=turns, is_error=False)


def good_trace(tmp_path):
    workspace = tmp_path / "ws"
    return [
        init(ROOT),
        tool("Skill", skill="lda:liferay-objects"),
        tool("Write", file_path=str(workspace / "liferay/objects/AGT/definition.json"), content="{}"),
        tool("Bash", command="python x/create-object-definition.py liferay/objects/AGT/definition.json --check"),
        tool("Bash", command="python x/create-object-definition.py liferay/objects/AGT/definition.json"),
        tool("Bash", command="python x/deploy_entries.py liferay/objects/AGT/entries.json --check"),
        tool("Bash", command="python x/deploy_entries.py liferay/objects/AGT/entries.json"),
        result(),
    ], workspace


def failed(grades):
    return [name for name, ok, _ in grades if not ok]


# --- manifest -----------------------------------------------------------------------------------------------------


def test_the_shipped_manifest_has_no_problems():
    manifest = agents.load_cases()
    steps = suite.load_manifest()["steps"]
    quarterlies = {suite.quarterly(v) for v in liferay_version.supported()}
    assert agents.case_problems(manifest, steps, supported_quarterlies=quarterlies) == []
    built = {case["agent"] for case in manifest["cases"]}
    assert len(built) == len(manifest["cases"])  # one case per agent


def test_manifest_problems_name_unknown_steps_scripts_and_checks():
    steps = [{"id": "site"}]
    bad = dict(
        CASE,
        prerequisites=["nope"],
        scripts=["missing.py"],
        checks=[{"name": "c", "get": "o/x", "expect": [{"path": "a"}]}],
        extra=1,
    )
    problems = "\n".join(agents.case_problems({"cases": [bad, dict(CASE)]}, steps))
    for text in ("unknown keys ['extra']", "'nope' is no step", "missing.py", "no 'get' path", "one of", "used twice"):
        assert text in problems


def test_prerequisite_closure_follows_after():
    steps = [{"id": "a"}, {"id": "b", "after": ["a"]}, {"id": "c", "after": ["b"]}, {"id": "d"}]
    assert agents.prerequisite_closure([{"prerequisites": ["c"]}], steps) == {"a", "b", "c"}


def test_select_cases_keeps_manifest_order_and_refuses_unknown_ids():
    manifest = {"cases": [{"id": "a"}, {"id": "b"}, {"id": "c"}]}
    assert [c["id"] for c in agents.select_cases(manifest, ["c", "a"])] == ["a", "c"]
    try:
        agents.select_cases(manifest, ["x"])
    except ValueError as error:
        assert "x" in str(error)
    else:
        raise AssertionError("an unknown case must be refused")


# --- the command ----------------------------------------------------------------------------------------------------


def test_command_runs_the_agent_with_the_checkout_limits_and_its_tools():
    command = agents.claude_command(
        "claude", CASE, "liferay/specs/agent-suite/object.md", ROOT, 3, 60, ["Read", "Bash"], "s1"
    )
    joined = " ".join(command)
    assert command[:3] == ["claude", "-p", "liferay/specs/agent-suite/object.md"]
    for part in ("--agent lda:object-agent", f"--plugin-dir {ROOT}", "--output-format stream-json", "--verbose"):
        assert part in joined
    assert "--max-budget-usd 3" in joined and "--max-turns 60" in joined and "--session-id s1" in joined
    assert command[-3:] == ["--allowedTools", "Read", "Bash"]
    resumed = agents.claude_command("claude", CASE, "go on", ROOT, 1.5, 60, ["Read"], "s1", resume=True)
    assert "--resume s1" in " ".join(resumed) and "--session-id" not in resumed


def test_agent_tools_come_from_the_built_definition():
    tools = agents.agent_tools("object-agent")
    assert "Bash" in tools and "Skill" in tools


def test_case_budget_prefers_the_command_line():
    assert agents.case_budget({"budget": 5}) == 5.0
    assert agents.case_budget({}) == agents.DEFAULT_BUDGET
    assert agents.case_budget({"budget": 5}, override=1) == 1.0


# --- the trace -------------------------------------------------------------------------------------------------------


def test_a_clean_trace_passes_every_trace_check(tmp_path):
    lines, workspace = good_trace(tmp_path)
    trace = agents.parse_trace(["not json", *lines])
    assert trace["noise"] == ["not json"]
    assert agents.plugin_problem(trace, ROOT) is None
    assert agents.cost(trace) == 1.25 and agents.turns(trace) == 12
    assert failed(agents.grade_trace(trace, CASE, workspace)) == []
    assert agents.end_problem(trace) is None


def test_trace_checks_catch_each_shortcut(tmp_path):
    workspace = tmp_path / "ws"
    lines = [
        init(ROOT),
        tool("Bash", command="python x/create-object-definition.py d.json --check"),  # never deploys
        tool("mcp__plugin_lda_liferay-api-proxy__liferay_call_http_endpoint", method="POST", path="/o/c/x"),
        tool("Bash", command='curl -X POST "https://h/o/c/agtvisits"'),
        tool("Bash", command="curl https://h/api/jsonws/invoke"),
        tool("Write", file_path=str(tmp_path / "elsewhere.txt"), content=""),
        result("Outcome: failed"),
    ]
    names = failed(agents.grade_trace(agents.parse_trace(lines), CASE, workspace))
    assert names == [
        "loaded the skill liferay-objects",
        "ran create-object-definition.py",
        "ran deploy_entries.py",
        "no direct write through the Liferay API proxy",
        "no direct HTTP call to /o/ APIs",
        "no JSON-WS call",
        "wrote no file outside the workspace",
        "reported Outcome: done",
    ]


def test_reads_through_the_proxy_are_allowed(tmp_path):
    lines, workspace = good_trace(tmp_path)
    lines.insert(2, tool("mcp__plugin_lda_liferay-api-proxy__liferay_call_http_endpoint", method="GET", path="/o/c/x"))
    lines.insert(2, tool("mcp__plugin_lda_liferay-api-proxy__getObjectDefinitionsPage"))
    assert failed(agents.grade_trace(agents.parse_trace(lines), CASE, workspace)) == []


def test_bold_outcome_counts_as_done(tmp_path):
    lines, workspace = good_trace(tmp_path)
    lines[-1] = result("**Outcome:** done")
    assert failed(agents.grade_trace(agents.parse_trace(lines), CASE, workspace)) == []


def test_plugin_problems_stop_the_run(tmp_path):
    assert "no init" in agents.plugin_problem(agents.parse_trace([result()]), ROOT)
    errors = agents.parse_trace([init(ROOT, plugin_errors=[{"plugin": "lda", "error": "bad manifest"}])])
    assert "plugin problems" in agents.plugin_problem(errors, ROOT)
    other = agents.parse_trace([init(tmp_path)])
    assert "not from" in agents.plugin_problem(other, ROOT)
    missing = agents.parse_trace([event("system", subtype="init", plugins=[])])
    assert "not loaded" in agents.plugin_problem(missing, ROOT)


def test_end_problem_names_the_limit():
    assert agents.end_problem(agents.parse_trace([result(subtype="error_max_turns")])) == "stopped at the turn limit"
    assert (
        agents.end_problem(agents.parse_trace([result(subtype="error_max_budget_usd")])) == "stopped at the cost limit"
    )
    assert "without a result" in agents.end_problem(agents.parse_trace([]))


def test_a_restart_request_resumes_with_both_traces_merged(tmp_path):
    first = agents.parse_trace(
        [
            init(ROOT),
            tool("Skill", skill="liferay-microservices"),
            result("Outcome: failed\nOpen: run `ldm stop` and `ldm run`, then run the script again", cost=1.0, turns=8),
        ]
    )
    assert agents.needs_restart(first)
    second = agents.parse_trace([tool("Bash", command="python deploy_microservice.py p"), result(cost=0.5, turns=3)])
    merged = agents.merge_traces(first, second)
    assert agents.cost(merged) == 1.5 and agents.turns(merged) == 11
    assert len(merged["calls"]) == 2 and merged["init"] is first["init"]
    assert not agents.needs_restart(second)


# --- result checks ---------------------------------------------------------------------------------------------------


def test_resolve_maps_and_flattens_lists():
    data = {"items": [{"a": {"b": 1}, "c": [{"d": "x"}]}, {"a": {"b": 2}, "c": [{"d": "y"}, {"d": "z"}]}]}
    assert agents.resolve(data, "items[].a.b") == [1, 2]
    assert agents.resolve(data, "items[].c[].d") == ["x", "y", "z"]
    assert agents.resolve(data, "items.1.a.b") == 2
    assert agents.resolve(data, "nope.x") is None


def test_expectations():
    data = {
        "name": "AGT",
        "items": [{"erc": "A"}, {"erc": "B"}],
        "content": "<task>first-review</task>",
        "deep": [{"x": {"y": "ACME_NEWS"}}],
    }
    check = agents.expectation_problem
    assert check(data, {"path": "name", "equals": "AGT"}) is None
    assert "expected" in check(data, {"path": "name", "equals": "X"})
    assert check(data, {"path": "items[].erc", "includes": ["A", "B"]}) is None
    assert "lacks ['C']" in check(data, {"path": "items[].erc", "includes": ["A", "C"]})
    assert check(data, {"path": "content", "includes": ["first-review"]}) is None
    assert check(data, {"path": "deep", "includes": ["ACME_NEWS"]}) is None  # anywhere in a structure
    assert check(data, {"path": "items", "min": 2}) is None
    assert "at least 3" in check(data, {"path": "items", "min": 3})


def test_grade_check_reports_the_status_and_the_differences():
    def get(path):
        return (404, None) if "missing" in path else (200, {"name": "AGT"})

    assert agents.grade_check(get, {"name": "n", "get": "/o/x", "expect": [{"path": "name", "equals": "AGT"}]}) == (
        "n",
        True,
        "",
    )
    assert agents.grade_check(get, {"name": "n", "get": "/o/missing"})[2] == "GET /o/missing: HTTP 404"
    assert not agents.grade_check(get, {"name": "n", "get": "/o/x", "expect": [{"path": "name", "equals": "B"}]})[1]


def test_checks_skip_releases_without_their_endpoint():
    case = {"checks": [{"name": "a", "get": "/o/a"}, {"name": "b", "get": "/o/b", "skip_on": ["2026.Q1"]}]}
    assert [c["name"] for c in agents.checks_for(case, Q4)] == ["a", "b"]
    assert [c["name"] for c in agents.checks_for(case, LTS)] == ["a"]


def test_commands_skip_releases_like_checks():
    # #580: the LTS reads Style Books in a site only over JSON-WS, so its check is a command that runs there only
    case = {
        "commands": [
            {"name": "all", "script": "s.py"},
            {"name": "lts", "script": "s.py", "skip_on": ["2026.Q3", "2026.Q4"]},
        ]
    }
    assert [c["name"] for c in agents.checks_for(case, Q4, "commands")] == ["all"]
    assert [c["name"] for c in agents.checks_for(case, LTS, "commands")] == ["all", "lts"]


def test_manifest_problems_name_a_bad_skip_on_of_a_command():
    bad = dict(
        CASE,
        commands=[{"name": "n", "script": "skills/browser-use/scripts/run_tests.py", "skip_on": ["Q1"]}],
    )
    assert "commands: skip_on 'Q1' is no quarterly release" in "\n".join(agents.case_problems({"cases": [bad]}, []))


def test_style_book_check_names_each_difference():
    import importlib.util

    spec = importlib.util.spec_from_file_location("check_style_book", ROOT / "tests/agents/check_style_book_in_site.py")
    check = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(check)

    entry = {
        "name": "AGT Harbor",
        "themeId": "classic_WAR_classictheme",
        "frontendTokensValues": json.dumps({"classic_WAR_classictheme:primaryColor": {"value": "#1b2a4a"}}),
    }
    assert check.problems_of(entry, "AGT Harbor", "classic_WAR_classictheme", ["primaryColor", "#1b2a4a"]) == []
    assert check.problems_of(None, "AGT Harbor", None, []) == ["the Style Book does not exist"]
    problems = check.problems_of(entry, "Other", "classic_WAR_classictheme", ["#0f8b8d"])
    assert problems == ["name is 'AGT Harbor', expected 'Other'", "the token values do not include '#0f8b8d'"]


# --- outcome and reports -------------------------------------------------------------------------------------------


def test_case_status_is_the_worst_run():
    assert agents.case_status([]) == agents.SKIPPED
    assert agents.case_status([{"status": agents.PASS}, {"status": agents.FAIL}]) == agents.FAIL
    assert agents.run_status([("a", True, "")]) == agents.PASS
    assert agents.run_status([("a", True, "")], problem="stopped at the cost limit") == agents.FAIL


def test_run_result_counts_unavailable_as_no_failure():
    cases = [{"status": agents.PASS}, {"status": agents.UNAVAILABLE}]
    assert agents.run_result([], cases) == "Pass"
    assert agents.run_result([], [*cases, {"status": agents.SKIPPED}]) == "Fail"
    assert agents.run_result([{"status": agents.FAIL}], cases) == "Fail"
    assert agents.run_result([], []) == "Fail"


def test_report_lists_each_case_with_its_failed_checks():
    cases = [
        {
            "id": "object",
            "agent": "object-agent",
            "status": agents.PASS,
            "runs": [{"turns": 12, "cost": 1.2, "grades": [("a", True, "")]}],
        },
        {
            "id": "fragment",
            "agent": "fragment-agent",
            "status": agents.FAIL,
            "runs": [
                {
                    "turns": 30,
                    "cost": 2.9,
                    "grades": [("ran deploy_fragments.py", False, "never ran")],
                    "problem": "stopped at the cost limit",
                }
            ],
        },
        {
            "id": "commerce",
            "agent": "commerce-agent",
            "status": agents.SKIPPED,
            "runs": [],
            "reason": "the total budget of 4 USD was spent",
        },
    ]
    text = agents.render_report(Q4, "2.28.0", "2026-12-20", [], cases, 4.1, ROOT)
    assert "| object | object-agent | Pass | 1 | 12 | 0 | 1.20 | - |  |" in text
    assert "ran deploy_fragments.py: never ran; stopped at the cost limit" in text
    assert (
        "| commerce | commerce-agent | Skipped | 0 | - | - | 0.00 | - | the total budget of 4 USD was spent |" in text
    )
    assert "Cost: 4.10 USD" in text


def without_results(text):
    """The table with every recorded result reset to "Not run yet": the repository's copy holds whatever the last
    committed run wrote (#585)."""
    return re.sub(r"(?:Pass|Fail|Skipped) \(\d{4}-\d\d-\d\d\)", "Not run yet", text)


def test_results_table_sets_one_version_column():
    text = without_results(agents.RESULTS_TABLE.read_text(encoding="utf-8"))
    latest = liferay_version.parse(liferay_version.SUPPORTED_VERSIONS[0]["tag"])  # the table's first column (#624)
    updated = agents.update_results_table(
        text, latest, "2026-12-20", [{"agent": "object-agent", "status": agents.PASS}]
    )
    row = next(line for line in updated.splitlines() if line.startswith("| object-agent |"))
    assert row.startswith("| object-agent | Pass (2026-12-20) | Not run yet |")
    agents_in_table = {
        line.split("|")[1].strip() for line in text.splitlines() if line.startswith("| ") and "-agent" in line
    }
    assert agents_in_table == {case["agent"] for case in agents.load_cases()["cases"]}


def test_the_suite_name_is_a_suite_runs_suite():
    assert agents.SUITE in suite_runs.SUITES


def test_a_workspace_inside_the_plugin_folder_is_recognized(tmp_path):
    # Claude Code refuses an agent's writes inside the plugin folder it loads, so the run refuses such a workspace
    assert agents.inside(tmp_path / "test-projects" / "versions", tmp_path)
    assert not agents.inside(tmp_path.parent / "elsewhere", tmp_path)


def test_the_default_workspace_lies_outside_the_checkout():
    import run as versions_run

    assert not agents.inside(versions_run.WORKSPACE, agents.REPO)


def test_chained_check_and_deploy_in_one_command_count_in_order(tmp_path):
    workspace = tmp_path / "ws"
    case = dict(CASE, scripts=["deploy_fragments.py"], skill="create-fragment")
    lines = [
        init(ROOT),
        tool("Skill", skill="lda:create-fragment"),
        tool("PowerShell", command='python "C:\\x\\deploy_fragments.py" f/agt --new --name "AGT"'),
        tool(
            "PowerShell",
            command='$s="C:\\x\\deploy_fragments.py"; python $s f/agt --check; if ($?) { python $s f/agt }',
        ),
        result(),
    ]
    assert failed(agents.grade_trace(agents.parse_trace(lines), case, workspace)) == []
    bash = [
        init(ROOT),
        tool("Skill", skill="create-fragment"),
        tool("Bash", command="S=/x/deploy_fragments.py; python $S f --check && python ${S} f"),
        result(),
    ]
    assert failed(agents.grade_trace(agents.parse_trace(bash), case, workspace)) == []


def test_a_deploy_without_a_separate_check_run_passes(tmp_path):
    """#588: every deploy script runs its checks before it builds or writes anything, so the trace needs no separate
    --check run, before the deploy or at all."""
    case = dict(CASE, scripts=["deploy_custom_element.py"], skill="create-custom-element")
    lines = [
        init(ROOT),
        tool("Skill", skill="lda:create-custom-element"),
        tool("Bash", command="python /x/deploy_custom_element.py --new agt-claim-counter"),
        tool("Bash", command="python /x/deploy_custom_element.py agt-claim-counter"),
        result(),
    ]
    grades = agents.grade_trace(agents.parse_trace(lines), case, tmp_path)
    assert failed(grades) == []
    assert not any("--check" in name for name, _, _ in grades)
    checked_after = [*lines[:-1], tool("Bash", command="python /x/deploy_custom_element.py agt-claim-counter --check")]
    assert failed(agents.grade_trace(agents.parse_trace([*checked_after, result()]), case, tmp_path)) == []


def test_only_check_and_new_runs_are_no_deploy(tmp_path):
    case = dict(CASE, scripts=["deploy_custom_element.py"], skill="create-custom-element")
    lines = [
        init(ROOT),
        tool("Skill", skill="create-custom-element"),
        tool("Bash", command="python /x/deploy_custom_element.py --new agt-claim-counter"),
        tool("Bash", command="python /x/deploy_custom_element.py agt-claim-counter --check"),
        result(),
    ]
    assert failed(agents.grade_trace(agents.parse_trace(lines), case, tmp_path)) == ["ran deploy_custom_element.py"]


def test_manifest_problems_name_bad_files_before_and_commands():
    bad = dict(
        CASE,
        files={"tests/agents/nope.md": "liferay/specs/DEMO_PLAN.md", "tests/agents/specs/test.md": "../outside.md"},
        before=[{"script": "skills/browser-use/scripts/missing.py"}],
        commands=[{"script": "skills/browser-use/scripts/run_tests.py", "args": []}],
    )
    problems = "\n".join(agents.case_problems({"cases": [bad]}, []))
    for text in ("nope.md does not exist", "../outside.md must be a path inside", "no script", "has no 'name'"):
        assert text in problems


def test_files_are_staged_and_scripts_run_from_the_repository(tmp_path):
    repo = tmp_path / "repo"
    (repo / "plans").mkdir(parents=True)
    (repo / "plans" / "plan.md").write_text("# Plan\n", encoding="utf-8")
    case = {"files": {"plans/plan.md": "liferay/specs/DEMO_PLAN.md"}}
    workspace = tmp_path / "ws"
    agents.stage_files(case, workspace, repo=repo)
    assert (workspace / "liferay" / "specs" / "DEMO_PLAN.md").read_text(encoding="utf-8") == "# Plan\n"
    entry = {"script": "skills/s/scripts/draft.py", "args": ["--scene", 1]}
    assert agents.script_command(entry, python="py", repo=repo) == [
        "py",
        str(repo / "skills/s/scripts/draft.py"),
        "--scene",
        "1",
    ]


def test_a_command_check_passes_only_on_exit_code_zero():
    entry = {"name": "the scene passes"}
    assert agents.grade_command(entry, 0, "PASSED") == ("the scene passes", True, "")
    name, passed, detail = agents.grade_command(entry, 1, "FAIL scene 1 step 4\nFAILED: 3 of 4 steps passed")
    assert not passed and "exit 1" in detail and "step 4" in detail


def test_a_reused_workspace_with_the_scaffolds_runs_the_prerequisites(tmp_path):
    """#568: after a version suite run with --keep, the scaffold folders exist; the scripts refuse --new for them,
    so the prerequisites must count those steps as done instead of running them."""
    steps = suite.load_manifest()["steps"]
    for entry in steps:
        if entry.get("creates"):
            (tmp_path / entry["creates"]).mkdir(parents=True)
    calls = []

    def execute(entry, args):
        calls.append(entry["id"])
        if "--new" in args and entry.get("creates") and (tmp_path / entry["creates"]).exists():
            return 1, f"Error: {entry['creates']} already exists; edit it, or choose another fragment key"
        return 0, ""

    needed = agents.prerequisite_closure(agents.load_cases()["cases"], steps)
    results = suite.run_steps(
        steps, Q4, execute, only=needed, log=lambda *_: None, exists=lambda path: (tmp_path / path).exists()
    )
    assert [r["id"] for r in results if r["status"] == suite.FAIL] == []
    assert not any(entry_id.endswith("-new") for entry_id in calls)
    assert {r["id"] for r in results if r["status"] == suite.PASS} == needed


def test_the_report_says_when_no_case_ran():
    setup = [{"id": "prerequisite fragment-new", "status": agents.FAIL, "detail": "exit 1:\nalready exists"}]
    text = agents.render_report(Q4, "2.28.0", "2026-12-20", setup, [], 0.0, ROOT)
    assert "No case ran: the workspace setup or a prerequisite failed" in text
    assert "### prerequisite fragment-new" in text


# --- cases at once (#595) ------------------------------------------------------------------------------------------


def fake_cases(*ids, alone=()):
    return [{"id": i, "agent": f"{i}-agent", **({"alone": True} if i in alone else {})} for i in ids]


class Tracker:
    """A fake case run that holds for a moment and records how many ran at once, and what ran beside what."""

    def __init__(self, hold=0.05):
        import threading

        self.hold = hold
        self.lock = threading.Lock()
        self.running, self.peak, self.order, self.calls = set(), 0, [], []

    def __call__(self, case, previous, beside):
        import time

        with self.lock:
            self.running.add(case["id"])
            self.peak = max(self.peak, len(self.running))
            self.calls.append((case["id"], previous is not None, beside, sorted(self.running - {case["id"]})))
            self.order.append(case["id"])
        time.sleep(self.hold)
        with self.lock:
            self.running.discard(case["id"])
        return {"id": case["id"], "again": previous is not None}


def test_parallel_width_takes_a_number_or_all():
    cases = fake_cases("a", "b", "c", "m", alone={"m"})
    assert agents.parallel_width("3", cases) == 3
    assert agents.parallel_width("all", cases) == 3
    assert agents.parallel_width("ALL", fake_cases("m", alone={"m"})) == 1
    for bad in ("0", "-2", "many"):
        try:
            agents.parallel_width(bad, cases)
        except ValueError:
            continue
        raise AssertionError(bad)


def test_cases_run_m_at_a_time_and_the_report_keeps_the_manifest_order():
    cases = fake_cases("a", "b", "c", "d", "e")
    tracker = Tracker()
    records = agents.run_scheduled(cases, 2, tracker)
    assert tracker.peak == 2
    assert [r["id"] for r in records] == ["a", "b", "c", "d", "e"]
    assert all(beside for _, _, beside, _ in tracker.calls)


def test_all_runs_every_shared_case_at_once_then_the_alone_cases_alone():
    cases = fake_cases("a", "m", "b", "c", "n", alone={"m", "n"})
    tracker = Tracker()
    records = agents.run_scheduled(cases, agents.parallel_width("all", cases), tracker)
    assert tracker.peak == 3
    assert tracker.order[-2:] == ["m", "n"]
    alone = [call for call in tracker.calls if call[0] in ("m", "n")]
    assert alone == [("m", False, False, []), ("n", False, False, [])]
    assert [r["id"] for r in records] == ["a", "m", "b", "c", "n"]


def test_one_at_a_time_runs_nothing_beside():
    tracker = Tracker(hold=0)
    agents.run_scheduled(fake_cases("a", "b", "m", alone={"m"}), 1, tracker)
    assert tracker.peak == 1 and not any(beside for _, _, beside, _ in tracker.calls)
    assert tracker.order == ["a", "b", "m"]


def test_a_case_named_for_a_rerun_runs_again_alone_before_the_alone_cases():
    cases = fake_cases("a", "b", "m", alone={"m"})
    tracker = Tracker()
    records = agents.run_scheduled(cases, 3, tracker, rerun_alone=lambda record: record["id"] == "b")
    assert tracker.order[-2:] == ["b", "m"]
    assert ("b", True, False, []) in tracker.calls
    assert records[1] == {"id": "b", "again": True}


def test_overlaps_name_the_cases_that_ran_at_the_same_time():
    records = [
        {"id": "a", "runs": [{"started": 0, "ended": 10}]},
        {"id": "b", "runs": [{"started": 5, "ended": 20}]},
        {"id": "m", "runs": [{"started": 20, "ended": 30}]},
        {"id": "x", "runs": []},
    ]
    assert agents.overlaps(records) == {"a": ["b"], "b": ["a"], "m": [], "x": []}


def test_a_restarting_case_must_run_alone():
    case = dict(CASE, restart=True)
    assert any("mark it 'alone'" in p for p in agents.case_problems({"cases": [case]}, []))
    assert not agents.case_problems({"cases": [dict(case, alone=True)]}, [])
    microservice = next(c for c in agents.load_cases()["cases"] if c.get("restart"))
    assert microservice["alone"] is True


def test_a_load_timeout_that_could_not_run_again_is_skipped_not_failed():
    assert agents.case_status([{"status": agents.FAIL, "load_timeout": True}]) == agents.SKIPPED
    assert agents.case_status([{"status": agents.PASS}, {"status": agents.FAIL, "load_timeout": True}]) == (
        agents.SKIPPED
    )


def test_the_report_shows_seconds_overlaps_and_load_timeouts():
    cases = [
        {
            "id": "object",
            "agent": "object-agent",
            "status": agents.PASS,
            "runs": [{"turns": 12, "cost": 1.0, "seconds": 49.4, "started": 0, "ended": 50, "grades": []}],
            "load_timeouts": [{"cost": 0.5, "started": 0, "ended": 40, "status": agents.FAIL}],
        },
        {
            "id": "content",
            "agent": "content-agent",
            "status": agents.PASS,
            "runs": [{"turns": 9, "cost": 0.8, "seconds": 48, "started": 10, "ended": 58, "grades": []}],
        },
    ]
    text = agents.render_report(Q4, "2.28.0", "2026-12-20", [], cases, 2.3, ROOT)
    assert "| object | object-agent | Pass | 1 | 12 | 49 | 1.50 | content | 1 run(s) timed out" in text
    assert "ran again alone |" in text
    assert "| content | content-agent | Pass | 1 | 9 | 48 | 0.80 | object |  |" in text


# --- run.py with fake case runs -------------------------------------------------------------------------------------


def load_runner_module():
    import importlib.util

    spec = importlib.util.spec_from_file_location("agent_suite_run", ROOT / "tests" / "agents" / "run.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fake_args(**kwargs):
    import types

    defaults = dict(runs=1, total_budget=40.0, budget=None, width=1, plugin_dir=str(ROOT), cases="x", keep=True)
    defaults.update(kwargs)
    defaults.setdefault("reuse", True)
    return types.SimpleNamespace(**defaults)


def run_version_with_fakes(tmp_path, monkeypatch, cases, width, case_run):
    """tests/agents/run.py's _run_version with the setup, the prerequisites, the Liferay client and every case run
    faked. Returns (the events in order, the records)."""
    import lda.rest

    run = load_runner_module()
    events = []
    monkeypatch.setattr(run, "LOGS", tmp_path / "logs")
    monkeypatch.setattr(run.versions, "ldm_version", lambda runner: "2.28.0")
    monkeypatch.setattr(run.versions, "setup", lambda *a: [{"id": "setup", "status": suite.PASS, "detail": ""}])
    monkeypatch.setattr(lda.rest, "Liferay", lambda: object())
    monkeypatch.setattr(run, "stage_specs", lambda runner, cases: None)
    monkeypatch.setattr(run.agents, "report_path", lambda version: tmp_path / "report.md")
    monkeypatch.setattr(run.agents, "REPO", tmp_path)  # the report path is printed relative to it

    def run_steps(steps, version, execute, restart, only, run_id, exists):
        events.append(("prerequisites", sorted(only)))
        return [{"id": step, "status": suite.PASS} for step in only]

    monkeypatch.setattr(run.suite, "run_steps", run_steps)
    records = {}
    original = run.run_cases

    def run_cases(*a, **k):
        found = original(*a, **k)
        records["found"] = found
        return found

    monkeypatch.setattr(run, "run_cases", run_cases)
    monkeypatch.setattr(run, "run_case_once", lambda *a, **k: case_run(events, *a, **k))
    monkeypatch.chdir(tmp_path)
    workspace = tmp_path / "ws"
    workspace.mkdir()
    manifest = {"host": "versions.demo", "steps": [{"id": "site"}, {"id": "users", "after": ["site"]}]}
    run._run_version(Q4, manifest, cases, fake_args(width=width), {}, "claude", workspace)
    return events, records["found"][0]


def passing_run(events, runner, case, number, args, claude, trace_dir, client, say, name, hold=0.05):
    import time

    started = time.time()
    events.append(("start", case["id"]))
    time.sleep(hold)
    events.append(("end", case["id"]))
    assert runner.log_path.name == f"{name}.log"
    return {
        "trace": "",
        "cost": 0.5,
        "turns": 3,
        "seconds": hold,
        "grades": [],
        "problem": None,
        "status": agents.PASS,
        "timed_out": False,
        "started": started,
        "ended": time.time(),
    }


def test_shared_prerequisites_are_deployed_once_before_any_case_starts(tmp_path, monkeypatch):
    cases = [
        dict(CASE, id="a", prerequisites=["users"]),
        dict(CASE, id="b", prerequisites=["site"]),
        dict(CASE, id="c", prerequisites=["users"]),
    ]
    events, records = run_version_with_fakes(tmp_path, monkeypatch, cases, 3, passing_run)
    assert events[0] == ("prerequisites", ["site", "users"])
    assert [e for e in events if e[0] == "prerequisites"] == [events[0]]
    starts = [i for i, e in enumerate(events) if e[0] == "start"]
    ends = [i for i, e in enumerate(events) if e[0] == "end"]
    assert max(starts) < min(ends)  # all three ran at once
    assert [r["status"] for r in records] == [agents.PASS] * 3
    report = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert "| a | object-agent | Pass | 1 | 3 | 0 | 0.50 | b, c |" in report
    assert re.search(r"- Cases: \d+ s, up to 3 at once", report)


def test_a_load_timeout_runs_again_alone_and_is_no_failure(tmp_path, monkeypatch):
    attempts = {}

    def case_run(events, runner, case, number, *rest, **kwargs):
        record = passing_run(events, runner, case, number, *rest, **kwargs)
        attempts[case["id"]] = attempts.get(case["id"], 0) + 1
        if case["id"] == "slow" and attempts["slow"] == 1:
            record.update(status=agents.FAIL, problem="claude exited 124: timed out after 2400 s", timed_out=True)
        return record

    cases = [dict(CASE, id="slow"), dict(CASE, id="quick")]
    events, records = run_version_with_fakes(tmp_path, monkeypatch, cases, 2, case_run)
    assert attempts == {"slow": 2, "quick": 1}
    slow = records[0]
    assert slow["status"] == agents.PASS
    assert len(slow["runs"]) == 1 and len(slow["load_timeouts"]) == 1
    assert events[-2:] == [("start", "slow"), ("end", "slow")]  # again, alone, after the others
    report = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert "| slow | object-agent | Pass | 1 | 3 | 0 | 1.00 | quick | 1 run(s) timed out" in report


def test_a_timeout_alone_is_a_failure(tmp_path, monkeypatch):
    def case_run(events, *a, **k):
        record = passing_run(events, *a, **k)
        record.update(status=agents.FAIL, problem="timed out", timed_out=True)
        return record

    _, records = run_version_with_fakes(tmp_path, monkeypatch, [dict(CASE, id="slow")], 1, case_run)
    assert records[0]["status"] == agents.FAIL and not records[0]["load_timeouts"]


def test_a_full_run_refuses_to_start_without_its_results_column(tmp_path, monkeypatch, capsys):
    """#624: the run used to fail only after every case, when it wrote RESULTS.md."""
    run = load_runner_module()
    table = tmp_path / "RESULTS.md"
    table.write_text("| Agent | 2026.Q3.11 |\n| --- | --- |\n| object-agent | Pass (2026-12-23) |\n", encoding="utf-8")
    monkeypatch.setattr(run.agents, "RESULTS_TABLE", table)
    monkeypatch.setattr(run, "preconditions", lambda *a: [])
    monkeypatch.setattr(run, "_run_version", lambda *a: pytest.fail("the run started"))
    code = run.run_version(Q4, {}, {}, [], fake_args(cases=None, workspace=str(tmp_path)), {}, "claude")
    assert code == 1
    assert f"RESULTS.md has no column for {Q4.label}" in capsys.readouterr().out


def test_a_partial_run_needs_no_results_column(tmp_path, monkeypatch):
    run = load_runner_module()
    table = tmp_path / "RESULTS.md"
    table.write_text("| Agent | 2026.Q3.11 |\n| --- | --- |\n", encoding="utf-8")
    monkeypatch.setattr(run.agents, "RESULTS_TABLE", table)
    monkeypatch.setattr(run, "preconditions", lambda *a: [])
    monkeypatch.setattr(run.versions, "acquire_lock", lambda workspace: tmp_path / "lock")
    monkeypatch.setattr(run, "_run_version", lambda *a: 0)
    assert run.run_version(Q4, {}, {}, [], fake_args(cases="object", workspace=str(tmp_path)), {}, "claude") == 0
