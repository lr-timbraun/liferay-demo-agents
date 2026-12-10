---
name: upgrade
description: Upgrade an LDA demo workspace to a newer Liferay DXP version - snapshot first, settings, LDM database upgrade, client extensions rebuilt, read-only checks of the demo - and roll it back from the snapshot. Only run when the user explicitly invokes /lda:upgrade or agrees to the upgrade /lda:resume recommends.
disable-model-invocation: true
---

# Liferay Upgrade Protocol

Moves the current demo workspace to a newer Liferay DXP version and checks that the demo still works. If the user supplied arguments with the command (for example a target version), take them into account throughout.

**Extension root:** `<extension_root>` below is the root folder of the Liferay Demo Agents extension, two levels above this skill's directory (this skill lives in `<extension_root>/skills/upgrade/`). Run every command from the workspace root (the folder with LDM's `meta`).

**Asking the user:** Whenever this protocol says to ask the user, use your structured question tool.

## What the upgrade does

`scripts/upgrade_workspace.py --to <version>` runs these steps and stops at the first one that fails:

1. Checks: the target is newer than the workspace's version (downgrades and the same version are refused), it is a version LDA supports (`COMPATIBILITY.md`) unless the user confirmed another one, and `ldm` is installed.
2. An LDM snapshot of the current state, named after the source version: `pre_upgrade_<version>_<date>_<time>`.
3. The workspace settings: the scaffold's feature flags and OSGi configurations, and `liferay.workspace.product` in `liferay/gradle.properties`.
4. `ldm run --tag <version> --upgrade-db`: LDM switches to the new image and Liferay upgrades the database while it starts.
5. Every client extension in `liferay/client-extensions/` is rebuilt and redeployed with its skill's script (custom elements, global CSS, global JS, microservices).
6. The preflight, then read-only checks of the demo: every page layout in `liferay/specs/pages/` resolves against Liferay (the page script's `--dry-run`), every page, master page and display page template exists, every content page answers, and the start URL of `liferay/specs/DEMO_PLAN.md` ("Before the Demo") answers. Nothing else is redeployed: the demo's content, users and settings stay as the database upgrade left them.
7. A summary of what passed and what failed. When a step after the snapshot failed, it prints the rollback command.

`--rollback <snapshot>` restores the snapshot with `ldm restore`, sets the source version back in `liferay/gradle.properties`, boots Liferay on the source version without a database upgrade, rebuilds the client extensions and runs the same checks.

## Protocol

1. **Status.** Run `python "<extension_root>/skills/upgrade/scripts/upgrade_workspace.py" --status`. It prints JSON with the workspace's version (`current`), whether it is supported, the supported versions and the recommended target (`recommended`, `recommended_tag`).
2. **Target.** If the user named a version, use it. Otherwise ask the user which version to upgrade to: the recommended target first, marked as recommended, then the other supported versions newer than the current one. A custom answer may name any other version.
   - If no supported version is newer than the current one, say so and stop: downgrades are not supported.
   - If the user picks a version LDA does not support, tell them that it is untested, so skills may fail on it, and name the supported versions. Continue only if the user confirms, and then add `--allow-unsupported` to the commands below.
3. **Check.** Run `python "<extension_root>/skills/upgrade/scripts/upgrade_workspace.py" --to <version> --check`. If it refuses, show its reasons and go back to step 2.
4. **Consent.** Unless the user has just agreed to this upgrade (for example in `/lda:resume`), tell them in two or three lines what will happen: a snapshot first, Liferay is down during the database upgrade (several minutes, longer for a large demo), the client extensions are rebuilt, and the snapshot allows a rollback. Ask the user to confirm. Never upgrade without the user's consent.
5. **Upgrade.** Run `python "<extension_root>/skills/upgrade/scripts/upgrade_workspace.py" --to <version>` in the foreground and wait for it to exit: do not background it. It can take 30 minutes or more, so give it a timeout of at least 60 minutes (if your shell tool accepts a timeout, set it explicitly; a short default timeout kills the upgrade halfway).
6. **Report.** Show the summary: the versions, what passed, and every failure with its detail.
   - All passed: tell the user the demo runs on the new version and keep the snapshot name in the report. If `liferay/specs/PROJECT_STATE.md` exists, add a handoff note with the upgrade (versions, date, snapshot).
   - Something failed: ask the user whether to roll back now (recommended when Liferay does not boot, the preflight fails or pages fail) or to keep the new version and fix the failures. To roll back, run the rollback command the summary printed, in the foreground with the same timeout, and report its summary. To keep the new version, hand each failing component to its sub-agent, as the orchestrator's rule "Delegate Diagnoses" describes.
7. **Snapshots.** Snapshots take disk space. Tell the user that `ldm snapshot --delete <name>` removes the upgrade snapshot once the demo has been checked on the new version.

## Rules

- Never edit `meta`, `docker-compose.yml` or LDM's folders yourself; the script and LDM change them.
- Never run the upgrade during a build (Phase 2) or a test run (Phase 3): finish or stop the current work first.
- If the script stops because of an LDM or Liferay error, show its last lines and do not try workarounds of your own; offer the rollback.
