---
name: demo-planning
description: Ingesting client materials, researching prospect domain data, interviewing the User, and co-creating live click-by-click presenter storyboards in close collaboration with the User.
---

# Skill: Demo Planning (Orchestrator co-creation)

## Description
This skill defines the two-stage planning process used by the Conductor:
1. **Collaborative Storyboarding (Phase 1A):** Ingest background materials from `liferay/input/`, research the prospect domain, interview the User, and collaboratively author and iterate on the presenter storyboard (`DEMO_PLAN.md`) until approved.
2. **Autonomous Implementation Planning (Phase 1B):** Once the storyboard is locked, autonomously convert it into the technical execution ledger (`IMPLEMENTATION_PLAN.md`) unassisted, without prompting the User.

---

## Strict Execution Protocol (Mandatory Reads)

You MUST NOT attempt to plan or author artifacts from memory. You MUST load and read the relevant reference documents at the start of each phase:
- **Before Storyboarding (Step 1 & Step 2):**
  * **Input Folder Materials**: Read and inspect all files located in `liferay/input/`.
  * **Demo Excellence Guide**: Read **[DEMO_EXCELLENCE_GUIDE.md](references/DEMO_EXCELLENCE_GUIDE.md)** for core heuristics on enterprise realism, narrative pacing, boardroom readiness, and anti-patterns to avoid.
  * **Storyboard Authoring Guide**: Read **[STORYBOARD_AUTHORING_GUIDE.md](references/STORYBOARD_AUTHORING_GUIDE.md)** for formatting standards, step granularity (one action per row), literal copy-paste values, and persona table structures.
  * **Demo Plan Template**: `templates/DEMO_PLAN.template.md` (Defines the standard click-by-click storyboard outline).
- **Before Technical Implementation Planning (Step 3):**
  * **Implementation Plan Template**: `templates/IMPLEMENTATION_PLAN.template.md` (Defines the standard technical DAG tracking ledger).
  * Only read and author this file AFTER `DEMO_PLAN.md` has been reviewed and approved by the User.

- **Illustrative Examples Warning (CRITICAL):**
  * All personas, scenarios, companies, email addresses, step descriptions, form fields, and copy-paste values appearing in this skill, reference guides, or templates are **STRICTLY NON-NORMATIVE ILLUSTRATIVE EXAMPLES** provided solely to illustrate expected formatting, granularity, and structure.
  * You are strictly forbidden from copying or reusing these literal example names (e.g., "PUMP-704B", "Hydraulic seal", "Apex Industrial", "sam.taylor", "alex.morgan") in actual demo plans.
  * You MUST dynamically synthesize authentic, completely original personas, steps, field values, and narratives tailored strictly to the specific prospect and use case discovered from `liferay/input/` and your domain research.

---

## Workflow Steps

### Step 1: Input Ingestion & Objective Discovery
- **Ingest `liferay/input/`:** Systematically read and analyze all user-provided materials, customer briefs, crawled pages, documents, and notes stored in `liferay/input/`. Use these gathered materials as the primary narrative, functional, and industry baseline for the demo.
- **Prospect Domain Research (Search & Crawling Recommended):** You are explicitly permitted and strongly encouraged to perform Google searches on the prospect and crawl/fetch their public website for domain information relevant to the use case. Research real product offerings, terminology, service catalogs, industry jargon, and customer journey flows so the demo plan incorporates authentic, realistic data rather than generic placeholders.
- **Pages Rendered by JavaScript and PDFs:** A web fetch returns an almost empty page for a site rendered in the browser, and binary data for a PDF. Read those with the `browser-use` skill's `read_page.py` ([its research guide](../browser-use/references/RESEARCH.md)): the rendered text of a page, the text of a PDF (URL or a file in `liferay/input/`). A fetched result that is nearly empty, binary or asks for JavaScript is the sign to switch.
- **Outsource Visual Brand Discovery:** While researching business domain information and realistic data from the web is recommended, extracting granular visual brand assets (HEX color tokens, font files, CSS stylesheets, Stylebooks) remains strictly outsourced to the `site-design-agent` during subsequent phases.
- **Interview the User (SE):** Ask targeted, high-signal multiple-choice questions to confirm presentation goals, validate target personas, confirm target products or services, and clarify desired workflow sequences or storylines based on the ingested inputs and domain research.

### Step 2: Presenter Storyboard Co-Creation (Collaborative)
- Create the storyboard at `liferay/specs/DEMO_PLAN.md` from `templates/DEMO_PLAN.template.md` (if it does not exist yet), then co-create and iteratively refine it as a click-by-click storyboard which details each step, standard talking points (bulleted, non-scripted), the expected visual outcomes, and timestamped Visual Receipt Checkpoint image targets.
- **Storyboard State Lifecycle (Draft to Locked):**
  * During co-creation and interview turns, the storyboard is an **active collaborative draft**. You and the User may freely iterate, add, reorder, or modify steps, personas, and talking points.
  * You MUST NOT author or touch `IMPLEMENTATION_PLAN.md` during this step. The demo plan must be completely finalized first.
  * The storyboard is ONLY marked **Locked & Frozen** once the User explicitly confirms and approves the final plan at the conclusion of planning.
