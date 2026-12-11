---
name: resume
description: Resume demo development inside an already configured Liferay Demo Agent (LDA) workspace. Only run when the user explicitly invokes /lda:resume.
disable-model-invocation: true
---

# Liferay Demo Agents Resume Protocol

Execute this protocol for the current project. If the user supplied arguments with the command, take them into account throughout.

**Extension root:** `<extension_root>` below refers to the root folder of the Liferay Demo Agents extension, which is two levels above this skill's directory (this skill lives in `<extension_root>/skills/resume/`).

**Asking the user:** Whenever this protocol says to ask the user, use your structured question tool.

1. Verify Core Tooling & Check Updates:
   - **Blade CLI:** Run `blade version` to get the current version. If the output indicates a newer version is available, you MUST explicitly ask the user for permission before running `blade update`.
   - **Liferay Docker Manager (LDM):** Run `ldm upgrade --check` (`ldm --version` alone does not say whether an update exists). If it reports a new version, ask the user right away whether to install it and run `ldm upgrade -y` before any other LDM command. Run this check in parallel with the other version checks.
   - **Python Availability:** Run `python --version`. Ensure the active version is **Python 3.10 or higher** to support LDM's internal handlers, Playwright testing, and automated Python helpers.
   - **A required tool is missing:** on Windows, Blade installed with jpm is the launcher `blade.cmd`, which POSIX shells such as Git Bash run only under that name: if `blade` is not found there, run `blade.cmd version` once, and if that works, use `blade.cmd` for every Blade command in this protocol. Otherwise, if `blade`, `ldm` or `python` is not found ("command not found", "is not recognized"), stop here and tell the user which tool is missing and how to install it; continue only after they have installed it and opened a new terminal. Never look for the tool elsewhere on the machine (for example a Blade jar bundled with an IDE plugin) or run it by a full path: a tool that isn't on PATH is a broken setup that would fail again later. Install instructions: Blade CLI (https://learn.liferay.com/w/dxp/development/tooling/blade-cli; macOS and Linux: `curl -L https://raw.githubusercontent.com/liferay/liferay-blade-cli/master/cli/installers/local | sh`, Windows: the Liferay Project SDK installer from that page; Blade needs a Java JDK), LDM (https://github.com/peterrichards-lr/liferay-docker-manager), Python 3.10 or higher (https://www.python.org/downloads/).

2. Automated Workspace Refresh & Self-Healing (Unified):
   - Run the unified scaffolding helper from the extension's `scripts/` directory to automatically verify existing portal-ext properties, configure Liferay MCP Server activation flags, recreate any missing specs folders, refresh the plugin's orchestrator files (`ORCHESTRATOR.md`, the CLI addenda, `SWARM_REGISTRY.md`; `ORCHESTRATOR.local.md` is the user's and stays untouched), set the required feature flags and settings, and generate/verify the `.env` file. If it prints `RESTART REQUIRED`, the preflight in step 5 tells whether a restart is still needed:
     `python "<extension_root>/scripts/scaffold-workspace.py" --mode activate`
   - Recover the `LIFERAY_HOST` and active agent admin account by running the shared `lda.env` helper from the project root: `python "<extension_root>/lib/lda/env.py"`. It prints the admin email and target host (never the password). You MUST NOT read or parse the local `.env` file directly; the proxy tools and helper scripts authenticate on their own.

3. Active Container Check & Boot Stack (Synchronous):
   - First, check if the project containers are already running by executing `ldm status` or checking if the `<LIFERAY_HOST>` URL is already responsive and healthy.
   - **Conditional Boot:** If and only if the containers are NOT already running or `<LIFERAY_HOST>` is inaccessible, run `ldm run` inside the current directory to boot the container stack.
     * **CRITICAL:** When booting, you MUST run this command in the foreground and wait for it to exit. Do NOT background the process or use background execution constructs. The command takes 2-5 minutes as LDM blocks until Liferay's health checks pass, so allow it a timeout of at least 10 minutes (if your shell tool accepts a timeout, set it explicitly; short default timeouts will kill the boot).

4. Native Proxy Tool Verification:
   - Once the boot process is complete and Liferay is active, the extension's statically loaded Liferay API Proxy tools (`liferay_get_openapis`, `liferay_get_openapi`, `liferay_call_http_endpoint`) are already active and will automatically connect and route requests to your local container using the active credentials inside `.env` with no restarts or manual MCP registration required!

5. Preflight (read-only):
   - From the project root, run `python "<extension_root>/scripts/preflight.py"`. It checks the admin login, every required feature flag (active, not only written), the fragment propagation setting, the APIs the builder scripts use, search, and the available languages.
   - If it reports problems, show them with the fixes it names. When the fix is a restart (a flag or setting written but not active, or the APIs answering 404 while pages work), ask the user whether to run `ldm restart -y` now (foreground, timeout of at least 10 minutes), then run the preflight again. Do not continue to step 6 while the preflight fails, unless the user tells you to.

6. Liferay Version:
   - Run `python "<extension_root>/skills/upgrade/scripts/upgrade_workspace.py" --status`. It prints JSON with the workspace's Liferay version (`current`), whether LDA supports it (`is_supported`), the supported versions and a recommended upgrade target (`recommended`).
   - If `recommended` is empty, say nothing about the version and continue with step 7. (A version that is unsupported but newer than every supported one has no target: the preflight already warned about it.)
   - Otherwise tell the user in two or three lines: the workspace runs `current`, which LDA no longer supports, or for which a newer patch release is supported (the `message` field says which); the recommended target; and what the upgrade does: it takes a snapshot first, upgrades Liferay and its database and checks the demo, and the snapshot allows a rollback. Then ask the user whether to upgrade now, with "Upgrade to <recommended>" as the first option, marked as recommended, and "Not now" as the second.
   - If the user agrees, read `<extension_root>/skills/upgrade/SKILL.md` and follow its protocol from step 3 with the recommended target (the user's answer is the consent of its step 4), then continue with step 7.
   - If the user declines, continue with step 7 and do not bring the upgrade up again in this session. Never upgrade without the user's consent.

7. Project State & Next Action:
   - Read `liferay/specs/PROJECT_STATE.md`. It records the phase, the next action and handoff notes, written by the previous session at a phase boundary. Do not inspect the rest of the workspace to reconstruct the state: trust the file.
   - Tell the user in two or three lines where the project stands and what you will continue with (its "Next action"), including any handoff note that affects it. Then ask the user to confirm, using your structured question tool, with the next action as the first option. Start only after the user confirms; if they choose something else, follow their direction.
   - When the next action is "Start Phase 2: build", continue with Phase 2 of `ORCHESTRATOR.md`: read `liferay/specs/IMPLEMENTATION_PLAN.md` and delegate the open tasks in dependency order.
   - **No state file** (projects created before LDA wrote one): inspect the workspace instead: read `liferay/specs/DEMO_PLAN.md` and `liferay/specs/IMPLEMENTATION_PLAN.md` if they exist and check which specs exist in `liferay/specs/`. Summarize what has been planned, built and deployed, suggest the next action, and wait for the user's direction. Write `liferay/specs/PROJECT_STATE.md` once the user has chosen.
