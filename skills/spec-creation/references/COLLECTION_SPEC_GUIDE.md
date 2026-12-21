# Specification Guide: Collections (`liferay/specs/collections/`)

A Collection specification describes one Collection: a saved list of CMS content items or site-scoped object entries that Collection Displays on pages show, either chosen by filter rules and sorted (dynamic), or hand-picked in order (manual). The content-agent builds a Collection of CMS content, the object-agent a Collection of object entries, with the collection-creation skill; the page-assembly-agent later shows it by its ERC.

Plan a Collection for every list of CMS content on a page, also a plain "all items, newest first" one: a Collection Display directly over a structure shows its items only to administrators. For object entries, plan one when a list needs more than "all entries, newest first": its own order (by an event date, alphabetical, featured first), filters on categories, dates, numbers or text, or a fixed selection; lists that only filter by a boolean, picklist or tag need no Collection, the page spec filters the Collection Display directly.

Name the file after the Collection: `liferay/specs/collections/<slug>-spec.md`. The building agent builds everything from this file alone, so write every value out.

---

## Mandatory Markdown Structure

### Build Target
*   **Output:** `liferay/collections/<slug>/`, where the agent writes the collection file (`collection.json`) it deploys.
*   **Built by:** the content-agent (CMS content) or the object-agent (object entries).
*   **Depends on:** the site or Space, the content structure or object, the Spaces it lists, and the items, tags, categories and picklists its rules or hand-picked items name, all by ERC.

### 1. Collection Identity
*   **Title:** as editors see it, e.g. `Featured News` (one title; Liferay stores no translations for it). It must differ from every other Collection's title in the same site or Space. <!-- covers collection-creation.unique-title -->
*   **ERC:** stable External Reference Code (uppercase letters, digits, `_`), e.g. `ACME_FEATURED_NEWS`. Pages show the Collection by this code. <!-- covers collection-creation.erc-format -->
*   **Type:** `dynamic` (filter rules and sort order) or `manual` (hand-picked items in order).

### 2. Source and Scope
*   **Items:** one CMS content structure (ERC) or one **site-scoped** object (ERC). Liferay does not offer company-scoped objects in Collections; show their entries with a Collection Display over the object or a data set instead. <!-- covers collection-creation.objects-in-sites -->
*   **Lives In:** the site (ERC) or one Space (ERC). A Collection of object entries lives in the site. A Collection in a Space lists only that Space's items and every site connected to the Space can show it; a Collection in a site can list items from several Spaces connected to it.
*   **Spaces:** a dynamic Collection of CMS content in a site: the Spaces whose items it lists, each connected to the site. <!-- covers collection-creation.spaces-in-scope -->

### 3. Filter Rules
Dynamic only: one row per rule; an item must match all of them (there is no "or"). Columns: field, operator, value, match (`any` or `all`, for text, picklist, tag, category and keyword rules). A field has at most one rule per operator and match: put all values into that one row. <!-- covers collection-creation.one-rule-per-operator -->
*   **Field:** a field of the structure or object (case-sensitive), or `tags`, `categories`, `keywords`, or a common field: `title`, `userName`, `createDate`, `modified`, `displayDate`, `publishDate`, `expirationDate`, `reviewDate`, `priority`, `viewCount`, `externalReferenceCode`. Image, file, relationship, aggregation, formula, auto-increment, encrypted, email and location fields cannot filter. <!-- covers collection-creation.filterable-fields -->
*   **Operators per field type:** <!-- covers collection-creation.operators -->
    *   boolean: none, the value is `true` or `false`;
    *   date, date and time, integer, decimal: `eq`, `not-eq`, `gt`, `ge`, `lt`, `le`, `between` (two values); dates as `2027-03-15` (`2027-03-15 09:00`) or relative: `now`, `past-day`, `past-24-hours`, `past-week`, `past-month`, `past-year`, `next-month`, `last-year`;
    *   text: `contains` or `not-contains` with match, the value one or more terms (a quoted phrase is one term);
    *   picklist, tags, categories, keywords: `contains` or `not-contains` with match, the value a list of picklist keys, tag names, category ERCs, or terms.
*   **Liferay before 2026.Q4** (2026.Q3, the 2026.Q1 LTS): rules on `tags`, `categories` and `keywords` only; a rule on a field of the structure or object, a common field or a date needs 2026.Q4. For a demo on an earlier release, choose the items by tags or categories. <!-- covers collection-creation.filters-by-version -->
*   **Searchable fields:** every date, date and time, integer or decimal field of a CMS content structure that the Collection filters or sorts by must be marked searchable in the content structure's spec; every field of an object, indexed in the object's spec. Name these fields here too, so the spec of the structure or object can be checked. <!-- covers collection-creation.searchable-fields -->

### 4. Sort Order
Dynamic only: one or two levels, each a field and a direction (`asc` or `desc`), e.g. `eventDate asc`, then `title asc`. Without it, Liferay sorts by modified date, newest first. Long text, rich text, multiselect picklist fields, tags, categories, keywords and `externalReferenceCode` cannot sort. CMS items have no publish date: to sort by a date the demo controls, sort by a date field of the structure. <!-- covers collection-creation.two-sort-levels --> <!-- covers collection-creation.sortable-fields -->

### 5. Hand-Picked Items
Manual only: one row per item, in display order: the item ERC and, for CMS content, its Space ERC.

### Demo Requirements
Concrete outcomes the demo relies on, including the exact items the Collection lists in order (or their number) with the demo's content, e.g. "lists ACME_NEWS_SOLAR_PARK, ACME_NEWS_WIND_FARM, ACME_NEWS_GRID in this order", "the internal news item never appears". The building agent puts the expected list into the collection file, and the deploy fails when Liferay lists something else.
