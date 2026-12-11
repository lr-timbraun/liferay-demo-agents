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
- **Start From the Template:** Copy `templates/acme-components/` (a set with the card fragment `acme-card`) to `liferay/fragments/{collection-name}/`, or only its `acme-card/` folder into an existing set, then rename the fragment folder to your fragment key and rewrite every file from the spec. The template shows each part working together, verified on 2026.Q4.2: a `select` variant, a checkbox, a localized text field, image, text, rich-text and link editables, a clickable card, scoped CSS with Style Book tokens. Keep what the spec needs, remove the rest.
- **Root Location:** `liferay/fragments/{collection-name}/`
- **Collection Metadata:** Every collection folder contains a `collection.json` with the set's `name`, `description` and `designLibrary`: the ERC of the design library (from the site file) the set is deployed into, e.g. `{"name": "Acme Components", "description": "...", "designLibrary": "ACME_DESIGN"}`. The spec names all three. If `collection.json` is missing, create it from the spec; if it exists (another fragment of the set), leave it unchanged.
- **Fragment Folders:** Each fragment is a folder directly inside the collection folder, next to `collection.json`. A fragment set has NO `fragments/` subfolder; never create one. The fragment's folder name is its fragment key.
- **Files:**
  ```
  {collection-name}/
  ├── collection.json
  └── {fragment-name}/
      ├── fragment.json      the name editors see in the page editor, and the paths of the other files
      ├── index.html         the markup (FreeMarker, square-bracket syntax)
      ├── index.css          the styles (when the fragment has any)
      ├── index.js           the behavior (when the fragment has any)
      └── configuration.json the configuration fields (when the fragment has any)
  ```
  `fragment.json` names every file the fragment has, as Liferay's fragment format requires: `{"name": "Acme Hero", "htmlPath": "index.html", "cssPath": "index.css", "jsPath": "index.js", "configurationPath": "configuration.json"}`; leave out the keys of files the fragment does not have. `deploy_fragments.py` refuses a path to a missing file.
- **UTF-8 Without BOM:** Write every fragment file as UTF-8 without a byte order mark, with your file-writing tool. Shell redirection (`echo ... >`) can write UTF-16, whose null bytes Liferay's database rejects.

## 3. Styling
- **Tokens:** Use `var(--token-name)` for every declaration where a Classic theme token exists: colors, fonts, radii, shadows. No hardcoded colors.
- **Spacing:** Margins, paddings and gaps use only the Style Book spacers `var(--spacer-0)` ... `var(--spacer-10)`. The Style Book sets their sizes, so the whole site's spacing changes in one place.
- **Clay:** Use Clay CSS classes (Bootstrap 4 based) for layout and common UI: `container`, `row`, `col-md-6`, `d-flex`, `btn btn-primary`, `card`, `badge`, `stretched-link`.
- **Scope Every Rule:** Every rule in `index.css` is nested under the fragment's own root class (e.g. `.acme-hero .acme-hero__title`); never a bare element or Clay selector (`div`, `a`, `.btn`), which would restyle the rest of the page and the page editor.
- **Images Are Set by the Page:** Fragments carry no image files (no `resources/` folder, no `[resources:...]`). Every image is an image editable with a neutral placeholder; the page sets the real image from a Space document.
- **Links Are Set by the Page:** Never hardcode a link into this Liferay (`href="/web/..."`, `/documents/...`, a page or item URL). Make every link a link editable or a `url` configuration field, so the page sets it as a reference to a page, content item or document. Only links outside Liferay may be fixed.

