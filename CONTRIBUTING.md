# Contributing to LDA

> LDA is **not** an official Liferay product and is **not supported by Liferay**. It is a community project maintained by [@lr-timbraun](https://github.com/lr-timbraun) and its contributors. Please don't contact Liferay Support about LDA; use this repository's issues.

Thank you for helping improve the Liferay Demo Agents (LDA). This guide is the standard for every change to this repository, whether a person or an AI assistant writes it. It keeps changes small, traceable and verified against a real Liferay instance.

Everyone taking part follows the [Code of Conduct](CODE_OF_CONDUCT.md).

Some steps below depend on repository tooling that is still being set up. Those steps link the issue that sets them up; until it is closed, follow the step by hand.

## Contents

1. [Ways to contribute](#ways-to-contribute)
2. [Issues and the Roadmap](#issues-and-the-roadmap)
3. [Development setup](#development-setup)
4. [Branches](#branches)
5. [Commits](#commits)
6. [Pull requests and review](#pull-requests-and-review)
7. [Quality gates](#quality-gates)
8. [Engineering rules](#engineering-rules)
9. [Documentation](#documentation)
10. [Versions, changelog and releases](#versions-changelog-and-releases)
11. [AI-assisted contributions](#ai-assisted-contributions)
12. [Security](#security)
13. [License](#license)

## Ways to contribute

- **Report a bug:** something LDA built was wrong, a script failed, or an agent did something its skill forbids. Search the [issues](https://github.com/lr-timbraun/liferay-demo-agents/issues) first.
- **Send feedback from a demo build:** run `/lda:feedback` in your demo workspace. It turns the feedback files the agents wrote into a report you can attach to an issue.
- **Suggest an improvement:** a new skill, a new spec type, a missing setting, a better default.
- **Fix or build something:** pick an open issue from the [LDA Roadmap](https://github.com/users/lr-timbraun/projects/2) and say in the issue that you are working on it.

## Issues and the Roadmap

**Every change starts with an issue.** No code, docs or configuration change is merged without one. The issue explains why the change exists, and the changelog and the Roadmap are built from issues. The one exception is Dependabot's dependency update pull requests: they need no issue and no changelog line of their own (the maintainer reviews and tests them like any other change, and the release notes mention notable updates).

The [LDA Roadmap](https://github.com/users/lr-timbraun/projects/2) is the master list of open work. Every issue is in it, with these fields:

| Field | Values | Meaning |
| --- | --- | --- |
| Status | Todo, In Progress, Blocked, Done, Duplicate, Won't Fix, Invalid | Where the work stands. Blocked needs a comment saying on what. |
| Target version | v1.0.0, v1.1.0, v1.x | The release the work is planned for; v1.x is a later release not yet planned. Version names start with a v, like the release tags, also in milestone names ("v1.1.0: Site copy"). |
| Priority | P0 critical, P1 high, P2 medium, P3 low | P0 blocks demos or the release and is done first. |
| Area | Orchestrator, a skill folder name, site-copy-agent, All skills, Repository / CI, Upstream: LDM, Upstream: Liferay, New skill: … | The part of the code the change lands in. |

Issues are also grouped into milestones. **A milestone belongs to exactly one release, and its title starts with that version:** a feature's milestone `v1.N.0: <feature>` is released once its last issue is merged; fixes go into a patch release's milestone, such as `v1.0.1: Post-release fixes` ([Versions, changelog and releases](#versions-changelog-and-releases)). One milestone belongs to no release: *Upstream: waiting for a fix* parks the issues that only wait for an LDM or Liferay fix (Engineering rules, upstream bugs), so that a release milestone holds only work that can be done now. New issues start from one of three forms (bug report, feature or improvement, task) and land in the Roadmap automatically; the maintainer then sets the milestone and the fields.

Labels give the type: `bug`, `enhancement`, `documentation` or `chore` (the forms set it), plus `duplicate`, `wontfix` and `invalid` for issues closed as not planned.

### A good issue

An issue must make sense to someone who has only the issue and the repository:

- **Problem** (or **Background**): what happened or what is missing, and why it matters. Spell out the facts; don't refer to private notes, chat logs or feedback codes.
- **What to do:** the steps or rules, as concrete as you know them. Mark open questions as such.
- **Done when:** one to three checks that prove the issue is finished.

One issue covers one part of the code (one Area). If it touches several, split it.

The repository is public. Never put customer or prospect names, private host names, email addresses or credentials into issues, commits or code.

### Plan before you build

For anything beyond a small fix, write your plan as a comment on the issue first: which files change, how, and how you will verify it. Start building once the maintainer has agreed. This catches wrong approaches before they cost a build and a review, and it matters most for AI-assisted work.

### Closing issues

- A merged pull request with a `Closes #N` line (or `Fixes`, `Resolves`) closes its issue as completed and sets Status to Done. Into `develop`, only a line that starts with the keyword counts; a sentence such as "the release that fixes #N" doesn't. GitHub's own closing on merges into `master` also matches such sentences, so don't write a keyword before an issue number the pull request doesn't close. GitHub does this itself only for merges into the default branch (`master`); for merges into `develop` the workflow *Close issues on develop* does it and comments which pull request closed it.
- Won't Fix: close as "not planned" with the reason in a comment. Invalid: the same, and add the `invalid` label first.
- Duplicate: close as "duplicate" (or as "not planned" with the `duplicate` label) with the comment `Duplicate of #N`.
- The *Roadmap status* workflow sets the Status from the close reason (Done, Won't Fix, Invalid, Duplicate; Todo when an issue is reopened) and adds the `wontfix` or `duplicate` label. *Close issues on develop* sets Done for the issues it closes. Both need the repository secret `ROADMAP_TOKEN`, a token with read and write access to Projects, because the default token can't write to a user-owned project. Without it, set the Status by hand.

## Development setup

You need Git, Python 3.11 or newer (Pillow 13 in `requirements-dev.txt` needs it; demo users only need 3.10, see the README), and for live checks [Liferay Docker Manager (LDM)](https://github.com/peterrichards-lr/liferay-docker-manager) with Docker. Node is needed for the MCP proxy (`index.js`).

1. Clone the repository and switch to `develop` (a fresh clone checks out `master`, the release branch; all work starts from `develop`):

   ```bash
   git clone https://github.com/lr-timbraun/liferay-demo-agents.git
   cd liferay-demo-agents
   git switch develop
   ```

2. Run the setup script, preferably in a virtual environment (`python -m venv .venv`, then activate it):

   ```bash
   python scripts/dev-setup.py --workspace <name>
   ```

   It checks the tools (Python and Git are required; LDM, Docker and Node are reported if missing), enables the Git hooks, installs the pinned dev tools from `requirements-dev.txt` (Ruff, pytest, the Playwright package the audit imports) and creates the git-ignored test workspace `test-projects/<name>/`, whose `.claude/settings.json` registers your clone as a `directory` marketplace and enables `lda@liferay-demo-agents`. Running it again changes nothing. Leave out `--workspace` if you keep your test workspace elsewhere.
3. Open the test workspace in Claude Code and run `/lda:init` there to create its LDM project. For Gemini CLI, link the clone as described in the README under [Installation](README.md#-installation--linking) ("Link a local clone").

**Which files Claude Code runs:** a plugin from a `directory` marketplace is loaded in place: sessions read the skills and agents straight from the folder registered for the marketplace on your machine, not from the copy in Claude Code's plugin cache. That holds in every workspace, inside the clone or outside it, with or without a project-scope install entry. The version `claude plugin list` shows for an install entry is the cache copy's and means nothing here. After you edit or switch branches in that clone, a new session runs the new files; nothing has to be copied. In turn, every LDA session on your machine, demo sessions included, runs whatever that clone has checked out. `python scripts/dev-setup.py` reports which folder is registered.

**Trying a branch in Claude Code:** check the branch out in a worktree, not in the registered clone, and start Claude Code from the test workspace with the worktree as its plugin. Worktrees go into the clone's `worktrees/` folder, one per issue; like `test-projects/`, git ignores it:

```bash
git worktree add worktrees/<issue> <branch>
cd test-projects/<name>
claude --plugin-dir ../../worktrees/<issue>
```

`--plugin-dir` overrides the installed `lda` for that one session; other sessions keep loading the registered clone. In VS Code, run it in the integrated terminal: the extension's chat panel has no way to pass it. A test workspace whose settings point the `liferay-demo-agents` marketplace at the worktree doesn't help: Claude Code registers a marketplace once per machine under the name in `.claude-plugin/marketplace.json`, and that registration wins.

Verified on Claude Code 2.1.352 on Windows ([#419](https://github.com/lr-timbraun/liferay-demo-agents/issues/419)): the base directory of a loaded skill, and an agent's description changed only in the worktree.

## Branches

| Branch | Purpose |
| --- | --- |
| `master` | The default branch, and released versions only. Every commit on it is a release, tagged `vX.Y.Z`. Users install from it. |
| `develop` | All work is merged here through pull requests. Development builds come from it. |
| `<type>/<issue>-<slug>` | One short-lived branch per issue (or per group of closely related issues, named after the main one), from `develop`. |
| `feature/<issue>-<slug>` | The exception for a larger feature whose steps can't keep `develop` working in between; see [Larger features](#larger-features). |
| `release/X.Y.Z` | A minor or major release: cut from `develop`, carries its release candidates and the fixes for their findings, then the release version and the changelog; merged into `master` ([Versions, changelog and releases](#versions-changelog-and-releases)). |

- Name branches after the commit type and the issue, for example `feat/23-commerce-orders` or `fix/41-master-page-name`.
- Keep a branch to one concern, and merge it within days, not weeks. Rebase on `develop` when it falls behind.
- Branches are deleted after merging.
- An urgent fix for a released version branches from `master` as `fix/<issue>-<slug>`, is merged into `master` and released as a patch. The fix itself (not the version change) is then cherry-picked into `develop`.
- **Pull requests into `master` and `Closes`:** GitHub itself closes the issues a pull request names with `Closes` as soon as it is merged into `master`. When an issue has steps after the merge (the tag, the published release, bringing the changelog to `develop`), name it with `Refs #N` instead, and close it once those steps are done.
- Never merge `master` back into `develop`: it would carry the release version into `develop`'s manifests. Bring individual changes over by cherry-picking.

`develop` and `master` are protected by rulesets:

- Nobody pushes to them directly, the maintainer included. Changes arrive only through pull requests.
- **Review:** a pull request into `develop` needs the approval of the code owner, the maintainer (`.github/CODEOWNERS`). An approval no longer counts once new commits are pushed. GitHub doesn't let authors approve their own pull requests, so the maintainer merges their own with an admin bypass that skips only the review, never the checks. Pull requests into `master` need the code owner's approval in the same way.
- **Checks:** required checks must pass, for everyone: `audit` and `live-test` on both branches, and on `master` also `check` (pull request target) and `release-gate` (the release gate on the pull request's head, see [Versions, changelog and releases](#versions-changelog-and-releases)).
- `develop` takes squash merges only, `master` merge commits only (releases and hotfixes keep their history). Pull requests into `master` must be up to date with it.
- No force pushes, no deleting either branch. Release tags `v*` can only be created by the maintainer and never moved or deleted.
- Merged branches are deleted automatically.
- The *Development version* workflow pushes its version stamp to `develop` with a deploy key that only it can use: the key is a secret of the environment `dev-version`, which only `develop` may use, and it bypasses only the `develop` rulesets.
- In an emergency the maintainer switches a ruleset off temporarily, and back on afterwards.

### Larger features

A feature that is too big for one pull request is planned as a **parent issue** (the goal and the "done when" of the whole feature) with **sub-issues** for its steps. GitHub links them, and the Roadmap adds sub-issues automatically.

**Default: small pull requests straight into `develop`.** Each sub-issue gets its own branch and pull request, merged one after another; the parent issue is closed with the last one.

- Every merge leaves `develop` working. Development builds are installed from `develop`, and agents use whatever skills and scripts the plugin contains, so nothing half-finished may be reachable.
- Order the steps so that holds: for example the script first, then the skill's guides, then the orchestrator wiring. A new skill or agent is registered in the last step.
- Steps that can't work separately (a spec format and the script that reads it) are one concern: put them in one pull request with a `Closes` line each. If that happens often, the issues were cut too fine.

**Exception: a feature branch,** when the steps can't keep `develop` working in between (for example a spec format change across many skills).

- Name it after the parent issue, `feature/<issue>-<slug>`, from `develop`, and keep it short-lived: aim for two weeks at most.
- Each sub-issue still gets its own branch and pull request, into the feature branch. These pull requests say `Refs #N`: issues close only on merges into `develop`.
- Merge `develop` into the feature branch at least weekly (merge, don't rebase: others build on the branch).
- The final pull request into `develop` lists every sub-issue and the parent with `Closes`. It is squash-merged like any other; the individual steps stay visible in the merged sub-pull requests.
- Feature branches are protected like `develop` (the ruleset in `.github/rulesets/feature-branches.json`): pull requests only, squash merges, a code-owner review, passing `audit`, `lint` and `live-test`, no force pushes. Deleting the branch after its final merge stays allowed. A merge into a feature branch closes no issue; the *Close issues on develop* workflow comments on every issue the pull request names, so the issue shows the step is in.
- Changing the ruleset: edit the JSON file in a pull request; after the merge, the maintainer applies it with `gh api repos/lr-timbraun/liferay-demo-agents/rulesets/<id> --method PUT --input .github/rulesets/feature-branches.json` (the first time: `--method POST` on `.../rulesets`, without an id).

## Commits

Commits follow [Conventional Commits](https://www.conventionalcommits.org/):

```
<type>(<scope>): <summary>

<body: what changed and why>

Refs #<issue>
```

- **type:** `feat` (new capability), `fix` (bug fix), `docs` (documentation only), `refactor` (no behavior change), `test`, `ci`, `chore` (maintenance, tooling, dependencies).
- **scope:** the Area of the issue in lower case: a skill folder name (`page-creation`, `liferay-objects`), `orchestrator`, an agent name, `repo` or `ci`.
- **summary:** imperative, lower case, no full stop, at most 72 characters. For example: `feat(catalog-management): create orders with inline items`.
- **body:** explain why, and anything a reviewer can't see in the diff (for example what you verified on which Liferay version).
- **Breaking changes:** add `!` after the scope and a `BREAKING CHANGE:` footer saying what users must change. In LDA, breaking means: a spec or data file format changes incompatibly (site, users, layout, content, catalog files and so on), a script option or command is removed or renamed, or the workspace layout changes.
- Prefer new commits over amending pushed ones. Pull requests are squash-merged, so small commits on a branch are fine.

## Pull requests and review

1. Open the pull request against `develop`. GitHub proposes `master` because it is the default branch; change the base. A fix for a release candidate's finding goes against `release/X.Y.Z` first ([Versions, changelog and releases](#versions-changelog-and-releases)). Only `release/*` and `fix/*` branches (and, rarely, `develop`) may target `master`; the check *Pull request target* fails any other pull request into `master`.
2. **Title:** a Conventional Commit summary. It becomes the commit title when squash-merged.
3. **Description:** `Closes #N`, what changed and why, and how you tested it (see [Quality gates](#quality-gates)). The pull request template has this checklist. A pull request that changes the implementation fills in the template's *Live test* section ([Live verification](#live-verification)) and stays a draft until it does.
4. Keep pull requests small: one concern per pull request, normally one issue. Closely related small issues may share a pull request when splitting them would only add reviews and rebases (for example two documentation changes to the same lines). List each with its own `Closes #N`, keep the pull request easy to review, and don't group an issue that might need to be reverted alone. Unrelated changes, and code together with CI or documentation changes, stay separate. Clean-ups unrelated to the issue go into their own issue and pull request.
5. All checks must pass, and the maintainer approves the pull request. The author answers each review comment with a change or a reason; new commits need a new approval.
6. The pull request is squash-merged (title and description become the commit), and GitHub deletes its branch.

## Quality gates

A change is ready for review when it passes all of these. One command runs every check below except the live test, each as its own step, and ends with `CHECKS PASSED` or `CHECKS FAILED: <step>, ...` (exit code 1):

```bash
python scripts/check.py          # audit (strict), Ruff lint and format check, unit tests, changelog check
python scripts/check.py --fast   # the same without the unit tests
```

The pre-push hook runs it and refuses a push when a check fails. A pull request into `master` also has to pass the release gate (`release-gate`, [Versions, changelog and releases](#versions-changelog-and-releases)), which `python scripts/release-notes.py --head HEAD` runs locally. Read each check's own result; never pipe a check's output through another command (`... | tail -1 && ...`): the pipe reports the last command's exit code, so a failure goes unnoticed.

### Structural audit

```bash
python tests/dry_run_audit.py
```

The audit runs on every pull request and on every push to `develop` and `master`. It checks manifests, skills, agents, generated files, file references, Markdown hygiene, CLI neutrality, credential handling and that every script compiles and imports. Run it with `--strict` to also fail on warnings; new code must not add warnings.

### Lint and unit tests

Ruff lints and formats LDA's Python code. Its settings are in `pyproject.toml`, its version is pinned in `requirements-dev.txt`, and the `lint` check runs it on every pull request and on every push to `develop` and `master`. Install it and run it before you push:

```bash
python -m pip install -r requirements-dev.txt
ruff check --fix . && ruff format .
```

The pre-commit hook runs the same checks on staged Python files when Ruff is installed. Keep findings fixed, not ignored: a `# noqa: <rule>` needs a comment that says why the rule does not apply there.

Formatting-only commits are listed in `.git-blame-ignore-revs`. GitHub's blame view skips them; for local `git blame`, run once per clone:

```bash
git config blame.ignoreRevsFile .git-blame-ignore-revs
```

Unit tests (`tests/unit/`, pytest) cover `lib/lda`, the script validators and the plugin's hook commands. Run them before every pull request:

```bash
python -m pytest tests/unit
```

CI runs them on Linux, macOS and Windows (the `unit-tests` jobs, #421), because LDA runs on all three. When GitHub cancels a job because no hosted runner took it within about 15 minutes (often on macOS), the *Runner retry* workflow reruns the run's failed and cancelled jobs, at most 3 times per run; a real failure or a cancel by a user is never rerun (#611). A test may not need Liferay, LDM, Docker or network access, and it must not assume one OS: build paths with `pathlib`, compare text without depending on line endings, and read and write files with an explicit encoding. A test that needs a tool a runner lacks skips with a reason. A command that a CLI runs rather than a script (such as the hooks in `hooks/hooks.json`) gets a test that runs it as written through that OS's shell (`tests/unit/test_hook_commands.py`).

A bug fix in a script comes with a unit test that fails without the fix, wherever the bug can be reproduced without Liferay.

A test that reads the repository's own files or constants takes every value that changes over time from its source, never as a literal ([#627](https://github.com/lr-timbraun/liferay-demo-agents/issues/627)). Otherwise an ordinary update elsewhere breaks it in an unrelated pull request.
- Take the value from its source: the supported Liferay versions from `SUPPORTED_VERSIONS`, the LDM versions, tool minimums and memory limits from `lib/lda/requirements.py`, a setting's default from `lib/lda/settings.py`, the version from the manifest.
- Or give the test a frozen copy of a skill's example (`tests/unit/fixtures/`) when it edits the example's text, and keep one test that checks the shipped example itself.
- A test that depends on today's date freezes or injects it.
- Fixed examples stay where they are the point: a version string in a parser test, a sample table in a fixture, a value below every minimum. So do tests of the data they describe (which flag a release needs): those change in the same pull request as the data.

To see what the unit tests reach (line and branch coverage of `lib/lda`, `skills`, `scripts` and `hooks`; settings in `pyproject.toml`):

```bash
python -m coverage run -m pytest tests/unit
python -m coverage report
```

The Linux `unit-tests` job writes the same report into its job summary. There is no minimum: most of a deploy script calls Liferay and is covered by live tests, not unit tests. What a unit test should reach is the code that runs without Liferay: `lib/lda`, the `validate()` and check functions that refuse a bad file before anything is sent, and the generators. When you add such code, look at its lines in the report (`python -m coverage report -m --include=<file>`).

### Live verification

Most of LDA talks to Liferay, and Liferay's APIs change between releases. **No pull request that changes the implementation is merged without a live test.** Implementation means `skills/` (scripts, `SKILL.md`, the references agents follow, templates), `lib/lda/`, `agents-src/`, `profiles/`, `templates/`, `scripts/`, `commands/`, `hooks/` and `index.js`. Pure documentation (README, CONTRIBUTING, CHANGELOG, `changelog.d/`), tests and CI are exempt.

A live test means running the changed script, or for an agent or instruction change the agent itself in Claude Code, in a test workspace against a real Liferay instance:

- Run the changed script, or the agent with the changed skill, in your test workspace against a real Liferay instance.
- Check the result the way a demo would see it: read it back through the API, and for anything visible, in the browser.
- Where permissions matter, check once as a non-admin demo user, not only as the administrator.
- Test in Claude Code; that is required. Gemini CLI is deprecated by Google and LDA for Gemini CLI is no longer actively maintained, so testing there is not a requirement and never blocks an issue or pull request. If you have Gemini CLI available, also test there when the change differs per CLI (profiles, commands) or affects agents. A Gemini CLI check you can't run goes into [#166](https://github.com/lr-timbraun/liferay-demo-agents/issues/166) as an item, and the issue closes on its Claude Code result. Either way, keep the Gemini CLI files building (the audit checks them).
- Verify on one of the supported Liferay versions in [COMPATIBILITY.md](COMPATIBILITY.md), preferably the newest.
- Report it in the *Live test* section of the pull request: tick the box and fill in **What I ran**, **Result** and **Liferay version** (for example 2026.Q4.2). When the changed code never calls Liferay (for example `scripts/dev-setup.py`, which only sets up the clone and Claude Code), its live test still runs it, and **Liferay version** reads `not applicable: <reason>`, for example `not applicable: dev-setup.py never calls Liferay`; without a reason the check fails. Until then the pull request stays a draft. The `live-test` check fails a pull request that changes an implementation path while the box is unticked or a field is empty, and runs again when you edit the description. Pull requests from `develop` and `release/*` are exempt: their changes were tested in their own pull requests.
- Before a release, and whenever the supported versions change, the version test suite runs every skill on every supported version ([#78](https://github.com/lr-timbraun/liferay-demo-agents/issues/78)), and the agent test suite every build agent ([#467](https://github.com/lr-timbraun/liferay-demo-agents/issues/467)); their results go into `COMPATIBILITY.md` ([#76](https://github.com/lr-timbraun/liferay-demo-agents/issues/76)).

Clean up what your test created, or use a test workspace you can reset with an LDM snapshot.

### Version test suite

`tests/versions/run.py` builds a fresh LDM workspace on a supported Liferay version, deploys every fixture in `tests/fixtures/` with its skill's script, checks the key pages in a browser, takes and restores a snapshot, then removes the workspace. It writes `tests/versions/results/<tag>.md` and fills in the version's cells in `COMPATIBILITY.md`. How to run it, the steps and the manifest are described in [tests/versions/README.md](tests/versions/README.md).

One-time setup: the suite's workspace answers at `versions.demo`, and its microservice at `acmeclaimsactions.versions.demo`. Add both host names to your hosts file (`127.0.0.1`), so that no run needs an administrator prompt. Put a DXP activation key into LDM's common folder `~/.ldm/common/`, or pass it with `--license`. A run needs about 8 GB of Docker memory and refuses to start while two other Liferay containers run. Before a release, `tests/release_suites.py` runs this suite and the agent test suite together on a release candidate (see *Release candidates* in [Versions, changelog and releases](#versions-changelog-and-releases)). With `--parallel 2` it runs two versions side by side, each in its own workspace and under its own host name, named after the version's role in the supported list, not its quarterly, so that the entries stay right when the versions move on: `latest.versions.demo`, `previous.versions.demo` and `lts.versions.demo`, each also with the microservice subdomains `acmeclaimsactions.` and `agtclaimtriage.` in front (nine entries; `--dry-run` lists them, #621).

### Agent test suite

`tests/agents/run.py` runs each build agent headless (`claude -p <spec> --agent lda:<agent>`) in the version suite's workspace, after deploying the prerequisites its case names, and grades what it built:
- the result, read back through the API, or for the test agent, its completed scene run with `run_tests.py`;
- the trace: its skill loaded, its scripts run with `--check` first, no direct API writes or JSON-WS;
- the pages it lists.

Each case run has a cost limit (3 USD by default), and each version run a total limit (40 USD). `--parallel M` runs M cases at once and `--parallel all` every case at once except those marked `"alone"` in `cases.json` (they change the whole instance, such as the microservice case's restart), which run last, one at a time; a case that times out beside others runs again alone (#595). A run of every case records the "Agents" row of `COMPATIBILITY.md`, Suite runs, and the version's column of `tests/agents/RESULTS.md`. Which run a change needs:

- **Before every release:** every case on every supported version, next to the version test suite: `python tests/release_suites.py vX.Y.Z-rc.N` runs both.
- **A change to an agent, a skill's `SKILL.md` or references, or a profile:** that agent's case on the newest supported quarterly. It can be the change's live test.
- **The version test suite finds a version difference in a skill:** that skill's agent on the affected version.

How to run it, the cases and the cost: [tests/agents/README.md](tests/agents/README.md). One-time setup: the version suite's, plus the hosts entry `agtclaimtriage.versions.demo` for the microservice case.

## Engineering rules

These rules keep LDA's agents reliable. The audit enforces some of them; reviews enforce the rest.

### Skills, agents and the orchestrator

- A skill lives in `skills/<name>/`: `SKILL.md` (when and how to use it), `references/` (guides and file references), `templates/` (example spec and data files) and `scripts/` (deploy and verify scripts).
- Each sub-agent builds exactly one component per task. The orchestrator plans and delegates; it does not fix things itself. Fixes go back to the sub-agent that owns the component.
- Agent definitions are written in `agents-src/`, execution rules in `profiles/rules.md`, and per-CLI differences in `profiles/<cli>/`. Shared text must stay CLI-neutral: no tool names of one CLI.
- **Agent tools (Claude Code):** every sub-agent gets only the tools listed in `profiles/claude/profile.json`: `defaults.tools` for all agents, and `add.tools` under an agent for the extra tools only that agent needs (the Liferay API proxy for agents that look things up in Liferay, `WebFetch` for the site-copy-agent). Each tool definition sits in the agent's context on every turn, so add a tool only when a skill or rule of that agent starts using it, and add it in the same pull request. A missing tool shows up live as an agent that cannot do a step its skill describes.
- **Never edit generated files by hand:** `agents/`, `build/claude/agents/`, `templates/ORCHESTRATOR.claude.md`, `templates/ORCHESTRATOR.gemini.md`, `templates/SWARM_REGISTRY.md` and `skills/page-creation/references/BUILTIN_CATALOG.md`. Change their sources and let the pre-commit hook (or `scripts/build-agents.py`, `build-registry.py`, `build-page-catalog.py`) regenerate them.
- Files LDA writes into a demo workspace are either plugin-owned (refreshed on every scaffold run) or user-owned (created once, never overwritten). Keep the two in separate files, and say at the top of each file which kind it is.
  - **One exception:** Claude Code's `.claude/settings.local.json` belongs to the user (Claude Code writes the permissions they approve there), and LDA owns exactly one key in it, `autoCompactWindow` (the setting `orchestrator.compact_window`, #404): a plugin cannot set the threshold any other way. `lib/lda/claude_settings.py` merges that key only, leaves every other entry unchanged, writes nothing when the value is already there, and refuses a file that is not valid JSON. Never touch permissions or any other key there.
- **Skill rules reach the spec guides.** A rule that limits what a spec may ask for (a planner could break it, the builder then has to refuse) is marked where the skill states it, `<!-- skill-rule <skill>.<name> -->` at the end of the line in `SKILL.md` or `references/`, where `<skill>` is the skill's folder. In the same pull request, the spec guide that feeds the skill states it with `<!-- covers <skill>.<name> -->` on that line; `lib/lda/skill_rules.py` maps each guide to its skills. A script refusal that enforces the rule starts its message with `[<skill>.<name>]`, so the agent can name it in its report; any other new refusal (file format, JSON shape) gets a `# builder-only` comment. Refusals older than this rule are listed in `tests/skill_rule_baseline.json`, which only shrinks: never add to it. The audit's *Skill rules* check enforces all of this, and in pull requests it warns about an added "never", "must", "cannot" or "forbidden" line in a skill without a marker when none of the skill's spec guides changed; a rule only the builder can break gets `<!-- builder-only -->`.

### Scripts

- A deploy script validates its input file first, deploys, then reads the result back and fails if it doesn't match. It offers a `--check` mode that only validates.
- Scripts are idempotent: running them twice gives the same result. They find existing items by external reference code (ERC) and update them instead of creating duplicates.
- Scripts print what they created or changed, with Liferay's ids next to the ERCs, and exit with a non-zero code on any failure. Never report success after a partial failure.
- Identifiers that scripts or generated code create at run time (file names, ERCs of new entries, folder names) must not collide when an action is repeated ([#60](https://github.com/lr-timbraun/liferay-demo-agents/issues/60)).
- Every script imports the shared library `lib/lda` with the standard header line and writes UTF-8 output, so it works on a Windows console.
- Scripts start LDM only with `lda.ldm.command(...)`. Python starts a program named in a list without a shell, and on Windows that finds only `ldm.exe`, never the `ldm.cmd` that LDM's upgrade can leave on PATH; the helper resolves LDM the way a terminal does. The audit fails on a bare `["ldm", ...]` list (#516).
- Credentials come only from the workspace's `.env`, read through `lda.env`. Never print, log or commit them.

### Liferay

- Use the headless REST APIs. Use JSON-WS only where no headless API can do the job, and say why in a comment.
- Verify Liferay behavior on a live instance. Don't rely on remembered or outdated documentation; record what you verified in the skill's references.
- Version 1.0.0 covers core features: no deprecated features and no add-ons. The rule keeps deprecated features out, not upcoming ones: a feature behind a feature flag (beta, or not yet released on a release, such as data sets on the 2026.Q1 LTS) may be used, but everything a demo shows with it is tested live on each release that needs the flag. The flags are listed in `lib/lda/requirements.py`: `REQUIRED_FLAGS` for every release, `RELEASE_FLAGS` for those only older releases need.
- Taxonomy (vocabularies, categories, tags) lives in the CMS group, outside any Space, and is made available to all Spaces or to chosen ones: only then does the CMS editor offer it (#291). Commerce product categories are the exception: they live in the Global site, where the storefront opens their category pages (#392). Fragments and style books go into design libraries, not into sites. Master pages and display page templates stay in the site on every release: no release lets a design library hold a master page, and a display page template in a design library can only use the Blank master, so it would lose the site's header, navigation and footer (#13, verified on 2026.Q4.3, 2026.Q3.10 and 2026.Q1.15).
- Demo content goes into CMS content structures in Spaces; objects are for business records.
- Liferay spells a language three ways (language ID `zh_CN`, code `zh-CN`, BCP 47 tag `zh-Hans-CN`) and mixes them, even within one response. Convert and compare language keys only with `lib/lda/languages.py`, whose docstring lists which API takes and returns which spelling: send language IDs, compare by language ID, key spec files and messages by code. Never swap `-` and `_` yourself; the audit fails on it (#505).

### Decisions

Ideas that come up again and again, and what was decided. Don't propose them again without new facts.

- **One component per sub-agent, no cap on parallel sub-agents.** The orchestrator delegates each component to its own sub-agent and runs independent ones in parallel without a limit. It never fixes a component itself: fixes go back to a sub-agent, because a fresh sub-agent with only its spec costs fewer tokens than the orchestrator's large context.
- **One page per page-assembly task.** Master pages are built beforehand by their own task; the page script deploys one page per run.
- **Best practices, not option checklists.** Where LDA has a rule (CMS content in Spaces, taxonomy in the CMS, design libraries, no deprecated features), agents apply it. Users are asked about the demo's content (story, personas, industry), never about how to build it.
- **No seed engine, no reset or redeploy-everything tooling.** Each agent generates the data of its component; LDM snapshots reset a demo.
- **Restore after every test run.** Phase 3 restores the snapshot after each test run, passed or failed, and fixes are deployed onto the restored system from their source files ([#56](https://github.com/lr-timbraun/liferay-demo-agents/issues/56)). When the restore is incomplete, the restore gets fixed ([#57](https://github.com/lr-timbraun/liferay-demo-agents/issues/57)); no cleanup scripts as a workaround.
- **Supported Liferay versions** are the latest two quarterly releases plus the latest LTS, each on its newest patch ([COMPATIBILITY.md](COMPATIBILITY.md)). Other versions get a warning, never a block.
- **Not in v1.0.0:** work on the site-copy-agent is planned for v1.1.0 (milestone "v1.1.0: Site copy"): the agent is rarely used, so v1.0.0 doesn't wait for it. Co-development is planned for v1.2.0 and the AI Hub with MCP server profiles for v1.3.0; segments and experiences (with the Liferay Data Platform), Proxy Objects and API Builder for a later v1.x.
- **Upstream bugs are worked around in LDA**, and an issue with Area "Upstream: LDM" or "Upstream: Liferay" stays open (Status Blocked) until the upstream fix ships and the workaround can go ([#638](https://github.com/lr-timbraun/liferay-demo-agents/issues/638)):
  - **The upstream issue only tracks the wait.** Its title is "Upstream (LDM): ..." or "Upstream (Liferay): ...", and its body links the upstream ticket and says what to remove once the fix ships. It goes into the milestone *Upstream: waiting for a fix*, with Target version v1.x, never into a release's milestone.
  - **The workaround is its own work:** an issue or pull request in the release that needs it, so the release isn't held up by the wait.
  - **When LDM or Liferay ships a release,** the issue that tests it (a new LDM release, or the move to a new Liferay patch) lists the parked issues to recheck on it. Each one the release fixes moves to the next release's milestone with Status Todo: remove the workaround, verify live, close.
  - **A feature that needs an upstream fix** lists its blockers in its own issue; the upstream issues stay parked.
- **Display page templates stay in the site** until a supported release can hold master pages in design libraries ([#94](https://github.com/lr-timbraun/liferay-demo-agents/issues/94)) and offers an API to create display page templates there. Copying a site template into the library over JSON-WS (`copy-layout-page-template-entry`) was tried on 2026.Q4.3 and rejected: the copy loses its ERC, its master page and custom fragments, and its mapped fields ([#13](https://github.com/lr-timbraun/liferay-demo-agents/issues/13)).
- **Gemini CLI is not actively maintained.** Claude Code tests are required; Gemini CLI is tested when available and never blocks ([#166](https://github.com/lr-timbraun/liferay-demo-agents/issues/166)).

## Documentation

- Update the documentation in the same pull request as the behavior: the skill's `SKILL.md` and `references/`, the templates, and the README for anything users see.
- Write plain, short sentences. Reference files describe what works today, not the history of how it got there.
- Markdown in skills, agents and profiles must not use emoji or CLI-specific tool names (the audit checks this).

## Versions, changelog and releases

- LDA follows [Semantic Versioning](https://semver.org/): `MAJOR.MINOR.PATCH`. Breaking changes (see [Commits](#commits)) raise MAJOR, new capabilities MINOR, fixes PATCH.
- `master` carries the release version, for example `1.0.0`. `develop` carries the development version `<next release>-dev.<n>`, for example `1.0.0-dev.231`, where `n` counts the commits on `develop`. Claude Code and Gemini CLI update an installed copy only when the version changes, so after every merge into `develop` a GitHub Action stamps the next number into both manifests and commits it.
- `<next release>` moves on by itself: once it has been released (a `vX.Y.Z` tag exists), the next stamp on `develop` switches to the next minor version, for example from `1.0.0-dev.250` to `1.1.0-dev.251` after `v1.0.0`. To plan a major or patch release instead, set `X.Y.Z-dev` (for example `2.0.0-dev`, or `1.0.1-dev` after `v1.0.0`) in both manifests in a pull request into `develop`; the audit accepts any version above the latest release, `master`'s (#617).
- **Otherwise, never change the version in an issue branch.** The audit rejects a pull request into `develop` that does; only the release pull request into `master` sets a release version.
- Every pull request with a user-visible change adds its own file to `changelog.d/`, named `<issue>-<slug>.md`, with [Keep a Changelog](https://keepachangelog.com/) sections (`### Added`, `### Fixed`, ...) and their lines ([changelog.d/README.md](changelog.d/README.md)). It does not edit `CHANGELOG.md`: pull requests that are open at the same time then never conflict over the changelog. The audit checks the files; `python scripts/changelog.py --preview` shows the `Unreleased` section with every file merged in. Entries still in the `Unreleased` section of `CHANGELOG.md` are kept and released with the files.
- **From 1.0.0 on, only a release candidate is released** as a minor or major release (patch releases: see the end of this section). Such a release is always a release candidate (see *Release candidates* below), released unchanged except for the version, the changelog and the suite results. The version test suite ([#78](https://github.com/lr-timbraun/liferay-demo-agents/issues/78)) and the agent test suite ([#467](https://github.com/lr-timbraun/liferay-demo-agents/issues/467)) must have run, and passed, on every supported Liferay version on exactly the candidate being released: a run on an earlier candidate doesn't count. Both run on the maintainer's machine, not in CI, and record each run, with the commit it tested, in the "Suite runs" table of [COMPATIBILITY.md](COMPATIBILITY.md). The release gate enforces the rule through that tested commit, twice: the required check `release-gate` (workflow *Release gate*) on every pull request into `master`, before anything reaches users, and the *Release* workflow on the `vX.Y.Z` tag ([#562](https://github.com/lr-timbraun/liferay-demo-agents/issues/562)). Both run `scripts/release-notes.py` with the same rules: the pull request's head, checked as the release its manifests name (`--head`, the tag must not exist yet), and the tag, need that table, in that commit, to have a Pass of both suites on every supported version, at most 7 days older than the tag and on a commit that is part of the release, after which only the suite results, the changelog and the version changed (any other change is code the suites did not test, [#553](https://github.com/lr-timbraun/liferay-demo-agents/issues/553)), and no skill says Fail on a supported version (a skill documented as not available is no failure). Releases before 1.0.0 say in their notes on which versions they were checked.
- **One feature, one minor release** ([#569](https://github.com/lr-timbraun/liferay-demo-agents/issues/569)). A feature gets its own milestone, named with its release (`v1.N.0: <feature>`); when its last issue is merged into `develop`, that milestone is released. Fixes in between go into patch releases (`v1.N.1`, ...). A milestone belongs to exactly one release, and its title starts with that version.
- **Release candidates:** a minor or major release is tested as a release candidate first, so that what is released is exactly what was tested. A release candidate is a tag `vX.Y.Z-rc.N` (N from 1) on the release branch `release/X.Y.Z`, which is cut from `develop` (its manifests say `X.Y.Z-dev.<n>`, the release it leads to). The *Release* workflow publishes a candidate as a pre-release with the `Unreleased` entries and the `changelog.d/` files as notes; testers install it as the README describes. Candidates don't count as releases, and the version stamp ignores `-rc` tags. `develop` is never frozen: other work goes on being merged while a candidate is tested, and goes into the next release. Only the maintainer can push tags, so the maintainer runs `scripts/release.py`.
  1. **Move to the newest patches:** if Liferay has released a newer patch of a supported version, update `SUPPORTED_VERSIONS` and `COMPATIBILITY.md` first, in a pull request into `develop` (see "Keeping this list current" in [COMPATIBILITY.md](COMPATIBILITY.md); the audit keeps them in sync). The release checks file their issues in the next release's milestone (label `release-check`, Priority P1), and `scripts/release.py X.Y.Z --candidate` refuses while the candidate's `SUPPORTED_VERSIONS` differ from what Docker Hub's releases ask for, naming the issue; a newer LDM release is only a warning there, because the release run tests it. `--skip-release-checks` goes on without the comparison when Docker Hub or GitHub can't be read ([#623](https://github.com/lr-timbraun/liferay-demo-agents/issues/623)).
  2. **Cut the release branch and tag the candidate:** `python scripts/release.py X.Y.Z --candidate` (`--dry-run` first shows what it does). The first time, it creates `release/X.Y.Z` from `origin/develop`; then it tags the next `vX.Y.Z-rc.N` on the branch's head and pushes both. When the head already has a candidate tag that exists only in the clone (its push failed), it pushes that tag instead of tagging the next one ([#634](https://github.com/lr-timbraun/liferay-demo-agents/issues/634)). When the head is a version stamp commit, whose skip-ci marker keeps the tag push from starting the *Release* workflow (#561), it starts the workflow by hand (`gh workflow run release.yml --ref release/X.Y.Z -f tag=vX.Y.Z-rc.N`); `gh release view vX.Y.Z-rc.N` shows the result.
  3. **Test the candidate:** run both test suites on every supported Liferay version with one command, plus whatever testers report:

     ```bash
     python tests/release_suites.py vX.Y.Z-rc.N --dry-run   # check the tag, see the commands and host names
     python tests/release_suites.py vX.Y.Z-rc.N             # one version at a time; --parallel 2 for two at once
     ```

     It checks that the tag is a release candidate, creates a checkout of it outside the clone (`~/lda-test-workspaces/candidates/vX.Y.Z-rc.N`), and runs, version by version, the version test suite with `--keep`, the agent test suite with `--reuse` in the same workspace, and the teardown ([#564](https://github.com/lr-timbraun/liferay-demo-agents/issues/564)). A failed version doesn't stop the next one; Ctrl+C removes the workspaces it started. Its summary gives Pass or Fail, duration and cost per version and suite, and the date until which the runs count. The suites write their results into that checkout's `COMPATIBILITY.md`, where `scripts/release.py` picks them up. The release check accepts runs up to 7 days before the release tag, so test the last candidate shortly before releasing. Every new candidate gets both suites again, on every supported version: a run on an earlier candidate doesn't count, not even when the fix looks small.
  4. **Fix the findings on the release branch:** each finding gets its own issue with the release's Target version and Priority P0 or P1. Its fix branches from `release/X.Y.Z` (`fix/<issue>-<slug>`) and goes in through a pull request into `release/X.Y.Z` that says `Refs #N` (the *Live test* check applies). Then bring the same fix to `develop`: cherry-pick the merged commit onto a branch from `develop` and open a pull request with `Closes #N`, which closes the issue. Merge it before releasing: `scripts/release.py` (the release and `--finish`) refuses while a fix on `release/X.Y.Z` has no change of the same patch id on `develop`, and names it; `--skip-fix-check` goes on when the fix reached `develop` in another form ([#635](https://github.com/lr-timbraun/liferay-demo-agents/issues/635)). Tag the next candidate (step 2) and test it again (step 3). Instead of a fix, a finding can also be documented as not available on that version, or the version dropped from the supported list (both in pull requests into the release branch, then into `develop`).
- **Releasing** the last candidate that passed, without other changes since (`scripts/release.py` checks that the newest candidate is the head of `release/X.Y.Z`). Every push of `scripts/release.py` runs the pre-push checks (about 2 minutes, their output shown), and they check the clone's checkout, not the pushed commits: run the script in a clone that has `develop` or the release branch checked out; it warns when the checkout is an older version ([#636](https://github.com/lr-timbraun/liferay-demo-agents/issues/636)). `--candidate` pushes a new release branch and its tag in one push:
  1. `python scripts/release.py X.Y.Z` (`--dry-run` first): in a worktree of the release branch (`worktrees/release-X.Y.Z`), it commits the candidate's suite results from the checkout of step 3 (or `--results <dir>`), sets `X.Y.Z` in `.claude-plugin/plugin.json` and `gemini-extension.json`, runs `python scripts/changelog.py --release X.Y.Z` (its own commit: it moves the `Unreleased` entries of `CHANGELOG.md` and every file in `changelog.d/` into a dated `X.Y.Z` section and deletes the files), and merges `master` with `-X ours` (`master` holds the previous release's merge commit and any hotfix, which the branch lacks, and a pull request into `master` must be up to date with it; everything on `master` is on `develop` in its newest form). It then checks that the branch differs from the candidate only in the version, the changelog and the suite results, and that it passes the release gate (`release-notes.py --head`'s rules), runs `python scripts/check.py` with the results in place (the pull request into `master` must pass the same checks, #585), pushes and opens the pull request into `master`.
  2. **Merge that pull request** with a merge commit (a release keeps its history). Its required check `release-gate` runs the release gate on the branch's head; when it fails, it names the reason.
  3. `python scripts/release.py X.Y.Z --finish`: tags `vX.Y.Z` on the merge commit and pushes the tag. Both modes compare the tag in the clone with the tag on `origin`: a tag whose push failed is pushed on the next run, and a tag on another commit stops the script. It tags only after the cherry-picks of the release commits onto `develop` (below) applied, so that a conflict stops it before anything is published. The *Release* workflow checks that the tag is on `master`, that both manifests say `X.Y.Z`, that `CHANGELOG.md` has a dated `X.Y.Z` section and that the suite runs are current and passed, then publishes the GitHub Release "LDA X.Y.Z" with that section as notes. If the check fails, the run says why and nothing is published: delete the tag (`git push origin :refs/tags/vX.Y.Z`), fix the cause and tag again. To check a tag before pushing it, run `python scripts/release-notes.py vX.Y.Z`. The script then opens the pull request into `develop` that cherry-picks the changelog and suite results commits, never the version: it adds the section and deletes the released files from `changelog.d/`; files added to `develop` since the release branch was cut stay for the next release.
  4. **Merge that pull request** too. `develop` moves on by itself: once the tag exists, the next development stamp switches to the next minor version. GitHub deletes the release branch.
- **A patch release of fixes merged into `develop`** (`X.Y.Z` with Z above 0) is planned with `X.Y.Z-dev` on `develop` (see above) and then made like a minor release, from release candidates with `scripts/release.py` (#617).
- A patch release from `master` (an urgent hotfix, `X.Y.Z` with Z above 0) needs no release candidate and no release branch, and doesn't use `scripts/release.py`, but it passes the same release gate as any other release: the hotfix branch (`fix/<issue>-<slug>`, from `master`) sets the patch version and its changelog section, and both test suites run on every supported version on the hotfix branch's code and record their results there, because the fix is code that no earlier run tested. The `release-gate` check on its pull request into `master` and the *Release* workflow on its tag apply the same rule, so the two never disagree.

## AI-assisted contributions

LDA is largely developed with AI assistants, and they are welcome here. The rules are the same as for any other contribution:

- The person who opens the pull request is responsible for it: they have read every line and stand behind it.
- AI-written changes pass the same quality gates, including live verification. Don't trust an assistant's claim that something works; check the result.
- Plan first: let the assistant write the plan into the issue, and agree on it before it builds.
- Keep the scope of the issue. Assistants tend to "improve" unrelated code; that goes into a separate issue.
- Instructions for assistants working on this repository are in [AGENTS.md](AGENTS.md), a short summary of this guide. Claude Code loads it through the root `CLAUDE.md`, for sessions in the repository only: a plugin's `CLAUDE.md` isn't loaded into users' sessions. Keep `AGENTS.md` in line with this guide when you change a rule.
- **Gemini CLI:** don't add a `GEMINI.md` to the repository root. The extension's context file is `GEMINI.md`, so Gemini CLI would load it into every user's demo session (the audit fails if one exists). Instead, add `AGENTS.md` to the context files in your own, git-ignored `.gemini/settings.json` in the clone: `{"context": {"fileName": ["AGENTS.md", "GEMINI.md"]}}`.
- A `Co-Authored-By` trailer naming the assistant is welcome but not required.

## Security

- Never commit credentials, tokens, `.env` files or private keys. Secret scanning with push protection blocks pushes that contain known secret formats; if it blocks yours, remove the secret from the commit, don't bypass the block.
- Dependabot opens weekly, grouped pull requests into `develop` for the GitHub Actions versions and the microservice templates (pip, Gradle, Docker images). They are reviewed like any other pull request; major updates of Spring Boot and of the Java image are ignored, because the template depends on them.
- Dependabot alerts report known vulnerabilities in these dependencies. Dependabot security updates are off: GitHub always opens them against the default branch (`master`), which only receives releases. Fix an alert with a pull request into `develop` (an issue first, as always), or take the fix from the next weekly version update; a serious one can go out as a patch release.
- Report security problems privately, not in a public issue: use **Report a vulnerability** on the repository's Security tab. [SECURITY.md](SECURITY.md) describes what is in scope, what to include and what to expect.
- LDA builds demo systems. Don't use it against production instances.

## License

By contributing, you agree that your contributions are licensed under the repository's [MIT License](LICENSE).
