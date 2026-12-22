# Specification Guide: Page Fragments (`liferay/specs/fragments/`)

A Fragment specification describes one custom page fragment: a small, reusable element of a page (a hero, a product card, a testimonial, a CTA), never a whole page. The fragment-agent builds it from this file alone, and page specifications place it by its key and fill its editables by id, so both must be fixed here.

Name the file after the fragment: `liferay/specs/fragments/<fragment-key>-spec.md`.

---

## Mandatory Markdown Structure

### Build Target
*   **Output:** `liferay/fragments/<set-key>/<fragment-key>/` (fragment folders sit directly in the set folder; there is no `fragments/` subfolder). <!-- covers create-fragment.no-fragments-subfolder -->
*   **Depends on:** the site spec that creates the design library, the objects, content structures or APIs the fragment reads, and the Style Book whose tokens it uses.

### 1. Identity
*   **Fragment Set:** set key (its folder name: lowercase letters, digits and `-`), display name, description, and the ERC of the design library it is deployed into (from the site spec; name it on every release, also on the 2026.Q1 LTS, where the fragments go into the Global site instead). The first fragment of a set writes them to `collection.json`.
*   **Fragment Key:** the fragment's folder name (lowercase letters, digits and `-`, like the set key). Pages refer to the fragment by this key. <!-- covers create-fragment.key-format -->
*   **Display Name:** as editors see it in the page editor, in the site's default language (a fragment has one name). <!-- covers create-fragment.one-name -->
*   **Form Input:** only for a custom input in a form (a page's Form Container): the object field types it fills (`text`, `long-text`, `number`, `date`, `date-time`, `boolean`, `select`, `multiselect`, `html`, `file`, `relationship`). Plan a custom input only when no built-in form fragment fits (page-creation BUILTIN_CATALOG.md, Form Fragments); its Editables and Data are `None`, because Liferay passes the field's label, value and options. Leave the line out for every other fragment. <!-- covers create-fragment.form-input-when-needed --> <!-- covers create-fragment.form-input-field-types -->

### 2. Design
*   **Layout:** the structure top to bottom and side by side, per viewport where it changes (desktop, tablet, mobile).
*   **Styling:** the Style Book tokens to use for colors, spacing, typography and radius (never hard-coded values), plus hover, focus and animation behavior. <!-- covers create-fragment.style-tokens --> <!-- covers create-fragment.spacers -->
*   **Visual Reference:** a short description of the intended look; when an image or design exists in `liferay/input/`, its path. It is only a design to look at: the images it shows (photos, logos) are set by the page in image editables, never copied into the fragment.
*   **Embedded Widgets:** each Liferay widget inside the fragment, by its alias (`nav`, `breadcrumb`, `search-bar`, `site-map`, `categories-nav`, `tags-nav`, `tag-cloud`, `related-assets`, `media-gallery`, `iframe`, `form`) or by its portlet id, or `None`. Never the Sign-In widget (sign-in is a link) or the legacy `asset-list`, `web-content` and `rss` widgets: the page shows content with a Collection Display ([FRAGMENT_RECIPES.md](../../create-fragment/references/FRAGMENT_RECIPES.md), "Embedding Widgets"). <!-- covers create-fragment.widget-aliases --> <!-- covers create-fragment.sign-in-link --> <!-- covers create-fragment.no-legacy-widgets -->
*   **Site Header:** a header fragment for a master page has the logo as an image editable inside a plain link to the site's home page, a `navigationMenuSelector` configuration field for the menu, and sign-in and sign-out links (with the signed-in user's name), never the Sign-In widget ([FRAGMENT_RECIPES.md](../../create-fragment/references/FRAGMENT_RECIPES.md), "The Site Header"). Leave the line out for every other fragment. <!-- covers create-fragment.site-header --> <!-- covers create-fragment.header-logo --> <!-- covers create-fragment.header-menu-field -->