- **Granular Step-by-Step Table Items (One Action Per Row Mandate - CRITICAL):**
  * Every single user action or click-path interaction MUST be documented as its OWN individual row in the storyboard table.
  * You are strictly forbidden from grouping multiple sequential actions into a single row (such as combining signing in, navigating to a page, and filling out a form).
  * Break down flows into discrete individual steps: e.g., Step A: Customer signs in -> Step B: Customer clicks menu link to navigate to self-service -> Step C: Customer fills out form -> Step D: Customer clicks submit -> Step E: Customer signs out.
  * This guarantees clear, granular click-by-click guidance for the presenter and enables automated browser validation (`browser-use`) to execute and capture visual verification receipts 1:1 for each discrete action.
- **Literal Copy-Paste Input Values Mandate (CRITICAL):**
  * Whenever a step requires text or form input (such as typing login credentials, search keywords, form field values, triage assessment notes, or approval comments), the storyboard MUST provide the exact literal text to be entered in backticks for copy-pasting.
  * Never write vague instructions such as "enter mock details", "fill out customer fields", or "type triage notes". Explicitly specify each field name and its exact string value.
  * This enables the live presenter to seamlessly copy and paste exact values during the demo without hesitation or typos, and ensures automated browser validation (`browser-use`) enters precise, reproducible test data.
  * **No run-time generated values:** never name values that are generated when an entry is created (case or order numbers, ids, generated ERCs, counts that change with every rehearsal). Refer to entries by values the seed data sets (title, name, a fixed ERC), e.g. "open the claim *Water damage, Elm Street 12*", not "open claim CLM-00042". Values the presenter types stay literal (see the authoring guide, "No Run-Time Generated Values").
  * Put every value in the step's **Inputs** column (`Label = value`, `select: option`, `file: <path>`), group the steps into scenes, and keep the sections of the template; the presenter page is built from exactly that structure (see the authoring guide).
- **Interactive UI Navigation & In-UI Authentication Mandate (CRITICAL):**
  * **Start Unauthenticated (Guest):** Demos must ALWAYS begin in an unauthenticated guest state. Use cases that do not require authentication (such as public landing pages, brand exploration, or open catalog browsing) should be demonstrated as a guest as fitting for the demo.
  * **Universal No Direct URL Navigation Rule:** It should NEVER be necessary or permitted to change or type the browser URL manually during a demo. The ONLY exception is when switching between completely different, unrelated sites (such as separate virtual hosts or independent portal instances without shared navigation links).
  * **100% In-UI Exploration:** All pages, catalog categories, dashboards, forms, and admin views must be reachable by clicking visible interactive elements within the portal (navigation menus, CTA buttons, breadcrumbs, cards, search results, or the Liferay Product Menu).
  * **In-UI Authentication Only (No Auth URLs):** NEVER navigate directly to `/c/portal/login`, `/c/portal/logout`, `/c/login`, or `/c/logout` URLs. Storyboards must always direct users to authenticate and log out using the regular buttons and navigation controls provided on the site.
  * **Environment-Adaptive Auth (Precise in Storyboards):** The specific sign-in and sign-out mechanism depends on the target demo environment (such as a header button, dropdown modal, standard login form, or SSO/OIDC button). While this skill remains environment-agnostic, the authored storyboard (`DEMO_PLAN.md`) itself MUST be precise for the planned demo, explicitly detailing the exact UI controls clicked to log in and log out during each persona transition.
- **Demo Excellence & Realism Heuristics:**
  * Strictly adhere to **[DEMO_EXCELLENCE_GUIDE.md](references/DEMO_EXCELLENCE_GUIDE.md)** for all qualitative criteria regarding persona realism (prospect email domains, fictitious B2B companies, no real people), narrative pacing (~60 min multi-page arc), least-privilege back-office UI, and content density minimums (where applicable).

