# Agent test suite

Runs each LDA build agent headless against a live Liferay and grades what it built ([#467](https://github.com/lr-timbraun/liferay-demo-agents/issues/467)). The version test suite ([tests/versions/README.md](../versions/README.md)) checks the scripts; this suite checks the agents that run them from a spec, the way the orchestrator delegates. It runs on the maintainer's machine, not in CI: it needs everything the version suite needs, plus Claude Code, and it costs money.

```bash
python tests/agents/run.py --version 2026.Q4.3 --claude <path to claude>          # every case on one version
python tests/agents/run.py --version all --claude <path to claude>                # every supported version
python tests/agents/run.py --version 2026.Q4.3 --cases object,fragment --claude <path>
python tests/agents/run.py --version 2026.Q4.3 --parallel all --claude <path>      # the cases at once (below)
python tests/agents/run.py --list                                                 # cases, agents, limits, hosts
```

`--claude` is the Claude Code executable; leave it out when `claude` is on PATH.

Before a release, `python tests/release_suites.py vX.Y.Z-rc.N` runs this suite and the version suite on the release candidate, version by version in a shared workspace (CONTRIBUTING.md, *Release candidates*). `--host <name>` and `--workspace <dir>` work as in the version suite; `--parallel-cases M|all` passes `--parallel` to this suite.

One-time setup: the version suite's (CONTRIBUTING.md, "Version test suite"), and a hosts entry (`127.0.0.1`) for each microservice subdomain `--list` names (`agtclaimtriage.versions.demo`).

## What a run does

1. **Workspace:** the version suite's setup in `~/lda-test-workspaces/versions/` (`ldm init`, `blade init`, the scaffold, `ldm run`, the agent admin, the preflight), or, with `--reuse`, the workspace a `tests/versions/run.py --keep` run left behind. The two suites share the workspace and its lock, so they never run at once. The workspace must lie outside the checkout under test: Claude Code refuses an agent's writes inside the plugin folder it loads (`--plugin-dir`) as edits of a sensitive file, and the run refuses to start there.
2. **Prerequisites:** the version suite's steps (`tests/versions/suite.json`) the selected cases name in `prerequisites`, with every step they depend on, deployed by script. Each case therefore starts from a known workspace, and only the agent under test does work. In a reused workspace, a scaffold step (`--new`) whose folder exists already counts as done instead of running ([#568](https://github.com/lr-timbraun/liferay-demo-agents/issues/568)). Every case builds new items (ERCs and names start with `AGT_` or `agt-`), so its result can only come from the agent.
3. **Cases** (`cases.json`), `--parallel` at a time (see *Cases at once* below). For each case the spec (`specs/<case>.md`) is copied to `liferay/specs/agent-suite/<case>.md`. Before each run, the case's `files` are copied into the workspace and its `before` scripts run there (the test agent's case stages a storyboard, `storyboards/test.md`, as `liferay/specs/DEMO_PLAN.md` and drafts its scene fresh with `draft_tests.py`). Then the agent runs from the workspace:

   ```
   claude -p liferay/specs/agent-suite/<case>.md --agent lda:<agent> --plugin-dir <checkout>
          --output-format stream-json --verbose --max-budget-usd <budget> --max-turns <turns>
          --session-id <uuid> --allowedTools <the agent's tools>
   ```

   The prompt is only the spec path, as the orchestrator delegates. The session runs as the sub-agent, which sees no `CLAUDE.md`, as a real sub-agent doesn't. When a case allows it (`"restart": true`) and the agent ends by asking for `ldm stop` and `ldm run` (a microservice's first deployment), the runner restarts Liferay and resumes the session.
4. **Grading,** deterministic:
   - **Result:** the case's `checks` read the items back through the API (`get`) and compare fields (`equals`, `includes`, `min`; a path like `items[].name` maps over a list; `includes` on an object searches its JSON). A check with `skip_on` (a quarterly such as `2026.Q1`) is left out where its endpoint does not exist. For an agent that builds nothing in Liferay, the case's `commands` run a script on what it wrote and pass on exit code 0: the test agent's completed scene must run with `run_tests.py` without `--draft`, which refuses a file with todos. A command can carry `skip_on` too, for a result that a release lets a script read but not a `get` (Style Books in a site on 2026.Q1, read over JSON-WS by `check_style_book_in_site.py`).
   - **Trace:**
     - the agent loaded its skill;
     - it ran each of the case's scripts without `--check` (a deploy). A separate `--check` run before it is optional: every deploy script runs the same checks before it builds or writes anything and deploys nothing that fails them (#588);
     - it made no write call through the Liferay API proxy, no `curl`-style call to `/o/` and no JSON-WS call;
     - it wrote no file outside the workspace;
     - its report says `Outcome: done`.
   - **Pages:** each page a case lists opens with `skills/browser-use/scripts/check_page.py` as the given user.

   A run whose init event reports plugin errors, or that loaded LDA from somewhere other than `--plugin-dir`, stops the suite: nothing it graded would be the checkout under test.
5. **Limits:**
   - Each case run has a cost limit: the case's `budget`, 3 USD by default, or `--budget`. It also has a turn limit (`max_turns`) and a timeout.
   - `--total-budget` (40 USD by default) ends a version's run. The remaining cases are reported as skipped.
   - `--runs N` repeats each case, for agents that look flaky; a case fails when any run fails.
