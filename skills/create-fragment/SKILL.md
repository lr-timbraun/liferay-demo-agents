---
name: create-fragment
description: Builds high-impact Liferay page fragments and deploys and verifies each one into the site's design library with a script.
---

# Skill: Create Fragment (Sub-Agent Implementation)

## Description
This skill builds one Liferay page fragment from its specification and deploys it into the site's design library. Pages place the fragment by its key and fill its editables and configuration (page-creation skill).

## Mandatory Reads

Read these before writing any code; never build fragments from memory:

- **[FRAGMENT_LFR_EDITABLE_TYPES.md](references/FRAGMENT_LFR_EDITABLE_TYPES.md)**: editables and drop zones.
- **[FRAGMENT_LFR_CONFIGURATION_TYPES.md](references/FRAGMENT_LFR_CONFIGURATION_TYPES.md)**: configuration fields, how the template reads them, localized values, navigation menus.
- **[FRAGMENT_API_CALLS_FREEMARKER.md](references/FRAGMENT_API_CALLS_FREEMARKER.md)**: only when the spec's Data section names an API path (`restClient`).

## 1. Spec Ingestion
- **Read the Spec:** Locate and read the provided specification (e.g. `liferay/specs/fragments/hero-banner-spec.md`).
- **Analyze Intent:** Identify the fragment set and key, the layout and Style Book tokens, the editables (ids, types and default content), the configuration fields, any data call, and the behavior. The spec is complete: build from it alone, and keep its editable ids, drop zone ids, configuration names and fragment key exactly, because pages refer to them.

## 2. Fragment Structure
- **Create the Fragment From the Template:** Run, from the workspace root, `python <skill_dir>/scripts/deploy_fragments.py liferay/fragments/{collection-name}/{fragment-key} --new --name "<Display Name>"`, adding `--library <DESIGN_LIBRARY_ERC>` (and `--set-name "<Set Name>"`) when the set does not exist yet. It creates the fragment folder from `templates/fragment/` (`fragment.json` with the name and file paths, `index.html` with a root element named after the key and one text editable, `index.css` with one scoped rule, `configuration.json` with no fields yet) and the set's `collection.json` when the set is new. Then write the files from the spec.
- **Root Location:** `liferay/fragments/{collection-name}/`
- **Collection Metadata:** Every collection folder contains a `collection.json` with the set's `name`, `description` and `designLibrary`: the ERC of the design library (from the site file) the set is deployed into, e.g. `{"name": "Acme Components", "description": "...", "designLibrary": "ACME_DESIGN"}`. The spec names all three. If `collection.json` is missing, create it from the spec; if it exists (another fragment of the set), leave it unchanged.
- **Fragment Folders:** Each fragment is a folder directly inside the collection folder, next to `collection.json`. A fragment set has NO `fragments/` subfolder; never create one. The fragment's folder name is its fragment key. <!-- skill-rule create-fragment.no-fragments-subfolder -->
- **Keys:** The fragment key and the set key (the two folder names) use only lowercase letters, digits and `-`. <!-- skill-rule create-fragment.key-format -->
- **Files:**
  ```
  {collection-name}/
  ├── collection.json
  └── {fragment-name}/
      ├── fragment.json      the name editors see in the page editor, and the paths of the other files
      ├── index.html         the markup (FreeMarker, square-bracket syntax)
      ├── index.css          the styles
      ├── index.js           the behavior (when the fragment has any)
      └── configuration.json the configuration fields (`{"fieldSets": []}` when there are none)
  ```
  Every fragment has `fragment.json`, `index.html`, `index.css` and `configuration.json`; `index.js` only when it has behavior. `fragment.json` names every file, as Liferay's fragment format requires: `{"name": "Acme Hero", "htmlPath": "index.html", "cssPath": "index.css", "jsPath": "index.js", "configurationPath": "configuration.json"}`; leave out `jsPath` without `index.js`. `deploy_fragments.py` refuses a path to a missing file.
- **UTF-8 Without BOM:** Write every fragment file as UTF-8 without a byte order mark, with your file-writing tool. Shell redirection (`echo ... >`) can write UTF-16, whose null bytes Liferay's database rejects.

