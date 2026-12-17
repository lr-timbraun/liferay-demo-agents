# Specification Guide: Page Assembly (`liferay/specs/pages/`)

A Page Assembly specification describes exactly one page: a **master page** (the shared shell around all content pages), a **content page**, or a **display page template** (the page design Liferay renders for every item of one content type). Each specification goes to its own page-assembly-agent task. Master pages are built first; a content page task may only start once its master page is deployed.

Name the file after the page: `liferay/specs/pages/<page-erc>-spec.md`. In a site copy scenario, page specifications go to `liferay/specs/site-copy/[scenario-name]/pages/<page-erc>-spec.md` instead. There, write every fragment key and content structure ERC of the Page Structure table in backticks: the site copy check matches them to their specifications.

---

## Mandatory Markdown Structure

### Build Target
*   **Output:** the layout file the page-assembly-agent writes, `liferay/specs/pages/<page-erc>.layout.json`.
*   **Depends on:** everything that must be deployed before this page, by identifier: the master page ERC, custom fragment set and fragment keys, client extension ids, data set ERCs, the Style Book key, CMS content structure and item ERCs, object ERCs and their entries. The Orchestrator schedules the page after them.

### 1. Page Identity
*   **Page Type:** `Master Page`, `Content Page` or `Display Page Template`.
*   **Site ERC:** External Reference Code of the destination site.
*   **Page ERC:** Stable External Reference Code of this page (letters, digits, `-`, `_`). <!-- covers page-creation.page-erc-format -->
*   **Page Name:** Name per language, when the demo uses more than one.
*   **Friendly URL (content pages):** URL path per language, starting with `/`. <!-- covers page-creation.friendly-url-slash -->
*   **Master Page ERC (content pages and display page templates):** The site's master page this page uses. Required: never Liferay's blank master, which has none of the site's header, footer, global CSS and JS. <!-- covers page-creation.master-page-required -->
*   **Displays (display page templates):** the object or CMS content structure (by ERC) whose items the template shows, and whether it is the default template for that type. When guests open its items, the content or object spec must make them guest-visible: without view permission the item URL returns 404. <!-- covers page-creation.display-page-view-permission -->
*   **Style Book Key:** The Style Book the page uses (its folder name in `liferay/stylebooks/`).
*   **Global CSS / JS:** master pages only: the global CSS and JS client extensions (by id) the whole site loads, or `None`. Every page using the master loads them; content pages and display page templates say `None` and use that master. For a global JS extension, say `bottom` when the script must load at the end of the page. <!-- covers page-creation.global-css-js-master-only -->
*   **Navigation (content pages):** the parent page ERC if the page sits below another one, and whether it is hidden from navigation menus.
*   **View Permissions:** who may see the page (e.g. everyone, signed-in users only, a role), when it is not public. A restricted page names the role whose users see it (a site role from a role spec, held on the site) and takes view away from Guest and Site Member. The page cannot hide itself from roles that may view or edit every page of the site (a role spec with page permissions, such as a page editor): their users see restricted pages too. To keep them out, the role spec must not grant page permissions; otherwise list them as seeing the page. <!-- covers page-creation.restricted-page-grants --> <!-- covers page-creation.roles-see-every-page -->
*   **Check As:** who must and must not see the page (content pages), by email address of a demo user or `guest` for visitors who are not signed in (e.g. `anna.berger@acme.com: sees`, `guest: does not see`). The deploy script checks each one.

### 2. Page Structure
*   Describe the page top to bottom as sections. For each section, state the building blocks in order: Containers and Grids for layout, built-in fragments and widgets (by catalog key), custom fragments (by key), client extensions (by id), data sets (by ERC), navigation menus (by ERC, shown with a Menu Display), and the texts, links and images they show. Name every link target as a reference: a page by its page ERC, a content item by its structure, Space and item ERCs, or an external URL for targets outside Liferay (never a URL into Liferay). Name every image by its file (e.g. `liferay/specs/pages/images/hero.jpg`) or document ERC, and the Space that stores the page's images. Spacing is given only as Style Book spacer steps `0`-`10`. <!-- covers page-creation.link-by-reference --> <!-- covers page-creation.images-by-reference --> <!-- covers page-creation.spacer-steps -->
*   A link to a content item or object entry opens its display page, so a display page template spec must exist for that type. Buttons are link editables: `action` editables are not supported. <!-- covers page-creation.content-link-needs-display-page --> <!-- covers page-creation.no-action-editables -->
*   Never plan a widget the page-creation catalog ([BUILTIN_CATALOG.md](../../page-creation/references/BUILTIN_CATALOG.md)) marks *needs setup*: it renders nothing. Use a Collection Display, a Form Container or a custom fragment instead. <!-- covers page-creation.no-needs-setup-widgets -->
*   Containers have no HTML id and images no aspect-ratio setting: an anchor target is a custom anchor fragment at the start of the section, and an image ratio comes from a cropped file or a `height`/`width` style. <!-- covers page-creation.no-container-id --> <!-- covers page-creation.no-image-aspect-ratio -->
*   For a master page: the header above the single content drop zone and the footer below it, each a custom fragment (never built-in header or footer fragments) whose menu configuration field names the site navigation menu it renders, by its ERC. The Classic theme's own header and footer are off on master pages, so the header fragment also carries sign-in for guests and the signed-in user's name with sign-out. The master page sets the logo in the header fragment's image editable from a file (SVG works), in the variant that contrasts with the header's background (a light logo on a dark header). <!-- covers page-creation.master-page-shell --> <!-- covers page-creation.one-drop-zone -->
*   For a display page template: for every editable that shows the displayed item, name the field it shows (e.g. headline: `headline`, body: `body`, hero image: `image`).

### 3. Dynamic Content
*   Prefer CMS content (content structures in a Space) over objects for anything editors publish; use objects only for business records. <!-- covers page-creation.prefer-cms-content -->
*   For every list, name the content structure or object (ERC), the fields shown per item, the number of items, and the columns.
*   A Collection Display shows items newest first, from every Space connected to the site: plan no other order and no limit to one Space. Narrow it only by boolean or picklist fields, categories or tags. A list users sort, search or filter is a data set (by ERC). <!-- covers page-creation.collection-display-limits --> <!-- covers page-creation.data-set-for-interactive-lists -->
*   For every text taken from one specific item, name the content structure, the Space ERC, the item ERC and the field (for an object entry: the object, the entry ERC and the field).
*   For every form that creates entries (a request, an application, a claim): the custom object (ERC), each input in order with the object field it fills, its built-in form fragment (by catalog key, e.g. `INPUTS-text-input`), label and help text, which optional fields the form makes required, the submit button's text, and what visitors see after submitting (a message, another page by ERC, an external URL, or a message replacing the form). Every field the object requires needs an input. Name who submits it: demo users need a role with add permission on the object, guests need Guest add permission in the object spec. <!-- covers page-creation.form-custom-object-only --> <!-- covers page-creation.form-required-inputs --> <!-- covers page-creation.form-add-permission -->
