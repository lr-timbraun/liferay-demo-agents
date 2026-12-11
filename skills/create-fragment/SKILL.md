---
name: create-fragment
description: Builds high-impact Liferay page fragments (standard and form fragments) and deploys and verifies each one into the site's design library with a script.
---

# Skill: Create Fragment (Sub-Agent Implementation)

## Description
This skill provides implementation guidance for creating high-impact Liferay UI Fragments, including standard and Form fragments. It is designed to be executed by a sub-agent using an intent-based specification.

## STRICT EXECUTION PROTOCOL (MANDATORY READS)

You MUST NOT attempt to build fragments from memory. You MUST read the following reference documents BEFORE generating any code:

- **Configuration Types**: Read **[FRAGMENT_LFR_CONFIGURATION_TYPES.md](references/FRAGMENT_LFR_CONFIGURATION_TYPES.md)** to verify valid field types for `configuration.json`.
- **Editable Types**: Read **[FRAGMENT_LFR_EDITABLE_TYPES.md](references/FRAGMENT_LFR_EDITABLE_TYPES.md)** to verify valid `lfr-editable` syntax for dynamic content.
- **Form Fragments**: Read **[FORM_FRAGMENT_DEVELOPMENT_GUIDE.md](references/FORM_FRAGMENT_DEVELOPMENT_GUIDE.md)** if building fragments for Form Containers.
- **API Calls (FreeMarker)**: Read **[FRAGMENT_API_CALLS_FREEMARKER.md](references/FRAGMENT_API_CALLS_FREEMARKER.md)** if the fragment needs to fetch data from Liferay Objects or Headless APIs using FreeMarker.

## Supplemental Guidance

### 1. Spec Ingestion
- **Read the Spec:** Locate and read the provided technical specification (e.g., `specs/fragments/hero-banner.md`).
- **Analyze Intent:** Identify the fragment set and key, the layout and Style Book tokens, the editables (ids, types and default content), the configuration fields, any data call, and the behavior. The spec is complete: build from it alone, and keep its editable ids and fragment key exactly, because pages refer to them.

### 2. Implementation: Fragment Structure
- **Root Location:** `liferay/fragments/{collection-name}/`
- **Collection Metadata:** Every collection folder MUST contain a `collection.json` with the set's `name`, `description` and `designLibrary`: the ERC of the design library (from the site file) the set is deployed into, e.g. `{"name": "Acme Components", "description": "...", "designLibrary": "ACME_DESIGN"}`. The spec names all three. If `collection.json` is missing, create it from the spec; if it exists (another fragment of the set), leave it unchanged.
- **Fragment Folders:** Each fragment is a folder directly inside the collection folder, next to `collection.json`. A fragment set has NO `fragments/` subfolder; never create one. The fragment's folder name is its fragment key.
- **UTF-8 Without BOM:** Write every fragment file (HTML, CSS, JS, JSON) as UTF-8 without a byte order mark, with your file-writing tool. Shell redirection (`echo ... >`) can write UTF-16, whose null bytes Liferay's database rejects.
- **Mandatory Hierarchy Pattern:**
  ```
  {collection-name}/
  ├── collection.json
  └── {fragment-name}/
      ├── fragment.json      (Defines metadata and file paths)
      ├── configuration.json (MANDATORY: Defines configurable fields)
      ├── index.html         (MANDATORY: Markup - may be empty)
      ├── index.css          (MANDATORY: Styling - may be empty)
      └── index.js           (MANDATORY: Interactivity - may be empty)
  ```

### 3. Styling & Polish
- **MANDATE:** You MUST exclusively use `var(--token-name)` for all declarations where a matching Classic theme token exists.
- **Spacing:** Margins, paddings and gaps use only the Style Book spacers `var(--spacer-0)` ... `var(--spacer-10)`. The Style Book sets their sizes, so the whole site's spacing changes in one place.
- **Lexicon/Clay:** Use Clay CSS classes for consistent Liferay UI patterns.
- **CSS Namespacing & Scope Protection:** To prevent a fragment's custom style from leaking into other neighboring fragments or Liferay's edit-mode control menus, you MUST NOT write raw, un-scoped CSS element selectors (such as `div`, `button`, `a`, `p`, `.btn`) inside `index.css`.
  *  **Wrapper Scoping:** Every custom style rule inside `index.css` MUST be strictly scoped under the fragment's unique root class (for example, nesting all styling selectors under `.fragment-collection-name-fragment-name` or wrapping them inside a unique container selector like `.my-custom-wrapper-class .btn`).

- **Images Are Set by the Page:** Fragments carry no image files (no `resources/` folder, no `[resources:...]`). Every image is an image editable with a neutral placeholder (an inline SVG data URI or an empty `src`); the page sets the real image from a Space document.
- **Links Are Set by the Page:** Never hardcode a link into this Liferay (`href="/web/..."`, `/documents/...`, a page or item URL) in the HTML. Make every link a link editable (`data-lfr-editable-type="link"`) or a `url` configuration field, and every image an image editable, so the page sets them as references to pages, content items and documents. Only links outside Liferay may be fixed.
- **The Site Header Signs Users In and Out:** Master pages switch off the Classic theme's own header, which held sign-in and the user menu, so the site's header fragment carries them. Take the URLs from `themeDisplay`, never a hardcoded link; signing in returns users to the page they came from. Verified on 2026.Q4.2:
  ```html
  [#if themeDisplay.isSignedIn()]
    <span class="acme-header__user">${themeDisplay.getUser().getFirstName()}</span>
    <a class="acme-header__sign-out" href="${themeDisplay.getURLSignOut()}">Sign out</a>
  [#else]
    <a class="acme-header__sign-in" href="${themeDisplay.getURLSignIn()}">Sign in</a>
  [/#if]
  ```