### Step 2b: Presenter Page
Once the storyboard is locked, build the presenter page from the workspace root:
```
python <skill_dir>/scripts/build_storyboard_page.py
```
It writes `liferay/specs/DEMO_STORYBOARD.html` (for the presenter, with the personas' passwords) and `liferay/specs/DEMO_STORYBOARD.share.html` (without passwords, for sharing). Both carry a short search description of the page after their title, so the share page can be published as it is. Fix every problem it reports in `DEMO_PLAN.md` and run it again. Before the users file and the Style Book exist, the page has no passwords and uses a default colour; the script is run again after Phase 3, when both exist. Tell the User where the page is.

### Step 3: Technical Implementation Plan Generation (Autonomous)
- **Autonomous & Unassisted:** This step begins ONLY after the User has reviewed and approved `DEMO_PLAN.md`. You MUST author `liferay/specs/IMPLEMENTATION_PLAN.md` autonomously without asking the User questions or requiring user input.
- **Storyboard-to-DAG Conversion:** Read the locked `DEMO_PLAN.md` and translate each scene and requirement into a dependency-gated execution DAG based on `templates/IMPLEMENTATION_PLAN.template.md`. Keep the template's task format (checkbox line `- [ ] **Task <n>:**`, the `*Spec:*` and `*Status:*` fields): the status script reads it. Then validate the plan from the workspace root and fix every problem it reports:
  ```
  python <skill_dir>/scripts/set_status.py --check
  ```
- **Spec and Storyboard Links:** Give every task the `id` of the specification it implements (`SPEC-[TYPE]-[SLUG]`, assigned now and used unchanged when the spec is drafted) and the storyboard steps it serves. The plan is the only place that links specs to the storyboard.
- **Where Logic Runs:** For every storyboard step where an interactive element triggers server logic, plan the components by the spec-creation skill's rule ("Where a custom element's logic runs" in its `SKILL.md`): a result that changes or belongs to a record is an object task plus a backend action task (object or workflow action), not a custom element that calls a microservice. Plan a direct call only for an answer that is not stored, and note why in the task.
- **Data Seeding & Content Population:** The implementation DAG MUST explicitly schedule dedicated tasks for data seeding and baseline population where applicable to the use case. Ensure specialized sub-agents (`object-agent` for historical object entries, `commerce-agent` for catalogs and past orders, `content-agent` for CMS content such as news, articles, offers and events, `administration-agent` for B2B accounts and user directories) are assigned to pre-populate substantial volumes before Phase 3 verification begins.
- **Fragment Modularity Mandate (CRITICAL):** Custom Page Fragments MUST be designed as highly modular, single elements of a page (such as a Hero Banner, a specific Product Card, a Testimonial, or a dynamic Feature block). You are strictly forbidden from planning or creating "full page fragments" or bundling an entire page layout into a single monolithic fragment. A proper Liferay page is constructed by dragging and dropping multiple small, reusable modular fragments onto the layout canvas, not by rendering a single full-page fragment.

### Step 3b: Decisions Brief
Right after the plan, write `liferay/specs/DECISIONS.md` from `templates/DECISIONS.template.md`: every decision of the planning conversation that neither the storyboard nor the plan holds (architecture and components, naming and languages, brand, personas and data, the User's preferences and what to avoid, settled questions), one line each, in the User's words where the words matter. Its **Shared Identifiers** section fixes the ERC, key, friendly URL or anchor of every item that more than one spec refers to: the specs are written in parallel and copy them exactly, so two specs never name the same site, Space, menu or fragment differently. Show it to the User and change it until they confirm it. The specs take their decisions from it, so a decision missing here is missing in the build. `set_status.py --state` names the file once it exists.

### Step 4: Task Status Updates (Phase 2)
During the build, the Orchestrator records every status change with one command from the workspace root, never by editing `IMPLEMENTATION_PLAN.md` by hand:
```
python <skill_dir>/scripts/set_status.py <task> <status> ["<message>"]
```
- `<task>` is the task number (`3`) or the task's spec id (`SPEC-FRAGMENT-HERO-BANNER`); several, separated by commas, get the same status (for example all tasks delegated in one turn).
- `<status>` is `Planned`, `In Progress`, `Completed`, `Blocked` or `Failed`.
- `<message>` is one short line for the log: "deployed and verified", the missing dependency, the error.

Several changes with different statuses or messages are one call, with `--set` repeated:
```
python <skill_dir>/scripts/set_status.py --set 3 Completed "deployed and verified" --set 5 Failed "<error>" --set 6,7 "In Progress"
```
All changes are checked first; one invalid change (an unknown task or status, a task named twice) changes nothing. Run the command in the same response as the next action (the delegation it belongs to), as a parallel tool call: a turn that only records a status re-reads the whole context for nothing. A report that arrives while other sub-agents are still running and starts nothing new gets no call of its own: its change becomes one more `--set` in the next call. When none is running any more, run it in the response that tells the User.

It sets the status, ticks the checkbox of completed tasks, appends to the Execution Log, recomputes the HUD and prints the new state. A wrong task or status changes nothing and names the problem.

The same script keeps the plan's **Project State** section, which `/lda:resume` reads to propose the next step: the phase, the next action and handoff notes (decisions and user requests that are in neither a spec nor a task). Progress is not written there; it comes from the tasks.
```
python <skill_dir>/scripts/set_status.py --phase "<phase>" --next "<next action>"
python <skill_dir>/scripts/set_status.py --note "<text>"      (add a handoff note)
python <skill_dir>/scripts/set_status.py --drop-note <n>      (remove note n)
python <skill_dir>/scripts/set_status.py --state              (print phase, next action, notes and progress)
```
State options can go with a task update in the same command.

---

## Available Resources
- Demo Excellence Guide: `references/DEMO_EXCELLENCE_GUIDE.md`
- Storyboard Authoring Guide: `references/STORYBOARD_AUTHORING_GUIDE.md`
- Demo Plan Template: `templates/DEMO_PLAN.template.md`
- Presenter page: `scripts/build_storyboard_page.py` (template `templates/DEMO_STORYBOARD.template.html`)
- Implementation Plan Template: `templates/IMPLEMENTATION_PLAN.template.md`
- Decisions Brief Template: `templates/DECISIONS.template.md` (see Step 3b)
- Task status and project state updates: `scripts/set_status.py` (see Step 4)