### 3. Editables
One row per editable: editable id (pages fill it by this id, case-sensitive), type (`text`, `rich-text`, `html`, `image`, `link`, `date-time`), what it shows, and its default content in the site's default language: the real text, an image placeholder, or a link label. Pages set the real values in every language. A whole card that is clickable is a link editable over the card (create-fragment skill, FRAGMENT_RECIPES.md, "Clickable Cards"), never editables inside a link. A link with an icon gets the icon from the fragment's CSS, never as content of the link editable: a link text the page sets replaces everything inside the link (create-fragment skill, FRAGMENT_LFR_EDITABLE_TYPES.md, `link`). Every image is an image editable; every link the page decides is a link editable or a `url` configuration field, never a URL into Liferay fixed in the HTML. Every fixed label (a "Read more", an empty-state or error text) is an editable or Liferay's translation key (`languageUtil.get`), never text in one language. Name every drop zone by its id and say what belongs in it. <!-- covers create-fragment.editable-types --> <!-- covers create-fragment.editable-ids-unique --> <!-- covers create-fragment.no-editables-in-link --> <!-- covers create-fragment.link-icons --> <!-- covers create-fragment.links-set-by-page --> <!-- covers create-fragment.no-hardcoded-text --> <!-- covers create-fragment.drop-zone-ids -->
*   **Images:** an image editable's default is a neutral placeholder (empty, or a plain inline SVG). The page sets the real image, logos included, from a file or a Space document (`{"file": ...}` in its layout file; [FRAGMENT_RECIPES.md](../../create-fragment/references/FRAGMENT_RECIPES.md), "The Site Header"). Never ask for fragment resources (`resources/`, `[resources:...]`, which the deploy script refuses) or an image embedded in the fragment. <!-- covers create-fragment.images-set-by-page -->
*   **Image Background:** for every image editable, name the Style Book token of the background it sits on, so the page picks an image or logo variant that contrasts with it (a light logo on a dark header).

### 4. Configuration
One row per configuration field: field name, label, type (`text`, `select`, `checkbox`, `colorPicker`, `colorPalette`, `length`, `url`, `navigationMenuSelector`: the types pages can set), whether a text field is localizable (one value per language), the options of a select, and the default value. Write `None` if the fragment has no configuration. <!-- covers create-fragment.config-types -->

### 5. Data
Write `None` for a fragment that shows only its editables. Otherwise:
*   **Source:** the REST path the fragment calls server-side (`restClient`), written as `restClient` takes it, after `/o`, with filter, sort and page size, e.g. `/c/supporttickets?filter=status eq 'open'&sort=dateCreated:desc&pageSize=5`. Content items and entries a page shows in a Collection Display or display page template need no Source: their fields are mapped into the editables. A Source that lists CMS content uses a Space as scope, `/c/<plural>/scopes/<Space ERC>/approved`, one call per Space, never the site (`scopeGroupId`): a site-scoped list comes back empty for guests and most personas while an admin sees every item. The `<plural>` of a CMS structure is its ERC without underscores, in lower case and plural (`ACME_NEWS_ARTICLE` is `/c/acmenewsarticles`). <!-- covers api-usage.cms-lists-per-space --> <!-- covers api-usage.cms-rest-name --> <!-- covers create-fragment.restclient-path --> <!-- covers create-fragment.mapped-not-fetched -->
*   **Fields Shown:** which response fields appear where, and how they are formatted (dates, numbers, picklist keys turned into labels).
*   **Audience:** whether the data depends on the signed-in user, and what a guest sees.
*   **Empty and Error States:** the text shown when the call returns nothing or fails, as an editable or Liferay's translation key, never text in one language.

### 6. Behavior
Client-side interactions (open/close, tabs, carousels, copy to clipboard, events it listens to), keyboard and screen-reader behavior, and anything that must happen on load. Write `None` if the fragment is static.

### Demo Requirements
Concrete outcomes the demo relies on, e.g. "shows the signed-in user's first name in the greeting", "the CTA links to the page set in its link editable", "renders the 3 newest open tickets".
