# Specification Guide: CMS Content (`liferay/specs/content/`)

A CMS Content specification describes one content structure and the content items to create with it. Content lives in a **Space**: the structure defines the fields, the items are stored in the Space, and every site connected to the Space can show them on its pages (Collection Displays and mapped fields).

Prefer CMS content over custom objects for anything editors publish: news, articles, offers, events, team members, testimonials, FAQs, locations, product highlights. Use custom objects only for business records that a process creates or changes (requests, tickets, applications, orders), where workflow, relationships or forms matter more than publishing.

Choose the structure's **kind**. A **file type** (kind `file`) when each item *is* a file and the fields describe it: brochures, data sheets, manuals, contracts, policies, press kits, certificates. Its items appear in the CMS Files section, open and download as files, and editors add more with the Files "New" menu. A **content structure** (kind `content`, the default) when each item is text that may carry images (jpg, jpeg, png, webp, gif, svg), but no other files. A document that goes with a text (a news article's PDF) is an item of a file type in the same Space, which pages offer as a download by its item ERC; a data sheet with a product line and a version is a file type too. <!-- covers liferay-content.content-kind-images-only -->

Name the file after the structure: `liferay/specs/content/<structure-erc>-spec.md`. In a site copy scenario, use `liferay/specs/site-copy/[scenario-name]/content/<structure-erc>-spec.md`.

---

## Mandatory Markdown Structure

### Build Target
*   **Output:** `liferay/content/<structure-erc>/`.
*   **Depends on:** everything that must exist first, by identifier: the Space (it must already be connected to the sites that show the items) and the vocabularies whose categories the items use.

### 1. Structure Identity
*   **Structure Name:** Display name, e.g. `News Article`.
*   **Kind:** `content` or `file` (see above). It cannot change once deployed. For a file type, the accepted file extensions (e.g. `pdf`), or `any`. <!-- covers liferay-content.kind-fixed -->
*   **Structure ERC:** Stable External Reference Code (uppercase letters, digits, `_`, starting with a letter; never the `L_` prefix), e.g. `ACME_NEWS_ARTICLE`. Pages reference the structure by this code. <!-- covers liferay-content.structure-erc-format -->
*   **Space ERC:** The Space that stores the items, and the sites it must be connected to.
*   **URL Separator:** The path segment in the URL of every item, set as the structure's `friendlyURLSeparator` when it is created. Items open at `/web/<site>/<separator>/<space friendly URL>/<item URL title>` through the structure's display page template, e.g. `news` gives `/web/acme/news/acme-newsroom/new-plant-opens`. Use a short, readable word in the demo's language: lowercase letters, digits and `-`. It must be unique among all content structures and objects: Liferay accepts a duplicate (e.g. `cmsblog`, used by the Blog structure) without an error. Without it, Liferay generates `c_<structurename>`. Set it at creation: changing it later breaks every existing item URL, without a redirect. <!-- covers liferay-content.url-separator-format --> <!-- covers liferay-content.url-separator-fixed -->
*   **Item Pages:** `yes` when items need their own URL (a "read more" link, a detail page, a link in a menu, email or search result), with the display page template that shows them: its page spec (Page Type `Display Page Template`, Displays this structure, default `yes`) and the sites it is deployed on. An item URL opens only on a site connected to the Space that has a default display page template for the structure; otherwise it returns 404. `no` when items appear only in Collection Displays or mapped fields on other pages. <!-- covers liferay-content.item-pages-need-display-page -->

### 2. Fields
One row per field: field name (camelCase; pages map editables to it, case-sensitive), label, type (`text`, `long text`, `rich text`, `image`, `date`, `date-time`, `boolean`, `integer`, `decimal`), required (decide it now: Liferay cannot make an existing field required once the structure is published), and whether it is translated (text types only). A field's type cannot change, and fields removed from the spec stay in Liferay: a later revision adds a new field under a new name instead. Name the field used as the item title; it must be of type `text`. A file type gets its `file` field automatically: never list a field named `file`. In a content structure, `image` is the only field type that holds a file. <!-- covers liferay-content.field-types --> <!-- covers liferay-content.translated-text-fields --> <!-- covers liferay-content.no-file-field --> <!-- covers liferay-content.no-later-required --> <!-- covers liferay-content.field-type-fixed --> <!-- covers liferay-content.title-field-text -->

### 3. Content Items
One row per item: item ERC (uppercase letters, digits, `_`, e.g. `ACME_NEWS_NEW_PLANT`, unique in the Space; pages use it to show one specific item), its URL title when items have their own page (the last part of the item URL, e.g. `new-plant-opens`, per language when the demo uses more than one: lowercase letters and digits joined by `-`, unique among the items; without one, Liferay derives it from the title, punctuation included), and the value of every field, per language when the demo uses more than one. Write the real texts; never placeholders. <!-- covers liferay-content.url-title-format -->
*   **Files (file types):** per item, the file name (e.g. `pump-x200.pdf`) and either its source (a file in `liferay/input/`) or a description precise enough to write it (document type, sections, length). Pages link to it as a download with the `file` field.
*   **Image fields:** per item, the image file name (e.g. `plant-opening.jpg`) and either its source (a file in `liferay/input/`) or a description precise enough to generate it (subject, setting, style, aspect ratio). Images are stored as documents of the Space.
*   **Categories and tags:** per item, the categories (by category ERC, only from vocabularies of the item's own Space) and tags (lowercase names) it carries, when pages filter or group by them. <!-- covers liferay-content.categories-same-space --> <!-- covers liferay-content.tags-lowercase -->
*   **Dates that matter:** when sorting or "latest" lists depend on dates, model them as a `date` field (e.g. `publishedOn`) and give every item a value. Items are published as soon as they are saved.

### 4. Visibility
*   **Guest View:** `yes` when visitors who are not signed in must see the items (any public page), `no` for signed-in users only. It applies to the structure in its Space, so items editors create later in the CMS are visible to guests too; Liferay does not grant Guest view by default, and without it Collection Displays show the empty message, mapped fields stay blank and display pages return 404. When all content of the Space is public, say so in the site spec (the Space's Guest View) instead: then images editors add later are visible too, which a structure's Guest View does not cover. <!-- covers liferay-content.guest-images-need-public-space -->
*   **Check As:** who must and must not see the items, by email address of a demo user or `guest` for visitors who are not signed in (e.g. `anna.berger@acme.com: sees`, `guest: does not see`). The deploy script checks each one.
