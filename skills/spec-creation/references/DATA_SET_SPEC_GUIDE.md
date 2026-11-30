# Specification Guide: Data Sets (`liferay/specs/data-sets/`)

A Data Set specification describes one data set: an interactive table, list or card view over a REST collection (object entries, CMS content items or a headless endpoint), with its columns, filters, sorting, paging and actions. The object-agent builds it with the data set admin API (`/o/data-set-admin/data-sets`, created or updated by ERC); the page-assembly-agent later places it on a page by its ERC.

Name the file after the data set: `liferay/specs/data-sets/<slug>-spec.md`. The object-agent builds everything from this file alone, so write every value out.

---

## Mandatory Markdown Structure

### Build Target
*   **Output:** `liferay/data-sets/<slug>/`, where the object-agent keeps the data set payload and its re-runnable deployment script.
*   **Depends on:** the source the data set reads (object ERC, CMS content structure ERC and Space ERC, or the headless endpoint), the display page templates its item actions open (by page ERC), and client extensions it uses for renderers or filters (by id).

### 1. Data Set Identity
*   **Name:** label per language, as editors see it in the data set admin, e.g. `Open Support Tickets`.
*   **ERC:** stable External Reference Code (uppercase letters, digits, `_`), e.g. `ACME_OPEN_TICKETS`. Pages place the data set by this code.
*   **Description:** one sentence on what the data set shows.

### 2. REST Source
Liferay fetches `/o` + REST application + REST endpoint, so state all three:
*   **Source Type:** `object`, `CMS content` or `headless endpoint`.
*   **Source:** the object ERC, the content structure ERC with its Space ERC, or the headless API, e.g. `headless-admin-user`.
*   **REST Application:** object or content structure: `/c/<plural>`, e.g. `/c/supporttickets`; headless API: its module path, e.g. `/headless-admin-user`.
*   **REST Endpoint:** company-scoped or site-scoped object: `/`; CMS content: `/scopes/<Space ERC>`; headless API: the versioned collection path, e.g. `/v1.0/accounts`.
*   **REST Schema:** the item schema name: the object's or structure's CamelCase name (e.g. `SupportTicket`), or the headless schema (e.g. `Account`).
*   **Fixed Query Parameters:** parameters always added to the request, e.g. `filter=state eq 'open'` to show only open tickets, or `None`.

### 3. Visualization Modes
One row per mode the data set offers: `table`, `list` or `cards`, and which one opens by default. A mode is offered only when it has fields.
*   **Table:** its columns are listed in section 4.
*   **List and Cards:** the field shown in each slot: `title`, `description`, `image` (an image URL or attachment field) and `symbol` (a Lexicon icon field). Leave unused slots `-`.

### 4. Table Columns
One row per column, in display order: field name (case-sensitive, as the REST source returns it; picklist fields as `<field>.name` for the label or `<field>.key` for the key; related fields as `<relationshipName>.<field>`), label per language, renderer, and sortable.
*   **Renderers:** `default` (plain text or number), `label` (badge, for picklists and states), `status` (workflow status badge), `date`, `dateTime`, `boolean`, `link`, `image`, `actionLink` (the value opens the first item action), or a client extension renderer by its id.
*   **Sortable:** only direct fields; related and picklist sub-fields (`<field>.name`) are never sortable.

### 5. Filters
One row per filter, in display order:
*   **Selection:** field name, label per language, values from a picklist (picklist ERC) or from a REST source (REST application, endpoint, schema, and the item key and label fields), single or multiple choice, include or exclude, and preselected values (picklist keys) if any.
*   **Date range:** date or date-time field, label per language, and an optional preset `from` / `to` (ISO 8601 dates).
*   **Client extension:** the filter client extension id, the field it filters, label per language.

### 6. Sorting, Search and Paging
*   **Sort Options:** one row per option the user can pick: field name, label per language, direction (`asc` or `desc`), and which one is the default sort.
*   **Search:** search box shown (`yes` / `no`) and search as you type (`yes` / `no`).
*   **Page Size:** default items per page and the selectable sizes, e.g. `20` of `10, 20, 50`.
*   **Empty State:** whether the management bar (search, filters, sort) stays visible when there are no items.

### 7. Actions
*   **Item Actions:** one row per action in the item's action menu, in order: label per language, icon (Lexicon icon name), type, URL, permission key, and messages.
    *   **Type:** `link` (opens the URL), `modal` or `sidePanel` (opens the URL in a modal with its size `sm`, `lg` or `full-screen`, or in a side panel, with a title per language), `async` (calls the URL with a method, e.g. `DELETE`, and reloads), `headless` (calls the REST action the item itself offers under the permission key).
    *   **URL:** written out in full; `{fieldName}` is replaced with the item's value, e.g. `/web/acme/tickets/{friendlyUrlPath}` opens the item's display page, `/o/c/supporttickets/{id}` deletes it.
    *   **Permission Key:** the item action that must be present for the user (`get`, `update`, `delete`, `permissions`), or `None` to always show it.
    *   **Messages:** confirmation message per language and its type (`info`, `secondary`, `success`, `danger`, `warning`); success and error messages per language for `async` and `headless` actions.
*   **Creation Actions:** one row per button in the add menu: label per language, icon, type (`link`, `modal`, `sidePanel`), URL, and permission key (`create` shows it only to users who may add items).

### 8. Audience
*   **Shown To:** the users or roles the demo shows the data set to, and the page it is placed on (by page ERC).
*   **Visible Items:** which items each of these users sees. The data set shows only what the REST source returns for that user (object permissions, account restriction), so state the expected result, e.g. `anna.berger@acme.com sees her 3 open tickets`.

### Demo Requirements
Concrete outcomes the demo relies on, e.g. "the table opens sorted by due date, oldest first", "filtering Status = Overdue leaves exactly 2 rows", "the View action opens the ticket's display page".
