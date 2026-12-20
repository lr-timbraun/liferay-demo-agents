# Specification Guide: Cloned Site Copies (`liferay/specs/site-copy/[scenario-name]/`)

This reference document defines the mandatory sections and visual schemas for authoring Cloned Site Copy specifications.

---

## Mandatory Markdown Structure

Every Site Copy specification file MUST implement the following sections. Its output is not deployable code but the specifications the Site Copy Agent drafts in `liferay/specs/site-copy/[scenario-name]/`; each of them follows the spec-creation skill and is self-contained.

### Build Target
*   **Output:** `liferay/specs/site-copy/<scenario-name>/` (the drafted fragment, content, site design and page specifications).
*   **Depends on:** the target site and Space, by ERC.

### 1. Environment & Target Inputs
*   **Source Site URL to Clone:** The external URL of the site to be cloned, which the Site Copy Agent will use as its crawling target.
*   **Target Portal Site Name:** Friendly, human-readable name of the destination site.
*   **Target Portal Site ERC:** Stable, persistent External Reference Code of the destination site.
*   **Target Asset Space Name:** Friendly, human-readable name of the connected Space used for media and content.
*   **Target Asset Space ERC:** Stable, persistent External Reference Code of the connected Space.

### 2. Existing Global Asset Auditing
The specification must list all pre-existing reusable assets using a single unified markdown table to prevent duplicate asset creation on disk. Each entry must define:
*   `Type`: The asset class, such as stylebook, fragment, content-structure, content-item, or file-media.
*   `Name`: Friendly display name of the existing asset.
*   `Workspace Path`: The relative folder path inside the local workspace for development lookup.
*   `System Location`: The Space, Site, or Design Library container where the asset resides, including folder hierarchies.
*   `System ERC`: The stable External Reference Code of the asset inside the portal.

#### Mandatory Tabular Structure:
```
| Type | Name | Workspace Path | System Location (Container -> Path/Set) | System ERC |
| :--- | :--- | :--- | :--- | :--- |
| [type] | [Name] | [relative_path] | [Space/Site/Library -> Folder/Set] | [ERC] |
```

### 3. Copy Scope
*   **Pages:** one row per source page to copy: source URL, target page ERC, page name per language, and target friendly URL. Pages not listed are not copied.
*   **Languages:** the languages the copy is built in, and which one the source texts are in.
*   **Exclusions:** sections, widgets or page areas of the source to leave out (e.g. cookie banners, chat widgets, third-party embeds).

### 4. Naming
The names the Site Copy Agent gives everything it specifies, so its specifications fit the rest of the demo:
*   **Design Library ERC:** the design library (from the site spec) that receives the fragment set and the Style Book. Fragments and Style Books live in design libraries, never in the site; the master page is built in the site.
*   **Fragment Set:** key and display name of the set that receives new fragments.
*   **Master Page ERC** and **Style Book Key** for the copied site.
*   **ERC Prefix:** the prefix for new content structures, content items and files (e.g. `ACME_`).
*   **Spec ID Prefix:** the prefix for the ids of the specifications it drafts (e.g. `SPEC-ACME-`), which the Orchestrator adds to `IMPLEMENTATION_PLAN.md`.

---

## What the Site Copy Agent Drafts, and the Check

The Site Copy Agent writes these specifications into `liferay/specs/site-copy/<scenario-name>/`, each following its own guide and template:
*   `fragments/<fragment-key>-spec.md`: one fragment spec per copied section, with its fixed fragment key. The copied markup keeps its structure, but colors and spacing become Style Book tokens, and every image and every link into the site becomes an editable that the page sets; the fragment carries no image files (create-fragment skill, [SKILL.md](../../create-fragment/SKILL.md), "Styling").
*   `content/<structure-erc>-spec.md`: one CMS content spec per repeating block.
*   `site-design-spec.md`: the site design spec with the Style Book key of the Naming section.
*   `pages/<page-erc>-spec.md`: one master page spec and one content page spec per page of the Copy Scope. In the Page Structure table, every fragment key and content structure ERC is written in backticks (`` `acme-hero` ``, `` `ACME_SERVICE` ``).

Before handing back, the agent runs the spec-creation skill's check and fixes every problem it lists, until it prints `OK`:
```
python <skill_dir>/scripts/check_site_copy_specs.py liferay/specs/site-copy/<scenario-name>/
```
It reports, with file and line: missing, misplaced or empty sections, template placeholders that were not replaced, references to other documents, content structure or item ERCs that are not uppercase letters, digits and `_`, fragment keys and content structures a page names without a spec, a Style Book key other than the site design spec's, a master page without a spec, and, when this site copy specification is in the scenario folder or next to it, Copy Scope pages without a page spec and names that differ from the Naming section.
