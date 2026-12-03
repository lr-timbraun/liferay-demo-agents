# Layout File Reference

A layout file describes exactly one page: a content page, a master page, or a display page template. `scripts/page_assembly_api.py` turns it into a Page Management API request, deploys it, and reads it back to verify it. Every rule Liferay imposes on that request (both page specifications, element positions and parents, experience codes, publication status, fragment code copies) is handled by the script; the layout file holds only design decisions.

Layout files live in `liferay/specs/pages/<page>.layout.json`. Working examples: `templates/content-page.layout.json`, `templates/master-page.layout.json` and `templates/display-page-template.layout.json`.

## Page

| Property | Required | Description |
| --- | --- | --- |
| `type` | no | `ContentPage` (default), `MasterPage` or `DisplayPageTemplate`. |
| `site` | yes | External reference code of the site (e.g. `L_GUEST`). |
| `page` | yes | External reference code of the page: letters, digits, `-`, `_`. Deploying the same code again replaces the page's layout. |
| `name` | yes | Page name. Text value (see [Text values](#text-values)). |
| `friendlyUrl` | content pages | URL path starting with `/`. Text value, so it can differ per language. |
| `displays` | display page templates | ERC of the object or CMS content structure the template displays. Editables show the displayed item's fields with `{"field": ...}` (see [Mapped values](#mapped-values)). Items open at `/web/<site>/<separator>/<space friendly URL>/<item URL title>` for CMS content and `/web/<site>/<separator>/<entry URL title>` for objects (site- or company-scoped); the separator is each definition's own `friendlyURLSeparator` (e.g. `c_acmenews` for a custom structure or object `AcmeNews`, `cmsbasicwebcontent` for Basic Web Content), and the script prints the resulting pattern after deploying. Visitors need view permission on the item (Guest has none on CMS items by default), otherwise the URL returns 404. |
| `default` | no | Display page templates: `true` makes this template the default for its content type, used whenever an item of that type is opened. Default `false`. |
| `masterPage` | no | Code of the master page to use (content pages and display page templates). It must already be deployed; the script refuses the page otherwise. Without it, the page uses Liferay's blank master. |
| `styleBook` | no | Key of a Style Book deployed to the same site (the folder name in `liferay/stylebooks/`). |
| `parentPage` | no | Code of an existing parent content page. |
| `hiddenFromNavigation` | no | `true` keeps the page out of navigation menus. Default `false`. |
| `imageSpace` | no | ERC of the Space that stores this page's images (see [Images](#images)). Needed when an image uses `file` or `document` without its own `space`. |
| `elements` | yes | The page's elements, top to bottom. |

## Elements

Every element needs an `id` (letters, digits, `-`, `_`), unique within the file. Elements are one of the kinds below; the kind is decided by the `fragment`, `widget`, `clientExtension`, `dataSet` or `menu` property, or else by `type`.

### Container (`"type": "Container"`)

The main structuring block: a section with spacing, background and width.

| Property | Description |
| --- | --- |
| `tag` | HTML tag: `Div` (default), `Section`, `Article`, `Aside`, `Header`, `Footer`, `Nav`. |
| `width` | `Fluid` (default, full width) or `Fixed` (centered container). |
| `layout` | Flex options: `contentDisplay` (`Block`, `FlexColumn`, `FlexRow`), `align` (`Baseline`, `Center`, `End`, `None`, `Start`, `Stretch`), `justify` (`Center`, `End`, `None`, `SpaceAround`, `SpaceBetween`, `Start`), `flexWrap` (`NoWrap`, `Wrap`, `WrapReverse`). |
| `backgroundImage` | An [image](#images) (without `alt`). |
| `style`, `cssClasses` | See [Styles](#styles). |
| `elements` | Child elements. |

### Grid (`"type": "Grid"`)

Columns. Each module is one column.

| Property | Description |
| --- | --- |
| `modules` | List of columns: `{"id": ..., "size": ..., "elements": [...]}`. Without `size`, columns share the row equally. `size` sets a column's width on Liferay's 12-column grid (`4` = a third), per viewport if needed (`{"Desktop": 4, "PortraitMobile": 12}`). `id` is optional. |
| `columnsPerRow` | Columns per row, a number or per viewport: `{"Desktop": 3, "Tablet": 2, "PortraitMobile": 1}`. |
| `gutters` | Space between columns. Default `true`. |
| `cssClasses` | Extra CSS classes. |

### Fragment (`"fragment": "<key>"`)

A built-in fragment from [BUILTIN_CATALOG.md](BUILTIN_CATALOG.md) or a custom fragment from the workspace (`liferay/fragments/<set>/<key>/`). A custom fragment's key is always its folder name; Liferay ignores a `fragmentEntryKey` in `fragment.json`. Custom fragments must be deployed before the page. The page starts with a copy of the fragment's current code, and Liferay updates that copy on every page whenever the fragment is imported again (fragment propagation is switched on in every LDA workspace). A changed fragment therefore never needs its pages redeployed: import the fragment, and every page shows the new version.

| Property | Description |
| --- | --- |
| `editables` | `{"<editable id>": value}`. Value formats per editable type are below. |
| `config` | `{"<configuration field>": value}`. Select values must be one of the field's options. Checkbox values are `true`/`false`; text fields can be [Text values](#text-values). URL fields take `{"page": "<page ERC>"}` for a page of this site, or an external URL (see [Links](#links)). |
| `dropZones` | For fragments with drop zones (tabs, accordion, dropdown, custom fragments with `<lfr-drop-zone>`): `{"<drop zone id>": [elements]}`. Tabs use `"1"`, `"2"`, ... per tab. |
| `style`, `cssClasses` | See [Styles](#styles). |

Editable values by type (the type of every editable is listed in the catalog, or read from the custom fragment's HTML):

| Type | Value |
| --- | --- |
| `text`, `rich-text`, `html` | A [text value](#text-values). Rich text and HTML take markup (`"<p>...</p>"`). Or a [mapped value](#mapped-values). |
| `link` | `{"text": <text value>, <target>, "target": "Self" or "Blank"}`, where `<target>` is `"page"`, `"content"` or `"href"` (see [Links](#links)). |
| `image` | An [image](#images): `{"file": ...}`, `{"document": ...}` or an external URL, each with an optional `"alt": <text value>`. |

`action` and `date-time` editables are not supported.

### Widget (`"widget": "<name>"`)

A built-in widget from the catalog, e.g. `com_liferay_site_navigation_language_web_portlet_SiteNavigationLanguagePortlet`. Widgets marked *needs setup* in the catalog render nothing until configured in the page editor. `style` and `cssClasses` apply.

`config` sets the widget's portlet preferences (`{"<preference>": "<string value>"}`, multi values comma separated; numbers and booleans are sent as strings). The verified keys for each widget are in the *Config keys* column of [BUILTIN_CATALOG.md](BUILTIN_CATALOG.md); the script warns on any other key, because Liferay stores a misspelled key without an error and it has no effect. Liferay applies `config` only to a new widget instance (a redeploy with the same instance id leaves the widget with empty preferences), so the script gives a configured widget a new instance id on every deploy, and after deploying reads every configured widget back and fails if its configuration was not stored. Value formats: Search Bar `searchScope` is `everything` or `this-site`, and `destination` must be the friendly URL of an existing page (otherwise guests see no search bar); Type Facet `assetTypes` takes class names; Category Facet `groupVocabularyExternalReferenceCodes` takes `<Space ERC>&&<vocabulary ERC>` (vocabularies live in Spaces; the taxonomy script prints the value; `vocabularyIds` is ignored); Blueprint Options `sxpBlueprintExternalReferenceCode` takes the ERC of an existing Search Blueprint.

### Client extension widget (`"clientExtension": "<id>"`)

A custom element client extension from `liferay/client-extensions/<project>/client-extension.yaml`, by its id (the top-level key of the extension in that file). It must be deployed before the page. `style` and `cssClasses` apply.

### Data Set (`"dataSet": "<ERC>"`)

An interactive table, list or card view (with filters, sorting, search and actions) defined by a data set file and deployed by the data-set-creation skill, by its ERC. It must be deployed before the page; the script refuses the page otherwise. `style` and `cssClasses` apply. Use it for back-office style lists users search and filter (tickets, orders, applications); use a Collection Display for designed lists of content.

### Menu Display (`"menu": "<ERC>"`)

A site navigation menu, by the ERC of the menu built by the administration-agent's navigation menu file. `displayStyle`: `horizontal` (default; submenus as dropdowns) or `stacked`; `sublevels`: `-1` (default, all levels) or `0`-`20`. Liferay resolves the menu when the page renders, so a master page can name a menu that is deployed later (the script warns). `style` and `cssClasses` apply. Put the site's main navigation on the master page.

### Collection Display (`"type": "CollectionDisplay"`)

Repeats elements for every item of a CMS content structure or every entry of an object. Use it for any list (news, offers, partners) instead of repeating fragments by hand.

| Property | Description |
| --- | --- |
| `collection` | `{"object": "<ERC>"}`: a CMS content structure (shows its items from every Space connected to the site), a custom object, or a system object (e.g. `L_USER`). |
| `item` | The elements repeated per entry. Inside them, editables can use `{"field": "<field name>"}`. |
| `listStyle` | `Grid` (default), `FlexColumn` or `FlexRow`. |
| `columns` | Columns of the grid, a number or per viewport. |
| `gutters` | Default `true`. |
| `maxItems` | Maximum number of entries. Default 20. |
| `pagination` | `None` (default), `Numeric` or `Simple`; `itemsPerPage` sets the page size. |
| `emptyMessage` | Text value shown when there are no entries. |

Visitors only see entries they have permission to view; for public pages, Guest needs view permission on the entries. CMS content items do not grant it by default, and their Space must be connected to the site.

### Drop Zone (`"type": "DropZone"`)

Master pages only, exactly one: marks where content pages place their elements. Everything before it and after it (header, footer) appears on every page that uses the master page.

## Text values

Every text (names, friendly URLs, editables, messages) is either a plain string, stored in the site's default language, or a map of translations: `{"en-US": "Welcome", "de-DE": "Willkommen"}`. A map must include the site's default language; languages without a translation fall back to it.

Exception: for a site that inherits its languages from the instance (often the Guest site), the API can report a default language that is not the real one, so a map must cover every site language, and a plain string is stored in all of them.

## Mapped values

Text, rich text and HTML editables can show a field of a CMS content item or object entry instead of fixed text:

- Inside a Collection Display `item`: `{"field": "partnerName"}` shows the field of the current entry.
- On a display page template (outside a Collection Display): `{"field": "headline"}` shows the field of the item the page displays, from the content type named in `displays`.
- Anywhere: `{"object": "<ERC>", "space": "<Space ERC>", "entry": "<item ERC>", "field": "headline"}` shows the field of one CMS content item. For a custom object entry, leave out `space`. System objects such as users cannot be mapped this way.

Field names are the structure's or object's field names and are case-sensitive. Translated fields follow the page language.

## Links

Everything inside this Liferay is linked by reference, never by URL. A reference keeps working when a page's friendly URL changes, an item is renamed, or the demo moves to another host. The script rejects URLs that point into Liferay (paths starting with `/`, or the Liferay host).

| Target | Value |
| --- | --- |
| A content page of this site | `"page": "<page ERC>"`. Pages can link to each other in any order: until the linked page is deployed, the link points to `#` (the script warns). |
| A CMS content item or object entry (opens its display page) | `"content": {"object": "<ERC>", "space": "<Space ERC>", "entry": "<item ERC>"}` (leave out `space` for an object entry). Inside a Collection Display `item`, or on a display page template, `"content": "current"` links to the current entry. A display page template for the structure or object must exist on the site, otherwise the link is empty. |
| Anything outside Liferay | `"href": "https://..."`, `"mailto:..."`, `"tel:..."` or `"#anchor"` (a section of the same page). |

## Images

Images are documents in a Space, referenced by ERC, never by URL.

- `{"file": "images/hero.jpg"}`: a local image file, relative to the layout file's folder (normally `liferay/specs/pages/images/`). Before sending the page, the script saves it as document `page-image-<path>` in the page's `imageSpace` (or the image's own `"space"`), uploads it again only when the file changed, and lets guests see it. Pages that use the same file share one document.
- `{"document": "<document ERC>", "space": "<Space ERC>"}`: an existing document of a Space. The script lets guests see it too.
- `"https://..."` or `{"url": "https://..."}`: only for images hosted outside Liferay.

Look at every image before you use it (see the generate-images skill).

## Styles

`style` sets design properties for Desktop: `{"paddingTop": "6", "backgroundColor": "brandColor1"}`. For other viewports, nest per viewport: `{"Desktop": {...}, "Tablet": {...}, "LandscapeMobile": {...}, "PortraitMobile": {...}}`.

Properties: `backgroundColor`, `borderColor`, `borderRadius`, `borderWidth`, `fontFamily`, `fontSize`, `fontWeight`, `height`, `hidden`, `marginTop`, `marginBottom`, `marginLeft`, `marginRight`, `maxHeight`, `maxWidth`, `minHeight`, `minWidth`, `opacity`, `overflow`, `paddingTop`, `paddingBottom`, `paddingLeft`, `paddingRight`, `shadow`, `textAlign`, `textColor`, `width`.

Use Style Book tokens so pages follow the site design:
- Margins and paddings are always Style Book spacer steps `"0"` to `"10"` (`"6"` becomes `var(--spacer-6)`); the script rejects any other value. The Style Book's spacer tokens (`spacer0` ... `spacer10`) set the actual sizes, so to change the spacing of the whole site, change the Style Book, never the pages.
- Colors are token names (`brandColor1` becomes `var(--brand-color-1)`); hex values (`#FF0000`) also work.

`cssClasses` adds CSS classes: `["my-class"]`.
