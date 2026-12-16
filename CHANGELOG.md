# Changelog

All notable changes to LDA are documented in this file. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and LDA uses [Semantic Versioning](https://semver.org/). Versions below 1.0.0 are initial development: anything may still change.

## [Unreleased]

### Added
- **Storyboard scene tests that run without an agent** (`browser-use`, `orchestrator`, `demo-planning`, new `test-agent`): Phase 3 tests the storyboard with one test file per scene, `liferay/tests/scene-NN.json`. `draft_tests.py` drafts them from `DEMO_PLAN.md` (personas, inputs, clicks, expected texts, screenshot names), a `test-agent` completes each scene once in the browser, and from then on `run_tests.py` runs every scene, writes the screenshots and `tests/TEST_REPORT_<run>.md` (failures, wait times, accepted deviations) and spends no agent tokens until a step fails.
- **Liferay UI library and `browse.py`** (`browser-use`): agents open pages as a persona, a guest or the admin, click, fill forms, use the applications, product and user menus, sign in and out, and act on workflow tasks with JSON actions instead of browser code; the script prints an outline of the page and a screenshot. Waits never rely on network idle, so pages that keep polling work, and a custom element whose token request is refused names the missing `OAuth2Application` permissions.
- **Visual and UX checks** (`browser-use`): `check_page.py` and every scene step find a missing or second H1, repeated headings, text below WCAG AA contrast, cards of unequal height, missing gaps between cards and blocks aligned unlike their neighbours, and outline each one in the screenshot.
- **Reading pages rendered by JavaScript and PDFs** (`browser-use`, `demo-planning`, `site-copy-agent`): `read_page.py` returns the rendered text or HTML of a page and the text of a PDF (pypdf), where a web fetch returns an empty page or binary data. It replaces `get_dom.py`. The init, activate and resume checks report a missing Playwright, Chromium or pypdf with the commands to install them.
- **CMS file types** (`liferay-content`, `spec-creation`, `content-agent`): a content file with `"kind": "file"` creates a file type, a structure whose items are files (brochures, data sheets, contracts) with their metadata, as the CMS structure builder does. Each item takes its `file`, uploaded and compared like images; `fileExtensions` limits what editors may upload. Items appear in the CMS Files section and the type in its "New" menu; with `guestView`, guests may also download the files. The content spec guide says when to choose a file type over a content structure. Example: `templates/file-type.json`.
- **Identifiers that cannot collide** (`api-usage`, `spec-creation`, `create-custom-element`, `create-fragment`, `liferay-microservices`): the API guide's new "Identifiers Created at Run Time" gives the rules for code that creates records while the demo runs (a generated id in every uploaded file name, a unique or no document title, entry ERCs never derived from user input), and the spec guide gives them for spec and data files (stable, unique in their scope). `deploy_custom_element.py` and `deploy_fragments.py` warn, with file and line, when code uploads a file under the user's own file name or gives every document the same title: the upload that works once and answers 409 for the next file with that name.
- **Site copy spec check** (`spec-creation`, `site-copy-agent`): `check_site_copy_specs.py liferay/specs/site-copy/<scenario-name>/` checks the specs the site-copy-agent drafted, offline, and lists every problem with file and line: sections of the spec type's template that are missing, out of order or empty, template placeholders left, references to other documents, fragment keys and content structures a page names without a spec, a missing site design or master page spec, a Style Book or master page that differs, and Copy Scope pages without a page spec. The site-copy-agent hands back only after a clean run.
- **Readable URL titles for CMS items** (`liferay-content`, `spec-creation`): a content item takes an optional `urlTitle` (per language if needed), so demo URLs read `/news/acme-newsroom/solar-plant-augsburg` instead of a title-derived `acme-opens-its-new-solar-plant-`. The script lets each structure take URL titles, as the CMS structure builder does, verifies them, and refuses a URL title that is not lowercase words joined by `-` or that two items share. Changing one later keeps the old URL working: Liferay redirects it.
- **Custom routes in microservices** (`liferay-microservices`, `spec-creation`): both microservice templates serve an example route that a custom element calls from the browser with the signed-in user's token (`GET /claims/estimate`), and the guide explains when to use one instead of an object action, how the element finds the service and which role permission users need. The backend action spec format has a `customRoute` trigger. `--check` accepts a project whose only routes are custom routes and warns while the example route is still there.
- **Where a custom element's logic runs** (`spec-creation`, `demo-planning`, `orchestrator`, `create-custom-element`): specs follow one rule: logic without a server stays in the element, a result that changes or belongs to a record comes from an object or workflow action, and a custom element calls a microservice directly only for an answer that is not stored, with the reason in its spec (`Direct Call Reason`). `deploy_custom_element.py` warns when an element calls a microservice and its spec gives no reason.
- **API pitfalls for custom elements** (`api-usage`, `create-custom-element`): the API guide explains how to find one object entry (by ERC; the friendly URL cannot be filtered on) and how to upload documents (unique file names, and who can open the file with each `viewableBy`). The custom element skill now reads the guide, and the docs say that per-page `properties` were verified in the browser.
- **Object entries from a file** (`liferay-objects`): the object-agent writes its entries into `entries.json` and `deploy_entries.py` deploys them by ERC instead of the agent's own population code. Picklist values by key, parents and many-to-many links by ERC, attachments uploaded only when the file changed, entries owned by a demo user (created signed in as that user, because Liferay ignores `creator`), and workflow steps taken on seeded entries (`"transitions": ["approve"]`). Entries that already hold the file's values are left alone, because every update restarts an entry's workflow: a second run changes nothing, an interrupted run continues, and editing the file patches the entries. `--check` validates the file against the definition offline.
- **Object definition checks and template** (`liferay-objects`): `create-object-definition.py --check` refuses what Liferay rejects or silently breaks: reserved field names, `DBType`, DateTime without `timeStorage`, required AutoIncrement or Boolean fields, picklist keys with `_`, `-` or `.`, refused attachment settings, picklists that do not exist, Text values over 280 characters. The definition file now carries its `picklists`, `workflow`, validation rules and account restriction, and a re-run adds new fields, relationships and rules and relabels fields. `--new` creates a definition and an entries file from a minimal template that deploys as is.
- **Read-only `--verify`** (`liferay-objects`): `create-object-definition.py`, `deploy_entries.py` and `demo_day.py` compare Liferay with their files, write nothing, name each difference and exit 1 when one is found.
- **Forms on pages** (`page-creation`, `create-fragment`, `liferay-objects`): a layout file places a `FormContainer` that creates entries of a custom object, with built-in form fragments (now in the built-in catalog) or custom inputs mapped to its fields, a submit button and what visitors see after submitting. The script refuses a form fragment outside a form, a form without a submit button or without an input for a field the object requires, an input that cannot fill its field's type, and fields Liferay sets itself, and prints who sees each form. `"guestAdd": true` in an object payload lets visitors who are not signed in submit its forms. The form fragment guide and the fragment and page spec guides cover forms.
- **Fragment template and checks** (`create-fragment`): `deploy_fragments.py --new` creates a fragment, and its set when new, from a minimal template. `deploy_fragments.py` now refuses widget aliases Liferay rejects, `restClient` paths starting with `/o/`, drop zones without an id, and editable and configuration types no layout file can fill. Before, these deployed and then broke on the page, or failed with "HTTP 500: None".
- **Undefined configuration names refused** (`create-fragment`): `deploy_fragments.py` refuses a fragment whose template reads a `configuration.<name>` that its `configuration.json` does not define and that has no FreeMarker default. Liferay would save such a fragment and then show an error box instead of it on every page.
- **No theme header and footer on master pages** (`page-creation`, `create-fragment`): master pages the script deploys switch off the Classic theme's own header and footer, which rendered around the master page's custom header and footer fragments, so demo pages showed two of each. `"themeHeader": true` or `"themeFooter": true` in a master page's layout file keeps them. The fragment guide shows the sign-in and sign-out links the site's header fragment now carries.
- **Classic theme recipes** (`global-css-creation`): the global CSS guide gives tested rules that keep a master page's footer at the bottom of short pages and add space between the rows of a Collection Display.
- **Visibility checks as demo users and guests** (`data-set-creation`, `liferay-content`, `page-creation`): data set, content and layout files take `checkAs`, a list of demo users (from the users files) and `guest`, each with whether they must see the rows, items or page. After deploying, the scripts check it as each of them and fail on any difference.
- **Guest view on objects** (`liferay-objects`): `"guestView": true` in an object payload grants Guest view on the entries, keeps every other Guest permission and checks it as a guest. Running the script again on an existing object now finds it instead of failing on Liferay's "Duplicate name" answer.
- **Object checks as each demo user** (`user-permission-management`): after deploying a users file, the script signs in as each user and checks that the objects their roles may view list their entries, with download links where a role may download attachments.
- **Navigation menu fields in custom fragments** (`page-creation`, `create-fragment`): a layout file sets a fragment's `navigationMenuSelector` field with `{"menu": "<navigation menu ERC>"}`, and the fragment renders the menu's items from `<field>Object.navItems` in its own markup.
- **LDA update check** (`init`, `resume`, `activate`, preflight): they say when a newer LDA is published (the latest release, or `develop`'s version for a development build) and give the update commands; offline, they continue with "could not check for LDA updates".
- **Supported LDM versions** (`init`, `resume`, `activate`, preflight): LDA needs LDM 2.27.4 or newer. `COMPATIBILITY.md` names the minimum and the version LDA was tested with; the preflight fails on an older LDM and warns on a newer, untested one, and init, resume and activate say so when they offer an LDM update. A daily check opens an issue when LDM releases a version newer than the tested one.
- **Preflight during the build** (`orchestrator`, `workspace-snapshots`): the orchestrator runs the preflight when the build starts in a session without `/lda:resume`, and whenever a sub-agent or script reports that Liferay does not answer or an `/o/` API returns 404; it then tells you the preflight's fix instead of letting agents poll or retry. Sub-agents report such errors after one retry. `snapshot.py take` runs the preflight before the snapshot (no snapshot of a broken stack) and after Liferay's restart.

- **Consistent test snapshots** (`workspace-snapshots`): Phase 3 takes and restores its snapshot with `snapshot.py take`, `restore <name>` and `list` instead of bare `ldm snapshot` and `ldm restore`. `take` stops only Liferay, so the database, the documents and the search index come from one moment, refuses a snapshot without the database and starts Liferay again. `restore` refuses a snapshot without the database, rechecks the search indexes when LDM falsely reports them broken, boots Liferay, waits until it answers and runs the preflight. The upgrade skill shares the same code (`lib/lda/snapshots.py`).
- **Upgrade skill** (`upgrade`): `/lda:upgrade` moves a demo workspace to a newer Liferay version. `upgrade_workspace.py` stops Liferay and takes an LDM snapshot named after the source version (refused when it lacks the database), refreshes the workspace settings and the Blade product version, runs LDM's database upgrade, then runs the preflight and read-only checks of the client extensions, the pages and the storyboard's start URL, and reports what passed. `--rollback <snapshot>` goes back to the snapshot and its version. Downgrades are refused.
- **Upgrade recommendation** (`resume`): `/lda:resume` recommends the upgrade when the workspace's Liferay version is no longer supported or a newer patch release is, and upgrades only after the user agrees.
- **Supported Liferay versions** (`init`): `/lda:init` offers the versions LDA supports first, the newest quarterly as recommended, and warns before using any other version. The preflight reports the instance's Liferay version and warns, without failing, when it is not supported. The list lives in `lib/lda/requirements.py`, and the audit fails when `COMPATIBILITY.md` lists other versions.
- **Plan status script** (`demo-planning`): `set_status.py <task> <status> ["<message>"]` sets a task's status in `IMPLEMENTATION_PLAN.md` by task number or spec id (several at once, separated by commas), ticks completed tasks, appends to a new Execution Log section and recomputes the progress HUD. A wrong task or status changes nothing. `--check` validates the plan after it is written. The orchestrator uses it instead of editing the plan by hand, and the site-copy-agent no longer edits the plan.
- **`AGENTS.md`** for AI assistants working on this repository: the working loop, quality gates, engineering rules and credential rules in short form, loaded by Claude Code through the root `CLAUDE.md`. CONTRIBUTING lists the project's standing decisions, and the audit fails on a root `GEMINI.md`, which the Gemini CLI extension would load into every demo session.
- **Site-wide global CSS and JS** (`page-creation`): the layout file of the site's master page takes `globalCSS` and `globalJS` lists, which every page using that master loads. Content pages and display page templates refuse them, and the script reads the bindings back after deploying.
- **Global JS script** (`global-js-creation`): `deploy_global_js.py` creates a global JS project (`--new`), checks the descriptor and the script (`--check`: no globals, single-page navigation, idempotence, no plain `fetch` to `/o/`, syntax with Node), hot-deploys it and verifies it.
- **Global CSS script** (`global-css-creation`): `deploy_global_css.py` creates a global CSS project (`--new`), checks the descriptor and the CSS (`--check`), hot-deploys it and verifies it. Every rule is scoped with `:where(#wrapper)` and the project's own class prefix, so global CSS never overrides fragment styles.
- **Custom element script** (`create-custom-element`): `deploy_custom_element.py` creates a custom element project from a React template (`--new`), checks the descriptor, the sources and the built bundle (`--check`), hot-deploys it and verifies that Liferay serves it. The template uses Liferay's shared React and Clay through the import map, and `Liferay.Util.fetch`.
- The microservice guide explains how to remove a microservice from an LDM project, in the order that keeps the object it served working.
- **Shared OAuth2 guide** (`skills/api-usage/references/OAUTH2_GUIDE.md`), for the custom element and microservice skills. It covers:
  - which authentication each caller uses;
  - the user agent and headless server applications;
  - how a custom element calls a microservice with `OAuth2Client`;
  - token verification, scope names and the routes Liferay writes;
  - the scope grant check after a Liferay start.
- The Python microservice template answers CORS requests from the instance's own domains, so custom elements can call it from the browser.
- **Removing a microservice** (`liferay-microservices`): `deploy_microservice.py --remove` removes a microservice from the LDM project. It refuses while an active workflow calls one of its functions, deletes the object actions and validation rules that use them, undeploys the client extension and waits until Liferay drops its OAuth applications, then removes the LDM copy, the container and the image. LDM has no command for this yet (LDM#2654, #160).
- **New microservice projects** (`liferay-microservices`): `deploy_microservice.py --new <name> --stack python|spring-boot` creates the project from the template and derives every name from `<name>`: the OAuth application ERC (`<name>-oaua`) in all files, the example functions' ERCs, `LCP.json`'s id, and for Spring Boot the Java package and application class. The wiring files start empty, so a new project deploys before any object exists.
- **`--check` compares a microservice's files:** the OAuth application ERC, the port (`client-extension.yaml`, `LCP.json`, `Dockerfile`, `server.port`), `LCP.json`'s id and routes variables must agree, and the code must serve every function's `resourcePath`. Warnings name the template's example functions still in the project. Projects generated earlier may report drift that used to go unnoticed, for example a Dockerfile `EXPOSE` with another port.
- **Validation rules for microservices:** both templates have an `objectValidationRule` route, and `deploy_microservice.py` wires the rules listed in `object-validation-rules.json` to their objects. Liferay waits for the answer and blocks the save with the rule's error message.
- **Workflows deployed by script** (`liferay-workflows`): the workflow-agent writes a folder (`workflow.xml` and `workflow.json`) and deploys it with `deploy_workflow.py`, which publishes the definition, links it to CMS content structures in Spaces and reads both back. Before it deploys anything, it refuses what Liferay rejects with "Unable to parse definition" or accepts and then breaks: elements out of order, scripts (Groovy, Java, DRL) and condition nodes, missing start or end states, unreachable nodes, forks without a join, more than one default transition, tasks without labels, nodes without positions (Process Builder drew them on top of each other), notification variables that stop the workflow, and roles, users, backend actions, structures and Spaces that do not exist (Liferay creates a missing role empty, so nobody gets the task). An unchanged definition is not sent again. `--new` creates a workflow from a minimal template that deploys as is; `--check` validates offline and `--verify` compares Liferay with the folder. The skill's guidance is split into rules, a file reference and tested recipes (resubmit, notifications, timers and escalation, parallel review, backend actions, CMS content in Spaces), and the workflow spec guide follows them.

### Changed
- **Item pages in content specs** (`liferay-content`, `spec-creation`): a content spec says whether its items need their own URL (`Item Pages`) and names the display page template that shows them. An item URL opens only on a site connected to the Space that has a default display page template for the structure, and returns 404 otherwise (verified on 2026.Q4), so the template is now planned with the structure instead of being found missing at test time.
- **Callback rules in microservices** (`liferay-microservices`): both templates now do an action's work on a worker pool and answer Liferay at once, skip the update their own write caused, write only values that change, and the Python template waits up to 120 s for Liferay instead of 30 s. Before, a write back could deadlock the service, restart a workflow in a loop or time out. The guide's new "Callback rules" section explains the four rules, including writing a parent entry after its children.
- **Fragment skill reviewed** (`create-fragment`, `spec-creation`): every example in the skill was tested on 2026.Q4.2 and corrected. `restClient` takes paths after `/o` and returns parsed JSON, so the old string-parsing examples did not work. Drop zones need `data-lfr-drop-zone-id`. New recipes cover the site header (sign-in, logo, search, language selector), embedded widgets, translations, clickable cards and formatted dates. The spec guide offers only what pages can fill, and form fragments wait until pages can place Form Containers.
- **Shorter fragment instructions** (`create-fragment`): the fragment reference guide is gone. Most of it repeated checks the deploy script makes. Its two rules the script cannot check, UTF-8 without BOM and FreeMarker defaults, are now in the skill, together with what a missing value does on the page. The current commerce account from `Liferay.CommerceContext`, now verified, moved to the api-usage guide.
- **Site logos and fragment changes** (`space-site-management`, `create-fragment`, `page-creation`): the site logo goes into the header fragment on the master page (SVG works there; Liferay's own site logo rejects SVG). The fragment skill says what happens to pages when a fragment's configuration field is removed or a drop zone is renamed or added, and that fragment propagation needs no restart.
- **Permissions demo users often need** (`user-permission-management`, `api-usage`, `spec-creation`): the role reference and the spec guides name the two that break non-admin personas: `VIEW` and `CREATE_TOKEN` on OAuth2 applications for users of a custom element that calls a microservice (the OAuth2 guide said every signed-in user gets a token), and `DOWNLOAD_FILE` on an object for users who open its attachments.
- **Phase 3 restores after every test run** (orchestrator): each run starts with a new snapshot and ends with its restore, passed or failed. Failing steps are fixed only after the restore, by their sub-agent in the component's source, and the next run's snapshot keeps the fixes. No hand-made fix in the tested system is lost at the next restore any more.
- **Smallest component that fully fits** (`spec-creation`, orchestrator): Phase 1 settles each component's kind before writing tasks: the smallest kind that fully meets the storyboard's requirements, one purpose each. Header, footer, cards, banners and heroes are custom fragments, never the built-in Card, Banner Slider, Slider or built-in headers and footers; headers and footers render their navigation menu from a menu configuration field.
- **Project state in the implementation plan** (`demo-planning`, `resume`, orchestrator): the phase, the next action and the handoff notes live in a "Project State" section of `IMPLEMENTATION_PLAN.md`, set with `set_status.py` (`--phase`, `--next`, `--note`, `--drop-note`) instead of a separate `PROJECT_STATE.md`. A session that ends during the build no longer leaves a stale state behind: `/lda:resume` reads the plan's progress and continues with the open tasks. Before the plan exists, Phase 1 keeps the same state in a `## Planning State` section of `DEMO_PLAN.md`, which the plan takes over when it is generated.
- **Missing tools stop the workspace setup** (`init`, `activate`): when Blade CLI, LDM or Python is not on PATH, the setup stops and tells you how to install it, instead of looking for another copy, such as a Blade jar bundled with an IDE plugin. On Windows, Blade's launcher `blade.cmd` counts.
- **Sub-agents get only the tools they use** (Claude Code): every agent file lists its tools (file tools, the shell and skills; the Liferay API proxy for the agents that look things up in Liferay; web fetching for the site-copy-agent). Before, every agent carried the definitions of all tools of the session, such as browser and desktop control, which every turn sent again.
- **Patch delegations:** a small revision or fix of a built component whose sub-agent cannot be resumed (for example in a new session) goes to a new sub-agent as a `PATCH` delegation naming the component, its files and the change. The sub-agent reads none of its skill's references and rebuilds, deploys and verifies only that component, instead of a full run.
- **Short sub-agent reports:** every sub-agent ends with the same five lines (`Outcome`, `Changed`, `Verified`, `Open`, `Feedback`) instead of a recap of its work, and the orchestrator delegates the diagnosis of a failure to the sub-agent that owns the component instead of reading logs and files itself. Both keep the orchestrator's context small over a long build.
- **Gemini CLI is no longer actively maintained.** Google has deprecated Gemini CLI. LDA still ships the extension. Tests in Claude Code are required; Gemini CLI is tested when it is available, but never blocks an issue or pull request. Open Gemini CLI checks are collected in [#166](https://github.com/lr-timbraun/liferay-demo-agents/issues/166).
- `deploy_microservice.py --check` reports an `objectValidationRule` that isn't wired in `object-validation-rules.json` as a warning instead of a problem: it does nothing until it is wired.
- **Pages need a master page** (`page-creation`): content pages and display page templates must name the site's master page in `masterPage`; the script refuses a page on Liferay's blank master, which has none of the site's header, footer, global CSS and JS.
- **One OAuth application for browser and Liferay calls:** `deploy_microservice.py` sets the LDM addresses in the built zip instead of in `client-extension.yaml`.
  - The application gets the service's public route, where browsers call it.
  - Each action gets the service container's address, where Liferay calls it.
  - Projects generated earlier need no change: deploy them again with the script.
- **Stricter token check in the Python microservice template:** `liferay.verify()` also requires the type `at+jwt`, reads the application's client id from the routes, caches Liferay's keys, and refuses a token naming an unknown key instead of trying the first key. Its routes are plain functions, so a write-back that triggers the service's own validation rule no longer deadlocks. For projects generated earlier, replace `liferay.py` with the template's and drop `async` from the routes (read the body with `payload: Annotated[dict, Body()]`).
- **Microservice guide corrected against Liferay's source:** Liferay doesn't wait for object and workflow actions; a workflow action's token belongs to the task's first assignee (or `default-service-account`); the full object action payload; `allowedObjectDefinitionNames`, now set in both templates.

### Fixed
- **Credentials in the custom element, fragment and site copy agents** (`custom-element-agent`, `fragment-agent`, `site-copy-agent`): these agents had no rule against reading the workspace `.env`, so an agent sourced it in the shell, which mangled a password with special characters, and built its own authorization header. They now carry the rule like every other agent; the custom element and fragment agents get the Liferay API proxy tools to see what an API returns, and the audit fails when an agent lacks the rule.
- **LDA structures in the CMS "New" menu** (`liferay-content`): editors could not create items of structures the content script built, because the CMS offers only structures with drafts enabled. The script now enables them on new and existing structures and checks it; items it saves are still published at once.
- **Download links to PDFs and other files** (`page-creation`): a link mapped to a file field (`"link": {"field": ...}`) rendered with an empty address for every file that is not an image, so the button opened the page itself. Links now use the file's download URL, which works for any file type; images shown in image editables are unchanged.
- **Document uploads: titles must be unique too** (`api-usage`): on 2026.Q4.3 a second upload with the same title answers 409 as well, also with another file name, and Liferay uses the file name as the title when none is sent. The upload section said only file names had to be unique; it now says both, with a tested example.
- **`required` on existing content fields** (`liferay-content`): changing `required` in a content file for an existing field had no effect and nothing reported it. A required field now becomes optional when the file says so, and `required` is verified after the deploy. Liferay cannot make an existing field of a published structure required, so the script refuses that before changing anything and says to add a new field instead.
- **Category Facet empty for guests** (`liferay-content`): `deploy_taxonomy.py` grants Guest view on a public vocabulary and its categories and checks it. Liferay gives taxonomy in a Space no Guest view, so a Category Facet on a public search page showed visitors nothing while signed-in administrators saw the categories with counts.
- **New microservices named like the template** (`liferay-microservices`): `deploy_microservice.py --new` wrote a wrong OAuth application ERC (`acme-claims-actions-actions-oaua`) for a project name starting with `acme-claims-`. It now replaces the template's names in one pass.
- **`--verify` after a scope grant repair** (`liferay-microservices`): when `deploy_microservice.py --verify` redeployed a microservice for missing OAuth scope grants, Liferay wrote its routes again after the container restart, so the script reported "verified" while the preflight then failed and asked for a second `--verify`. It now repairs the routes and restarts a stale container after the grant repair, and checks reachability last.
- **Changing an object's workflow** (`liferay-objects`): switching `workflow` in a definition file left a link to a version of the new workflow that does not exist, because Liferay keeps a link's version when it is switched; new entries then waited without a task. The script now detaches the old link and creates a new one, and also detaches links Liferay accepts and entries ignore (by numeric id, or in a site for a company-scoped object) instead of asking you to remove them in Process Builder.
- **Changing the workflow of a CMS structure** (`liferay-workflows`): `deploy_workflow.py` refused a structure that another workflow linked in the Space, for the same Liferay bug. It now switches the structure to its workflow the same way, and refuses only a structure that two workflow folders of the workspace both list.
- **Entries in parallel review** (`liferay-objects`): `deploy_entries.py` took a transition from the first open task of an entry, which fails in a workflow with parallel tasks; it now takes each transition from the task that offers it, and waits for the status a backend action sets.
- **Seeded object entries skipped their workflow** (`liferay-objects`): Liferay accepts a workflow link made with the object's numeric id, or in a site for a company-scoped object, and entries then skip the workflow. The definition script now links the workflow itself with the object's class name at the right scope, and `--verify` reports other links. Seeded entries without `transitions` wait for review with a task for the reviewers.
- **Relationships built the wrong way round** (`liferay-objects`): a relationship in an object's creation payload always made the new object the parent, so a child-side declaration became a relationship of the object to itself. The script creates relationships on the parent, from either object's file, and the documented relationship field name (`r_<relationship>_c_<parent>Id`) is now correct.
- **Demo-day dates on objects with a workflow** (`liferay-objects`): moving an approved entry's dates restarted its workflow and failed. `demo_day.py` now takes the entry's workflow steps from its entries file again.

- **The preflight asked for `--verify` on healthy Spring Boot microservices.** It compared container start times in whole seconds, and it also counted rewrites of Liferay's shared `dxp` routes whose content hadn't changed (for example when another extension deployed). It now compares to the fraction of a second, and only against the service's own OAuth routes; a `:8080` in the `dxp` routes is reported on its own.
- **Java microservices stopped trusting Liferay after `ldm run`.** The deploy script copied LDM's public CA certificate only into LDM's build folder, and `ldm run` unpacks the zip there again and rebuilds the image without it. The certificate now goes into the built zip. Spring Boot projects deployed earlier: deploy them once more.
- **Other microservices stayed down after `ldm run`** (#158): the preflight now checks each microservice's container (stopped, unhealthy, Liferay's `:8080` in the routes, a Spring Boot service started before its routes changed) and names the `--verify` command that repairs it.
- **Workflow actions read the wrong payload path.** The microservice skill taught `entryDTO.properties.<field>`, but Liferay sends the entry's fields at the top level of `entryDTO`, so generated workflow actions saw empty values and took the wrong path (for example, approving every claim). Microservices generated earlier: replace `entryDTO["properties"]["<field>"]` with `entryDTO["<field>"]` in Python, and `entry.optJSONObject("properties", ...).opt...("<field>")` with `entry.opt...("<field>")` in Spring Boot.
- The Python microservice template read its working directory as Liferay's routes when a `LIFERAY_ROUTES_*` variable was unset.
- **Microservices on Liferay 2026.Q4 behind LDM:** Liferay writes its container port `:8080` into the routes it gives client extensions, and LDM's workaround bundle doesn't cover 2026.Q4 (LDM#2344, #158). The Spring Boot service then can't fetch Liferay's keys and exits, and the Python service rejects every token. `deploy_microservice.py` removes the port from the routes on every deploy and `--verify`, and restarts the service when its routes changed after it started.
- **Microservice containers kept a stale OAuth client** after a redeploy, because `ldm deploy --rebuild` keeps the container when the image is unchanged; validation rules then blocked every save. The deploy and `--verify` restart stopped or stale containers and wait until Liferay has rewritten the service's routes.
- **Microservices with uppercase letters in their LCP id** failed to build, because LDM uses the service name as the image name (LDM#2653, #159). The deploy script writes a lowercase image name into `docker-compose.override.yml`, which LDM's compose calls merge.
- Microservice actions failed after `ldm run` or a restore, because LDM switched the service's scheme to https while the service listens on http.

### Removed
- **Object population guide and payload schema** (`liferay-objects`): `OBJECT_ENTRY_POPULATION.md`, `OBJECT_DEFINITION_CREATION.md` and `templates/object-definition.json` (Liferay's OpenAPI schema with placeholders) are replaced by the definition and entries file references, `OBJECT_RECIPES.md` and the minimal templates.
- **Image name workaround for uppercase LDM project names** (`liferay-microservices`): LDM 2.27.4, LDA's minimum, names microservice images in lowercase itself. `deploy_microservice.py` no longer writes `docker-compose.override.yml`, and deletes the one older LDA versions wrote.

- **The `ldm-sysadmin` skill** ([#147](https://github.com/lr-timbraun/liferay-demo-agents/issues/147)). Each client extension agent deploys and verifies its own extension with its skill's script, so the orchestrator no longer has a deploy step, and the bulk redeploy `deploy-client-extensions.py` is gone (a restore brings extensions back from the LDM snapshot). Each client extension guide has a short "Packaging and deployment" section for its type, and the generic packaging rules from `DEPLOYMENT_GUIDE.md` are documented in `lib/lda/client_extensions.py`.
- The global JS skill's old templates, `lint_js.py` and `LIFERAY_JS_CLIENT_EXTENSION_GUIDE.md`, replaced by the new template and `GLOBAL_JS_GUIDE.md`.
- The global CSS skill's old templates, `lint_css.py` and `LIFERAY_CSS_CLIENT_EXTENSION_GUIDE.md`. They used `urls:` and no `assemble` block, so nothing was packaged; `GLOBAL_CSS_GUIDE.md` replaces them.
- The custom element skill's `templates/react-boilerplate` (a sunset Create React App setup), `REACT_CUSTOM_ELEMENT_GUIDE.md` and `LIFERAY_CUSTOM_ELEMENT_YAML_REFERENCE.md`, replaced by the new template and `CUSTOM_ELEMENT_GUIDE.md`.
- The custom element skill's `LIFERAY_OAUTH2_CLIENT_GUIDE.md`. It claimed that `Liferay.Util.fetch` adds and refreshes OAuth tokens; it sends the session and the CSRF token. The custom element references no longer put an OAuth property on `customElement`, which has none.

## [0.3.4] - 2026-12-11

Repository automation only; nothing changes in LDA itself.

### Added

- **Release workflow:** pushing a `vX.Y.Z` tag checks that it is on `master`, that both manifests carry its version and that `CHANGELOG.md` has its dated section, then publishes the GitHub Release with that section as notes. `vX.Y.Z-rc.N` tags on `develop` become pre-releases.
- **Weekly Liferay release check:** a scheduled workflow compares the Liferay versions LDA supports with the `liferay/dxp` releases on Docker Hub and opens an issue when a new release changes the list.
- **Roadmap status from the close reason:** closing an issue sets its Status in the LDA Roadmap (Done, Won't Fix, Invalid, Duplicate; Todo when reopened) and adds the matching label.

## [0.3.3] - 2026-12-07

A security fix for both microservice templates, newer dependencies for the Python template, and lint and formatting checks for LDA's own code.

### Security

- The microservice templates (Python and Spring Boot) call only the Liferay instance they are configured for. Before, a workflow action posted the caller's token to any absolute `transitionURL` in the request body, so a forged payload could send it to another host. Microservices generated earlier keep the old code: in Python, replace `liferay.py` with the template's and catch `ValueError` around `portal.post(payload["transitionURL"], ...)` as the template's `app.py` does; in Spring Boot, copy the `_resolve` check from the template's `ClaimAutoApproveRestController`.

### Added

- Ruff lints and formats LDA's own Python code; a new `lint` check runs it on every pull request, and the pre-commit hook runs it on staged files (see CONTRIBUTING.md).

### Changed

- The Python microservice template uses Python 3.15, FastAPI 0.165.1, uvicorn 0.55.0, PyJWT 2.15.1 and requests 2.34.2 (tested live against Liferay 2026.Q4).

## [0.3.2] - 2026-12-07

A security fix for the Python microservice template, clearer installation instructions, and the project's community and security policies.

### Security

- The Python microservice template uses PyJWT 2.15.0 and requests 2.33.0, which fix known vulnerabilities. PyJWT verifies Liferay's token in every generated microservice. Microservices generated earlier keep their old versions; update their `requirements.txt` the same way.

### Added

- **Community project notice:** the README, the contributing guide and the plugin descriptions (`claude plugin list`, `gemini extensions list`) state that LDA is a community project, not an official Liferay product and not supported by Liferay. Report problems in this repository's issues, not to Liferay Support.
- **Code of conduct** (Contributor Covenant 2.1) and **security policy** (`SECURITY.md`): report security problems privately with "Report a vulnerability" on the repository's Security tab.
- **Dependabot** opens weekly update pull requests for the GitHub Actions versions and the microservice templates.

### Changed

- **Installation:** the README describes two channels with terminal commands that work on every OS: releases from `master` (the default) and development builds from `develop`, chosen explicitly. It also covers the two-step update in Claude Code and how to check the installation.
- **Contributing:** every change needs the maintainer's review. The guide describes branch protection, grouping closely related issues in one pull request, larger features (sub-issues; feature branches as the exception) and how Dependabot alerts are handled.

## [0.3.1] - 2026-12-07

For contributors; LDA itself is unchanged.

### Added

- **Issue forms:** new issues start from a bug report, feature or improvement, or task form instead of a blank text box. Each form sets its type label, and the bug report asks for the LDA version, the Liferay version and the CLI.
- **Pull request template** with the checklist from the contributing guide: the issue link, how the change was tested (including the Liferay version), changelog and docs.
- **Pull request target check:** a pull request into `master` fails unless it comes from `develop`, a `release/*` or a `fix/*` branch.

### Changed

- `CONTRIBUTING.md` describes the issue forms, the label set, the release and hotfix branches, and how issues are closed by merges into `develop`.

## [0.3.0] - 2026-12-07

A preview of LDA 1.0, and a rebuild of almost everything since 0.2.2. LDA now runs in Claude Code as well as in Gemini CLI. It builds demos through Liferay's headless APIs instead of clicking through the UI, plans them with you click by click, and verifies every component it deploys. The release is not feature-complete: the open work towards 1.0.0 is tracked in the [LDA Roadmap](https://github.com/users/lr-timbraun/projects/2).

### Upgrading from 0.2.x

Start a new demo workspace with `/lda:init`. Workspaces created with 0.2.x contain copies of the old scripts and use the old spec formats, which 0.3.0 doesn't read.

From 0.3.0 on, no upgrade step is needed: scripts, skills and agents are no longer copied into demo workspaces but run from the plugin, so updating the plugin updates every workspace.

### Two CLIs, one plugin

- **Claude Code plugin** next to the Gemini CLI extension, sharing the same 11 sub-agents, 25 skills, scripts and Liferay API proxy. The agent files and orchestrator rules for each CLI are generated from one CLI-neutral source, so both stay in step.
- **Liferay API proxy** as an MCP server in both CLIs: agents can list and read Liferay's OpenAPI specs and call any endpoint of the running instance, with credentials read from the workspace at call time.
- **Plugin-owned workspace files** (orchestrator rules, agent registry) are refreshed on every run; your own additions live in separate files that LDA never overwrites.

### Planning with you, building in parallel, testing like a presenter

- **Storyboard co-creation:** the orchestrator reads your briefs, researches the prospect, interviews you and writes a click-by-click presenter storyboard (`DEMO_PLAN.md`) with you until you approve and lock it.
- **Presenter page:** the locked storyboard becomes an HTML page with one card per step, copy buttons for every input and the current step remembered. In Claude Code it can be shared as a private Claude artifact, without passwords.
- **Self-contained specs:** one spec per component, complete enough for a sub-agent to build it from the spec alone, linked to the storyboard by a dependency-ordered implementation plan. Spec types cover sites and Spaces, users and accounts, roles, taxonomy, CMS content, objects, workflows, fragments, pages, site design, custom elements, catalogs, backend actions, data sets and navigation menus.
- **One component per agent, in parallel:** independent components are built at the same time by isolated sub-agents. In Claude Code, specs are written in forks of the orchestrator, and fixes go back to the sub-agent that built the component.
- **Testing against the storyboard:** the orchestrator clicks through every step in a headless browser like a presenter and saves a screenshot per checkpoint.
- **Session handoff and feedback:** `/lda:resume` picks up where the last session stopped (`PROJECT_STATE.md`). Agents record problems with LDA itself in feedback files, and `/lda:feedback` turns them into a report for the LDA maintainer.
- **Demo-day dates:** one command moves time-relative object entries (due dates, appointments) to the day of the demo.

### Everything deployed through Liferay's APIs, and verified

Every builder skill has a deploy script. Each one validates its input file first, deploys through the headless REST APIs, reads the result back, fails on any difference, runs again safely, and prints Liferay's ids next to the external reference codes.

- **Sites and Spaces:** sites with languages, friendly URLs and virtual host; Spaces with any friendly URL, connected to their sites; navigation menus with pages, URLs, submenus and CMS items; the instance's landing and logout pages.
- **Users and permissions:** roles with exact permissions; organizations, accounts with addresses, user groups and demo users with birth dates and personal addresses, and all their site, Space, organization, account and role memberships.
- **The new CMS:** content structures with their items in Spaces (translations, images, categories, tags, guest visibility), and each Space's taxonomy. Vocabularies, categories and tags live only in Spaces.
- **Objects** for business records, with field rules and demo data.
- **Pages through the Page Management API:** master pages, content pages and display page templates built from a layout file, with containers, grids, built-in and custom fragments, widgets and their settings, client extensions, data sets, menus, collection displays with filters, mapped fields and images, permissions, priority and translations. Header and footer fragments show a chosen navigation menu.
- **Design libraries:** fragments and style books are deployed into design libraries and verified; fragment changes reach every page that uses them, so pages are never rebuilt for a fragment change.
- **Data sets:** table, list and card views over object entries, CMS content or any headless endpoint.
- **Commerce:** catalogs with channel, specifications, options, products with SKUs, images and categories, price lists with tier prices, discounts, warehouses and stock; account groups in the users file.
- **Microservices:** Python and Spring Boot templates for object and workflow actions. They verify Liferay's token, call back into Liferay as the user who triggered the action, run as containers next to the LDM stack, and get their OAuth grants repaired when Liferay drops them at boot.

### Workspace and tooling

- **`/lda:init`** offers the LDM update first, runs `ldm init` and `blade init` in parallel, and writes the feature flags and settings LDA needs.
- **Preflight** checks the instance before building: feature flags, the APIs the scripts call, OSGi settings and microservice OAuth scopes.
- **Credentials** are read only from the workspace's `.env`; no agent or skill reads it directly.
- **Images:** every agent looks at each image before using it, and changed files are uploaded again.
- **Structural audit in CI:** manifests, skills, agents, generated files, file references, CLI neutrality, credential handling and that every script compiles and imports.
- `CONTRIBUTING.md` (the development standard) and `COMPATIBILITY.md` (supported Liferay versions).

### Changed

- The monolithic skills of 0.2.x are split into focused skills, one per kind of component, each with its own reference guides, templates and scripts.
- Fragments and style books go into design libraries instead of the site.

### Removed

- The project upgrader (`upgrades/`): it copied new script versions into each workspace, which is unnecessary now that everything runs from the plugin.
- The Playwright-based fragment and style book import, replaced by API-based deploy scripts.

### Known limits

- The scripts were checked during development on Liferay DXP 2026.Q4.0 and 2026.Q4.1 only. The other supported versions (2026.Q3.10, 2026.Q1.15 LTS) and 2026.Q4.2 have not been tested yet.
- Master pages and display page templates are still deployed to the site, not into design libraries.
- Several skills still work from guides without a deploy script, among them workflows and custom elements.

[Unreleased]: https://github.com/lr-timbraun/liferay-demo-agents/compare/v0.3.4...develop
[0.3.4]: https://github.com/lr-timbraun/liferay-demo-agents/compare/v0.3.3...v0.3.4
[0.3.3]: https://github.com/lr-timbraun/liferay-demo-agents/compare/v0.3.2...v0.3.3
[0.3.2]: https://github.com/lr-timbraun/liferay-demo-agents/compare/v0.3.1...v0.3.2
[0.3.1]: https://github.com/lr-timbraun/liferay-demo-agents/compare/v0.3.0...v0.3.1
[0.3.0]: https://github.com/lr-timbraun/liferay-demo-agents/compare/v0.2.2...v0.3.0