## 3. Styling
- **Tokens:** Use `var(--token-name)` for every declaration where a Classic theme token exists: colors, fonts, radii, shadows. No hardcoded colors. <!-- skill-rule create-fragment.style-tokens -->
- **Spacing:** Margins, paddings and gaps use only the Style Book spacers `var(--spacer-0)` ... `var(--spacer-10)`. The Style Book sets their sizes, so the whole site's spacing changes in one place. <!-- skill-rule create-fragment.spacers -->
- **Clay:** Use Clay CSS classes (Bootstrap 4 based) for layout and common UI: `container`, `row`, `col-md-6`, `d-flex`, `btn btn-primary`, `card`, `badge`, `stretched-link`.
- **Scope Every Rule:** Every rule in `index.css` is nested under the fragment's own root class (e.g. `.acme-hero .acme-hero__title`); never a bare element or Clay selector (`div`, `a`, `.btn`), which would restyle the rest of the page and the page editor.
- **Images Are Set by the Page:** Fragments carry no image files (no `resources/` folder, no `[resources:...]`) and embed no images: `deploy_fragments.py` refuses an image data URI over 1 KB, so only small icons and placeholders fit. Every image is an image editable with a neutral placeholder; the page sets the real image from a Space document. <!-- skill-rule create-fragment.images-set-by-page -->
- **Links Are Set by the Page:** Never hardcode a link into this Liferay (`href="/web/..."`, `/documents/...`, a page or item URL). Make every link a link editable or a `url` configuration field, so the page sets it as a reference to a page, content item or document. Only links outside Liferay may be fixed. <!-- skill-rule create-fragment.links-set-by-page -->

