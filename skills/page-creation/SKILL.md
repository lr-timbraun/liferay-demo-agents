---
name: page-creation
description: Builds one Liferay content page, master page, display page template or utility page (sign in, error pages) from a layout file (containers, grids, built-in and custom fragments, widgets, client extensions, data sets, menus, collection displays, forms, mapped fields, translations) and deploys it with the Page Management API.
---

# Skill: Page Creation

## Description
A page is described in a **layout file** (`liferay/specs/pages/<page>.layout.json`) and deployed by `scripts/page_assembly_api.py`. The layout file holds the design decisions: structure, building blocks, texts, styles. The script handles everything Liferay's Page Management API requires on top of that, resolves every reference against Liferay, and verifies the published result.

One run deploys one page. Master pages are separate pages, deployed before the content pages that use them. A display page template is a page design for one content type (an object, a CMS content structure, or commerce products with `L_COMMERCE_PRODUCT`): Liferay renders it whenever an item of that type is opened, filling its mapped editables with the item's fields. It is deployed like a content page, after its master page and its content type. Master pages and display page templates are deployed into the page's site on every release, never into a design library: no release lets a design library hold a master page, and a display page template in a design library can only use the Blank master, so it would lose the site's header, navigation and footer (verified on 2026.Q4.3). A utility page (`"type": "UtilityPage"`) is a branded sign-in, account, error, cookie policy or terms page that becomes the site's default page of its kind; it is deployed like a content page, after its master page.

## STRICT EXECUTION PROTOCOL (MANDATORY READS)

