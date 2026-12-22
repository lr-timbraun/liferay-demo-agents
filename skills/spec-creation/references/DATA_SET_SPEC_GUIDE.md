# Specification Guide: Data Sets (`liferay/specs/data-sets/`)

A Data Set specification describes one data set: an interactive table, list or card view over a REST collection (object entries, CMS content items or a headless endpoint), with its columns, filters, sorting, paging and actions. The object-agent builds it with the data set admin API (`/o/data-set-admin/data-sets`, created or updated by ERC); the page-assembly-agent later places it on a page by its ERC.

Name the file after the data set: `liferay/specs/data-sets/<slug>-spec.md`. The object-agent builds everything from this file alone, so write every value out.

---

## Mandatory Markdown Structure

### Build Target
*   **Output:** `liferay/data-sets/<slug>/`, where the object-agent writes the data set file (`data-set.json`) it deploys.
*   **Depends on:** the source the data set reads (object ERC, CMS content structure ERC and Space ERC, or the headless endpoint), the display page templates its item actions open (by page ERC), and cell renderer client extensions it uses (by id).

### 1. Data Set Identity
*   **Name:** as editors see it in the data set admin, e.g. `Open Support Tickets` (one name; Liferay stores no translations for it). <!-- covers data-set-creation.name-one-language -->
*   **ERC:** stable External Reference Code (uppercase letters, digits, `_`), e.g. `ACME_OPEN_TICKETS`. Pages place the data set by this code. <!-- covers data-set-creation.erc-format -->
*   **Description:** one sentence on what the data set shows.

### 2. REST Source
*   **Source:** one of
    *   an object: its ERC, and for a site-scoped object the site whose entries it shows;
    *   CMS content: the content structure ERC and the Space ERC; the data set shows the approved items. Add `drafts` only for a data set editors use to see drafts (signed-in users only, never guests). One data set reads one list: when guests need the approved items and editors their drafts, plan two data sets; <!-- covers data-set-creation.drafts-signed-in-only -->
    *   a headless endpoint: REST application (module path, e.g. `/headless-admin-user`), REST endpoint (versioned collection path, e.g. `/v1.0/accounts`) and REST schema (e.g. `Account`).
*   **Fixed Query Parameters:** parameters always added to the request, e.g. `filter=state eq 'open'` to show only open tickets, or `None`. They may use the tokens `{siteId}`, `{scopeKey}`, `{userId}` and `{userExternalReferenceCode}`.

### 3. Visualization Modes
One row per mode the data set offers: `table`, `list` or `cards`, and which one opens by default. A mode is offered only when it has fields.
*   **Table:** its columns are listed in section 4.
*   **List and Cards:** the field shown in each slot: `title`, `description`, `image` (an image URL or attachment field) and `symbol` (a Lexicon icon field). Leave unused slots `-`. Slots show the value as it is, with no renderer: use text or number fields, a picklist's label as `<field>.name`, or a related entry's field. Never a date, date-time or boolean field, or a picklist itself: dates show as `2027-01-15T00:00:00.000Z`, booleans as nothing, and a picklist breaks the data set. When a card should show a date or a yes/no, the object needs a text field its entries fill with the formatted value (name it in the object spec), or the field goes into a table column. <!-- covers data-set-creation.slot-field-types -->

### 4. Table Columns
One row per column, in display order: field name (case-sensitive, as the REST source returns it; picklist fields as `<field>.name` for the label or `<field>.key` for the key; related fields as `<relationshipName>.<field>`), label per language, renderer, and sortable. Each field appears in at most one column. <!-- covers data-set-creation.one-column-per-field -->
*   **Renderers:** `default` (plain text or number), `label` (badge, for picklists and states), `status` (workflow status badge), `date`, `dateTime`, `boolean`, `link`, `image`, `actionLink` (the value opens the first item action), or a client extension renderer by its id. <!-- covers data-set-creation.renderers -->
*   **Sortable:** only direct fields; related and picklist sub-fields (`<field>.name`) are never sortable. <!-- covers data-set-creation.sortable-direct-only -->

### 5. Filters
One row per filter, in display order, with at most one filter per field: <!-- covers data-set-creation.one-filter-per-field -->
*   **Selection:** field name, label per language, values from a picklist (picklist ERC) or from a related object (its ERC and the field shown as the option label; the field is the relationship's `r_<relationship>_c_<object>ERC` field), and single or multiple choice. Visitors can switch a selection to exclude themselves.
*   **Date range:** date or date-time field and label per language.

### 6. Sorting, Search and Paging
*   **Sort Options:** one row per option the user can pick: field name, label per language, direction (`asc` or `desc`), and which one is the default sort.
*   **Search:** search box shown (`yes` / `no`) and search as you type (`yes` / `no`).
*   **Page Size:** default items per page and the selectable sizes, e.g. `20` of `10, 20, 50`.
*   **Empty State:** whether the management bar (search, filters, sort) stays visible when there are no items.

### 7. Actions
*   **Item Actions:** one row per action in the item's action menu, in order: label per language, icon (Lexicon icon name), type, URL, permission key, and messages.
    *   **Type:** `link` (opens the URL), `modal` (opens it in a modal) or `sidePanel` (opens it in a side panel). An action only opens a URL: a data set cannot delete or change items. <!-- covers data-set-creation.action-targets -->
    *   **URL:** written out in full; `{fieldName}` is replaced with the item's value, for top-level fields only (`{id}`, `{friendlyUrlPath}`, `{externalReferenceCode}`). An object entry's display page is `/web/<site>/<URL separator>/{friendlyUrlPath}`, a CMS item's `/web/<site>/<URL separator>/<space friendly URL>/{friendlyUrlPath}`, e.g. `/web/acme/news/acme-newsroom/{friendlyUrlPath}`. <!-- covers data-set-creation.action-url-top-level-fields -->
    *   **Permission Key:** the item action that must be present for the user (`get`, `update`, `delete`), or `None` to always show it.
    *   **Confirmation:** a confirmation question per language, or `None`.
*   **Creation Actions:** one row per button in the add menu: label per language, icon, type (`link`, `modal`, `sidePanel`), URL, and permission key (`create` shows it only to users who may add items).

### 8. Audience
*   **Shown To:** the users or roles the demo shows the data set to, and the page it is placed on (by page ERC).
*   **Visible Items:** which items each of these users sees. The data set shows only what the REST source returns for that user (object permissions, account restriction), so state the expected result, e.g. `anna.berger@acme.com sees her 3 open tickets`. <!-- covers data-set-creation.rows-per-viewer -->
*   **Check As:** who must and must not see rows of the data set, by email address of a demo user or `guest` for visitors who are not signed in (e.g. `anna.berger@acme.com: sees`, `guest: does not see`). The deploy script checks each one.
*   Data sets over CMS content work on public pages when the content is guest-visible: guests see its approved items, never drafts. A data set with `drafts` is for signed-in editors only.

### Demo Requirements
Concrete outcomes the demo relies on, e.g. "the table opens sorted by due date, oldest first", "filtering Status = Overdue leaves exactly 2 rows", "the View action opens the ticket's display page".
