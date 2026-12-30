---
name: upgrade
description: Upgrade an LDA demo workspace to a newer Liferay DXP version - snapshot first, settings, LDM database upgrade, read-only checks of the demo - and roll it back from the snapshot. Only run when the user explicitly invokes /lda:upgrade or agrees to the upgrade /lda:resume recommends.
disable-model-invocation: true
---

# Liferay Upgrade Protocol

Moves the current demo workspace to a newer Liferay DXP version and checks that the demo still works. If the user supplied arguments with the command (for example a target version), take them into account throughout.

**Extension root:** `<extension_root>` below is the root folder of the Liferay Demo Agents extension, two levels above this skill's directory (this skill lives in `<extension_root>/skills/upgrade/`). Run every command from the workspace root (the folder with LDM's `meta`).

**Asking the user:** Whenever this protocol says to ask the user, use your structured question tool.

## What the upgrade does

`scripts/upgrade_workspace.py --to <version>` runs these steps and stops at the first one that fails:

1. Checks: the target is newer than the workspace's version (downgrades and the same version are refused), it is a version LDA supports (`COMPATIBILITY.md`) unless the user confirmed another one, and `ldm` is installed.
2. A snapshot of the current state: LDM stops Liferay, takes a snapshot named after the source version (`pre_upgrade_<version>_<date>_<time>`) and starts Liferay again. The script checks that the snapshot includes the database and the search index.
3. The workspace settings: the scaffold's feature flags and OSGi configurations, and `liferay.workspace.product` in `liferay/gradle.properties`.
4. The project stops, and `ldm run --tag <version> --upgrade-db` boots the new image; Liferay upgrades the database while it starts.
5. The preflight, then read-only checks of the demo:
   - **Components.** Every component file in `liferay/` is compared with Liferay by its deploy script's `--verify`, in dependency order: sites, style books, fragment sets, taxonomy, roles, users, object definitions, workflows, object entries, content, Collections, data sets, product categories and catalogs, and after the pages the navigation menus and `liferay/instance.json`. Each gets one line: *matches*; *differs*, with the differences the script names (a difference fails the check); *fails its script's checks* when the file itself breaks a rule its skill added since it was written (it was not compared; the file needs its component's sub-agent); or *not verified* when its script has no `--verify` mode yet.
   - **Client extensions.** Liferay serves every file of every deployed frontend client extension. Every microservice is compared with its project by its deploy script's read-only `--verify` (current build, OAuth scope grants, routes, container, payment methods, reachability); what differs is fixed with `--repair` or the plain deploy, as the line says.
   - **Pages.** Every page layout in `liferay/specs/pages/` matches its page (the page script's `--verify`), every page, master page and display page template exists, and every content page answers.
   - **Start URL.** The start URL of `liferay/specs/DEMO_PLAN.md` ("Before the Demo") answers.

   Nothing is redeployed: the demo's content, users, settings and client extensions stay as the database upgrade left them.
6. A summary of what passed and what failed. When a step after the snapshot failed, it prints the rollback command. A failing client extension comes with the skill command that redeploys it.

   A component that differs right after an upgrade usually differed before it too (someone changed it in Liferay during a demo), or the upgrade changed how Liferay stores it. Either way the difference lines name the item and the field.

`--rollback <snapshot>` sets the source version back in `liferay/gradle.properties` (LDM reads it while restoring), stops the project, restores the snapshot with `ldm restore`, boots Liferay on the source version without a database upgrade and runs the same checks. `--verify` runs only the checks.

### How LDM behaves during an upgrade

Checked with LDM 2.27.6 (the script handles each point):

- LDM changes the image only of a stopped project: `ldm run --tag` on a running project fails with "already running".
- `ldm snapshot` of a running project stops Liferay for the copy and starts it again, so the database, the document library and the search index come from one moment. Of a stopped project it dumps the database but skips the search index without saying so, because it doesn't start LDM's shared search container. The script snapshots the running project and refuses a snapshot whose `meta` lacks the database or the search index.
- Booting the older image after a restore needs no `--force-downgrade`.
- `ldm run` reports Liferay ready before the container's health check passes, and LDM's proxy routes to the container only after that: for a few minutes after a boot (longer after a database upgrade) the site answers the proxy's 404. The script waits until the home page answers (up to 15 minutes) before it checks anything.
- Deployed frontend client extensions (their zips in `osgi/modules/`) survive the image change and keep working: they hold static files, nothing compiled against a Liferay version, so they are not rebuilt. Microservices run in their own containers; the preflight checks their state and OAuth scope grants, which Liferay can drop when it starts.

## Protocol

1. **Status.** Run `python "<extension_root>/skills/upgrade/scripts/upgrade_workspace.py" --status`. It prints JSON with the workspace's version (`current`), whether it is supported, the supported versions and the recommended target (`recommended`, `recommended_tag`).
2. **Target.** If the user named a version, use it. Otherwise ask the user which version to upgrade to: the recommended target first, marked as recommended, then the other supported versions newer than the current one. A custom answer may name any other version.
   - If no supported version is newer than the current one, say so and stop: downgrades are not supported.
   - If the user picks a version LDA does not support, tell them that it is untested, so skills may fail on it, and name the supported versions. Continue only if the user confirms, and then add `--allow-unsupported` to the commands below.
3. **Check.** Run `python "<extension_root>/skills/upgrade/scripts/upgrade_workspace.py" --to <version> --check`. If it refuses, show its reasons and go back to step 2.
4. **Consent.** Unless the user has just agreed to this upgrade (for example in `/lda:resume`), tell them in two or three lines what will happen: a snapshot first, Liferay is down from the snapshot until the end of the database upgrade (10 to 20 minutes, longer for a large demo), the demo is then checked without changes, and the snapshot allows a rollback. Ask the user to confirm. Never upgrade without the user's consent.
5. **Upgrade.** Run `python "<extension_root>/skills/upgrade/scripts/upgrade_workspace.py" --to <version>` in the foreground and wait for it to exit: do not background it. It can take 30 minutes or more, so give it a timeout of at least 60 minutes (if your shell tool accepts a timeout, set it explicitly; a short default timeout kills the upgrade halfway).
6. **Report.** Show the summary: the versions, what passed, and every failure with its detail.
   - All passed: tell the user the demo runs on the new version and keep the snapshot name in the report. If `liferay/specs/IMPLEMENTATION_PLAN.md` exists, add a handoff note with the upgrade: `python "<extension_root>/skills/demo-planning/scripts/set_status.py" --note "Upgraded from <old> to <new> on <date>; snapshot <name>"`.
   - Something failed: ask the user whether to roll back now (recommended when Liferay does not boot, the preflight fails, pages fail or many components differ) or to keep the new version and fix the failures. A client extension that is not served can usually be fixed without a rollback by the redeploy command the summary names. To roll back, run the rollback command the summary printed, in the foreground with the same timeout, and report its summary. To keep the new version, hand each failing component to its sub-agent, as the orchestrator's rule "Delegate Diagnoses" describes.
7. **Snapshots.** Snapshots take disk space. Tell the user that `ldm snapshot --delete <name>` removes the upgrade snapshot once the demo has been checked on the new version.

## Rules

- Never edit `meta`, `docker-compose.yml` or LDM's folders yourself; the script and LDM change them.
- Never run the upgrade during a build (Phase 2) or a test run (Phase 3): finish or stop the current work first.
- If the script stops because of an LDM or Liferay error, show its last lines and do not try workarounds of your own; offer the rollback.
