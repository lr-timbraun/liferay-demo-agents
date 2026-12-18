---
name: spec-creation
description: Standardized, self-contained Markdown spec formats (guides and templates) for every buildable demo item - fragments, objects, CMS content, custom elements, pages, workflows, site design, sites and Spaces, taxonomy, users and accounts, roles, commerce catalogs, backend actions, data sets, Collections and navigation menus.
---

# Skill: Specification Creation (Sub-Agent Implementation)

## Description
This skill provides the unified specification structures, templates, and formatting standards utilized by spec-authoring agents (the Orchestrator and the Site Copy Agent) to draft technical, zero-guesswork specifications inside `liferay/specs/`.

---

## General Specification Policy (Shared Mandates)

Every specification file created under `liferay/specs/` MUST adhere to the following shared standards:

### 1. Mandatory Unified Front Matter Header
Every spec file MUST start with this exact Front Matter header containing a unique tracking ID, status variable, and full ISO 8601 timestamp:
```
---
id: SPEC-[TYPE]-[SLUG]
title: [Descriptive Specification Title]
type: [fragment | object | content-structure | custom-element | site-copy | site-design | page-assembly | workflow | site-space | taxonomy | users-accounts | roles-permissions | commerce-catalog | backend-action | data-set | collection | navigation-menu]
status: [Planned | Drafted | User-Approved | Completed]
last_updated: YYYY-MM-DDTHH:MM:SSZ
---
```
The `id` is stable for the life of the spec (e.g. `SPEC-FRAGMENT-HERO-BANNER`). `IMPLEMENTATION_PLAN.md` references every spec by this `id`; never rename it once a task points to it.

### 2. Self-Contained Specifications (CRITICAL)
A spec is the only input its implementing sub-agent receives: the Orchestrator delegates a task by passing the spec's path, nothing more. The spec MUST therefore contain every detail needed to build its item, written out in full:
*   **Names and identifiers:** every name, key, ERC, URL and label the item defines or uses, even when another spec holds the same value.
*   **Content:** all real texts, sample data and default values. Never placeholders, and never "to be decided by the implementer".
*   **Demo requirements:** the concrete outcomes the demo depends on (data that must exist, states that must be reachable, texts that must appear), stated as requirements of this item.
*   **Output:** where the implementer writes its files.

A spec MUST NOT send the implementer elsewhere for details: no references to `DEMO_PLAN.md`, `IMPLEMENTATION_PLAN.md`, storyboard steps or other specs ("see the hero spec", "as in step 4"). Items it depends on are named by their identifiers (ERC, key, URL), which the implementer uses directly. The link from a spec to its task and storyboard step lives only in `IMPLEMENTATION_PLAN.md`, matched by the spec `id`. When a detail is missing, fix the spec instead of explaining it in the delegation.

### 3. Mandatory Section Order
Every spec file follows this order, with the type-specific sections of its template in the middle:
1.  Front Matter header (section 1 above) and the `# Specification: [Name]` title.
2.  **`## Build Target`**: the output location (folder or file the implementer creates) and the deployed items it depends on, by identifier (`None` if it has no dependencies).
3.  The type-specific sections from the template and reference guide.
4.  **`## Demo Requirements`**: a checklist of concrete, verifiable outcomes the demo depends on, or `None`.
5.  **`## Additional Instructions`** and **`## History`** (section 5 below).

### 4. Strict Read-on-Demand Protocol (Anti-Context-Bloat)
To preserve context window efficiency and prevent cognitive token bloat during spec authoring, you MUST NOT load multiple standards guides. You MUST adhere to this strict loading sequence:
1.  Read this `SKILL.md` file first to register the general metadata rules and tracking headers.
2.  Identify the exact type of asset specification you are preparing to author.
3.  Read **ONLY the single, specific reference guide** matching that type from the `references/` directory.
4.  **You are strictly forbidden from reading any other reference guides** in the `references/` folder during that turn.

