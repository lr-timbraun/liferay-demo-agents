<!-- Target branch: develop. Only release/* and fix/* branches (and, rarely, develop) target master. -->

Closes #
<!-- Several closely related issues: one Closes line each. -->

## What changed and why

<!-- The change in a few sentences, and why it is needed. The issue holds the background; don't repeat it. -->

## How it was tested

- [ ] Audit: `python tests/dry_run_audit.py` passes with no new warnings
- [ ] Lint: `ruff check . && ruff format --check .` passes
- [ ] Unit tests, once they are in CI (#71)
- [ ] Live check against a real Liferay instance, if the change touches a script, a skill's API usage, a spec format or an agent's instructions
  - What I ran:
  - Liferay version (see COMPATIBILITY.md):
  - CLI: Claude Code / Gemini CLI / both

## Checklist

- [ ] One concern (one issue, or closely related issues each listed with Closes), one branch, Conventional Commit title (`<type>(<scope>): <summary>`)
- [ ] A changelog file `changelog.d/<issue>-<slug>.md`, if users will notice the change (don't edit `CHANGELOG.md`)
- [ ] Docs updated (README, the skill's guides, CONTRIBUTING), if behavior or setup changed
- [ ] No credentials, customer names or private hostnames in code, docs or this description
- [ ] Manifests' version not changed (the development version is stamped automatically)