Before writing a layout file, read:
- **[references/LAYOUT_FILE_REFERENCE.md](references/LAYOUT_FILE_REFERENCE.md)**: the layout file format.
- **[references/BUILTIN_CATALOG.md](references/BUILTIN_CATALOG.md)**: the built-in fragments (keys, editable ids, configuration options, drop zones) and widgets you may use.
- The matching example: **[templates/content-page.layout.json](templates/content-page.layout.json)**, **[templates/master-page.layout.json](templates/master-page.layout.json)** or **[templates/display-page-template.layout.json](templates/display-page-template.layout.json)**; for a store: **[templates/category-page.layout.json](templates/category-page.layout.json)** (the channel's category page) and **[templates/product-display-page-template.layout.json](templates/product-display-page-template.layout.json)** (the product page).

Never write Page Management API requests by hand, and never place a building block that is not in the catalog or the workspace: Liferay accepts unknown references without an error and renders an empty block.

## Workflow

1. **Collect references** from the page specification and the workspace:
   - custom fragment keys: the folder names in `liferay/fragments/<set>/<key>/`, with editable ids from each fragment's HTML;
   - client extension ids: the top-level keys in `liferay/client-extensions/*/client-extension.yaml`;
   - data set ERCs: the `erc` in `liferay/data-sets/*/data-set.json`;
   - navigation menu ERCs: the `erc` in `liferay/navigation/*/navigation-menu.json`;
   - Style Book key: the folder name in `liferay/stylebooks/`;
   - page ERCs of the pages the page links to (from the page specifications; they may be deployed later), and the Space that stores the page's images;
   - content structure, Space and item external reference codes and field names: from the content specifications (object codes and field names from object specifications).
2. **Write the layout file** to `liferay/specs/pages/<page>.layout.json`. For a content page, the spec's Check As rows go into `checkAs`: the script then checks, as each demo user and as a guest, who sees the page.
3. **Validate offline:**
   ```
   python <skill_dir>/scripts/page_assembly_api.py liferay/specs/pages/<page>.layout.json --check
   ```
   Fix every reported problem; the script lists them all at once.
4. **Deploy** (from the workspace root):
   ```
   python <skill_dir>/scripts/page_assembly_api.py liferay/specs/pages/<page>.layout.json
   ```
   Before sending, the script confirms that the site, master page, Style Book, custom fragments, content structures, objects, items, entries and fields exist. After sending, it reads the page back and checks that both specifications are published with every element as the file sets it. Success ends with `deployed and published` (followed by the page URL for content pages, or the URL pattern of the displayed items for display page templates). Any other outcome is a failure: report the script's message, do not work around it with manual API calls.
   - `--dry-run` resolves everything against Liferay and prints the request without sending it.
   - `--verify` checks the file and resolves its references, then reads the deployed page back and compares it with the file the same way a deploy does, writing nothing: the page's name, friendly URL and settings; both specifications (published and draft), their master page, Style Book, global CSS and JS and theme settings; and the element tree, element by element (missing, added or moved elements, fragment references, editable and configuration values, styles, links, mappings, widget configurations, Collection Displays, forms), plus the page's permissions and the documents of its local image files. It prints each difference (item, field, the value found and the value expected) and exits 1 when anything differs or the page is missing; when everything matches it ends with `Nothing was changed.` What Liferay fills in itself (ids, dates, generated keys) and the copy of a custom fragment's code stored on the page (fragment deploys update it) are not compared.
     ```
     python <skill_dir>/scripts/page_assembly_api.py liferay/specs/pages/<page>.layout.json --verify
     ```

Deploying the same layout file again replaces the page's layout, so redeploying is safe. Redeploy a page only when its layout file changed. **Never redeploy pages because a custom fragment changed:** importing the changed fragment updates it on every page that uses it (fragment propagation).

## Design Rules

- **Structure with built-in layout elements.** Use Containers for sections (spacing, background, width) and Grids for columns. Keep custom fragments for the components the design actually needs.
- **Global elements belong to the master page.** Headers, navigation and footers go on the master page around its single DropZone; every content page and display page template must reference it with `masterPage` (never Liferay's blank master; the script refuses a page without one). The site's global CSS and JS go there too (`globalCSS`, `globalJS`); the script refuses them on other pages. Every master page the script deploys switches off the Classic theme's own header and footer (`themeHeader` and `themeFooter` default to `false`), so the master's header fragment, with its sign-in and sign-out links, is the page's only header. <!-- skill-rule page-creation.master-page-shell -->
- **Header and footer are custom fragments.** A master page's header and footer are fragments from the site's design library (the Global site on a Liferay without design libraries), built with the create-fragment skill ("The Site Header": logo, navigation menu, sign-in for guests, the user's name and sign-out). Never Liferay's navigation bar or footer fragments (`NAVIGATION_BARS-*`, `FOOTERS-*`): their links are static, so a signed-in persona still sees "Sign In" and finds no sign-out. The catalog leaves them out and the script refuses them. <!-- skill-rule page-creation.custom-header-footer -->
- **Repeating content uses a Collection Display**, never copies of the same fragment: over a Collection for CMS content (a structure directly shows its items only to administrators; LAYOUT_FILE_REFERENCE.md, Collection Display), over an object for business records.
- **Forms that create object entries use a FormContainer** with built-in form fragments mapped to the object's fields and a submit button. Check who must submit it: Liferay hides the form from users who may not add entries of the object; the script prints who sees it.
- **Prefer CMS content over objects** for anything editors publish (news, offers, events, teams, testimonials): map fragments to content items instead of hardcoding texts that belong in the CMS. <!-- skill-rule page-creation.prefer-cms-content -->
- **Link by reference, never by URL.** Links to pages use `page`, links to CMS items and object entries use `content`, images are `file` or `document` references; URLs are only for targets outside Liferay. The script rejects URLs into Liferay.
- **Style with Style Book tokens** (`brandColor1`, spacer steps) rather than fixed values, so the page follows the site's design. Margins and paddings are only spacer steps `0`-`10`: the Style Book sets their sizes, so spacing changes go into the Style Book, not into pages.
- **Translate texts** with language maps when the demo uses more than one language.

## Available Resources
- Deployment script: `scripts/page_assembly_api.py`
- Layout file format: `references/LAYOUT_FILE_REFERENCE.md`
- Built-in fragments and widgets: `references/BUILTIN_CATALOG.md` (generated from `data/builtin-fragments.json` and `data/builtin-widgets.json`)
- Examples: `templates/content-page.layout.json`, `templates/master-page.layout.json`, `templates/display-page-template.layout.json`, `templates/category-page.layout.json`, `templates/product-display-page-template.layout.json`
