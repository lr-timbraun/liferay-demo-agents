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

2. Automated Workspace Refresh & Self-Healing (Unified):
   - Run the unified scaffolding helper from the extension's `scripts/` directory to automatically verify existing portal-ext properties, configure Liferay MCP Server activation flags, recreate any missing specs folders, generate the workspace orchestrator context file with the "Zero-Direct-Code" mandate, and generate/verify the `.env` file:
     `python "<extension_root>/scripts/scaffold-workspace.py" --mode activate`
   - Recover the `LIFERAY_HOST` and active agent admin account by running the shared `lda.env` helper from the project root: `python "<extension_root>/lib/lda/env.py"`. It prints the admin email and target host (never the password). You MUST NOT read or parse the local `.env` file directly; the proxy tools and helper scripts authenticate on their own.

3. Active Container Check & Boot Stack (Synchronous):
   - First, check if the project containers are already running by executing `ldm status` or checking if the `<LIFERAY_HOST>` URL is already responsive and healthy.
   - **Conditional Boot:** If and only if the containers are NOT already running or `<LIFERAY_HOST>` is inaccessible, run `ldm run` inside the current directory to boot the container stack.
     * **CRITICAL:** When booting, you MUST run this command in the foreground and wait for it to exit. Do NOT background the process or use background execution constructs. The command takes 2-5 minutes as LDM blocks until Liferay's health checks pass, so allow it a timeout of at least 10 minutes (if your shell tool accepts a timeout, set it explicitly; short default timeouts will kill the boot).

4. Native Proxy Tool Verification:
   - Once the boot process is complete and Liferay is active, the extension's statically loaded Liferay API Proxy tools (`liferay_get_openapis`, `liferay_get_openapi`, `liferay_call_http_endpoint`) are already active and will automatically connect and route requests to your local container using the active credentials inside `.env` with no restarts or manual MCP registration required!

5. Status & MCP Verification Check:
   - Do NOT start or reset the demo planning phase by default (planning may have already concluded).
   - Inspect the workspace to check the status of the current system (e.g., read `liferay/specs/DEMO_PLAN.md` if it exists, check for specifications in `liferay/specs/`, and scan files inside `liferay/`).
   - Summarize the current state of development clearly (e.g., what has already been planned, built, or deployed, and what milestones are remaining).
   - Present this concise status report to the user and suggest the next logical action (e.g., resuming a specific sub-agent implementation task, validating deployed fragments, etc.), waiting for their direction on how they want to proceed.
