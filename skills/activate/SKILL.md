---
name: activate
description: Activate and convert an existing local LDM project directory into a full Liferay Demo Agent (LDA) workspace. Only run when the user explicitly invokes /lda:activate.
disable-model-invocation: true
---

# Liferay Demo Agents Activation Protocol

Execute this protocol to convert an existing plain LDM project in the current directory into a full LDA workspace. If the user supplied arguments with the command, take them into account throughout.

**Extension root:** `<extension_root>` below refers to the root folder of the Liferay Demo Agents extension, which is two levels above this skill's directory (this skill lives in `<extension_root>/skills/activate/`).

**Already activated?** If `ORCHESTRATOR.md` already exists in the current directory, this project is already an LDA workspace. Stop immediately without changing anything and tell the user to run `/lda:resume` instead.

**Asking the user:** Whenever this protocol says to ask the user, use your structured question tool and group the questions exactly as described, one tool call per prompt group. A decision this protocol leaves to the user (installing an update, installing a missing tool) is always such a question, and you wait for the answer before you continue: never only mention it in a progress message and go on. Where a free-text answer is needed, offer sensible suggested values as options and let the user type their own value as a custom answer.

1. Verify Core Tooling & Check Updates
   - **Blade CLI:** Run `blade version` to get the current version. If the output indicates a newer version is available, you MUST explicitly ask the user for permission before running `blade update`.
   - **Liferay Docker Manager (LDM):** Run `ldm upgrade --check` (`ldm --version` alone does not say whether an update exists). If it reports a new version, ask the user right away whether to install it and run `ldm upgrade -y` before any other LDM command. Run this check in parallel with the other version checks. Also run `python "<extension_root>/lib/lda/version.py" --check` in parallel as well: it says whether a newer LDA is published. If it is, ask the user whether to update now, in the same prompt as the other updates, with two options: stop here to update (give the commands it prints; the plugin can't update itself inside this session, so the user runs them and restarts the CLI) or continue on the current version. Continue only after the answer. When it could not check (offline), mention that once and continue. Also run `python "<extension_root>/lib/lda/ldm_version.py"` (in parallel): it prints the minimum LDM version LDA needs, the version LDA was tested with, and the installed one. If the installed LDM is older than the minimum, the update is required, not optional: tell the user LDA does not work with it and stop until it is updated. When the offered version is newer than the tested one, say so in the question ("newer than the version LDA was tested with; it should work, but it is untested"), and let the user choose.
   - **Python Availability:** Run `python --version`. Ensure the active version is **Python 3.10 or higher** to support LDM's internal handlers, Playwright testing, and automated Python helpers.
   - **Browser and PDF Tools:** Run `python "<extension_root>/skills/browser-use/scripts/browse.py" --setup` in parallel with the other checks. It says whether Playwright, its Chromium and pypdf are installed, which the Phase 3 scene tests and reading pages rendered by JavaScript or PDFs need. If something is missing, ask the user whether to install it, with the commands it prints, and run them when they agree; continue either way.
   - **A required tool is missing:** on Windows, Blade installed with jpm is the launcher `blade.cmd`, which POSIX shells such as Git Bash run only under that name: if `blade` is not found there, run `blade.cmd version` once, and if that works, use `blade.cmd` for every Blade command in this protocol. Otherwise, if `blade`, `ldm` or `python` is not found ("command not found", "is not recognized"), stop here and tell the user which tool is missing and how to install it; continue only after they have installed it and opened a new terminal. Never look for the tool elsewhere on the machine (for example a Blade jar bundled with an IDE plugin) or run it by a full path: a tool that isn't on PATH is a broken setup that would fail again later. Install instructions: Blade CLI (https://learn.liferay.com/w/dxp/development/tooling/blade-cli; macOS and Linux: `curl -L https://raw.githubusercontent.com/liferay/liferay-blade-cli/master/cli/installers/local | sh`, Windows: the Liferay Project SDK installer from that page; Blade needs a Java JDK), LDM (https://github.com/peterrichards-lr/liferay-docker-manager), Python 3.10 or higher (https://www.python.org/downloads/).

2. Project Audit & URL Extraction:
   - Verify the current folder contains an existing LDM project (has `docker-compose.yml` or `meta`). Extract the project name (CWD name) and Liferay tag.
   - **SSL Requirement:** LDA always runs Liferay over SSL. Read the local `meta` file; if its `ssl` value is not "true", stop and tell the user that LDA requires the LDM project to have SSL enabled.
   - **Automated URL Extraction:** Do NOT ask the user to choose or input the URL. The scaffolding script (step 4) derives `LIFERAY_HOST` from `meta` and prints it as `Resolved LIFERAY_HOST: ...`; use that value wherever this protocol refers to `<LIFERAY_HOST>`.

3. Sourcing Optional Repo Tracking:
   - **First Prompt (Core Sourcing):** First ask the user a Yes/No question: do they want to create a remote GitHub repository to track their workspace source code?
   - **Second Prompt (GitHub Details - Conditional):** If and only if the user answered "Yes" to GitHub tracking, resolve the active user's GitHub username by running `gh api user --jq .login` (defaulting to "github-username" if not present or authenticated).
     * Resolve the `<project-name>` (derived directly from the current working directory name).
     * Ask a second, separate prompt with the remaining 2 questions (keeping them fully separate so the user can configure either one individually):
       - **Repo Visibility:** A multiple-choice option for `Private` (default) or `Public`.
       - **Repo Path:** The organization/repo path, defaulting exactly to `{github_username}/{project-name}` (e.g., `github-username/test-demo`).

4. Workspace Scaffolding & Configuration Orchestrator (Automated Script):
   - Run Blade Workspace initialization if `./liferay/` does not exist: `blade init -v <extracted-tag> liferay` directly inside the current directory to scaffold a standard Liferay Workspace in a `./liferay/` subdirectory.
   - **Unified Workspace Scaffolding Script:** Run the unified scaffolding helper from the extension's `scripts/` directory to automatically verify existing portal-ext properties, configure Liferay MCP Server activation flags, create specs folders, generate the workspace orchestrator context file with the "Zero-Direct-Code" mandate, setup `.gitignore` exclusions (including `.env` exclusions), and generate/update the `.env` file:
     `python "<extension_root>/scripts/scaffold-workspace.py" --mode activate`

5. Optional GitHub Repository Provisioning:
   - If the user chose to create a GitHub repository, you MUST track *only* the `./liferay/` workspace subdirectory (all AI/IDE config directories and `.env` have already been securely excluded in `./liferay/.gitignore` by the scaffolding script):
     * Change directories into the `./liferay/` folder.
     * Initialize Git locally: `git init`.
     * Add and commit the initial workspace: `git add .` and `git commit -m "Initial commit of Liferay Workspace"`.
     * Create the remote GitHub repository using GitHub CLI:
       `gh repo create <repo-path-or-name> --private` (or `--public` based on input) `--source=. --remote=origin --push`.
     * Ensure default branch is pushed (e.g., `git push -u origin master` or `git push -u origin main`).
     * Return to the main project directory.

6. Active Container Check, Boot & Health Verification (Synchronous):
   - First, check if the project containers are already running by executing `ldm status` or checking if the `<LIFERAY_HOST>` URL is already responsive and healthy.
   - **Conditional Boot:** If and only if the containers are NOT already running or `<LIFERAY_HOST>` is inaccessible, run `ldm run` inside the current directory to boot the stack.
     * **CRITICAL:** When booting, you MUST run `ldm run` in the foreground and wait for it to exit. Do NOT background the process or use background execution constructs. The command takes 2-5 minutes, so allow it a timeout of at least 10 minutes (if your shell tool accepts a timeout, set it explicitly; short default timeouts will kill the boot).
   - Once LDM is active (either because boot was skipped as already active, or because it booted successfully), verify that the Liferay instance is healthy and accessible at `<LIFERAY_HOST>`.

7. Agent Admin Account Provisioning (Automated Helper):
   - Run the automated Python provisioning helper script from the extension root:
     `python "<extension_root>/scripts/provision-agent-admin.py"`
   - **Unified Proxy Accessibility:** Once the Shirley Temple account is successfully provisioned, the extension's statically loaded Liferay API Proxy tools (`liferay_get_openapis`, `liferay_get_openapi`, `liferay_call_http_endpoint`) are already active and will automatically connect and route requests to your local container using the updated credentials in `.env` with no restarts or manual MCP registration required!

8. Preflight (read-only): run `python "<extension_root>/scripts/preflight.py"` from the project root. It confirms that every required feature flag, setting and API is active. The scaffold may have added flags or settings to a project that was already running: if the preflight asks for a restart, tell the user why and run `ldm restart -y` in the foreground (timeout of at least 10 minutes), then run the preflight again. Resolve any other problem it reports before planning. When it names the search clause limit repair (`search_engine.py --repair`), tell the user that it restarts the search container every LDM project on this machine shares (searches pause for about a minute) and run it in the foreground, then run the preflight again.

9. Image provider: follow the "Image provider" section of the `settings` skill (`<extension_root>/skills/settings/SKILL.md`). It checks which image providers work and confirms the choice with the user when none or several work.

10. Boot & Begin Implementation: Once the container is running and the Shirley Temple agent account is verified functional and saved in `.env`, do NOT stop or hand off to the user. Immediately transition into Centralized Planning (Phase 1) and begin implementation for the requested demo in the same window/session.