6. **Teardown:** `ldm down --delete`, unless `--keep` or `--reuse`.
7. **Results:**
   - `results/<tag>.md` lists pass, fail, skipped or not available per case, with turns, cost and the failed checks.
   - A run of every case, with the cases' own budgets, also does two things:
     - It sets the version's column in `RESULTS.md`, per agent.
     - It records the version's "Agents" row in `COMPATIBILITY.md`, Suite runs: the date, the LDA version and commit, and Pass when no case failed. The release gate ([#189](https://github.com/lr-timbraun/liferay-demo-agents/issues/189)) reads that row.
   - A run whose setup or prerequisites fail runs no case: it records Fail in `COMPATIBILITY.md` and leaves the agents' cells in `RESULTS.md` as they were; the report says that no case ran and lists the setup failures.
   - Like the version suite, a full run refuses to start while files other than its outputs have uncommitted changes.
   - The report has the seconds of each case run, and the cases it ran beside, so a slow or timed-out case can be traced to the load.
   - Traces go to `test-projects/agent-suite-logs/<tag>/<case>-<run>.jsonl`, the output of each case run's commands beside it in `<case>-<run>.log`, and the setup's and prerequisites' output to `test-projects/agent-suite-logs/<tag>.log`.

## Cases at once

`--parallel M` runs up to M cases at once; `--parallel all` runs every case at once that may run beside others ([#595](https://github.com/lr-timbraun/liferay-demo-agents/issues/595)).

- **Alone:** a case that changes the whole instance has `"alone": true` in `cases.json`: it runs after the others, one at a time, with nothing beside it. The microservice case is one: it restarts Liferay (`"restart": true`, which requires `"alone"`).
- **Prerequisites** are deployed once, before the first case starts, as before. A case's `files` and `before` scripts write only that case's paths, so they run with the case.
- **Output:** each case run writes its own trace and log; its console lines come as one block when it ends; the report keeps the order of `cases.json`.
- **Timeouts under load:** a case run that hits its timeout while other cases run beside it may have waited on the load, not failed: it runs once more, alone, after the others, and only that run counts (the report says so; its cost counts too). A case that times out alone fails. A retry costs less than timeouts scaled with M would: the timeouts (40 to 60 min) are far above a case's 20 s to 4 min, so a timeout under load is rare, and a scaled one would only make a stuck case wait longer.
- **Budget:** `--total-budget` is checked as each case starts; the cases already running finish. Each case keeps its own cost limit.

**Default: 10 at once.** The cases are short and of very different length: in seven runs one at a time (v1.0.0-rc.5 and rc.6, all three versions), the agent sessions took 23 s (administration) to 66 s (commerce) as medians, 211 s for the microservice case; the ten cases that may run beside others add up to about 7 min. Run all at once on 2026.Q4.3 ([#595](https://github.com/lr-timbraun/liferay-demo-agents/issues/595)), they took 92 s together, the same results and the same cost: each case took 0 to 60 % longer than alone (commerce 92 s), so the case phase lasts about as long as its longest case. Any M below the number of cases only adds waiting (M = 5: about a minute more per version), and Liferay had no trouble with ten agents at once. So the default runs every current case that may run beside others at once; it is a number, not `all`, so that cases added later queue instead of raising the load unseen. Lower it (`--parallel 3`) on a machine short of memory: each agent session is a Claude Code process of its own, and `tests/release_suites.py --parallel 2` doubles them.

## Which run a change needs

| When | Run |
| --- | --- |
| Before every release | every case on every supported version (`--version all`), next to the version suite |
| A change to an agent (`agents-src/`), a skill's `SKILL.md` or references, or a profile | that agent's case on the newest supported quarterly (`--version <newest> --cases <case>`) |
| The version suite finds a version difference in a skill | that skill's agent on the affected version |

Cost: the cases' budgets add up to 37 USD per version; a passing run of all eleven usually costs about 7 USD. A run of every case takes about 10 min per version in a kept workspace: about 5 min for the setup and the prerequisites, 1.5 min for the cases that run at once and 3.5 min for the microservice case; a new workspace adds about 12 min (the version suite's setup).

## Adding a case

Add an entry to `cases.json` and its spec to `specs/`:
- `id`, `agent`, `spec`;
- `skill` and `scripts`: the trace must show the skill loaded and each script run without `--check` (runs with `--new` don't count);
- `prerequisites` (step ids of `tests/versions/suite.json`), `outputs`, `checks`, `pages`;
- optionally `budget`, `max_turns`, `timeout`, `restart`, `subdomains` (hosts entries a microservice needs) and `unavailable` (`{"2026.Q1": "<reason>"}`);
- for an agent whose result is files, not items in Liferay: `files` (`{"<repository path>": "<workspace path>"}`, copied before each run), `before` and `commands` (`[{"script": "<repository path>", "args": [...]}]`, run in the workspace before the agent and after it; a command also has a `name` and passes on exit code 0).

Write the spec from the spec-creation skill's template and guide for its type, self-contained, with new `AGT_` identifiers. `tests/unit/test_agent_suite.py` checks the manifest.
