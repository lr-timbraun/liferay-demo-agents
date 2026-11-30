# Specification Guide: CMS Content (`liferay/specs/content/`)

A CMS Content specification describes one content structure and the content items to create with it. Content lives in a **Space**: the structure defines the fields, the items are stored in the Space, and every site connected to the Space can show them on its pages (Collection Displays and mapped fields).

Prefer CMS content over custom objects for anything editors publish: news, articles, offers, events, team members, testimonials, FAQs, locations, product highlights. Use custom objects only for business records that a process creates or changes (requests, tickets, applications, orders), where workflow, relationships or forms matter more than publishing.

Name the file after the structure: `liferay/specs/content/<structure-erc>-spec.md`. In a site copy scenario, use `liferay/specs/site-copy/[scenario-name]/content/<structure-erc>-spec.md`.

---

## Mandatory Markdown Structure

### 1. Structure Identity
*   **Structure Name:** Display name, e.g. `News Article`.
*   **Structure ERC:** Stable External Reference Code (uppercase letters, digits, `_`), e.g. `ACME_NEWS_ARTICLE`. Pages reference the structure by this code.
*   **Space ERC:** The Space that stores the items, and the sites it must be connected to.

### 2. Fields
One row per field: field name (camelCase; pages map editables to it, case-sensitive), label, type (text, long text, rich text, image, date, boolean, number), required, and whether it is translated. Name the field used as the item title.

### 3. Content Items
One row per item: item ERC (pages use it to show one specific item) and the value of every field, per language when the demo uses more than one. Write the real texts; never placeholders.
*   **Image fields:** the source file (path in `liferay/input/` or URL), its alt text, and the Space folder it is stored in.
*   **Categories and tags:** per item, the categories (vocabulary and category ERC) and tags it carries, when pages filter or group by them.
*   **Publication:** whether items are published directly or go through a workflow (by workflow name), and the publish date when it matters for sorting.

### 4. Visibility
*   State who must see the items. For public pages, Guest needs view permission on every item; without it, Collection Displays show the empty message and mapped fields stay blank.
