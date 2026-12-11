# Specification Guide: Page Fragments (`liferay/specs/fragments/`)

A Fragment specification describes one custom page fragment: a small, reusable element of a page (a hero, a product card, a testimonial, a CTA), never a whole page. The fragment-agent builds it from this file alone, and page specifications place it by its key and fill its editables by id, so both must be fixed here.

Name the file after the fragment: `liferay/specs/fragments/<fragment-key>-spec.md`.

---

## Mandatory Markdown Structure

### Build Target
*   **Output:** `liferay/fragments/<set-key>/<fragment-key>/` (fragment folders sit directly in the set folder; there is no `fragments/` subfolder).
*   **Depends on:** the site spec that creates the design library, the objects, content structures or APIs the fragment reads, and the Style Book whose tokens it uses.

### 1. Identity
*   **Fragment Set:** set key (its folder name), display name, description, and the ERC of the design library it is deployed into (from the site spec). The first fragment of a set writes them to `collection.json`.
*   **Fragment Key:** the fragment's folder name (lowercase, `-`). Pages refer to the fragment by this key.
*   **Display Name:** as editors see it in the page editor, in the site's default language (a fragment has one name).
*   **Form Input:** only for a custom input in a form (a page's Form Container): the object field types it fills (`text`, `long-text`, `number`, `date`, `date-time`, `boolean`, `select`, `multiselect`, `html`, `file`, `relationship`). Plan a custom input only when no built-in form fragment fits (page-creation BUILTIN_CATALOG.md, Form Fragments); its Editables and Data are `None`, because Liferay passes the field's label, value and options. Leave the line out for every other fragment.

### 2. Design
*   **Layout:** the structure top to bottom and side by side, per viewport where it changes (desktop, tablet, mobile).
*   **Styling:** the Style Book tokens to use for colors, spacing, typography and radius (never hard-coded values), plus hover, focus and animation behavior.
*   **Visual Reference:** a short description of the intended look; when an image or design exists in `liferay/input/`, its path.

### 3. Editables
One row per editable: editable id (pages fill it by this id, case-sensitive), type (`text`, `rich-text`, `html`, `image`, `link`, `date-time`), what it shows, and its default content in the site's default language: the real text, an image placeholder, or a link label. Pages set the real values in every language. A whole card that is clickable is a link editable over the card (create-fragment skill, FRAGMENT_RECIPES.md, "Clickable Cards"), never editables inside a link. Every link and image the page decides is an editable or a `url` configuration field, never a URL into Liferay fixed in the HTML. Name every drop zone by its id and say what belongs in it.

### 4. Configuration
One row per configuration field: field name, label, type (`text`, `select`, `checkbox`, `colorPicker`, `colorPalette`, `length`, `url`, `navigationMenuSelector`: the types pages can set), whether a text field is localizable (one value per language), the options of a select, and the default value. Write `None` if the fragment has no configuration.

### 5. Data
Write `None` for a fragment that shows only its editables. Otherwise:
*   **Source:** the REST path the fragment calls server-side (`restClient`), written as `restClient` takes it, after `/o`, with filter, sort and page size, e.g. `/c/supporttickets?filter=status eq 'open'&sort=dateCreated:desc&pageSize=5`. Content items and entries a page shows in a Collection Display or display page template need no Source: their fields are mapped into the editables.
*   **Fields Shown:** which response fields appear where, and how they are formatted (dates, numbers, picklist keys turned into labels).
*   **Audience:** whether the data depends on the signed-in user, and what a guest sees.
*   **Empty and Error States:** the text shown when the call returns nothing or fails.

### 6. Behavior
Client-side interactions (open/close, tabs, carousels, copy to clipboard, events it listens to), keyboard and screen-reader behavior, and anything that must happen on load. Write `None` if the fragment is static.

### Demo Requirements
Concrete outcomes the demo relies on, e.g. "shows the signed-in user's first name in the greeting", "the CTA links to the page set in its link editable", "renders the 3 newest open tickets".
