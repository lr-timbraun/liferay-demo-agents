---
name: spec-creation
description: Standardized, self-contained Markdown spec formats (guides and templates) for every buildable demo item - fragments, objects, CMS content, custom elements, pages, workflows, site design, sites and Spaces, taxonomy, users and accounts, roles, commerce catalogs, backend actions, data sets and navigation menus.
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
type: [fragment | object | content-structure | custom-element | site-copy | site-design | page-assembly | workflow | site-space | taxonomy | users-accounts | roles-permissions | commerce-catalog | backend-action | data-set | navigation-menu]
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
*   **`## History`**: A standard Markdown changelog table tracking the file's incremental updates:
    ```
    ## History
    | Revision | Date | Author | Description of Changes |
    | :--- | :--- | :--- | :--- |
    | **v1.0** | YYYY-MM-DDTHH:MM:SSZ | Orchestrator | Initial specification draft |
    ```

### 6. The Smallest Component That Fits, One Purpose Each
Decide which kind of component each part of a page or feature is before writing its spec, and choose the smallest kind that does the job. Every step up costs a build, and a component that turns out too big or too small is rebuilt later. In order of preference:
1.  **Built-in:** a built-in fragment or widget, a Collection Display over CMS content or object entries, or a data set. Lists, cards and tables of existing data need no custom code.
2.  **Custom fragment:** for a designed section of a page. Its configuration fields and editables let each page set its own texts, images and options, so one fragment serves every page that shows that section.
3.  **Custom element:** only for client-side interactivity a fragment can't do: state across several steps, live calculations, calls whose results change the UI. Its properties are the same on every page that places it.
4.  **Microservice:** only for logic that must run on the server when data changes (object actions, workflow actions, validation rules).

Give each component **one purpose**. Don't build one component that serves two different jobs, such as one custom element for a summary card on one page and a form on another: build two, each with its own spec. When the same section differs between pages only in texts, images or options, that is one fragment with configuration fields, not two components.

Never wrap built-in components in a custom fragment only to add a heading, a text or a button: place a built-in Heading, Paragraph or Button next to them on the page. A heading that differs per page above a list of existing data is a built-in Heading plus a Collection Display (or data set) on each page, with no custom fragment at all. Plan a custom fragment only when the storyboard asks for a design the built-in components and the Style Book can't give.

---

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
| **Navigation Menu** | `liferay/specs/navigation/` | **`references/NAVIGATION_MENU_SPEC_GUIDE.md`** |

---

## Available Resources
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
- Navigation Menu Template: `templates/navigation-menu-spec.template.md`
