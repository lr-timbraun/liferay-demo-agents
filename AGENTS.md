# Instructions for AI assistants working on LDA

This file is for assistants that change this repository. It summarizes [CONTRIBUTING.md](CONTRIBUTING.md); read the linked section there when a rule needs detail. It is not loaded into demo sessions: the plugin's agents, skills and the orchestrator template are what users get.

## The repository

| Path | What it is |
|---|---|
| `skills/<name>/` | One skill: `SKILL.md`, `references/` (guides), `templates/` (example spec and data files), `scripts/` (deploy and verify). |
| `agents-src/`, `profiles/` | Sources of the sub-agents and their per-CLI rules. |
| `agents/`, `build/claude/agents/`, `templates/ORCHESTRATOR.<cli>.md`, `templates/SWARM_REGISTRY.md`, `skills/page-creation/references/BUILTIN_CATALOG.md` | **Generated.** Never edit; change the sources. The pre-commit hook regenerates them (enable it once with `git config core.hooksPath .githooks`; without it, run `scripts/build-agents.py`, `build-registry.py`, `build-page-catalog.py`). |
| `templates/ORCHESTRATOR.template.md` | The orchestrator's instructions, copied into every demo workspace. |
| `lib/lda/` | The shared Python library every script imports (`lda.env` reads credentials, `lda.rest` calls Liferay). |
| `scripts/` | Repo and workspace tooling: scaffold, preflight, generators. |
| `commands/`, `index.js` | Slash commands; the Liferay API proxy (MCP server). |
| `hooks/` | Claude Code hooks the plugin ships (`hooks.json`); the phase-aware compaction hook. |
| `tests/dry_run_audit.py`, `tests/unit/` | Structural audit; pytest unit tests. |
| `test-projects/` | Git-ignored test workspaces for live checks. |
| `worktrees/` | Git-ignored worktrees, one per issue (`worktrees/<issue>`). |

## How to work on an issue