### 5. Mandatory Footer Sections (Additional Instructions & Changelog History)
Every specification file created under `liferay/specs/` MUST terminate with these exact two standard H2 sections:
*   **`## Additional Instructions`**: A dedicated section for capturing any special edge-case requirements, visual rules, or custom boundary guidelines.
*   **`## History`**: one entry per version, oldest first, each a `###` heading with the version, the date, the author (`Orchestrator` or the sub-agent's name) and, for a change made from a change file, its number. The spec starts with the first entry:
    ```
    ## History

    ### v1.0 (2026-12-12, Orchestrator)
    Initial specification.

    ### v1.3 (2026-12-18, fragment-agent, change 03)
    Changed: the "Request a demo" button links to the contact page instead of the form.
    Why: the User wants every enquiry to go through the contact page (scene 4).
    Verified: the fragment was redeployed; the button's link on the home page points to /contact.
    Supersedes: v1.1
    ```
    The sub-agent that carries out a change file appends the entry after it has verified the change: the next version (a minor step for each change), past tense, so the entry reads as a record and not as an instruction. `Changed:`, `Why:` and `Verified:` in every entry; `Cause:` for a defect, with what caused it; `Supersedes:` when the entry overturns an earlier one, which stays as it is. The body of the spec always describes the current state; the History says how it got there. A spec written before this format keeps its table; new entries go below it in this format.

### 6. The Smallest Component That Fits, One Purpose Each
Decide which kind of component each part of a page or feature is before writing its spec. Choose the smallest kind that **fully** meets every requirement the storyboard sets for that part: its content, its look, its interactions, the data it shows or changes, its languages and how it behaves on mobile. Check each requirement against what the kind can do; when you are not sure a kind can meet all of them, take the next one up. A component that meets most of the requirements is rebuilt later as a different kind, which costs more than choosing the right kind first. In order of preference:
1.  **Built-in:** layout and data plumbing: Containers and Grids, the built-in Heading, Paragraph, Image, Button and Separator, widgets, a Menu Display, a Collection Display over CMS content or object entries, or a data set. Lists and tables of existing data need no custom code.
2.  **Custom fragment:** for a designed section of a page. Its configuration fields and editables let each page set its own texts, images and options, so one fragment serves every page that shows that section.
3.  **Custom element:** only for client-side interactivity a fragment can't do: state across several steps, live calculations, calls whose results change the UI. Its properties are the same on every page that places it.
4.  **Microservice:** only for logic that must run on the server when data changes (object actions, workflow actions, validation rules).

**Where a custom element's logic runs.** When a custom element triggers logic, decide in this order:
1.  **In the element**, when the logic needs no secret and no server: it runs in the browser, and no microservice is needed.
2.  **Through Liferay**, when the result changes or belongs to a record (a claim is triaged, a ticket gets a priority): the element saves the entry (or a `standalone` object action button runs on it), and an object action or workflow action calls the microservice, which writes the result back to the entry. This is the default for anything that needs a server: the result is stored, and Liferay's permissions, workflow and audit trail apply. Liferay runs the action after it answers the element, so an element that shows the result reads the entry again until the field is set (its spec says which field, how often and for how long).
3.  **A direct call from the element to a microservice route**, only for a request whose answer the user waits for and that is not stored anywhere (an estimate, a quote, an eligibility check, an AI summary, a live lookup in an outside system), and only when the logic needs a server (a secret, an outside system, protected computation). Object actions can't serve this case: Liferay queues the call and never returns the service's answer. The custom element spec states why options 1 and 2 don't fit (`Direct Call Reason`) and names the regular role that lets its personas get a token; the backend action spec describes the route as a `customRoute`.

**Designed sections are custom fragments.** The built-in presentational fragments (Card, Banner Slider, Slider, the built-in headers and footers) look generic and can't carry the demo's design: never use them. In particular:
*   **Header and footer** are one custom fragment each, placed on the master page, never a stack of built-in fragments. Each renders its own navigation: a `navigationMenuSelector` configuration field takes the site navigation menu, and the fragment's template renders its items in the fragment's own markup (desktop menu, submenus, mobile burger), so the design is not limited by a built-in menu.
*   **Cards, banners, heroes and teasers** are custom fragments. Cards in a Collection Display are a custom card fragment whose editables the Collection Display maps to the item's fields.

Give each component **one purpose**. Don't build one component that serves two different jobs, such as one custom element for a summary card on one page and a form on another: build two, each with its own spec. When the same section differs between pages only in texts, images or options, that is one fragment with configuration fields, not two components.

Never wrap built-in plumbing in a custom fragment only to add a heading, a text or a button: place a built-in Heading, Paragraph or Button next to it on the page. A heading that differs per page above a list of existing data is a built-in Heading plus a Collection Display (or data set) on each page, not a custom fragment around the list.

---

### 7. Identifiers That Cannot Collide
Every identifier a spec defines must work on every redeploy and every time the demo runs:
*   **In spec and data files** (ERCs, keys, friendly URLs, URL titles, file names): derived from what the item is (`ACME_NEWS_PLANT_OPENING`, `acme-hero-banner`), never from a date, a counter or a random value, so a redeploy finds and updates the same item instead of creating a copy. Unique within their scope: ERCs per type across the whole demo (prefix them with the demo's short name), friendly URLs per site, URL titles and keys per structure or set. Only the characters the target format allows; the deploy scripts list the rules and refuse anything else at `--check`.
*   **Created at run time** by code a spec describes (a custom element, fragment JavaScript or a microservice that creates entries or uploads files): the spec says how each identifier is made unique per record, following the api-usage skill's "Identifiers Created at Run Time": a generated id in every uploaded file name, a unique or no document title, ERCs of new entries left to Liferay or generated, never derived from user input. A demo step that repeats an action (two users uploading `receipt.pdf`, the presenter submitting twice) must work every time.

## Type-Specific Skill Directories

| Spec Type | Target Directory | Active Reference Guide (Read on Demand ONLY) |
| :--- | :--- | :--- |
| **Page Fragment** | `liferay/specs/fragments/` | **`references/FRAGMENT_SPEC_GUIDE.md`** |
| **Object Schema** | `liferay/specs/objects/` | **`references/OBJECT_SPEC_GUIDE.md`** |
| **CMS Content** | `liferay/specs/content/` | **`references/CONTENT_STRUCTURE_SPEC_GUIDE.md`** |
| **Custom Element** | `liferay/specs/client-extensions/` | **`references/CUSTOM_ELEMENT_SPEC_GUIDE.md`** |
| **Site Copy Scenario** | `liferay/specs/site-copy/[scenario-name]/` | **`references/SITE_COPY_SPEC_GUIDE.md`** |
| **Site Design (Styling)** | `liferay/specs/site-design/` | **`references/SITE_DESIGN_SPEC_GUIDE.md`** |
| **Page Assembly (Layout)**| `liferay/specs/pages/` | **`references/PAGE_ASSEMBLY_SPEC_GUIDE.md`** |
| **Workflow** | `liferay/specs/workflows/` | **`references/WORKFLOW_SPEC_GUIDE.md`** |
| **Site & Space** | `liferay/specs/sites/` | **`references/SITE_SPACE_SPEC_GUIDE.md`** |
| **Taxonomy** | `liferay/specs/taxonomy/` | **`references/TAXONOMY_SPEC_GUIDE.md`** |
| **Users & Accounts** | `liferay/specs/users/` | **`references/USERS_ACCOUNTS_SPEC_GUIDE.md`** |
| **Roles & Permissions** | `liferay/specs/roles/` | **`references/ROLES_PERMISSIONS_SPEC_GUIDE.md`** |
| **Commerce Catalog** | `liferay/specs/commerce/` | **`references/COMMERCE_CATALOG_SPEC_GUIDE.md`** |
| **Backend Action** | `liferay/specs/backend-actions/` | **`references/BACKEND_ACTION_SPEC_GUIDE.md`** |
| **Data Set** | `liferay/specs/data-sets/` | **`references/DATA_SET_SPEC_GUIDE.md`** |
| **Collection** | `liferay/specs/collections/` | **`references/COLLECTION_SPEC_GUIDE.md`** |
| **Navigation Menu** | `liferay/specs/navigation/` | **`references/NAVIGATION_MENU_SPEC_GUIDE.md`** |

---

## Checking Site Copy Specifications

The Site Copy Agent checks the specifications it drafted for a scenario before it hands back, and fixes every problem the script lists until it prints `OK`:
```
python <skill_dir>/scripts/check_site_copy_specs.py liferay/specs/site-copy/<scenario-name>/
```
Run it from the workspace root; it does not contact Liferay. Each problem names its file and line. Per spec, it checks that every `##` section of the spec type's template is there, in order and filled, that no template placeholder is left, that the spec refers to no other document (Section 2) and that a content spec's structure and item ERCs are uppercase letters, digits and `_`, as the content script requires. Across the scenario, it checks that the site design spec and one master page spec exist, that every fragment key and content structure ERC a page names in backticks has its spec, that every page uses the site design spec's Style Book and the scenario's master page, and, when the scenario's site copy spec is found (in the folder, or next to it with the folder as its Output), that the Copy Scope pages have page specs and the Naming is used. Fenced code blocks, which hold the copied source markup, are not checked.

---

## Available Resources
- Site copy spec check: `scripts/check_site_copy_specs.py`
- Fragment Template: `templates/fragment-spec.template.md`
- Object Template: `templates/object-spec.template.md`
- CMS Content Template: `templates/content-structure-spec.template.md`
- Custom Element Template: `templates/custom-element-spec.template.md`
- Site Copy Template: `templates/site-copy-spec.template.md`
- Site Design Template: `templates/site-design-spec.template.md`
- Page Assembly Template: `templates/page-assembly-spec.template.md`
- Workflow Template: `templates/workflow-spec.template.md`
- Site & Space Template: `templates/site-space-spec.template.md`
- Taxonomy Template: `templates/taxonomy-spec.template.md`
- Users & Accounts Template: `templates/users-accounts-spec.template.md`
- Roles & Permissions Template: `templates/roles-permissions-spec.template.md`
- Commerce Catalog Template: `templates/commerce-catalog-spec.template.md`
- Backend Action Template: `templates/backend-action-spec.template.md`
- Data Set Template: `templates/data-set-spec.template.md`
- Collection Template: `templates/collection-spec.template.md`
- Navigation Menu Template: `templates/navigation-menu-spec.template.md`
