# Guide: Global CSS Client Extensions

How to build a global CSS client extension: one stylesheet that Liferay adds to the pages it is attached to. `scripts/deploy_global_css.py` creates the project from the template, checks it, builds it, hot-deploys it and verifies it. How it is packaged and deployed is in [Packaging and deployment](#packaging-and-deployment).

Sources: Liferay's CSS client extension docs and YAML reference on learn.liferay.com, `GlobalCSSCET`, `ClientExtensionDynamicIncludeUtil`, the workspace plugin's hashify step, the samples `liferay-sample-global-css-1` and `-2`, and live checks on Liferay 2026.Q4.

## When to use it

The Style Book does most of the styling: colors, fonts, spacing, radii and shadows as tokens that every fragment and Clay component reads. Global CSS is only for what tokens can't express:

- site-wide **classes of your own** that pages, containers and fragments opt into, such as a brand band, a card hover effect or an animated entrance;
- small **layout rules** for the master page's header or footer, through classes set on their containers.

Never restyle Liferay's components or every element of a kind. In a real demo project, the rule `#wrapper a` recolored every fragment link, and a global heading rule put a blue title on a blue hero (#122).

## Workflow

```
python <skill_dir>/scripts/deploy_global_css.py --new <name> [--title "<Display Name>"]
python <skill_dir>/scripts/deploy_global_css.py <name> --check
python <skill_dir>/scripts/deploy_global_css.py <name>
```

1. **`--new <name>`** copies `templates/global-css/` to `liferay/client-extensions/<name>/`. `<name>` is the spec's ERC: lowercase words joined by `-`. The script sets the ERC and display name, and prefixes the template's classes with the name's initials (`acme-global-css` → `agc-`).
2. **Write the spec's rules** in the project's `global.css` (folder `assets`), following the rules below.
3. **`--check`** validates the descriptor and the CSS, builds the project and checks the zip. **`--dry-run`** validates without building. **`--verify`** builds and deploys nothing: it checks that the last build is current with the sources and that Liferay serves each of its files with status 200, the right content type and exactly the built content (`verify_deployed` in `lda.client_extensions`), and exits 1 on any difference. Warnings (`warn`) don't stop the run, but fix them unless the spec needs otherwise.
4. **Without a flag** it also deploys and verifies: Liferay starts the extension and the stylesheet answers 200 as `text/css`. Success ends with `Global CSS '<name>' deployed and verified`.
5. **Attach it** to the whole site with page-creation: `"globalCSS": ["<name>"]` in the layout file of the site's master page, which every page of the site uses, then redeploy the master. With the default scope, the CSS loads nowhere until then.

## `client-extension.yaml`

```yaml
assemble:
    -   from: assets
        hashify: global.css
        into: static
acme-global-css:
    name: ACME Global CSS
    type: globalCSS
    url: global.*.css
```

- **One entry per project, and nothing else.** With two `globalCSS` entries in one project, Liferay injects only one.
- **`url`** is one file name, relative to `static/`. Use the singular `url`, not a list.
- **`hashify: global.css`** gives the built file a content hash (`global.<sha1>.css`), so browsers load the new version after every redeploy. The wildcard `global.*.css` resolves to it at build time. Without `hashify`, write the plain file name.
- **`scope`:**
  - `layout` (the default): the CSS loads only on pages whose master page attaches it. Use this.
  - `company`: it loads on every page of the instance, including the Control Panel and admin pages. The check warns.
- Optional: `description`, `sourceCodeURL`.
- `assemble` is a top-level key, never inside the entry. Without it, nothing reaches `static/` and the file answers 404.

## Where Liferay adds it

Liferay adds a `<link rel="stylesheet" data-senna-track="temporary">` to the page head, ordered by site, master page, page, then company scope. A later stylesheet wins only when its specificity is equal or higher. With `:where(#wrapper)` (below) global rules have the lowest possible specificity, so fragments and the Style Book always win.

## Scoping rules (enforced by `--check`)

1. **Every selector starts with `:where(#wrapper)`.** `:where()` adds zero specificity, so a fragment's own `.title { color: ... }` beats `:where(#wrapper) .agc-band .title`. Rules inside a cascade layer (`@layer acme { ... }`) are exempt, because unlayered fragment styles beat every layer.
2. **Style your own classes only**, prefixed with the project's initials (`.agc-...`). Never bare elements (`a`, `h1`–`h6`, `p`, `button`, `input`, `img`, `table`, ...) or Clay components (`.btn`, `.card`, `.form-control`, `.navbar`, `.dropdown-menu`). Those restyle every fragment on the page. Below a class of your own they are fine, also in lists: `:where(#wrapper) .agc-prose :is(h1, h2, h3)`, `.agc-form .form-control`; a leading `:is(h1, h2)` without a class still restyles every heading. <!-- skill-rule global-css-creation.own-classes -->
3. **Never Liferay's page or UI:** no rules on `html`, `body`, `:root` or a bare `#wrapper`, and no `.lfr-*`, control menu or page editor classes. Admin screens and the page editor must keep working. <!-- skill-rule global-css-creation.not-liferay-ui -->
4. **No `!important`.** It beats fragment and Style Book styles.
5. **Tokens, not values:** `var(--primary)`, `var(--spacer-4)`, `var(--border-radius-lg)`, `var(--box-shadow-lg)`. Never redefine a token; brand values belong in the Style Book. The check warns about hard-coded colors.
6. **Motion:** every animation or transition gets a `@media (prefers-reduced-motion: reduce)` rule that turns it off. The check warns when one is missing.
7. **No remote `@import`:** demos must not load third-party CSS. Fonts go into the Style Book. <!-- skill-rule global-css-creation.no-remote-import -->

```css
:where(#wrapper) .agc-band {
	background: linear-gradient(135deg, var(--primary), var(--secondary));
	color: var(--white);
}

@media (prefers-reduced-motion: reduce) {
	:where(#wrapper) .agc-lift {
		transition: none;
	}
}
```

## Using the classes

The spec names the classes and where they go. Page-creation sets them as CSS classes on containers and fragments (`cssClasses`). A fragment can use them in its markup. Document every class in the spec, so the page and fragment agents use the same names. <!-- skill-rule global-css-creation.document-classes -->

## Recipes for the Classic theme

Both verified on Liferay 2026.Q4.2. Replace `agc-` with the project's prefix.

**Footer at the bottom of short pages.** Classic makes `#wrapper` a column as high as the window and stretches `#content` to fill it, but the master page inside `#content` (`#master-layout-wrapper`) only takes the height of its content, so on a short page the master page's footer sits right below the content. Put the class `agc-footer` on the footer container of the master page (a top-level element, after the drop zone), and pass the height on to the drop zone (`#main-content`):

```css
:where(#wrapper) #content:has(> #master-layout-wrapper > .agc-footer) {
	display: flex;
	flex-direction: column;
}

:where(#wrapper) #master-layout-wrapper:has(> .agc-footer) {
	display: flex;
	flex: 1 0 auto;
	flex-direction: column;
}

:where(#wrapper) #master-layout-wrapper:has(> .agc-footer) > #main-content {
	flex: 1 0 auto;
}
```

The rules apply only to pages whose master page has the class, and not in the page editor, which has no `#master-layout-wrapper`. Master pages deployed by the page-creation skill switch off Classic's own footer ("Powered by Liferay"), so the master page's footer ends exactly at the bottom of the window; a master page with `"themeFooter": true` shows Classic's footer below it, with a small margin.

**Space between the rows of a Collection Display.** A Collection Display puts all items into one wrapping `.row`: the columns have gutters, but the rows touch. A Collection Display takes no CSS classes, so put the class `agc-collection-gap` on a container around it:

```css
:where(#wrapper) .agc-collection-gap .row {
	row-gap: var(--spacer-4);
}
```

## Packaging and deployment

- **The key is the ERC.** The `globalCSS` key in `client-extension.yaml` is the ERC that master pages store. Renaming it detaches the stylesheet from every master page that uses it.
- **Only the script builds and deploys.** It builds the zip with Gradle and puts it into LDM's hot deploy folder (`deploy/`); Liferay serves the file itself, without a container. Never pack the zip by hand, copy it into LDM's `client-extensions/` or `osgi/` folders, or run `ldm deploy` for it: LDM would then run it as a container and bring an old version back on `ldm run` and restore.
- **Builds in one workspace run one at a time.** Every Gradle build runs the workspace's yarn install, which links all client extension projects into `liferay/node_modules`; two builds at once break each other (`EEXIST ... symlink`). The script holds the lock file `liferay/.lda-build.lock` while it builds: a second build started meanwhile prints `Waiting for the build of <project> ...` and starts when the first ends. Let it wait; delete the file only when no build runs (the script also takes over the lock of a process that has ended).
- Liferay serves the stylesheet at `/o/<project>/<file>`. After a redeploy the new hash answers and the old one is gone.

## What the check covers

| Stage | Checks |
|---|---|
| Sources (`--dry-run`, `--check`, deploy) | Exactly one `globalCSS` entry, known keys (suggests `url` for `urls`), `name` and `url` present, `scope` valid, `url` matching one hashed file or an existing file, a top-level `assemble` with `from` and `into: static`, the CSS rules above, balanced braces |
| Build (`--check`, deploy) | Directory entries and forward slashes in the zip, the named file present, one `globalCSS` entry |
| Deploy | `STARTED <projectId>_` in Liferay's log, the stylesheet answers 200 as `text/css` |