1. **Every change needs an issue** in the [LDA Roadmap](https://github.com/users/lr-timbraun/projects/2), with a milestone (one per release, its title starting with the version; an issue that only waits for an upstream fix goes into *Upstream: waiting for a fix*) and the fields below. Look for open work there, not in local notes. If there is no issue yet, create it, add it to the Roadmap (`gh project item-add 2 --owner lr-timbraun --url <issue url>`) and set the milestone and all four fields yourself.
2. **Plan first:** post the plan as an issue comment (files, approach, how you will verify) before building, unless the change is small: one file or a few lines, with an obvious fix and no design choice.
3. **Set Status to In Progress** when you start (create the branch). Nothing sets it automatically.
4. **Branch** `<type>/<issue>-<slug>` from an up-to-date `develop` (for example `fix/41-master-page-name`). Never commit to `develop` or `master`. Work in a worktree of your own, `git worktree add worktrees/<issue> -b <branch> origin/develop`: other sessions use the main checkout and switch its branch. `worktrees/` is git-ignored, like `test-projects/`; remove your worktree after the merge (`git worktree remove worktrees/<issue>`). Temporary files (drafts, reports) go into your session's scratch folder, never next to the clone.
5. **Commit after each logical change**, Conventional Commits: `<type>(<scope>): <summary>`, a body that says why and what you verified, and a `Refs #N` footer. The scope is the issue's Area in lower case: a skill folder name (`liferay-microservices`), `orchestrator`, an agent name, `repo` (Area "Repository / CI") or `ci`. Never use `--no-verify`. Never write the CI skip marker (the words "skip ci" in square brackets) in a commit message or pull request: GitHub then skips every workflow.
6. **Pull request into `develop`** (GitHub proposes `master`; change it; a fix for a release candidate's finding goes into `release/X.Y.Z` first). The title is a Conventional Commit summary; the body has `Closes #N`, what changed and why, and how it was tested, including the Liferay version. A pull request into `master` (a release or hotfix) uses `Refs #N` for an issue that has steps after the merge, such as the tag: GitHub closes `Closes` issues as soon as a merge into `master` happens.
7. **The maintainer reviews and merges.** Never approve or merge a pull request yourself, and never bypass the rulesets. Fix review findings with new commits; never amend or force-push a pushed branch. A new push dismisses an approval: say so before pushing to an approved pull request.
8. **After the merge**, check that the closed issues show Status Done: the *Close issues on develop* and *Roadmap status* workflows set it once the `ROADMAP_TOKEN` secret exists; otherwise set it yourself. Issues closed as not planned get Won't Fix, Duplicate or Invalid, with the reason in a comment ([CONTRIBUTING.md, Closing issues](CONTRIBUTING.md#closing-issues)).

Roadmap field ids, for `gh project item-edit --project-id PVT_kwHOCU-E6M4Bui1R --id <item> --field-id <field> --single-select-option-id <option>`. Find `<item>` (the project item id, not the issue number) with `gh project item-list 2 --owner lr-timbraun --limit 500 --format json --jq '.items[] | select(.content.number == <N>) | .id'`.

| Field | Field id | Options |
|---|---|---|
| Status | `PVTSSF_lAHOCU-E6M4Bui1Rzhsm2hU` | Todo `f75ad846`, In Progress `47fc9ee4`, Blocked `8e54bd54`, Done `98236657`, Duplicate `81d07af7`, Won't Fix `405e682f`, Invalid `c1c3f7d4` |
| Target version | `PVTSSF_lAHOCU-E6M4Bui1Rzhsm2ng` | one per planned release, named with a v (`v1.1.0`, `v1.x`); list them with `gh project field-list 2 --owner lr-timbraun --format json` |
| Priority | `PVTSSF_lAHOCU-E6M4Bui1Rzhs8ta8` | P0 `d85d4516`, P1 `577b6dd2`, P2 `9f440271`, P3 `35e753fd` |
| Area | `PVTSSF_lAHOCU-E6M4Bui1Rzhsm2pQ` | list them with `gh project field-list 2 --owner lr-timbraun` |

Issues must make sense to someone who has only the issue and the repository: Problem, What to do, Done when. The repository is public: no customer or prospect names, private host names, email addresses or credentials in issues, commits, code or logs you post.

## Before you open a pull request

```bash
ruff check --fix . && ruff format .   # fix what Ruff can
python scripts/check.py               # audit (strict), lint, format, unit tests, changelog: one verdict
```

- `scripts/check.py` must end with `CHECKS PASSED`. The pre-push hook runs it too and refuses the push otherwise. Never pipe a check's output through another command (`| tail`, `| grep`): the pipe hides its exit code ([CONTRIBUTING.md, Quality gates](CONTRIBUTING.md#quality-gates)).

- For anything users notice, add a file `changelog.d/<issue>-<slug>.md` with a Keep a Changelog section and its line ([changelog.d/README.md](changelog.d/README.md)); don't edit `CHANGELOG.md`. Never change the version in the manifests.
- Update the skill's `SKILL.md` and `references/`, and the README, in the same pull request as the behavior.
- **Verify live** in a test workspace on a supported Liferay version ([COMPATIBILITY.md](COMPATIBILITY.md)): run the changed script or agent, read the result back through the API, and check visible results in the browser. Don't trust a claim that something works; check it.
- **No pull request that changes the implementation is merged without a live test.** Implementation is `skills/` (scripts, `SKILL.md`, references, templates), `lib/lda/`, `agents-src/`, `profiles/`, `templates/`, `scripts/`, `commands/`, `hooks/` and `index.js`; documentation, tests and CI are exempt. For a script, run it; for an agent or instruction change, run the agent in Claude Code. Fill in the *Live test* section of the pull request (box ticked, What I ran, Result, Liferay version); the `live-test` check fails without it. Keep the pull request a draft until then ([CONTRIBUTING.md, Live verification](CONTRIBUTING.md#live-verification)).
- Testing in Claude Code is required; Gemini CLI is tested when available and never blocks: add each Gemini check you could not run as a checklist item to [#166](https://github.com/lr-timbraun/liferay-demo-agents/issues/166), and the issue closes on its Claude Code result.
- A script bug fix comes with a unit test that fails without the fix, where that is possible without Liferay.
- **Releases:** one feature per minor release. A milestone belongs to exactly one release and its title starts with the version (`v1.N.0: <feature>`). A minor or major release is always a release candidate (`vX.Y.Z-rc.N`, tagged on `release/X.Y.Z`) that passed both test suites on every supported version, on that candidate. `develop` is never frozen: a fix for a candidate's finding goes into `release/X.Y.Z` by pull request (`Refs #N`), then into `develop` (`Closes #N`). The maintainer runs `scripts/release.py` and `tests/release_suites.py` ([CONTRIBUTING.md, Versions, changelog and releases](CONTRIBUTING.md#versions-changelog-and-releases)).

## Engineering rules

Details: [CONTRIBUTING.md, Engineering rules](CONTRIBUTING.md#engineering-rules).

- **Scripts** validate first (`--check`), deploy, read the result back and fail when it doesn't match. They are idempotent, find items by ERC, print what they changed and never report success after a partial failure.
- **Liferay:** headless REST APIs; JSON-WS only where nothing else works, with a comment saying why. Verify behavior live instead of trusting remembered documentation.
- **Scope of 1.0.0:** core features, no deprecated features, no add-ons. Features behind a feature flag (beta or not yet released) are fine, but test everything a demo shows with them live on each release that needs the flag.
- **Where things go:** taxonomy only in Spaces; fragments and style books in design libraries, master pages and display page templates in the site (#13); demo content in CMS structures in Spaces; objects for business records.
- **Shared text is CLI-neutral:** no tool names of one CLI and no emoji in skills, agents and profiles (the audit checks this).
- **Skill rules reach the spec guides:** a rule a spec could break gets `<!-- skill-rule <skill>.<name> -->` where the skill states it and `<!-- covers <skill>.<name> -->` in its spec guide, in the same pull request; a script refusal that enforces it starts with `[<skill>.<name>]`, any other new refusal gets `# builder-only`. Never add to `tests/skill_rule_baseline.json` (the audit checks this; [CONTRIBUTING.md, Skills, agents and the orchestrator](CONTRIBUTING.md#skills-agents-and-the-orchestrator)).
- **Files LDA writes into a workspace** are plugin-owned (refreshed on every scaffold) or user-owned (created once, never overwritten), kept in separate files.
- **Docs** give terminal commands that run unchanged on Windows, macOS and Linux; no steps in an app's or IDE's dialogs.
- **Decisions** that look like improvements but were rejected are listed in [CONTRIBUTING.md, Decisions](CONTRIBUTING.md#decisions). Don't propose them again.

## Credentials and privacy

- Credentials live only in a workspace's `.env` and are read through `lda.env`. Never print, log or commit them. Read `.env` literally (Python); never `source` it, passwords may contain `$`.
- The LDM project's `meta` file contains credentials too: never print it whole; read single keys.
- Never write into a user's permission settings from the plugin.
- Redact user names, customer or project names and secrets from logs before you post them in an issue or upstream ticket.

## Live checks

- Set up a clone with `python scripts/dev-setup.py --workspace <name>`: hooks, pinned dev tools, and a test workspace in `test-projects/<name>/` that loads the clone as its plugin ([CONTRIBUTING.md, Development setup](CONTRIBUTING.md#development-setup)). The test workspace becomes an LDM project with `/lda:init`.
- Claude Code loads LDA in place from the clone registered as the `directory` marketplace, in every workspace: all LDA sessions on the machine run the branch that clone has checked out. To test an issue branch without switching it, start a CLI session in the test workspace with `claude --plugin-dir <your worktree>`; it loads the worktree for that session only and doesn't affect other sessions ([CONTRIBUTING.md, Development setup](CONTRIBUTING.md#development-setup)).
- Run LDA scripts from the workspace root (the folder with `meta`): `python <repo>/skills/<skill>/scripts/<script>.py ...`. They read `.env` and `meta` from there.
- LDM bugs: work around them in LDA and keep an issue with Area "Upstream: LDM" and Status Blocked open until LDM ships the fix. The same goes for Liferay bugs (Area "Upstream: Liferay"). That issue is titled "Upstream (LDM): ..." or "Upstream (Liferay): ...", parks in the milestone *Upstream: waiting for a fix* (Target version v1.x), and moves to the next release's milestone once the fix ships, to remove the workaround ([CONTRIBUTING.md, Engineering rules](CONTRIBUTING.md#engineering-rules)).
- Windows with Git Bash: `export MSYS_NO_PATHCONV=1` before passing `/o/...` paths as arguments, or Git Bash rewrites them into file paths.
