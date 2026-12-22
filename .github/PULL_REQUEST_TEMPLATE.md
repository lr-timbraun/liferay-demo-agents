<!-- Target branch: develop. Only release/* and fix/* branches (and, rarely, develop) target master. -->

Closes #
<!-- Several closely related issues: one Closes line each. -->

## What changed and why

<!-- The change in a few sentences, and why it is needed. The issue holds the background; don't repeat it. -->

## How it was tested

- [ ] Audit: `python tests/dry_run_audit.py` passes with no new warnings
- [ ] Lint: `ruff check . && ruff format --check .` passes
- [ ] Unit tests: `python -m pytest tests/unit` passes (CI runs them on Linux, macOS and Windows)

## Live test

<!-- Required, and checked by the live-test check, when the pull request changes the implementation: skills/, lib/lda/,
agents-src/, profiles/, templates/, scripts/, commands/, hooks/ or index.js. Pure documentation, tests and CI are exempt.
Run the changed script, or the agent with the changed skill or instructions, in Claude Code in a test workspace
(CONTRIBUTING.md, "Live verification"). Keep the pull request a draft until this section is filled in.
If the changed code never calls Liferay, write the Liferay version as "not applicable: <reason>".
Gemini CLI checks you could not run go into #166. -->

- [ ] Live test in a test workspace
  - What I ran:
  - Result:
  - Liferay version (see COMPATIBILITY.md):

## Checklist

- [ ] One concern (one issue, or closely related issues each listed with Closes), one branch, Conventional Commit title (`<type>(<scope>): <summary>`)
- [ ] A changelog file `changelog.d/<issue>-<slug>.md`, if users will notice the change (don't edit `CHANGELOG.md`)
- [ ] Docs updated (README, the skill's guides, CONTRIBUTING), if behavior or setup changed
- [ ] No credentials, customer names or private hostnames in code, docs or this description
- [ ] Manifests' version not changed (the development version is stamped automatically)