## 4. Dynamic Data
- **Mapped, Not Fetched:** Content items and object entries reach a fragment through its editables: in a Collection Display or a display page template, the page maps their fields into the editables (page-creation skill). Build such a fragment with editables only, no API call.
- **restClient for the Rest:** Data the page cannot map (counts, the signed-in user's records, lookups) comes from `restClient` in the template, as in FRAGMENT_API_CALLS_FREEMARKER.md. Its paths start after `/o` (`/c/tickets`), and it returns parsed JSON.
- **FreeMarker Defaults:** Give every value the template reads a default: `${configuration.title!'Our services'}` for text, `[#if (configuration.showBadge)!false]` for conditions, `${(ticket.subject)!''}` for API fields. A name that is missing or null (a typo, a field not in `configuration.json`, an absent API value) replaces the whole fragment on the page with "FreeMarker syntax is invalid ... has evaluated to null or missing" (verified on 2026.Q4.2). `deploy_fragments.py` refuses a `configuration.<name>` that `configuration.json` does not define and that has no default (`!`, `??`, `?has_content`); values from APIs it cannot check.
- **JavaScript:** `index.js` runs once per fragment instance with `fragmentElement` (the root element) and `configuration`. Query inside `fragmentElement`, never the whole document. Browser calls to Liferay use `Liferay.Util.fetch` (api-usage skill).
- **Commerce Account:** On a site with a commerce channel, fragment JavaScript reads the buyer's current account from `Liferay.CommerceContext` (api-usage skill, [API_USAGE_GUIDE.md](../api-usage/references/API_USAGE_GUIDE.md#4-the-current-commerce-account)).

## 5. Recipes

Verified on 2026.Q4.2.

### The Site Header: Sign-In, Sign-Out, Logo, Language
Master pages switch off the Classic theme's own header, which held sign-in and the user menu, so the site's header fragment carries them.
- **Sign-in and sign-out:** take the URLs from `themeDisplay`, never a hardcoded link; signing in returns users to the page they came from.
  ```html
  [#if themeDisplay.isSignedIn()]
    <span class="acme-header__user">${themeDisplay.getUser().getFirstName()}</span>
    <a class="acme-header__sign-out" href="${themeDisplay.getURLSignOut()}">${languageUtil.get(locale, "sign-out")}</a>
  [#else]
    <a class="acme-header__sign-in" href="${themeDisplay.getURLSignIn()}">${languageUtil.get(locale, "sign-in")}</a>
  [/#if]
  ```
- **Logo:** an image editable inside a plain link to the site's home page. The master page's layout file sets the logo file (SVG works); Liferay's own site logo setting is not used.
  ```html
  <a class="acme-header__home" href="${themeDisplay.getScopeGroup().getDisplayURL(themeDisplay)}">
    <img class="acme-header__logo" src="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg'/%3E" alt="" data-lfr-editable-id="logo" data-lfr-editable-type="image">
  </a>
  ```
- **Navigation:** a `navigationMenuSelector` field (FRAGMENT_LFR_CONFIGURATION_TYPES.md).
- **Language selector:** embed Liferay's widget (below).

### Embedding Widgets
A fragment embeds a Liferay widget with a widget tag or the runtime macro. The widget renders with its default settings.
- **Widget tags** exist only for these aliases: `nav`, `breadcrumb`, `search-bar`, `site-map`, `categories-nav`, `tags-nav`, `tag-cloud`, `related-assets`, `media-gallery`, `iframe`, `form`, `asset-list`, `web-content`, `rss`. Liferay rejects any other alias, and `deploy_fragments.py` refuses it. `asset-list`, `web-content` and `rss` are legacy widgets: show content with a Collection Display instead.
  ```html
  <div class="acme-header__search"><lfr-widget-search-bar></lfr-widget-search-bar></div>
  ```
- **Any other widget** by its portlet id (see the widget catalog of the page-creation skill), e.g. the language selector:
  ```html
  <div class="acme-header__language">
    [@liferay_portlet["runtime"] portletName="com_liferay_site_navigation_language_web_portlet_SiteNavigationLanguagePortlet" /]
  </div>
  ```
- Never embed the Sign-In widget in a header: link to sign-in as above.

### Translations
- **Editables and localized configuration:** the default content is in the site's default language; the page's layout file sets every language (`{"en-US": "...", "de-DE": "..."}`). A `text` configuration field takes per-language values with `"localizable": true`.
- **Fixed interface text** that is neither (a "Sign in" link, a "Read more" label, an empty-state message): use Liferay's own translation key where one exists, `${languageUtil.get(locale, "read-more")}`, which renders "Read More" and "Weiterlesen". Otherwise make the text an editable.
- `fragment.json` and configuration labels have one value, in the site's default language.

### Clickable Cards
Editables cannot sit inside a link editable. To make a whole card clickable, put a link editable with Clay's `stretched-link` last in the card: it stretches over the nearest positioned ancestor, so a click anywhere on the card follows the link, while the title and text stay editables.
```html
<article class="acme-card card position-relative">
  <img class="card-img-top" src="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg'/%3E" alt="" data-lfr-editable-id="image" data-lfr-editable-type="image">
  <div class="card-body">
    <h3 class="card-title" data-lfr-editable-id="title" data-lfr-editable-type="text">Smart metering</h3>
    <p class="card-text" data-lfr-editable-id="text" data-lfr-editable-type="text">Read your meter from your phone.</p>
    <a class="stretched-link" href="#" data-lfr-editable-id="link" data-lfr-editable-type="link">Learn more</a>
  </div>
</article>
```
In a Collection Display, the page maps the link to each item's display page.

### Formatted Dates
- A date the page maps from a content item or object field: a `date-time` editable; the layout file sets the field and the Java date pattern.
- A date from an API: `${(item.dateCreated?datetime.iso?string("dd.MM.yyyy"))!''}` (FRAGMENT_API_CALLS_FREEMARKER.md, "Dates").

## 6. Validation and Deployment
- **Check Yourself:** the fragment sits at `liferay/fragments/{collection-name}/{fragment-name}/` (no `fragments/` subfolder); `index.css` has no hardcoded colors or spacing and every rule is scoped; no link or image in `index.html` points into this Liferay by URL.
- **Deploy and Verify:** Run from the workspace root, with the path of your own fragment folder:
  ```bash
  python <skill_dir>/scripts/deploy_fragments.py liferay/fragments/{collection-name}/{fragment-name} --check   # offline
  python <skill_dir>/scripts/deploy_fragments.py liferay/fragments/{collection-name}/{fragment-name}
  ```
  The script checks the files (structure, JSON, configuration field types, configuration names the template reads, editable types and ids, drop zone ids, widget aliases, `restClient` paths, links into Liferay, resources), creates or updates the set and your fragment in the design library, publishes it and reads it back. Success ends with `deployed and verified`; any other outcome is a failure: fix the files and run it again, or report the script's message.
- **Rendering Errors Show Only on Pages:** Liferay saves a template that fails at render time (a missing value, a failing call) and shows "FreeMarker syntax is invalid" on the page instead. When the spec names a page that uses the fragment, open it after deploying and check that the fragment renders.

## 7. Changing a Fragment
Edit the files in place, keep the folder name (the fragment key) and run `deploy_fragments.py` again. Liferay updates the fragment on every page that uses it (fragment propagation) and keeps the values pages set for its editables and configuration. Pages are never redeployed or rebuilt because a fragment changed. Only when you rename, remove or retype an editable or configuration field do the layout files that set it need updating: a renamed editable shows its default text on pages until their layout files use the new id. Verified on 2026.Q4.2, for content pages, master pages and display page templates alike:
- A removed configuration field: pages keep rendering and keep their other values. The page script refuses a layout file that still sets the field; remove it there.
- A renamed drop zone: what pages placed in it disappears from every page until their layout files use the new id and are deployed again.
- An added drop zone: the other drop zones keep their content; the new one stays empty until a layout file fills it.
- Fragment propagation (`propagateChanges` in `osgi/configs/com.liferay.fragment.configuration.FragmentServiceConfiguration.config`) takes effect on a running Liferay as soon as the file changes; no restart.

## Form Fragments
Form fragments (`"type": "input"`) work only inside a Form Container, and the page script cannot place Form Containers yet, so no page can use one. Do not build them. [FORM_FRAGMENT_DEVELOPMENT_GUIDE.md](references/FORM_FRAGMENT_DEVELOPMENT_GUIDE.md) describes them for when it can. A fragment's type cannot change later; a new type needs a new key.

## Available Resources
- Liferay Learn - Developing Page Fragments: https://learn.liferay.com/w/dxp/development/developing-page-fragments
- Clay CSS: https://clayui.com/docs/css/
- Template: `templates/acme-components/`
