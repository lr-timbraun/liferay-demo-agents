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
*   **Fragment Set:** key and display name of the set that receives new fragments.
*   **Master Page ERC** and **Style Book Key** for the copied site.
*   **ERC Prefix:** the prefix for new content structures, content items and files (e.g. `ACME_`).
*   **Spec ID Prefix:** the prefix for the ids of the specifications it drafts (e.g. `SPEC-ACME-`), which the Orchestrator adds to `IMPLEMENTATION_PLAN.md`.
