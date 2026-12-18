# Specification Guide: Taxonomy (`liferay/specs/taxonomy/`)

A Taxonomy specification describes the taxonomy of one Space: one vocabulary and its category tree, which content types editors categorize with it, and the Space's tags. Taxonomy lives only in Spaces: the items of a Space use the vocabularies and tags of that Space. Pages filter and group content by these categories (Category Facet, Collection Display filters), so the ERCs written here are what page specs and content specs use. The content-agent builds everything from this file alone, so write every value out. <!-- covers liferay-content.taxonomy-in-spaces -->

Write one spec per vocabulary. Tags have no tree; put the tags of one Space in a tags-only taxonomy spec, with slug `<space-slug>-tags` and `None` under Vocabulary and Categories. When several Spaces need the same vocabulary, write one spec per Space. Commerce product categories are not Space taxonomy: they live in the Global site, where the storefront opens their category pages, and the Commerce Catalog spec defines them (its section 3).

Name the file after the vocabulary: `liferay/specs/taxonomy/<vocabulary-slug>-spec.md`.

---

## Mandatory Markdown Structure

### Build Target
*   **Output:** `liferay/taxonomy/<vocabulary-slug>/`, where the content-agent writes the taxonomy file (`taxonomy.json`) it deploys.
*   **Depends on:** the Space (by ERC) and the content structures the vocabulary is limited to (section 2). A vocabulary limited to a structure can only be created once the structure exists: the structure's content task deploys the structure and stops until this taxonomy exists, then runs again to save its items. <!-- covers liferay-content.content-types-exist -->

### 1. Vocabulary
*   **Space ERC:** the Space that holds the vocabulary (and the tags). Only items of this Space can use it.
*   **Name:** per language the demo uses, e.g. `en-US: Industry; de-DE: Branche`, at most 75 characters. Editors see it when they categorize an item; visitors see it as the facet title.
*   **ERC:** stable External Reference Code (uppercase letters, digits, `_`), e.g. `ACME_INDUSTRY`. Never use the `L_` prefix. <!-- covers liferay-content.taxonomy-erc-format -->
*   **Description:** one sentence, per language.
*   **Visibility:** `public` (visitors see the categories, e.g. in a Category Facet or on a display page) or `internal` (only editors see them; for back-office sorting, never for facets). A public vocabulary makes the Space's vocabularies and categories visible to guests, including categories editors add later. <!-- covers liferay-content.internal-vocabulary-editors-only -->
*   **Facet Reference:** the value pages use to filter by this vocabulary: `<Space ERC>&&<vocabulary ERC>`, e.g. `ACME_NEWSROOM&&ACME_INDUSTRY`.

### 2. Usage
*   **Applies To:** one row per content structure of the Space that editors categorize with this vocabulary: its ERC, and whether a category is **required** (editors cannot save an item of that type without one, and every item the demo creates of that type must carry one). Write `All content types` when the demo does not show a restriction.
*   **Multiple Categories:** `yes` when an item may carry several categories of this vocabulary, `no` for exactly one.

### 3. Categories
One row per category, parents before their children: category ERC (uppercase letters, digits, `_`, e.g. `ACME_INDUSTRY_AUTOMOTIVE`), parent category ERC (`-` for a top-level category), name per language, and description when visitors see it. Content specs assign categories by category ERC, so write the full tree, in the order editors and facets should list it. Keep names short (facets show them as filter labels; Liferay cuts them at 255 characters), in the demo's language, and different from the other categories under the same parent. <!-- covers liferay-content.taxonomy-names --> Categories removed in a later revision stay in Liferay: to change a category, rename it under its ERC instead of replacing it. <!-- covers liferay-content.categories-parents-first --> <!-- covers liferay-content.taxonomy-erc-format --> <!-- covers liferay-content.categories-stay -->

### 4. Tags
Only in a tags-only spec; `None` otherwise. One row per tag name of the Space. Liferay stores tag names in lowercase, so write them in lowercase. A tag has at most 75 characters and none of `& ' @ \ : , = < > / [ ] { } % | + # ? " ; * ~`: write `food and beverage`, not `food & beverage`. <!-- covers liferay-content.tag-names --> List only tags the demo relies on (search, filters, related content); content specs then assign them by name. <!-- covers liferay-content.tags-lowercase -->

### Demo Requirements
Concrete outcomes the demo relies on, e.g. "the Category Facet on `/web/acme/news` lists Automotive, Energy and Logistics", "the vocabulary is offered when an editor categorizes a News Article in the Acme Newsroom Space", "visitors never see the internal `Review Status` categories".

---
