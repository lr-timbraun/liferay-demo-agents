---
name: init
description: Initialize and scaffold a brand new Liferay LDM project and workspace in the current directory. Only run when the user explicitly invokes /lda:init.
disable-model-invocation: true
---

# Liferay Demo Agents Initialization Protocol

Execute this protocol for a fresh project in the current directory. If the user supplied arguments with the command, take them into account throughout.

**Extension root:** `<extension_root>` below refers to the root folder of the Liferay Demo Agents extension, which is two levels above this skill's directory (this skill lives in `<extension_root>/skills/init/`).

**Asking the user:** Whenever this protocol says to ask the user, use your structured question tool and group the questions exactly as described, one tool call per prompt group. A decision this protocol leaves to the user (installing an update, installing a missing tool) is always such a question, and you wait for the answer before you continue: never only mention it in a progress message and go on. Where a free-text answer is needed, offer sensible suggested values as options and let the user type their own value as a custom answer.

1. Setup Check & Updates (before anything else; nothing is created in this step)
   - **Setup check:** run `python "<extension_root>/lib/lda/setup_check.py"` (up to a minute; it calls `ldm doctor`). It checks every prerequisite once: Python 3.10 or newer as the command `python`, Docker (installed, running, Compose v2, memory), LDM (at least the minimum version in `COMPATIBILITY.md`), mkcert with a trusted root CA, a Java JDK 17 or 21, Blade, Node.js, the Python libraries and Chromium of the browser scripts, and the optional Git and GitHub CLI. Each line that is not `ok` names what it found, what LDA needs and the fix for this operating system. With `--json` it prints the same as JSON (`checks`, each with `status`, `blocking` and `fix` with `kind` and `command`; `auto_fixes` lists the ids LDA may install).
   - **`python` is not found:** the check can't run. Run `python3 --version`; if that works, run the check with `python3` once: it names the fix for the missing `python` command. Otherwise stop and tell the user to install Python 3.10 or newer (Windows: `winget install -e --id Python.Python.3.12`, macOS: `brew install python`, Linux: `sudo apt install python3 python-is-python3`), open a new terminal, start the CLI there and run `/lda:init` again.
   - **Show every problem once:** list all lines that are not `ok` in one message, each with its fix command exactly as printed, before asking anything. Then handle them by the kind of fix:
     * **LDA can run it for you** (`auto`: the LDM installer, `ldm upgrade -y`, `blade update`, the Python libraries, Chromium): these need no admin rights. Ask the user in one question whether to install all of them, and only when they agree run `python "<extension_root>/lib/lda/setup_check.py" --install <ids>` with the ids from `auto_fixes`. It runs the fixes and checks again.
     * **Run it yourself** (`user`: Docker, Java, Blade, Node.js, mkcert, Python) and **needs admin rights** (`admin`: `mkcert -install`, starting the Docker service, `sudo` commands): never run these, not even when the user asks you to; they may need a password, an Administrator terminal or change the trust store. Give the commands as printed and wait until the user says they are done.
     * After LDM, Java, Blade, Node.js or Python was installed, this CLI session still has the old PATH: the check says `not on this terminal's PATH` or still `missing`. Ask the user to open a new terminal, start the CLI there and run `/lda:init` again.
   - **Continue only when the check ends with "every required prerequisite is ready"** (exit code 0): run it again after each round of fixes. Warnings do not stop the protocol (an LDM newer than the tested version or a pre-release, less than 8 GB of Docker memory, Python libraries or Chromium the user did not want, no Git or GitHub CLI); mention each once. Without Git and the GitHub CLI, skip the GitHub question in step 2 (no repository).
   - **Launchers:** where the check prints `call it as ldm.cmd` or `call it as blade.cmd` (Windows launchers that POSIX shells such as Git Bash run only under that name), use that name for every LDM or Blade command in this protocol. Never look for a tool elsewhere on the machine (for example a Blade jar bundled with an IDE plugin) or run it by a full path: a tool that isn't on PATH is a broken setup that would fail again later.
   - **Updates:** once the check passes, run these at the same time (parallel tool calls in one turn): `ldm upgrade --check`, `blade version`, `blade init --list --all` and `python "<extension_root>/lib/lda/liferay_version.py"` (both needed in step 2), and `python "<extension_root>/lib/lda/version.py" --check`.
   - **Liferay Docker Manager (LDM):** `ldm upgrade --check` says whether a newer LDM exists ("A new version of LDM is available: vX.Y.Z") without installing anything. If one is, ask the user whether to install it and run `ldm upgrade -y` when they agree. Every later step runs on the version the user chose. When the offered version is newer than the version LDA was tested with (the setup check names it), say so in the question ("newer than the version LDA was tested with; it should work, but it is untested"), and let the user choose.
   - **LDA itself:** `version.py --check` says whether a newer LDA is published. If it is, ask the user whether to update now, in the same prompt as the other updates, with two options: stop here to update (give the commands it prints; the plugin can't update itself inside this session, so the user runs them and restarts the CLI, then runs `/lda:init` again) or continue on the current version. Continue only after the answer. When it could not check (offline), mention that once and continue.
   - **Blade CLI:** If the `blade version` output indicates a newer version is available, ask the user for permission before running `blade update`.
   - Ask about all available updates (LDA, LDM, Blade) in the same prompt as one group, before the setup questions of step 2, and wait for the answers.

2. Version Retrieval & Sequential User Prompts:
   - **Supported versions:** `liferay_version.py` (step 1) lists the Liferay versions LDA supports and tests (see `COMPATIBILITY.md`), recommended first, each with its exact tag. Check each tag against the `blade init --list --all` output (without `--all`, Blade lists only the newest patch of each quarterly, so a supported version would disappear as soon as Liferay ships the next patch). Leave out a supported version Blade does not offer at all and say so.
   - **Newer patch releases:** If Blade offers a newer patch of a supported quarterly than the supported one (e.g. `dxp-2026.q4.5` while 2026.Q4.4 is supported), mention it in one line under the question: it is newer, but LDA has not tested it yet.
   - **First Prompt (Core Setup):** Ask the user the following questions together:
     * **Local URL:** The preferred local URL for the Liferay instance. Offer suggestions such as `https://localhost` and `https://<project-name>.demo` (derived from the current directory name) and let the user enter their own.
     * **Liferay Version:** Present a multiple-choice list of the supported versions in the order the script printed them, labelled with the version and the reason, the first one marked as recommended (e.g., `2026.Q4.3, latest quarterly (Recommended)`, `2026.Q3.11, previous quarterly`, `2026.Q1.16 LTS`). A custom answer lets the user enter any other version tag from the `blade init --list --all` output (e.g., `dxp-2024.q1.27`).
     * **Unsupported version:** If the user enters a version that is not in the supported list (check it with `python "<extension_root>/lib/lda/liferay_version.py" <tag>`), tell them that LDA does not test this version, so skills may fail on it, and name the supported versions. Ask whether to continue with it or choose a supported one, and continue only after the user confirms.
     * **GitHub Tracking:** A Yes/No choice asking if they want to create a remote GitHub repository to track their workspace source code.
   - **Second Prompt (GitHub Details - Conditional):** If and only if the user answered "Yes" to GitHub Tracking, resolve the active user's GitHub username by running `gh api user --jq .login` (defaulting to "github-username" if not present or authenticated).
     * Resolve the `<project-name>` (derived directly from the current working directory name).
     * Ask a second, separate prompt with the remaining 2 questions (keeping them fully separate so the user can configure either one individually):
       - **Repo Visibility:** A multiple-choice option for `Private` (default) or `Public`.
       - **Repo Path:** The organization/repo path, defaulting exactly to `{github_username}/{project-name}` (e.g., `github-username/test-demo`).
   - **Host name:** once the Local URL is chosen, run `python "<extension_root>/lib/lda/setup_check.py" --only hosts --url <user-provided-url>`. LDA's scripts need the host name to resolve to this machine (only `localhost` always does). If it does not, give the user the hosts entry command it prints and wait: it needs admin rights, so never run it yourself and never edit the hosts file. Run the check again after the user says it is done, and continue only when it passes. On Windows, suggest `.demo` or `.test` instead of a `.local` name.
   - **CRITICAL TAG RESOLUTION:** Resolve and translate any choice selected to the **exact raw version tag** (e.g. `dxp-2026.q4.4` or `dxp-2026.q1.16-lts`). Under no circumstances should the literal words "latest" or "lts" (or labels containing descriptive text like "2026.Q4.3, latest quarterly (Recommended)") be passed as the `<version-tag>` to Blade or LDM.

3. Scaffolding (In-Place & Automated):
   - Run in-place LDM initialization: `ldm init . --tag <version-tag> --host-name <clean-local-domain> -y`
     * Note on directory: You MUST pass `.` as the target directory to initialize in-place and prevent creating a nested folder.
     * Note on host-name: Derive the clean local domain from the Local URL provided by the user (e.g., `321test.demo` if URL is `https://321test.demo`). This is critical to configure Traefik host routing and prevent 404 errors.
     * Note on non-interactivity: You MUST pass the `-y` / `--non-interactive` flag so that LDM initializes headlessly.
   - Run Blade Workspace initialization: `blade init -v <version-tag> liferay` directly inside the current directory to bootstrap a standard Liferay Workspace in a `./liferay/` subdirectory.
   - **Run `ldm init` and `blade init` in parallel** (two tool calls in the same turn): they do not depend on each other. `ldm init` takes about 1–2 minutes, `blade init` about 15 seconds, so give the `ldm init` call a timeout of at least 5 minutes.
   - **Then, once both have finished, run the scaffolding script** (it takes seconds). It cannot run in parallel with them: it reads the admin login from LDM's metadata, adds a flag to the `files/portal-ext.properties` that `ldm init` writes, and writes into `./liferay/`, which `blade init` refuses to use once it contains files.
   - **Unified Workspace Scaffolding Script:** Run the unified python scaffolding script from the extension's `scripts/` directory to automatically verify portal-ext properties, configure Liferay MCP Server activation flags, create specs folders, generate the workspace orchestrator context file with the "Zero-Direct-Code" mandate, setup `.gitignore` exclusions (including `.env` exclusions), and generate the pre-boot `.env` file:
     `python "<extension_root>/scripts/scaffold-workspace.py" --mode init --host <user-provided-url>`

4. Optional GitHub Repository Provisioning:
   - If the user chose to create a GitHub repository, you MUST track *only* the `./liferay/` workspace subdirectory (all AI/IDE config directories and `.env` have already been securely excluded in `./liferay/.gitignore` by the scaffolding script):
     * Change directories into the `./liferay/` folder.
     * Initialize Git locally: `git init`.
     * Add and commit the initial workspace: `git add .` and `git commit -m "Initial commit of Liferay Workspace"`.
     * Create the remote GitHub repository using GitHub CLI:
       `gh repo create <repo-path-or-name> --private` (or `--public` based on input) `--source=. --remote=origin --push`.
     * Ensure default branch is pushed (e.g., `git push -u origin master` or `git push -u origin main`).
     * Return to the main project directory.

5. Boot & Health Verification (Synchronous):
   - Run `ldm run` inside the current directory to launch the containers and boot Liferay.
   - **CRITICAL:** You MUST run this command in the foreground and wait for it to exit. Do NOT background the process or use background execution constructs. The command takes 2-5 minutes as LDM blocks until Liferay's health checks pass, so allow it a timeout of at least 10 minutes (if your shell tool accepts a timeout, set it explicitly; short default timeouts will kill the boot).
   - Once LDM completes and exits successfully, verify that Liferay is accessible at the configured URL.

6. Agent Admin Account Provisioning (Automated Helper):
   - Run the automated Python provisioning helper script from the extension root:
     `python "<extension_root>/scripts/provision-agent-admin.py"`
   - **Unified Proxy Accessibility:** Once the Shirley Temple account is successfully provisioned, the extension's Liferay API proxy is already active: it forwards the agents' MCP calls to Liferay's MCP server (`/o/mcp`) with the updated credentials in `.env`, with no restart or manual MCP registration. On the 2026.Q1 LTS it offers no tools, and agents use the skill scripts.

7. Preflight (read-only): run `python "<extension_root>/scripts/preflight.py"` from the project root. It confirms that every required feature flag, setting and API is active, and warns (without failing) when the Liferay version is not one LDA supports, which is expected when the user confirmed such a version in step 2. If it reports problems, show them with the fixes it names and resolve them before planning (for a restart, run `ldm restart -y` in the foreground with a timeout of at least 10 minutes, then run the preflight again). When it names the search clause limit repair (`search_engine.py --repair`), tell the user that it restarts the search container every LDM project on this machine shares (searches pause for about a minute) and run it in the foreground, then run the preflight again.

8. Image provider: follow the "Image provider" section of the `settings` skill (`<extension_root>/skills/settings/SKILL.md`). It checks which image providers work and confirms the choice with the user when none or several work.

9. Plan: Transition directly into Centralized Planning (Phase 1) to begin demo building.
