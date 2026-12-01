# Specification Guide: Taxonomy (`liferay/specs/taxonomy/`)

A Taxonomy specification describes one vocabulary and its category tree: where it lives, which content types editors categorize with it, and every category. Pages filter and group content by these categories (Category Facet, Collection Display filters), so the ERCs written here are what page specs and content specs use. The content-agent builds everything from this file alone, so write every value out.

Write one spec per vocabulary. Tags have no tree; put the tags of one Space (or site) in a tags-only taxonomy spec, with slug `<space-slug>-tags` and `None` under Vocabulary and Categories. The Commerce product taxonomy is not covered here; it belongs to the Commerce Catalog spec.

Name the file after the vocabulary: `liferay/specs/taxonomy/<vocabulary-slug>-spec.md`.

---

## Mandatory Markdown Structure

### Build Target
*   **Output:** `liferay/taxonomy/<vocabulary-slug>/`, where the content-agent writes the taxonomy file (`taxonomy.json`) it deploys.
*   **Depends on:** the site the vocabulary lives in when it is not `Global`, the Space or site that holds the tags, and the content structures or objects the vocabulary is limited to (section 2), by ERC. A vocabulary limited to a structure can only be created once the structure exists: the structure's content task deploys the structure and stops until this taxonomy exists, then runs again to save its items.

### 1. Vocabulary
*   **Name:** per language the demo uses, e.g. `en-US: Industry; de-DE: Branche`. Editors see it when they categorize an item; visitors see it as the facet title.
*   **ERC:** stable External Reference Code (uppercase letters, digits, `_`), e.g. `ACME_INDUSTRY`. Never use the `L_` prefix. Global already holds Liferay's CMS vocabularies `Topic` (`L_TOPIC`), `Audience` (`L_AUDIENCE`) and `Stage` (`L_STAGE`), still empty; reuse one of them only when its name fits, and then write its ERC here and list only the categories to add.
*   **Description:** one sentence, per language.
*   **Location:** `Global` (default) or a site ERC.
    *   `Global`: the vocabulary is available in the CMS for Space content and on every site. Use it for anything stored in a Space (CMS structures, files) and for company-scoped objects.
    *   A site ERC: the vocabulary exists only in that site. Use it only for site-scoped objects that a single site uses.
*   **Visibility:** `public` (visitors see the categories, e.g. in a Category Facet or on a display page) or `internal` (only editors see them; for back-office sorting, never for facets).
*   **Facet Reference:** the value pages use to filter by this vocabulary: `<group ERC>&&<vocabulary ERC>`, where the group is `L_GLOBAL` for a Global vocabulary or the site ERC, e.g. `L_GLOBAL&&ACME_INDUSTRY`.

### 2. Usage
*   **Applies To:** one row per content type editors categorize with this vocabulary: its ERC, its kind (`CMS structure`, `object`, `file`), and whether a category is **required** (editors cannot save an item of that type without one, and every item the demo creates of that type must carry one). Write `All content types` when the demo does not show a restriction. An object only accepts categories when its categorization feature is enabled.
*   **Multiple Categories:** `yes` when an item may carry several categories of this vocabulary, `no` for exactly one.

### 3. Categories
One row per category, parents before their children: category ERC (uppercase letters, digits, `_`, e.g. `ACME_INDUSTRY_AUTOMOTIVE`), parent category ERC (`-` for a top-level category), name per language, and description when visitors see it. Content specs assign categories by vocabulary and category ERC, so write the full tree, in the order editors and facets should list it. Keep names short (facets show them as filter labels) and in the demo's language.

### 4. Tags
Only in a tags-only spec; `None` otherwise.
*   **Location:** the Space ERC (or site ERC) where the tagged items live. Tags belong to one Space or site.
*   **Tags:** one row per tag name. Liferay stores tag names in lowercase, so write them in lowercase. List only tags the demo relies on (search, filters, related content); content specs then assign them by name.

### Demo Requirements
Concrete outcomes the demo relies on, e.g. "the Category Facet on `/web/acme/news` lists Automotive, Energy and Logistics", "the vocabulary is offered when an editor categorizes a News Article in the Acme Newsroom Space", "visitors never see the internal `Review Status` categories".

---
