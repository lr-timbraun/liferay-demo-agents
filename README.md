# Liferay Demo Agent Framework

> ℹ️ **Community project:** LDA is **not** an official Liferay product and is **not supported by Liferay**. Please don't contact Liferay Support about it; report problems in this repository's [issues](https://github.com/lr-timbraun/liferay-demo-agents/issues). See [About this project](#ℹ️-about-this-project).

> ⚠️ **Gemini CLI is not actively maintained.** Google has deprecated Gemini CLI. LDA still ships the Gemini CLI extension and it may keep working, but changes are only required to be tested in Claude Code; Gemini CLI is tested when it is available, without blocking anything. Open Gemini CLI checks are collected in [#166](https://github.com/lr-timbraun/liferay-demo-agents/issues/166). Use Claude Code for new projects.

This repository houses the configuration, specialized agent personas, custom skills, and local automation scripts designed for **Claude Code** (and, unmaintained, **Gemini CLI**) to automate the development, packaging, and validation of Liferay DXP demonstrations locally using **Liferay Docker Manager (LDM)** and **Blade CLI**.

It is tailored specifically for building visually stunning, "Boardroom Ready" proof-of-concepts and demos with speed, consistency, and structural integrity.

---

## 🚀 Key Features

*   **Orchestrator/Sub-Agent Workflow:** Separates strategic planning (Phase 1) from granular implementation (Phase 2) and final delivery/validation (Phase 3).
*   **Specialized Agent Personas:** Dedicated sub-agents, each with its own skills, for the building blocks of a Liferay demo (see the [Swarm Registry](templates/SWARM_REGISTRY.md)).
*   **Concurrently Isolated Execution:** Sub-agents are restricted to their assigned directories, enabling multiple agents to run in parallel without file collisions.
*   **Automated Deployment Scripts:** Deploy-and-verify scripts for every buildable item (sites, design libraries, Style Books, fragments, pages, content, objects, users, catalogs and more), plus a script that compiles and hot-deploys client extensions.
*   **Liferay API Proxy:** A small Node MCP server, with no dependencies, that forwards every MCP call to Liferay's own MCP server (`/o/mcp`) on your LDM instance. It signs in with the agent admin from your local `.env`, read at every call, so a refreshed login needs no session restart. Agents find an API operation with `getToolSetsPage` and the tool summaries and run it with `postToolSetToolSetNameToolInvoke`. Liferay's server masks email addresses in its answers (`[EMAIL_ADDRESS]`). LDA switches the server on (flag LPD-63311 and its configuration). On the 2026.Q1 LTS the server's tools cannot reach Liferay from inside the LDM container, so the proxy offers none there, and agents use the skill scripts.
*   **End-to-End Persona Validation:** Clicks through the approved storyboard (`liferay/specs/DEMO_PLAN.md`) in a headless browser on the live site like a real presenter, capturing screenshots at every checkpoint.

---

## 📥 Installation & Linking

LDA works with **Claude Code** (as the `lda` plugin). It is also still available for **Gemini CLI** (as the `liferay-demo-agents` extension), but that is not actively maintained (see the note at the top). Both share the same agents, skills, scripts, and Liferay API proxy.

LDA has two channels:

*   **Releases** (recommended) come from the `master` branch. They change only when a new version is released (see [CHANGELOG.md](CHANGELOG.md)).
*   **Development builds** come from the `develop` branch and change with every merged change. Use them only if you want to try unreleased work, and choose them explicitly as shown below.
*   **Release candidates** are tagged builds of an upcoming release, published before it so that it can be tested, for example `v1.1.0-rc.1`. They are listed as pre-releases on the [Releases](https://github.com/lr-timbraun/liferay-demo-agents/releases) page and show the version `X.Y.Z-dev.<n>`. Install one only if you were asked to test it.

All commands below run in a terminal and are the same on Windows, macOS and Linux.

### Claude Code

**Install a release:**
```bash
claude plugin marketplace add lr-timbraun/liferay-demo-agents
claude plugin install lda@liferay-demo-agents
```

**Install a development build instead** (the `#develop` selects the branch):
```bash
claude plugin marketplace add lr-timbraun/liferay-demo-agents#develop
claude plugin install lda@liferay-demo-agents
```
**Install a release candidate instead** (put the tag of the candidate after the `#`):
```bash
claude plugin marketplace add lr-timbraun/liferay-demo-agents#v1.0.0-rc.1
claude plugin install lda@liferay-demo-agents
```
A release candidate stays installed until you switch: *Update* below keeps the same tag. To move to the next candidate or back to releases, switch channels.

To switch channels later, remove the marketplace with `claude plugin marketplace remove liferay-demo-agents` and add it again without a suffix (releases), with `#develop` or with the tag of a release candidate, then install `lda@liferay-demo-agents` again.

**Update** (both steps are needed: the first refreshes the marketplace, the second updates the plugin), then restart Claude Code. `/lda:init`, `/lda:resume`, `/lda:activate` and the preflight tell you when a newer LDA is published:
```bash
claude plugin marketplace update liferay-demo-agents
claude plugin update lda@liferay-demo-agents
```

**Verify:** `claude plugin list` shows `lda` with its version, and `claude mcp list` shows the `liferay-api-proxy` server.

**Load a local clone** (if you develop LDA): start Claude Code from your demo project with the plugin directory pointing at your clone:
```bash
git clone https://github.com/lr-timbraun/liferay-demo-agents.git
claude --plugin-dir /path/to/liferay-demo-agents
```

### Gemini CLI

> ⚠️ Not actively maintained: Google has deprecated Gemini CLI. LDA is tested there only when it is available, never as a requirement ([#166](https://github.com/lr-timbraun/liferay-demo-agents/issues/166)).

**Install a release:**
```bash
gemini extensions install https://github.com/lr-timbraun/liferay-demo-agents
```

**Install a development build instead:**
```bash
gemini extensions install https://github.com/lr-timbraun/liferay-demo-agents --ref develop
```

**Install a release candidate instead** (the tag of the candidate after `--ref`). To move to the next candidate or back to releases, uninstall it with `gemini extensions uninstall liferay-demo-agents` and install again:
```bash
gemini extensions install https://github.com/lr-timbraun/liferay-demo-agents --ref v1.0.0-rc.1
```

**Update:**
```bash
gemini extensions update liferay-demo-agents
```

**Verify:** `gemini extensions list` shows `liferay-demo-agents` with its version.

**Link a local clone** (if you develop LDA), so changes are picked up in new sessions:
```bash
git clone https://github.com/lr-timbraun/liferay-demo-agents.git
cd liferay-demo-agents
gemini extensions link .
```

---

## 🛠️ Project Setup & Prerequisites

### 1. Prerequisites
`/lda:init` starts with a setup check (`lib/lda/setup_check.py`) before it creates anything: it reports each missing or too old prerequisite once, with its fix for your operating system. With your consent it installs what needs no admin rights (LDM, the Python libraries, Chromium); everything else it prints for you to run, and waits. You can run the same check yourself at any time:

```bash
python <path-to-lda>/lib/lda/setup_check.py
```

What LDA needs, and how to install it (Windows uses [winget](https://learn.microsoft.com/windows/package-manager/winget/), macOS [Homebrew](https://brew.sh), Linux the commands of Debian and Ubuntu; use your distribution's package manager otherwise):

| Prerequisite | Version | Windows | macOS | Linux |
|---|---|---|---|---|
| **Docker** with Compose v2, running, 8 GB of memory | | `winget install -e --id Docker.DockerDesktop` | `brew install --cask docker` (or Colima, OrbStack) | [Docker Engine](https://docs.docker.com/engine/install/) and `sudo apt install docker-compose-plugin` |
| **Liferay Docker Manager (LDM)** | 2.28.0+ ([COMPATIBILITY.md](COMPATIBILITY.md#supported-ldm-versions)) | `powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://github.com/peterrichards-lr/liferay-docker-manager/releases/latest/download/install.ps1 \| iex"` | `curl -fsSL https://github.com/peterrichards-lr/liferay-docker-manager/releases/latest/download/install.sh \| sh` | same as macOS |
| **mkcert**, its root CA trusted (LDA always uses HTTPS) | | `scoop install mkcert` (or as Administrator `choco install mkcert`), then `mkcert -install` | `brew install mkcert nss`, then `mkcert -install` | `sudo apt install mkcert libnss3-tools`, then `mkcert -install` |
| **Java JDK** | 17 or 21 | `winget install -e --id Microsoft.OpenJDK.21` | `brew install --cask zulu@21` | `sudo apt install openjdk-21-jdk` |
| **Blade CLI** | 8.0.1+ | the Liferay Project SDK installer from [liferay-ide releases](https://github.com/liferay/liferay-ide/releases/) | `curl -L https://raw.githubusercontent.com/liferay/liferay-blade-cli/master/cli/installers/local \| sh` | same as macOS |
| **Node.js** (runs the Liferay API proxy) | 18+ | `winget install -e --id OpenJS.NodeJS.LTS` | `brew install node` | `sudo apt install nodejs` (or [nodejs.org](https://nodejs.org/en/download) if that is older than 18) |
| **Python**, as the command `python` | 3.10+ | `winget install -e --id Python.Python.3.12` | `brew install python` | `sudo apt install python3 python3-pip python-is-python3` |
| **Playwright, pypdf, Pillow and Chromium** (browser tests, PDFs, images) | | `python -m pip install playwright pypdf Pillow`, then `python -m playwright install chromium` | same | same |
| **Git and GitHub CLI** (optional: only for a GitHub repository of the workspace; `gh auth status` must say you are logged in) | | `winget install -e --id Git.Git` and `winget install -e --id GitHub.cli` | `brew install git gh` | `sudo apt install git gh` |

Open a new terminal after installing a tool, so that it is on your PATH. A Local URL other than `localhost` (such as `https://acme.demo`) needs a hosts entry `127.0.0.1 acme.demo`; `/lda:init` prints the command for your system and waits while you run it, because it needs admin rights.

**Liferay version:** use one of the versions in [COMPATIBILITY.md](COMPATIBILITY.md). LDA supports the latest two quarterly releases and the latest LTS release, each on its newest patch release.

### 2. Auto-Initialization
Create an empty directory, open Claude Code or Gemini CLI in it, and run the following command (it is the same in both):

```bash
/lda:init
```

If you already have an LDM Project, you can add LDA to it by using

```bash
/lda:activate
```

Always start your CLI from the project root, where LDA keeps the `.env` file the Liferay API proxy reads its connection details from.

The scaffolding writes the orchestrator instructions into the project root: `ORCHESTRATOR.md`, one addendum per CLI (`ORCHESTRATOR.claude.md`, `ORCHESTRATOR.gemini.md`) and `SWARM_REGISTRY.md`. These belong to LDA and are replaced on every `/lda:init`, `/lda:activate` and `/lda:resume`, so a plugin update reaches existing projects. Put project-specific rules into `ORCHESTRATOR.local.md`: LDA creates it once and never changes it. `CLAUDE.md` and `GEMINI.md` import the plugin's files first and `ORCHESTRATOR.local.md` last, so your rules refine or override the plugin's.

The scaffolding also sets the feature flags LDA needs in the project's own `files/portal-ext.properties`, enables automatic fragment propagation, and adds a Tomcat setting (`files/tomcat/conf/Catalina/localhost/ROOT.xml`) that takes https and its port from LDM's proxy, so that redirects Liferay builds from the request stay on https and microservices get a reachable Liferay address. You don't need to add flags to LDM's `common` folder; the project's settings take precedence over it. After Liferay has booted, and on every `/lda:resume`, a read-only preflight confirms that every flag, setting and API is active and names the fix (usually a restart) when one is not.

At the end of every phase, the orchestrator records the project state (phase, next action, handoff notes) at the top of `liferay/specs/IMPLEMENTATION_PLAN.md`. In Claude Code, the whole project runs in one session: before the specs are written the orchestrator asks you to type `/compact`, and the plugin's hooks keep what the next phase needs (see *Context size* below); each later phase starts in the same session with its entry steps (the preflight before the build; the preflight and the scene test check before testing) and your confirmation of the next action. In Gemini CLI, each phase after planning starts in a new session with `/lda:resume` (see *Continuing your work*).

### 3. Continuing your work
The project's state is kept in the workspace, not in the chat: the storyboard, the plan with its phase, next action and handoff notes, the specs and the decisions brief. You can stop at any point and continue later, in the same session or a new one. Start your CLI in the project root and run:

```bash
/lda:resume
```

Run it when you come back after a break (for example after restarting your computer or Docker), after updating LDA, and in Gemini CLI at the start of each phase after planning. After an update, the plugin notices at the start of a session that the workspace's files come from another LDA version and asks you to run it.

`/lda:resume` goes through these steps and asks you before anything that changes your setup:

1. It checks your tools and offers the updates it finds for LDA, LDM and the browser tools. Nothing is installed without your answer; an LDM older than LDA needs has to be updated first.
2. It refreshes the plugin's files in the workspace: the orchestrator files, feature flags and settings. Your `ORCHESTRATOR.local.md` and `.env` stay as they are.
3. It starts Liferay with `ldm run` if it isn't running, which takes a few minutes.
4. It runs the preflight and offers the fix for each problem it finds, such as a restart. It doesn't continue while the preflight fails, unless you tell it to.
5. It recommends an upgrade when LDA no longer supports the workspace's Liferay version, or supports a newer patch release of it (see below).
6. It reads the project state from `liferay/specs/IMPLEMENTATION_PLAN.md` (during planning, from `liferay/specs/DEMO_PLAN.md`), tells you where the project stands, and continues with the next action once you confirm.

You can add instructions, for example `/lda:resume don't install updates`.

`/lda:resume` restores the workspace, not the conversation. A new session with `/lda:resume` is enough to continue, because everything the next step needs is in the workspace. In Claude Code you can also bring back the previous conversation, with `claude --continue` (your most recent session in this folder) or `/resume` (choose a session), and then run `/lda:resume` in it when you come back after a break. A continued conversation keeps its context, which helps in the middle of a phase but makes every further step cost more.

`/lda:init` offers the Liferay versions LDA supports ([COMPATIBILITY.md](COMPATIBILITY.md)), and the preflight warns when a workspace runs another one. Demo workspaces live for weeks, and Liferay ships new releases meanwhile: when the workspace's version is no longer supported, or a newer patch release of it is, `/lda:resume` recommends an upgrade. You can also start one yourself:

```bash
/lda:upgrade
```

It takes an LDM snapshot first, upgrades Liferay and its database, and then checks the demo without changing it: the preflight, the client extensions, every page, and the storyboard's start URL. When something fails, it offers to roll back to the snapshot. Downgrades are not supported.

### 4. Settings and images
To see what a workspace is configured with, check it, or change a choice, run:

```bash
/lda:settings
```

It lists every setting and where it comes from: the Liferay connection in `.env`, the feature flags and OSGi settings the scaffolding writes, and your choices, such as the image source. Passwords and API keys are shown only as set or not set, and LDA never asks you to paste them into the chat: you add them yourself.

Choices and API keys can be set for one workspace or for every workspace on your machine. The more specific one wins:

| Priority | Where | Holds |
|---|---|---|
| highest | the workspace: `lda-settings.properties` (choices) and `.env` (keys) | settings for this demo |
| | `~/.lda/settings.properties` in your home folder | choices and API keys for every workspace |
| lowest | system environment variables | API keys |

LDA creates `lda-settings.properties` once and the global file only when you set a choice for every workspace, and never overwrites either. The Liferay login is always per workspace.

**Only the local Liferay.** LDA's scripts and its API proxy sign in with an administrator account and create, change and delete data. That's why they work only on the workspace's own LDM instance: the host name in LDM's `meta` file, or `localhost`. If `LIFERAY_HOST` in `.env` names any other host, they stop with a message instead of sending anything. To work on another instance on purpose, for example a shared test server, add `LDA_ALLOW_REMOTE_HOST=true` to `.env` yourself. `/lda:settings` shows the setting but never sets it, and the preflight warns while it is on. Certificates are checked for every host; for the local instance, LDA also trusts the local certificate authority LDM creates its certificates with (mkcert).

**Context size (Claude Code).** The orchestrator's context is the largest cost of a demo. Claude Code compacts a session (replaces the conversation with a summary) only when its context gets large: on 1M-token models near 367k tokens by default. LDA lowers that to 250k with the setting `orchestrator.compact_window`, which `/lda:init`, `/lda:activate`, `/lda:resume` and `/lda:settings` write as `autoCompactWindow` into the workspace's `.claude/settings.local.json`. That file is yours: LDA changes only this one key and never your permissions there. Set at least `150000`, or `auto` for Claude Code's own default. A change applies from the next session on:

```bash
/lda:settings orchestrator.compact_window 300000
```

When the session compacts, automatically or because you type `/compact`, the plugin's hooks tell Claude Code what to keep in the current phase: your decisions and the running sub-agents with their IDs always, plus the open specs while specs are written, the open tasks during the build, the current test run during testing. After the summary they add the project state from `liferay/specs/IMPLEMENTATION_PLAN.md`, so the orchestrator continues from the plan instead of from memory. Sub-agents compact at about 140k tokens with builder instructions. The hooks do nothing in projects that are not LDA workspaces, and Gemini CLI has no equivalent.

The orchestrator answers questions about what is in Liferay (is a task's page deployed, which fragments a page holds, how many items a Space has, which specs mention an ERC) with a read-only inspect script, `scripts/inspect_state.py`, instead of writing its own queries. In Claude Code a plugin hook reminds it of that, and that fixes belong to the component's sub-agent, when it starts inline Python or a direct API call; the hook never blocks and leaves sub-agents alone.

Demo images come from one of four sources. `/lda:init` checks which ones work and asks you to choose when none or several image generators work, and whether the choice applies to every workspace; a source chosen for every workspace is used without asking. `/lda:resume` asks again when none is chosen or its key is missing, and `/lda:settings` checks whether the keys still work.

| Source | What it does | API key (`.env`, `~/.lda/settings.properties` or environment variable) |
|---|---|---|
| `gemini` | generates images | `GEMINI_API_KEY` |
| `openai` | generates images | `OPENAI_API_KEY` |
| `pixabay` | license-free stock photos, no attribution needed | `PIXABAY_API_KEY` (free with a Pixabay account) |
| `openverse` | CC0 and public domain photos | none |

Every key is optional. Without one, agents use Openverse, which has few usable photos of people. When the chosen generator fails during a build (quota, an expired key), agents fall back to stock photos. Where each image came from is recorded in `liferay/image-sources/`.

### 5. Sending feedback on LDA
While they work, the orchestrator and every sub-agent record issues with LDA itself, one file per issue in `liferay/feedback/`: documentation they had to discover on their own, work they had to do by hand that a script should do, bugs in a script or guide, Liferay or LDM behaviour the skills don't warn about, and friction with the orchestration rules. They also note work that succeeded but that they did step by step and a script could do on every run; the report lists those in a separate "Could Be Scripted" section. To turn them into one report, run:

```bash
/lda:feedback
```

It writes `liferay/feedback/LDA_FEEDBACK_REPORT.md` with the LDA, Liferay and LDM versions. Host names, credentials, e-mail addresses, tokens and local paths are replaced with placeholders. Read the report and remove anything confidential about the prospect, then send it to the LDA maintainer.

---

## 🔄 The Demo Lifecycle Workflow

The main agent acts as the **Orchestrator**: it plans, writes specifications, deploys, and tests, but never writes deployable code itself. All code and Liferay configuration is produced by specialized sub-agents. The full rules live in the workspace's `ORCHESTRATOR.md`.

### Phase 1: Planning (Orchestrator)
Driven by the `demo-planning` and `spec-creation` skills:
1.  **Ingests Inputs:** Reads everything you place in `liferay/input/` (customer briefs, documents, notes) and researches the prospect's public web presence for domain context. Extracting the prospect's visual brand (colors, fonts, styles) is left to the `site-design-agent`.
2.  **Interviews You:** Asks targeted questions to confirm goals, personas, products, and storylines.
3.  **Co-Creates the Storyboard (`liferay/specs/DEMO_PLAN.md`):** A click-by-click presenter storyboard with talking points, expected outcomes, and screenshot checkpoints. You iterate on it together until you approve it, after which it is locked.
    Once it is locked, a presenter page (`liferay/specs/DEMO_STORYBOARD.html`) is built from it: one card per step, copy buttons for every input, the current step remembered. In Claude Code it is also published as a private Claude artifact (without passwords) that you can share with colleagues. It is rebuilt after testing with wait times and accepted deviations.
4.  **Builds the Implementation Plan (`liferay/specs/IMPLEMENTATION_PLAN.md`):** Autonomously converts the approved storyboard into a dependency-ordered task list.
5.  **Writes the Decisions Brief (`liferay/specs/DECISIONS.md`):** Everything you decided in the conversation that the storyboard and the plan don't hold (architecture, naming, brand, personas, your preferences and what to avoid). You confirm it; every spec takes its decisions from it.
6.  **Writes Technical Specs (`liferay/specs/`):** One specification per component for the sub-agents, after checking `REUSABLE_ASSETS.md` for existing components that can be reused.

### Phase 2: Implementation (Delegation & Deployment)
The Orchestrator works through `IMPLEMENTATION_PLAN.md` as a dependency graph, delegating each component to one sub-agent instance and running independent components in parallel:

The available sub-agents and their skills are listed in the [Swarm Registry](templates/SWARM_REGISTRY.md).

Every sub-agent deploys and verifies what it builds with its skill's script; the Orchestrator has no deploy step of its own:
*   **Client extensions:** custom elements, global CSS and global JS are hot-deployed through LDM's `deploy/` folder without containers (`deploy_custom_element.py`, `deploy_global_css.py`, `deploy_global_js.py`); microservices run as LDM containers (`deploy_microservice.py`).
*   **Collections** of CMS content or object entries are saved by the content-agent or object-agent (`deploy_collection.py` in collection-creation) after the items they list, before the pages that show them.
*   **Page fragments and Style Books** go into the design library the site file creates (`deploy_fragments.py` in create-fragment, `deploy_style_book.py` in style-book-creation). Changed fragments reach every page that uses them (fragment propagation), so pages are never redeployed for them.

Progress is tracked live in `IMPLEMENTATION_PLAN.md`.

**Changes and fixes** to a built component go out as a short change file (`liferay/specs/changes/<spec id>-<NN>.md`): what to change, or what fails and what to find out, why, and the check that shows it works. A sub-agent of the component's type carries the change into the spec, changes and redeploys the component, checks the result itself and records the change in the spec's History. In Claude Code the orchestrator resumes the agent that built the component only right after its report, while that agent's cache is still warm; otherwise a new agent takes the change file. When the same step fails twice, the next change file asks for everything the flow needs instead of the next single fix; after a third failure the orchestrator stops and asks you how to go on.

### Phase 3: Testing (Orchestrator)
1.  **Snapshots Every Run:** Takes a consistent, timestamped LDM snapshot (database, documents and search index from one moment) with the `workspace-snapshots` skill before each test run.
2.  **Runs the Storyboard as Scene Tests:** On the first run, the `browser-use` skill drafts one test file per storyboard scene (`liferay/tests/scene-NN.json`) and a `test-agent` completes each one in the browser. Every later run is a script (`run_tests.py`) that clicks through every step of the locked `DEMO_PLAN.md` as the personas, checks each expected outcome, runs visual and UX checks (one H1, contrast, card heights, gaps, alignment) and saves screenshots to `tests/receipts/<timestamp>/`, without spending agent tokens until a step fails.
3.  **Always Restores:** Restores the run's snapshot after every run, passed or failed, so no test data stays in the demo.
4.  **Fixes at the Source:** After the restore, hands each failing step to the responsible sub-agent, which fixes the component's source and redeploys it. The next run starts with a new snapshot that includes the fixes, until a run passes.
5.  **Reports:** The test script writes `tests/TEST_REPORT_<timestamp>.md` with the result of every step, links to its screenshots, the failures, the wait times for the presenter notes and the deviations the User accepted.

---

## 🧩 Developing LDA: Agents for Claude Code and Gemini CLI

How to contribute (issues, branches, commits, pull requests, testing and releases) is described in [CONTRIBUTING.md](CONTRIBUTING.md). This section explains how the agent files are built.

The sub-agents run in both CLIs, which reward different habits: Gemini CLI caps how many turns a sub-agent may take, Claude Code does not. Each CLI therefore gets its own generated agent files and orchestrator addendum, built from one shared source:

| Edit this | For |
| --- | --- |
| `agents-src/<agent>.md` | An agent's persona, skills and contract (CLI-neutral). |
| `profiles/rules.md` | The execution rules, shared or with one variant per CLI. |
| `profiles/<cli>/profile.json` | Frontmatter fields added for that CLI (for example a model choice). |
| `profiles/<cli>/orchestrator.md` | The orchestrator rules that differ per CLI. |

Then run `python scripts/build-agents.py`. It writes `agents/` (Gemini CLI), `build/claude/agents/` (Claude Code, listed in `.claude-plugin/plugin.json`) and `templates/ORCHESTRATOR.<cli>.md`. Never edit those by hand: `python tests/dry_run_audit.py` fails when they are out of date. A workspace's `CLAUDE.md` and `GEMINI.md` import the shared `ORCHESTRATOR.md` plus their CLI's addendum, which `/lda:init` and `/lda:activate` refresh.

**Regenerate automatically on commit.** The repository's pre-commit hook does this. `python scripts/dev-setup.py` enables it, together with the rest of the development setup ([CONTRIBUTING.md](CONTRIBUTING.md#development-setup)); to enable only the hook:

```bash
git config core.hooksPath .githooks
```

**Versions.** `master` carries the release version (for example `1.0.0`); `develop` carries the development version `<next release>-dev.<n>` (for example `1.0.0-dev.231`). Claude Code and Gemini CLI update an installed copy only when this version changes, so after every merge into `develop` the **Development version** workflow stamps the next number into `.claude-plugin/plugin.json` and `gemini-extension.json` (`scripts/stamp-dev-version.py`) and commits it. After a release (a `vX.Y.Z` tag), the next stamp moves `develop` to the next minor version; a pull request may raise it to a major or patch version as `X.Y.Z-dev`. Apart from that, issue branches never change the version, so parallel pull requests can't conflict over it; the audit rejects a pull request into `develop` that does.

When a commit touches agent sources, profiles, catalog data or a generator, the hook reruns `build-agents.py`, `build-registry.py` and `build-page-catalog.py` and adds their output to the commit. It refuses the commit if one of those sources has unstaged changes, since the generated files would then not match the commit. On GitHub, the **Audit** workflow runs `tests/dry_run_audit.py` on every push and pull request and fails if a generated file is out of date.

---

## ℹ️ About this project

LDA is a community project maintained by [@lr-timbraun](https://github.com/lr-timbraun) and its contributors. It is not an official Liferay product, it is not supported by Liferay, and Liferay Support can't help with it. Questions and problems go to this repository's [issues](https://github.com/lr-timbraun/liferay-demo-agents/issues); security problems are reported privately as described in [SECURITY.md](SECURITY.md). LDA is provided as is, without warranty, under the MIT License below.

---

## 📄 License
This agent framework is released under the [MIT License](LICENSE). It is intended for creating Demo systems, not for production environments.
