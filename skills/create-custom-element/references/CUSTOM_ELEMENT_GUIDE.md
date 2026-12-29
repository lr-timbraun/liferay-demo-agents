# Guide: Custom Element Client Extensions

How to build a custom element: a React app that Liferay registers as a widget and that pages place by its ERC. The script `scripts/deploy_custom_element.py` creates the project from the template, checks it, builds it, hot-deploys it and verifies it. How it is packaged and deployed is in [Packaging and deployment](#packaging-and-deployment). API calls and OAuth are in the api-usage skill's [OAUTH2_GUIDE.md](../../api-usage/references/OAUTH2_GUIDE.md).

Sources: Liferay's custom element YAML reference and frontend client extension docs on learn.liferay.com, the sample workspace (`liferay-sample-custom-element-1` to `-7`), `CustomElementCET`, and live checks on Liferay 2026.Q4.

## Workflow

```
python <skill_dir>/scripts/deploy_custom_element.py --new <name> [--title "<Display Name>"]
python <skill_dir>/scripts/deploy_custom_element.py <name> --check
python <skill_dir>/scripts/deploy_custom_element.py <name>
```

1. **`--new <name>`** copies `templates/react-custom-element/` to `liferay/client-extensions/<name>/`. `<name>` is the spec's ERC: lowercase words joined by `-`, at least two words, because it is also the element's tag name. The script replaces the ERC, element name, class name and display name in every file. <!-- skill-rule create-custom-element.one-erc -->
2. **Implement the spec** in `src/` and `client-extension.yaml` (below).
3. **`--check`** validates the sources, builds the project, and checks the zip and the bundle. **`--dry-run`** validates the sources only. **`--verify`** builds and deploys nothing: it checks that the last build is current with the sources and that Liferay serves each of its files with status 200, the right content type and exactly the built content (`verify_deployed` in `lda.client_extensions`), and exits 1 on any difference.
4. **Without a flag** it also deploys and verifies. Success ends with `Custom element '<name>' deployed and verified`.

## Project layout

| File | Purpose |
|---|---|
| `client-extension.yaml` | The `assemble` block and the `customElement` entry. |
| `package.json` | The esbuild build script. React, Clay and the OAuth2 client stay external. |
| `src/index.jsx` | Registers the element and mounts React into it. Keep its structure. |
| `src/App.jsx` | The UI. |
| `src/i18n.js` | UI texts per language. |
| `src/index.css` | Styles, every rule prefixed with the element name. |

Liferay's workspace runs the `build` script of `package.json` before `assemble`. Never add `react-scripts`, `public/` or `bnd.bnd`. Create React App is retired, and it bundles its own React.

## `client-extension.yaml`

```yaml
assemble:
    -   from: build/static
        hashify: index.*
        into: static
acme-claim-tracker:
    cssURLs:
        -   index.*.css
    friendlyURLMapping: acme-claim-tracker
    htmlElementName: acme-claim-tracker
    instanceable: true
    name: ACME Claim Tracker
    portletCategoryName: category.client-extensions
    properties:
        heading: Open claims
    type: customElement
    urls:
        -   index.*.js
    useESM: true
```

- **The key is the ERC.** Pages place the widget by it (page-creation's `clientExtension: <ERC>`). Never rename it after pages use it.
- **Required:** `name` (shown in the widget menu), `htmlElementName` (the tag name; must equal the name in `customElements.define`), and `urls` (the JS files; one of them must define the element).
- **Optional:**
  - `cssURLs`: CSS files. The keys are case-sensitive: Liferay silently ignores `cssUrls`.
  - `friendlyURLMapping`: routes under `/-/<mapping>/`.
  - `instanceable`: whether a page may hold the widget more than once; default `false`.
  - `portletCategoryName`: the widget menu category; default `category.client-extensions`.
  - `properties`: a **map** of defaults. Liferay renders them as attributes of the element, and each widget instance can override them: a layout file's `properties` give the element on each page its own values (verified in the browser on 2026.Q4.2). Use them when the same component needs different settings per page; one element for two different purposes is still two elements. <!-- skill-rule create-custom-element.one-purpose -->
  - `panelCategoryKey` with `panelAppOrder` (only together): shows the element as an application in a Control Panel or Site Menu category.
  - `description`, `sourceCodeURL`.
- **`useESM: true`:** the bundle is an ES module that imports React from Liferay's import map.
- **`urls` and `cssURLs`** are relative to `static/`, without that prefix. `hashify: index.*` gives the built files a content hash, and the wildcards `index.*.js` and `index.*.css` resolve to them at build time.
- `customElement` has no OAuth property. A custom element calls a microservice through the microservice's user agent application (OAUTH2_GUIDE.md).
- A project may also hold configuration-only entries, never a microservice or batch entry. The check names unknown keys, with a suggestion for typos.

## Build: esbuild with Liferay's React

Liferay's import map provides these modules on every page (verified on 2026.Q4.1):

| Import | Module |
|---|---|
| `react` | React 18.2 |
| `react-dom`, `react-dom/client` (`createRoot`) | React DOM 18.2 |
| `@clayui/<component>`, e.g. `@clayui/button`, `@clayui/loading-indicator`, `@clayui/table`, `@clayui/form`, `@clayui/core` | Clay |
| `@liferay/oauth2-provider-web/client` | OAuth2Client |

The template's build script keeps them external, so the bundle stays small (about 2 KB) and uses the page's React:

```
esbuild src/index.jsx --bundle --format=esm --minify --jsx=transform --loader:.js=jsx --outdir=build/static
  --entry-names=index --define:process.env.NODE_ENV=\"production\" --external:react --external:react-dom
  --external:react-dom/client --external:@clayui/* --external:@liferay/oauth2-provider-web/client
```

- **Classic JSX (`--jsx=transform`):** the import map has no `react/jsx-runtime`, so every file with JSX imports `React`.
- **`NODE_ENV`** must be defined as `"production"` (the `--define` above): a bundle that still reads Node's `process` object never runs in the browser.
- **Other npm packages** (date or chart libraries) are bundled: add them to `dependencies` and import them. Don't bundle a second React. The check fails when the bundle contains React itself.
- A new Clay import must be a component that the import map lists. Look for it in the page source (`<script type="importmap">`).

## `src/index.jsx`: the element

The template's wrapper:
- defines the element under `htmlElementName`;
- mounts React into the element itself (light DOM, so the theme's CSS and Clay's styles apply);
- lists every property in `observedAttributes` and re-renders when a widget's property changes;
- unmounts the root in `disconnectedCallback`. Liferay removes and adds elements on page edits and navigation, and without the unmount React keeps running.

Add each new property to `ATTRIBUTES`. Attribute values are strings: convert numbers and booleans in `App`.

## `src/App.jsx`: the UI

- **Data from Liferay:** `Liferay.Util.fetch('/o/...')` sends the user's session and CSRF token, so the request runs with the user's own permissions. Check `response.ok`, then call `response.json()`. A plain `fetch('/o/...')` sends no session: on objects a guest can't read, it silently returns empty lists. The check refuses it.
- **The current user:** `GET /o/headless-admin-user/v1.0/my-user-account`, rather than ids from `Liferay.ThemeDisplay`.
- **Guests:** `Liferay.ThemeDisplay.isSignedIn()`. Show a sign-in hint instead of calling APIs that need a user.
- **Every state the spec names:** loading (`ClayLoadingIndicator`), empty, error (`alert alert-danger`) and success.
- **Writes:** POST, PATCH or DELETE with `Liferay.Util.fetch` and a JSON body with `Content-Type: application/json`. Afterwards, update the list from the response instead of reloading the page.
- **Widgets talking to each other:** `Liferay.fire('<event>', payload)` and `Liferay.on('<event>', handler)`. Remove the handler with `Liferay.detach` on unmount.
- **A microservice:** `OAuth2Client` (OAUTH2_GUIDE.md).
- **Commerce (add to cart, checkout, a one-step purchase):** copy `templates/commerce/commerce.js` into `src/` and follow [COMMERCE_CART_RECIPE.md](COMMERCE_CART_RECIPE.md). A buyer cannot read the channel list or a channel by ERC; the channel and account come from `Liferay.CommerceContext`.

## Texts and languages

`src/i18n.js` holds the texts per language, keyed by `Liferay.ThemeDisplay.getLanguageId()` (`en_US`, `de_DE`, ...), with English as the fallback. Put every visible text from the spec there. Texts that differ per page come from properties instead, such as the template's `heading`.

Names that Liferay stores per language come from headless APIs as `_i18n` maps, such as a picklist entry's `name_i18n` (headless-admin-list-type). Their keys are BCP 47 tags (`en-US`, `de-DE`, `zh-Hans-CN`), not language IDs: `languageId.replace('_', '-')` finds `de-DE` but misses `zh-Hans-CN` for `zh_CN`. Show them with the template's `localized(item.name_i18n, item.name)` from `src/i18n.js`: it matches `Liferay.ThemeDisplay.getBCP47LanguageId()`, then language and country, then the language alone, and falls back to `en-US` and then to the plain value.

## Styling

- Prefix every rule with the element name (`acme-claim-tracker .card { ... }`) so nothing leaks into the page.
- Use Clay's classes (`card`, `btn btn-primary`, `table`, `alert`) and the Classic theme's tokens (`var(--primary)`, `var(--spacer-3)`, `var(--border-radius-lg)`) wherever a token exists. Hard-coded colors break when the Style Book changes. <!-- skill-rule create-custom-element.style-book-tokens -->

## Packaging and deployment

- **The key is the ERC.** The `customElement` key in `client-extension.yaml` is the ERC that pages store. Renaming it removes the widget from every page that places it.
- **One element per project**, combined at most with configuration entries (an OAuth application, `instanceSettings`). A microservice or batch entry in the same project fails the build: give it its own project.
- **Only the script builds and deploys.** It builds the zip with Gradle and puts it into LDM's hot deploy folder (`deploy/`); Liferay serves the files itself, without a container. Never pack the zip by hand, copy it into LDM's `client-extensions/` or `osgi/` folders, or run `ldm deploy` for it: LDM would then run it as a container and bring an old version back on `ldm run` and restore.
- **Builds in one workspace run one at a time.** Every Gradle build runs the workspace's yarn install, which links all client extension projects into `liferay/node_modules`; two builds at once break each other (`EEXIST ... symlink`). The script holds the lock file `liferay/.lda-build.lock` while it builds: a second build started meanwhile prints `Waiting for the build of <project> ...` and starts when the first ends. Let it wait; delete the file only when no build runs (the script also takes over the lock of a process that has ended).
- Liferay serves the built files at `/o/<project>/<file>`. After a redeploy the new hash answers and the old one is gone.

## What the check covers

| Stage | Checks |
|---|---|
| Sources (`--dry-run`, `--check`, deploy) | Known YAML keys, required keys, ERC and element name format, `urls` without `static/`, `properties` as a map, panel keys in pairs, `useESM: true`, a top-level `assemble` with `into: static`, only frontend or configuration entries, no `react-scripts`, a `build` script, `customElements.define` with the element name, an unmount, every property read in `src/`, no plain `fetch('/o/...')` |
| Build (`--check`, deploy) | Directory entries and forward slashes in the zip, every named file present, React not bundled, no `process.env`, the element name in the JS |
| Deploy | `STARTED <projectId>_` in Liferay's log; every file answers 200 with a JS or CSS content type; the served JS defines the element |

## Placing the element

Pages place the element with page-creation: `{"clientExtension": "<ERC>", "properties": {...}}`. The widget's portlet ID is `com_liferay_client_extension_web_internal_portlet_ClientExtensionEntryPortlet_<companyId>_LXC_<ERC>`, with `-` in the ERC replaced by `_`.