### 4. Implementation: Dynamic Data & Forms
- **Liferay Objects:** For dynamic data, use the `lfr-editable` attribute instead of configuration mapping.
- **Form Fragments:** If building for a form, you MUST bind input attributes to the system-provided `\${input}` variable.
- **Server-Side Data:** Use the `restClient` object for all server-side API calls within the fragment template.
- **FreeMarker Defaults:** Give every value the template reads a default: `${configuration.title!'Our services'}` for text, `[#if (configuration.showBadge)!false]` for conditions. A name that is missing or null (a typo, a field not in `configuration.json`, an absent API value) replaces the whole fragment on the page with "FreeMarker syntax is invalid ... has evaluated to null or missing" (verified on 2026.Q4.2). `deploy_fragments.py` refuses a `configuration.<name>` that `configuration.json` does not define and that has no default (`!`, `??`, `?has_content`); values from APIs it cannot check. Configuration fields also take a `defaultValue` (see [FRAGMENT_LFR_CONFIGURATION_TYPES.md](references/FRAGMENT_LFR_CONFIGURATION_TYPES.md)).
- **Commerce Account:** On a site with a commerce channel, fragment JavaScript reads the buyer's current account from `Liferay.CommerceContext` (api-usage skill, [API_USAGE_GUIDE.md](../api-usage/references/API_USAGE_GUIDE.md#4-the-current-commerce-account)).

### 5. Validation and Deployment
- **Structural Integrity:** Verify the fragment is at `liferay/fragments/{collection-name}/{fragment-name}/` (no `fragments/` subfolder) and contains all mandatory files (including `configuration.json`).
- **File References:** Ensure `fragment.json` contains the correct `configurationPath: "configuration.json"` key.
- **Styling Check:** Ensure NO hardcoded colors or spacing exist in `index.css`.
- **Link Check:** Ensure no link or image in `index.html` points into this Liferay by URL.
- **Deploy and Verify:** Run from the workspace root, with the path of your own fragment folder:
  ```bash
  python <skill_dir>/scripts/deploy_fragments.py liferay/fragments/{collection-name}/{fragment-name} --check   # offline
  python <skill_dir>/scripts/deploy_fragments.py liferay/fragments/{collection-name}/{fragment-name}
  ```
  The script checks the files (structure, JSON, configuration field types, configuration names the template reads, form field types, editable ids, links into Liferay, resources), creates or updates the set and your fragment in the design library, publishes it and reads it back. Success ends with `deployed and verified`; any other outcome is a failure: fix the files and run it again, or report the script's message.

### 6. Changing a Fragment
Edit the files in place, keep the folder name (the fragment key) and run `deploy_fragments.py` again. Liferay updates the fragment on every page that uses it (fragment propagation) and keeps the values pages set for its editables and configuration. Pages are never redeployed or rebuilt because a fragment changed. Only when you rename, remove or retype an editable or configuration field do the layout files that set it need updating: a renamed editable shows its default text on pages until their layout files use the new id. Verified on 2026.Q4.2, for content pages, master pages and display page templates alike:
- A removed configuration field: pages keep rendering and keep their other values. The page script refuses a layout file that still sets the field; remove it there.
- A renamed drop zone: what pages placed in it disappears from every page until their layout files use the new id and are deployed again.
- An added drop zone: the other drop zones keep their content; the new one stays empty until a layout file fills it.
- Fragment propagation (`propagateChanges` in `osgi/configs/com.liferay.fragment.configuration.FragmentServiceConfiguration.config`) takes effect on a running Liferay as soon as the file changes; no restart. A fragment's type (component or input) cannot change; a new type needs a new key.
- **Form Mapping:** For form fragments, confirm that `name="\${input.name}"` is correctly implemented.

## Available Resources
- Liferay Learn - Developing Page Fragments: https://learn.liferay.com/w/dxp/development/developing-page-fragments
- Liferay Learn - Creating Form Fragments: https://learn.liferay.com/w/dxp/sites/creating-pages/page-fragments-and-widgets/using-fragments/using-form-fragments/creating-form-fragments
- Lexicon/Clay Documentation: https://clayui.com/
- Reference: Configuration Types: `references/FRAGMENT_LFR_CONFIGURATION_TYPES.md`
- Reference: Editable Types: `references/FRAGMENT_LFR_EDITABLE_TYPES.md`
- Reference: Form Fragment Guide: `references/FORM_FRAGMENT_DEVELOPMENT_GUIDE.md`
- Reference: API Calls (FreeMarker): `references/FRAGMENT_API_CALLS_FREEMARKER.md`
