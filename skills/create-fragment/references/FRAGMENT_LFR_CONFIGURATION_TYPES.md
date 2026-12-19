# Configuration Fields

`configuration.json` holds a fragment's settings: a layout variant, a toggle, a color, a spacing, a target URL, a navigation menu. Content (texts, images, links the editor writes) belongs in editables (FRAGMENT_LFR_EDITABLE_TYPES.md). The page sets each field in its layout file's `config` (page-creation skill).

These are the field types a layout file can set. `deploy_fragments.py` refuses the other types Liferay offers (`itemSelector`, `collectionSelector`, `videoSelector`, `categoryTreeNodeSelector`, `targetCollectionDisplay`) and says what to use instead. Everything here was verified on 2026.Q4.2. <!-- skill-rule create-fragment.config-types -->

## Structure

```json
{
  "fieldSets": [
    {
      "label": "Layout",
      "fields": [
        {
          "name": "variant",
          "label": "Variant",
          "type": "select",
          "dataType": "string",
          "defaultValue": "light",
          "typeOptions": {
            "validValues": [
              {"value": "light", "label": "Light"},
              {"value": "dark", "label": "Dark"}
            ]
          }
        },
        {"name": "showBadge", "label": "Show badge", "type": "checkbox", "defaultValue": true}
      ]
    }
  ]
}
```

- `name`: letters and digits only, unique. The template reads it as `configuration.<name>`, and the layout file sets it by that name. `deploy_fragments.py` refuses a template that reads a name the file does not define.
- `label`: shown in the page editor, in the site's default language. Liferay translates only its own language keys.
- `defaultValue`: what the fragment uses until a page sets the field. Still give the template a FreeMarker default (`!`): a field can be empty, and a `url` field without a page value is null despite its `defaultValue`.

## Types

| Type | The template gets | Template example | Layout file sets it as |
|---|---|---|---|
| `text` | a string | `${configuration.tagline!''}` | `"tagline": "Our services"`, or per language with `localizable` (below) |
| `select` | the chosen value | `<div class="acme-hero acme-hero--${configuration.variant!'light'}">` | `"variant": "dark"` (one of `validValues`) |
| `checkbox` | a boolean | `[#if (configuration.showBadge)!false]...[/#if]` | `"showBadge": false` |
| `colorPicker` | a CSS color, e.g. `#ff0000` | `style="--acme-accent: ${configuration.accent!'var(--primary)'}"` | `"accent": "#ff0000"` |
| `colorPalette` | a hash: `cssClass` and `color` hold the Style Book color token, e.g. `primary` | see below | `"accent": "primary"` |
| `length` | a CSS length, e.g. `2rem` | `style="gap: ${configuration.gap!'var(--spacer-3)'}"` | `"gap": "2rem"` |
| `url` | an absolute URL | `<a href="${configuration.target!'#'}">` | `"target": {"page": "<page ERC>"}` or `"target": "https://example.com"` |
| `navigationMenuSelector` | the menu, as `<name>Object` | see below | `"menu": {"menu": "<navigation menu ERC>"}` |

Prefer a `select` of named variants over free colors and lengths: the variants use Style Book tokens in `index.css`, so the design stays consistent.

### Localized Text

A `text` field with `"localizable": true` takes one value per language, and the page shows the value of its language:

```json
{"name": "tagline", "label": "Tagline", "type": "text", "localizable": true, "defaultValue": "Our services"}
```

The layout file sets it as `"tagline": {"en-US": "Our services", "de-DE": "Unsere Leistungen"}`.

### `colorPalette`

The editor picks a Style Book color; the template turns its token into a Clay utility class:

```json
{"name": "accent", "label": "Accent", "type": "colorPalette", "dataType": "object"}
```

```html
<span class="badge [#if (configuration.accent.cssClass)?has_content]bg-${configuration.accent.cssClass}[/#if]">New</span>
```

Without a page value, `cssClass` is empty.

### `navigationMenuSelector`

```json
{"name": "navigationMenu", "label": "Navigation Menu", "type": "navigationMenuSelector"}
```

The template reads the selected menu through the variable `<field name>Object` (here `navigationMenuObject`), never through an API call. Its `navItems` are the menu's top-level items, already resolved for the current language, page and user. Each item has `getName()`, `getURL()`, `getTarget()`, `isSelected()` (the current page), `hasChildren()` and `getChildren()`. Render a submenu entry (an item with children) as a toggle, not a link.

```html
<nav class="acme-header__nav">
  <ul>
  [#if navigationMenuObject?? && navigationMenuObject.navItems??]
    [#list navigationMenuObject.navItems as navItem]
      <li class="${navItem.isSelected()?then('active', '')}">
      [#if navItem.hasChildren()]
        <button type="button" aria-expanded="false">${navItem.getName()}</button>
        <ul>
        [#list navItem.getChildren() as child]
          <li><a href="${child.getURL()}" ${child.getTarget()}>${child.getName()}</a></li>
        [/#list]
        </ul>
      [#else]
        <a href="${navItem.getURL()}" ${navItem.getTarget()}>${navItem.getName()}</a>
      [/#if]
      </li>
    [/#list]
  [/#if]
  </ul>
</nav>
```

The layout file names the menu by its ERC: `"config": {"navigationMenu": {"menu": "ACME_MAIN_NAVIGATION"}}`.

## In JavaScript

`index.js` receives the same values in the `configuration` object (`configuration.variant`), and `fragmentElement` is the fragment's root element. Query inside `fragmentElement`, never the whole document, so several instances on one page stay independent.