## 4. Dynamic Data
- **Mapped, Not Fetched:** Content items and object entries reach a fragment through its editables: in a Collection Display or a display page template, the page maps their fields into the editables (page-creation skill). Build such a fragment with editables only, no API call. <!-- skill-rule create-fragment.mapped-not-fetched -->
- **restClient for the Rest:** Data the page cannot map (counts, the signed-in user's records, lookups) comes from `restClient` in the template, as in FRAGMENT_API_CALLS_FREEMARKER.md. Its paths start after `/o` (`/c/tickets`), and it returns parsed JSON. <!-- skill-rule create-fragment.restclient-path -->
- **FreeMarker Defaults:** Give every value the template reads a default: `${configuration.title!'Our services'}` for text, `[#if (configuration.showBadge)!false]` for conditions, `${(ticket.subject)!''}` for API fields. A name that is missing or null (a typo, a field not in `configuration.json`, an absent API value) replaces the whole fragment on the page with "FreeMarker syntax is invalid ... has evaluated to null or missing" (verified on 2026.Q4.2). `deploy_fragments.py` refuses a `configuration.<name>` that `configuration.json` does not define and that has no default (`!`, `??`, `?has_content`); values from APIs it cannot check.
- **JavaScript:** `index.js` runs once per fragment instance with `fragmentElement` (the root element) and `configuration`. Query inside `fragmentElement`, never the whole document. Browser calls to Liferay use `Liferay.Util.fetch` (api-usage skill). JavaScript that creates entries or uploads files gives each one identifiers that cannot collide ([Identifiers Created at Run Time](../api-usage/references/API_USAGE_GUIDE.md#7-identifiers-created-at-run-time)).
- **Commerce Account:** On a site with a commerce channel, fragment JavaScript reads the buyer's current account from `Liferay.CommerceContext` (api-usage skill, [API_USAGE_GUIDE.md](../api-usage/references/API_USAGE_GUIDE.md#4-the-current-commerce-account)).

## 5. Recipes

[FRAGMENT_RECIPES.md](references/FRAGMENT_RECIPES.md) has tested code for parts many demos need. Read its section when your spec calls for it:
- **The site header** (the header fragment on a master page): sign-in and sign-out, a logo linked to the site home, navigation, search and the language selector.
- **Embedding widgets:** the spec places a Liferay widget (search bar, breadcrumb, language selector) inside the fragment.
- **Translations:** the site has more than one language.
- **Clickable cards:** a click anywhere on a card or tile must follow its link.
- **Formatted dates:** the fragment shows a date.

These rules apply to every fragment:
- **No Hardcoded Interface Text:** text that is neither an editable nor a configuration value (a "Read more" label, an empty-state message) uses Liferay's translation key where one exists, `${languageUtil.get(locale, "read-more")}`; otherwise it is an editable. <!-- skill-rule create-fragment.no-hardcoded-text -->
- **Widgets:** `<lfr-widget-*>` tags exist only for 14 aliases (FRAGMENT_RECIPES.md, "Embedding Widgets"); any other widget is embedded with `[@liferay_portlet["runtime"] portletName="<portlet id>" /]`. `deploy_fragments.py` refuses other aliases. <!-- skill-rule create-fragment.widget-aliases -->
- **Sign-In Is a Link:** never embed the Sign-In widget; link to `${themeDisplay.getURLSignIn()}`. <!-- skill-rule create-fragment.sign-in-link -->
- **No Editables Inside a Link Editable:** a clickable area with editables inside uses a `stretched-link` link editable (FRAGMENT_RECIPES.md, "Clickable Cards"). <!-- skill-rule create-fragment.no-editables-in-link -->

## 6. Validation and Deployment
- **Check Yourself:** the fragment sits at `liferay/fragments/{collection-name}/{fragment-name}/` (no `fragments/` subfolder); `index.css` has no hardcoded colors or spacing and every rule is scoped; no link or image in `index.html` points into this Liferay by URL.
- **Deploy and Verify:** Run from the workspace root, with the path of your own fragment folder:
  ```bash
  python <skill_dir>/scripts/deploy_fragments.py liferay/fragments/{collection-name}/{fragment-name} --check   # offline
  python <skill_dir>/scripts/deploy_fragments.py liferay/fragments/{collection-name}/{fragment-name}
  ```
  The script checks the files (structure, JSON, configuration field types, configuration names the template reads, editable types and ids, drop zone ids, widget aliases, `restClient` paths, links into Liferay, resources), creates or updates the set and your fragment in the design library, publishes it and reads it back. Success ends with `deployed and verified`; any other outcome is a failure: fix the files and run it again, or report the script's message.
- **Compare Without Writing (`--verify`):** `python <skill_dir>/scripts/deploy_fragments.py liferay/fragments/{collection-name} --verify` (or a fragment folder) checks the files, reads the set and its fragments back the way the deploy does and writes nothing. It compares the set's name and description and each fragment's set, type, publication, name, HTML, CSS, JS, configuration, icon, cacheable and form field types, not the ids and dates Liferay fills in. Each difference is one line with the fragment, the field, what Liferay holds and what the files say (for HTML, CSS and JS the first differing line), and the script exits 1; when everything matches it ends with `Nothing was changed.` Use it to check a demo after a Liferay upgrade or a change in the page editor's fragment UI; deploy to make Liferay match the files again.
- **No Design Libraries, Global Site:** Some Liferay releases (the 2026.Q1 LTS) have no design libraries. There the script prints a note and deploys the set into the Global site, which every site can use; success then says `deployed and verified in the Global site`. That is the expected result, not a mismatch: keep `designLibrary` in `collection.json` as the spec names it, and pages find the fragment by its key as usual.
- **Parallel Deploys Into One Set Wait:** Fragment agents deploy into the same set at the same time, and Liferay rejects two overlapping writes to one set. The script holds the lock file `liferay/fragments/{collection-name}/.deploy.lock` while it writes: a deploy started meanwhile prints `Waiting for the deploy of <fragment> ...` and starts when the first ends. Let it wait; delete the file only when no deploy runs (the script also takes over the lock of a process that has ended). It updates the set only when its name or description changed, and repeats a write once when Liferay fails it with HTTP 500 at that moment.
- **Rendering Errors Show Only on Pages:** Liferay saves a template that fails at render time (a missing value, a failing call) and shows "FreeMarker syntax is invalid" on the page instead. When the spec names a page that uses the fragment, open it after deploying and check that the fragment renders.

## 7. Changing a Fragment
Edit the files in place, keep the folder name (the fragment key) and run `deploy_fragments.py` again. Liferay updates the fragment on every page that uses it (fragment propagation) and keeps the values pages set for its editables and configuration. Pages are never redeployed or rebuilt because a fragment changed. Only when you rename, remove or retype an editable or configuration field do the layout files that set it need updating: a renamed editable shows its default text on pages until their layout files use the new id. Verified on 2026.Q4.2, for content pages, master pages and display page templates alike:
- A removed configuration field: pages keep rendering and keep their other values. The page script refuses a layout file that still sets the field; remove it there.
- A renamed drop zone: what pages placed in it disappears from every page until their layout files use the new id and are deployed again.
- An added drop zone: the other drop zones keep their content; the new one stays empty until a layout file fills it.
- Fragment propagation (`propagateChanges` in `osgi/configs/com.liferay.fragment.configuration.FragmentServiceConfiguration.config`) takes effect on a running Liferay as soon as the file changes; no restart.

## Form Fragments
When the spec has a **Form Input** line, the fragment is a custom input for a page's Form Container: read [FORM_FRAGMENT_DEVELOPMENT_GUIDE.md](references/FORM_FRAGMENT_DEVELOPMENT_GUIDE.md) and follow it. Pages place it inside a Form Container and map it to an object field (page-creation skill). A fragment's type cannot change later; a new type needs a new key.

## Available Resources
- Liferay Learn - Developing Page Fragments: https://learn.liferay.com/w/dxp/development/developing-page-fragments
- Clay CSS: https://clayui.com/docs/css/
- Template: `templates/fragment/` (used by `--new`)
- Recipes: `references/FRAGMENT_RECIPES.md`
