# Guide: Global JS Client Extensions

How to build a global JS client extension: one script that Liferay adds to the pages it is attached to. `scripts/deploy_global_js.py` creates the project from the template, checks it, builds it, hot-deploys it and verifies it. How it is packaged and deployed is in [Packaging and deployment](#packaging-and-deployment).

Sources: Liferay's JavaScript client extension docs and YAML reference on learn.liferay.com, `GlobalJSCET`, `ClientExtensionDynamicIncludeUtil`, the samples `liferay-sample-global-js-1` to `-3`, and live checks on Liferay 2026.Q4.

## When to use it

Global JS adds **site-wide behavior that pages opt into with CSS classes**: reveal-on-scroll effects, a sticky header, analytics events for the demo, or small enhancements across fragments. Interactive UI with its own state belongs in a custom element (create-custom-element), and behavior of one fragment in that fragment's own JavaScript. <!-- skill-rule global-js-creation.opt-in-behavior -->

## Workflow

```
python <skill_dir>/scripts/deploy_global_js.py --new <name> [--title "<Display Name>"]
python <skill_dir>/scripts/deploy_global_js.py <name> --check
python <skill_dir>/scripts/deploy_global_js.py <name>
```

1. **`--new <name>`** copies `templates/global-js/` to `liferay/client-extensions/<name>/`. `<name>` is the spec's ERC: lowercase words joined by `-`. The script sets the ERC and display name, and prefixes the template's classes, data attributes and load flag with the name's initials (`acme-global-js` → `agj-reveal`, `data-agj-ready`).
2. **Write the spec's behavior** in the project's `global.js` (folder `assets`), following the rules below.
3. **`--check`** validates the descriptor and the script, builds the project and checks the zip. It parses the script with `node --check` when Node is installed. **`--dry-run`** validates without building. **`--verify`** builds and deploys nothing: it checks that the last build is current with the sources and that Liferay serves each of its files with status 200, the right content type and exactly the built content (`verify_deployed` in `lda.client_extensions`), and exits 1 on any difference.
4. **Without a flag** it also deploys and verifies: Liferay starts the extension and the script answers 200 as JavaScript. Success ends with `Global JS '<name>' deployed and verified`.
5. **Attach it** to the whole site with page-creation: `"globalJS": ["<name>"]` in the layout file of the site's master page, which every page of the site uses, then redeploy the master. With the default scope, the script runs nowhere until then.

## `client-extension.yaml`

```yaml
assemble:
    -   from: assets
        hashify: global.js
        into: static
acme-global-js:
    name: ACME Global JS
    scriptElementAttributes:
        data-senna-track: permanent
    type: globalJS
    url: global.*.js
```

- **One entry per project, and nothing else.** With two `globalJS` entries in one project, Liferay injects only one.
- **`url`** is one file name, relative to `static/`. **`hashify`** gives the built file a content hash, and the wildcard `global.*.js` resolves to it at build time.
- **`scope`:**
  - `layout` (the default): the script runs only on pages whose master page attaches it. Use this.
  - `company`: it runs on every page of the instance, including the Control Panel and admin pages. The check warns.
- **`scriptLocation`:** `head` (the default) or `bottom` of the page.
- **`scriptElementAttributes`:** a map of attributes for the `<script>` element.
  - `data-senna-track: permanent` keeps the script loaded across Liferay's single-page navigation, so it loads once per tab. Use it, together with the `endNavigate` handler below.
  - `type: module` loads the file as an ES module; it may then declare at the top level.
  - Liferay drops `async` and `defer`. The check warns about them.
- Optional: `description`, `sourceCodeURL`.

## The script (enforced by `--check`)

1. **No globals.** Wrap the code in one IIFE (`(function () { ... })();`), or load it as a module. Top-level `var`, `let`, `const`, `function` or `class` in a classic script lands in every page's global scope and can collide with Liferay's or a fragment's code.
2. **Wait for the page.** Run the work on `DOMContentLoaded`, or at once when `document.readyState` is past `loading`.
3. **Single-page navigation.** Liferay replaces the page content without a full reload. Run the work again on `Liferay.on('endNavigate', init)`. With `data-senna-track: permanent` the check requires it.
4. **Idempotent.**
   - Guard the one-time setup with a flag on `document.documentElement.dataset`.
   - Mark each element you handle with a data attribute (`data-agj-ready`) and skip marked ones, so `init()` can run any number of times.
5. **Liferay's APIs:**
   - `Liferay.Util.fetch('/o/...')` sends the user's session and CSRF token.
   - A plain `fetch('/o/...')` sends no session, so the check refuses it.
   - No JSON web services (`/api/jsonws`).
6. **No `alert` or `document.write`:** they block or break the page.
7. **Motion:** honor `prefers-reduced-motion: reduce`. The template shows elements at once in that case.
8. **Style through CSS.** Toggle classes and data attributes, and put the styles in a global CSS extension, scoped as its guide requires. For example, the CSS shows `[data-agj-ready='shown']` and hides `[data-agj-ready='waiting']`. <!-- skill-rule global-js-creation.style-through-css -->

Liferay adds the page's CSP nonce to the script element automatically.

## Using the behavior

The spec names the classes and where they go. Page-creation sets them as CSS classes on containers and fragments (`cssClasses`). Document every class and data attribute in the spec, so the page, fragment and global CSS agents use the same names. <!-- skill-rule global-js-creation.document-classes -->

## Packaging and deployment

- **The key is the ERC.** The `globalJS` key in `client-extension.yaml` is the ERC that master pages store. Renaming it detaches the script from every master page that uses it.
- **Only the script builds and deploys.** It builds the zip with Gradle and puts it into LDM's hot deploy folder (`deploy/`); Liferay serves the file itself, without a container. Never pack the zip by hand, copy it into LDM's `client-extensions/` or `osgi/` folders, or run `ldm deploy` for it: LDM would then run it as a container and bring an old version back on `ldm run` and restore.
- **Builds in one workspace run one at a time.** Every Gradle build runs the workspace's yarn install, which links all client extension projects into `liferay/node_modules`; two builds at once break each other (`EEXIST ... symlink`). The script holds the lock file `liferay/.lda-build.lock` while it builds: a second build started meanwhile prints `Waiting for the build of <project> ...` and starts when the first ends. Let it wait; delete the file only when no build runs (the script also takes over the lock of a process that has ended).
- Liferay serves the script at `/o/<project>/<file>`. After a redeploy the new hash answers and the old one is gone.

## What the check covers

| Stage | Checks |
|---|---|
| Sources (`--dry-run`, `--check`, deploy) | Exactly one `globalJS` entry, known keys (suggests `url` for `urls`), `name` and `url` present, `scope` and `scriptLocation` valid, `scriptElementAttributes` a map, `url` matching one hashed file or an existing file, a top-level `assemble`. The script parses, has no top-level declarations (classic scripts), no plain `fetch('/o/...')`, no `/api/jsonws`, no `alert` or `document.write`, and has an `endNavigate` handler when permanent. Warnings: `async` or `defer`, no wait for the page, Node not installed. |
| Build (`--check`, deploy) | Directory entries and forward slashes in the zip, the named file present, one `globalJS` entry |
| Deploy | `STARTED <projectId>_` in Liferay's log, the script answers 200 as JavaScript |
