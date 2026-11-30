# Specification Guide: Site & Space (`liferay/specs/sites/`)

A Site & Space specification describes one site and the Spaces it uses: the site's identity, languages and settings, each Space (where CMS content, files and tags live) and the sites it connects to, and who works in each Space. The administration-agent builds everything from this file alone, so write every value out.

Write one spec per site. Every Space is created by exactly one site spec, normally the site it mainly serves. When a site uses a Space that another site spec creates, list that Space as `connect only` and name it under **Depends on** by its ERC.

Name the file after the site: `liferay/specs/sites/<site-slug>-spec.md`.

---

## Mandatory Markdown Structure

### Build Target
*   **Output:** `liferay/sites/<site-slug>/`, where the administration-agent keeps the site and Space payloads and its re-runnable provisioning script.
*   **Depends on:** Spaces this site connects to but does not create (by ERC), and users or user groups added to a Space (by email address or ERC). `None` otherwise.

### 1. Site Identity
*   **Site Name:** per language the demo uses, e.g. `Acme Industries`.
*   **Site ERC:** stable External Reference Code (uppercase letters, digits, `_`), e.g. `ACME_SITE`. Pages, display page templates, style books and navigation menus are deployed to the site by this code. Never use the `L_` prefix: it is reserved for Liferay's own items (`L_GUEST`, `L_GLOBAL`).
*   **Friendly URL:** the site path, e.g. `/acme`; its pages open at `/web/acme/<page>`. Use lowercase letters, digits and `-`. Set it at creation: every page, item and display page URL contains it.
*   **Description:** one sentence, per language.
*   **Membership Type:** `open` (anyone may join), `restricted` (users request membership) or `private` (members are added by administrators). Use `private` unless the demo shows joining a site.

### 2. Languages
*   **Default Language:** e.g. `en-US`.
*   **Available Languages:** every language the site's pages and content are translated into, e.g. `en-US, de-DE`.

Always state both. The builder sets them on the site explicitly instead of inheriting them from the instance: a site that inherits its languages can report a wrong default language through the API, and page and content builders read the site's languages from there. Use BCP 47 codes (`en-US`); the builder converts them where an API expects `en_US`.

### 3. Site Settings
Only what the demo depends on; leave out what keeps Liferay's default.
*   **Guest Access:** whether visitors who are not signed in can view the site's public pages (`yes` for any public website; the Liferay default). Guest access to CMS items is a separate permission, stated in each content spec.
*   **Other Settings:** any further setting the demo shows, with its value (e.g. mentions enabled, recycle bin disabled).

### 4. Spaces
One block per Space the site uses.
*   **Space Name:** per language, e.g. `Acme Newsroom`. Editors see it in the CMS.
*   **Space ERC:** stable External Reference Code, e.g. `ACME_NEWSROOM`. Content structures, items, files, vocabularies and tags refer to the Space by this code.
*   **Type:** always `Space`.
*   **Friendly URL:** e.g. `/acme-newsroom`. It becomes part of every CMS item's URL: `/web/<site>/<structure URL separator>/<space friendly URL>/<item URL title>`, e.g. `/web/acme/news/acme-newsroom/new-plant-opens`. Name it readably in the demo's language (lowercase letters, digits, `-`) and set it at creation: changing it later breaks every existing item URL.
*   **Description:** one sentence, per language.
*   **Languages:** the default and available languages of the Space's content. Normally the same as the site's.
*   **Created Here:** `yes` when this spec creates the Space, `connect only` when another site spec creates it.
*   **Connected Sites:** every site ERC the Space connects to (at least this site), and per site whether the Space's content is searchable there (`yes` when the site's search results must show the Space's items). A site shows a Space's content in Collection Displays, display pages and search only when connected.

### 5. Space Members
One row per user or user group that works in a Space: Space ERC, the user's email address (or user group ERC), and the Space role: `Space Owner`, `Space Administrator`, `Space Content Reviewer` or `Space Member`. Liferay's administrator and members of connected sites need no row. Write `None` when the demo shows no editors working in the CMS.

### Demo Requirements
Concrete outcomes the demo relies on, e.g. "`/web/acme/home` opens for a visitor who is not signed in", "the site shows its pages in English and German", "`anna.berger@acme.com` can create News Article items in the Acme Newsroom Space".

---
