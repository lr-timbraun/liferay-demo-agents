# Layout File Reference

A layout file describes exactly one page: a content page, a master page, or a display page template. Every one is deployed into the site named in the file, never into a design library (see the page-creation skill). `scripts/page_assembly_api.py` turns it into a Page Management API request, deploys it, and reads it back to verify it. Every rule Liferay imposes on that request (both page specifications, element positions and parents, experience codes, publication status, fragment code copies) is handled by the script; the layout file holds only design decisions.

Layout files live in `liferay/specs/pages/<page>.layout.json`. Working examples: `templates/content-page.layout.json`, `templates/master-page.layout.json` and `templates/display-page-template.layout.json`.

## Page

| Property | Required | Description |
| --- | --- | --- |
| `type` | no | `ContentPage` (default), `MasterPage`, `DisplayPageTemplate` or `UtilityPage` (see [Utility pages](#utility-pages)). |
| `utilityType` | utility pages | `Login`, `CreateAccount`, `ForgotPassword`, `Error`, `ErrorCode404`, `ErrorCode500`, `ErrorCode503`, `CookiePolicy` or `TermsOfUse`. |
| `site` | yes | External reference code of the site (e.g. `ACME_SITE`). |
| `page` | yes | External reference code of the page: letters, digits, `-`, `_`. Deploying the same code again replaces the page's layout. | <!-- skill-rule page-creation.page-erc-format -->
| `name` | yes | Page name. Text value (see [Text values](#text-values)). Content and utility pages: at most 255 characters in every language. | <!-- skill-rule page-creation.page-name-rules -->
| `friendlyUrl` | content pages (optional on utility pages) | URL path starting with `/`. Text value, so it can differ per language. Liferay's rules apply (see [Friendly URL rules](#friendly-url-rules)). | <!-- skill-rule page-creation.friendly-url-slash -->
| `displays` | display page templates | ERC of the object or CMS content structure the template displays, or `L_COMMERCE_PRODUCT` for commerce products (see [Product display page templates](#product-display-page-templates)). Editables show the displayed item's fields with `{"field": ...}` (see [Mapped values](#mapped-values)). Items open at `/web/<site>/<separator>/<space friendly URL>/<item URL title>` for CMS content and `/web/<site>/<separator>/<entry URL title>` for objects (site- or company-scoped); the separator is each definition's own `friendlyURLSeparator` (e.g. `c_acmenews` for a custom structure or object `AcmeNews`, `cmsbasicwebcontent` for Basic Web Content), and the script prints the resulting pattern after deploying. Visitors need view permission on the item (Guest has none on CMS items by default), otherwise the URL returns 404. | <!-- skill-rule page-creation.display-page-view-permission -->
| `default` | no | Utility pages: `true` makes this page the site's page of its `utilityType` (its sign-in page, its 404 page). Display page templates: `true` makes this template the default for its content type, used whenever an item of that type is opened. Master pages: `true` makes it the site's default master, which new pages created in the page editor start with. Default `false`. |
| `masterPage` | content pages, display page templates and utility pages | Code of the site's master page. It must already be deployed; the script refuses the page otherwise. The script also refuses a page without it: Liferay's blank master has none of the site's header, footer, global CSS and JS. | <!-- skill-rule page-creation.master-page-required -->
| `styleBook` | no | Key of a Style Book in a design library connected to the site (the folder name in `liferay/stylebooks/`; on a Liferay without design libraries, the 2026.Q1 LTS, in the site itself). A changed Style Book reaches the page without a redeploy. On a master page it is the site's default: pages using the master page without a `styleBook` of their own use it. |
| `globalCSS` | no | Master pages only: global CSS client extensions every page using this master loads, `["acme-global-css"]`, by id (see [Global CSS and JS](#global-css-and-js)). |
| `globalJS` | no | Master pages only: global JS client extensions every page using this master loads, `["acme-global-js"]`, or `{"id": ..., "scriptLocation": ..., "loadType": ...}` per script (see [Global CSS and JS](#global-css-and-js)). |
| `themeHeader`, `themeFooter` | no | Master pages only: `true` keeps the Classic theme's own header (site name, sign-in, user menu, page navigation) or footer ("Powered by Liferay") around every page that uses this master. Default `false`: the master page's header and footer fragments replace them, so the header fragment carries sign-in and sign-out (create-fragment skill). Content pages and display page templates using the master inherit the setting. Signed-in editors keep the control menu and the page editor. |
| `parentPage` | no | Code of an existing parent content page. |
| `hiddenFromNavigation` | no | `true` keeps the page out of navigation menus. Default `false`. |
| `priority` | no | Content pages: position among the pages with the same parent, from `0` (first). A top-level page with `0` is the site's home page. Without it, a redeploy keeps the page's current position, and a new page is added at the end. |
| `permissions` | no | `{"<role name>": ["VIEW", ...]}`: each listed role gets exactly these actions on the page, `[]` removes all; roles not listed keep their grants on this page. E.g. a members-only page: `{"Guest": [], "Site Member": ["VIEW"]}`. Role names must match existing roles exactly. The script reads the permissions back, and a redeploy keeps them. See [Restricting a page](#restricting-a-page). |
| `checkAs` | no | Who must and must not see the page (content pages), checked after the deploy: `[{"user": "<email>", "sees": true}, {"user": "guest", "sees": false}]`. A user is a demo user from `liferay/users/*/users.json` (the script reads the password there); `guest` is a visitor who is not signed in. The deploy fails when someone sees a page they must not see, or cannot open one they must. A user is checked through the site pages API; a guest opens the page URL, and a sign-in redirect or 404 counts as not seeing it. When Liferay answers a check with a server error (5xx), the deploy fails with "cannot check as", Liferay's status and detail: that is a Liferay error, not a permission problem, so do not change permissions for it. |
| `documentSpace` | no | ERC of the Space that stores this page's images and files (see [Images](#images)). Needed when an image or download uses `file` or `document` without its own `space`. |
| `elements` | yes | The page's elements, top to bottom. |

### Friendly URL rules

Liferay refuses these friendly URLs, and the page API answers each with a bare HTTP 500, so `--check` refuses them first and names the rule (`LayoutImpl`, `LayoutLocalServiceHelper`, `layout.friendly.url.keywords`): <!-- skill-rule page-creation.friendly-url-rules -->

- Characters other than letters, digits and `- . _ + * %` (no spaces, no `&`, `?`, `#`); letters of other alphabets are fine, Liferay stores them percent-encoded. Liferay stores uppercase letters in lowercase, so write lowercase.
- A trailing `/`, `//`, fewer than 2 or more than 255 characters (counted percent-encoded).
- A first segment that is one of Liferay's reserved words: `/a`, `/c`, `/o`, `/combo`, `/delegate`, `/dtd`, `/elqNow`, `/facebook`, `/google_gadget`, `/group`, `/html`, `/image`, `/language`, `/lucene`, `/netvibes`, `/osgi`, `/page`, `/pbhs`, `/private`, `/public`, `/rest`, `/tunnel-web`, `/user`, `/wap`, `/web`, `/xmlrpc`, or any URL that starts with `/api`, `/widget`, `/webdav`, `/sitemap`, `/sharepoint`, `/_vti_`, `/robots.txt` or `/llms.txt`. `/pages` and `/web-shop` are fine: only the word itself and the paths below it are reserved, except for the prefixes.
- A one-letter first segment (`/w`, `/b/news`): Liferay keeps them for its URL separators.
- `/-/` anywhere or a trailing `/-`, which address widgets.
- Only digits (`/2027`): Liferay reads a numeric URL as a page ID. `/2027-report` is fine.

## Restricting a page

A page is restricted on purpose, so its grants belong on the page. List every role whose access changes: `Guest` and `Site Member` with `[]`, and each role that may see the page with `["VIEW"]`, e.g. `{"Guest": [], "Site Member": [], "Acme Insider": ["VIEW"]}`. The insider role is a site role from a role file that needs no page permissions of its own; users who hold it on the site see the page. Add `checkAs` with one user who must see the page and one who must not, and `guest`. <!-- skill-rule page-creation.restricted-page-grants -->

The page's `permissions` change only grants on this page. A role can also see or edit **every** page of the site through its own permissions, and these the page cannot change: <!-- skill-rule page-creation.roles-see-every-page -->

- **Site roles with page permissions in their role file** (`com.liferay.portal.kernel.model.Layout` with `own` scope, e.g. `VIEW` and `UPDATE` for a page editor): users who hold such a role on the site see every page, restricted ones too. Change them in the role file (user-permission-management skill), or keep the role and expect its users to see the page (`"sees": true` in `checkAs`).
- **Regular roles with `company` or `site:<ERC>` scope on pages**, from a role file, likewise.
- **Liferay's own roles**, such as the Design Library roles, which hold `UPDATE` on pages at company scope.

Liferay lists these roles in the page's permissions with their actions, although no grant on the page exists. The script leaves them out when it writes the page's grants, so a later change of the role file still takes effect, and prints the roles that see every page when guests cannot see this one. When the layout file lists such a role with fewer actions than it holds, the read-back fails and names the role and its scope: change the role file or list the role with the actions it holds. Liferay keeps a role that loses all its actions on the page with an empty list; such a row grants nothing and the script ignores it.

## Utility pages

A utility page is a page Liferay shows in a special situation: the sign-in page (`Login`), account creation and password reset, error pages (`Error` for any error, `ErrorCode404`, `ErrorCode500`, `ErrorCode503`), and the cookie policy and terms of use. Build it like a content page, with `masterPage`, `styleBook` and `elements`, and set `utilityType` and `"default": true` to make it the site's page of that type:

```json
{
  "type": "UtilityPage", "utilityType": "Login", "default": true,
  "site": "ACME_SITE", "page": "acme-sign-in", "name": "Sign In", "friendlyUrl": "/sign-in",
  "masterPage": "acme-master", "styleBook": "acme-style",
  "elements": [
    {"id": "title", "fragment": "BASIC_COMPONENT-heading", "editables": {"element-text": "Welcome back"}},
    {"id": "login", "widget": "com_liferay_login_web_portlet_LoginPortlet", "decoration": "barebone"}
  ]
}
```

A sign-in page needs the Sign In widget (`com_liferay_login_web_portlet_LoginPortlet`). Every sign-in that starts on a page of the site (the header's sign-in link) opens the site's default sign-in page; `/c/portal/login` without a page of the site opens the default site's. A guest who opens a restricted page of a private site gets the 404 page, not the sign-in page (verified on 2026.Q4.3). `name` is one plain string and is also the browser title. Without `friendlyUrl`, Liferay derives the URL from the name. The script creates or updates the page by its code, also one first created in the page editor, marks it default and reads it back. `permissions` and `checkAs` do not apply.

## Global CSS and JS

Global CSS and JS apply to the whole site. `globalCSS` and `globalJS` attach global CSS and JS client extensions from `liferay/client-extensions/` to the site's master page, by id (the top-level key in the project's `client-extension.yaml`). The global-css-creation and global-js-creation skills build and deploy them; deploy them before the master page.

- **Master pages only.** Liferay's public API cannot attach them to the site itself, so the site's master page carries them: Liferay loads them on every page and display page template that uses it. The script refuses the keys on content pages and display page templates. <!-- skill-rule page-creation.global-css-js-master-only -->
- **Every page of the site uses that master.** Each content page and display page template must name it in `masterPage` (the script refuses a page without one). Give the master `"default": true` so pages created in the page editor start with it too.
- **The layout file is the complete list.** Each deploy replaces the master's attached extensions with these lists, so an extension attached in the page editor and missing here is removed.
- **`globalJS` options** (`{"id": "acme-global-js", "scriptLocation": "bottom"}`):
  - `scriptLocation`: `head` or `bottom` of the page. Default: the extension's own `scriptLocation`, else `head`.
  - `loadType`: `default`, `async` or `defer`. Default `default`. A script that waits for `DOMContentLoaded`, like the global-js-creation template, works with all three.

```json
"globalCSS": ["acme-global-css"],
"globalJS": [{"id": "acme-global-js", "scriptLocation": "bottom"}]
```

The script checks that each id is a project of the right type in `liferay/client-extensions/`, sends it as `LXC:<id>` (the name Liferay gives an extension deployed from the workspace), and reads the attached extensions back after deploying. Liferay accepts a binding to an extension that isn't deployed and then renders nothing, so deploy each extension with its skill's script first.

## Elements

Every element needs an `id` (letters, digits, `-`, `_`), unique within the file. Elements are one of the kinds below; the kind is decided by the `fragment`, `widget`, `clientExtension`, `dataSet` or `menu` property, or else by `type`.

### Container (`"type": "Container"`)

The main structuring block: a section with spacing, background and width.

| Property | Description |
| --- | --- |
| `tag` | HTML tag: `Div` (default), `Section`, `Article`, `Aside`, `Header`, `Footer`, `Nav`. |
| `width` | `Fluid` (default, full width) or `Fixed` (centered container). |
| `layout` | Flex options: `contentDisplay` (`Block`, `FlexColumn`, `FlexRow`), `align` (`Baseline`, `Center`, `End`, `None`, `Start`, `Stretch`), `justify` (`Center`, `End`, `None`, `SpaceAround`, `SpaceBetween`, `Start`), `flexWrap` (`NoWrap`, `Wrap`, `WrapReverse`). |
| `backgroundImage` | An [image](#images) (without `alt`), also a mapped image field. |
| `link` | Makes the whole container a link (a clickable card or teaser): `{<target>, "target": "Self" or "Blank"}` with the targets of [Links](#links). |
| `style`, `cssClasses` | See [Styles](#styles). |
| `elements` | Child elements. |

### Grid (`"type": "Grid"`)

Columns. Each module is one column.

| Property | Description |
| --- | --- |
| `modules` | List of columns: `{"id": ..., "size": ..., "elements": [...]}`. Without `size`, columns share the row equally: the script gives each one 12 divided by `columnsPerRow` (or by the number of modules without it) for every viewport `columnsPerRow` names, the last columns of a row one more when 12 doesn't divide (5 per row: 2, 2, 2, 3, 3, so cards in that row differ in width and height); for equal columns use 1, 2, 3, 4 or 6 per row. Liferay itself would make each one full width. `size` sets a column's width on Liferay's 12-column grid (`4` = a third), per viewport if needed (`{"Desktop": 4, "PortraitMobile": 12}`). `id` is optional. |
| `columnsPerRow` | Columns per row, a number or per viewport: `{"Desktop": 3, "Tablet": 2, "PortraitMobile": 1}`. |
| `gutters` | Space between columns. Default `true`. |
| `cssClasses` | Extra CSS classes. |

### Fragment (`"fragment": "<key>"`)

A built-in fragment from [BUILTIN_CATALOG.md](BUILTIN_CATALOG.md) or a custom fragment from the workspace (`liferay/fragments/<set>/<key>/`). A custom fragment's key is always its folder name; Liferay ignores a `fragmentEntryKey` in `fragment.json`. Custom fragments must be deployed before the page, into a design library connected to the page's site (the script finds them there by key; on a Liferay without design libraries, the 2026.Q1 LTS, in the Global site). The page starts with a copy of the fragment's current code, and Liferay updates that copy on every page whenever the fragment is imported again (fragment propagation is switched on in every LDA workspace). A changed fragment therefore never needs its pages redeployed: import the fragment, and every page shows the new version.

A master page's header and footer are custom fragments (create-fragment skill, "The Site Header"). The script refuses Liferay's navigation bar and footer fragments (`NAVIGATION_BARS-*`, `FOOTERS-*`): their links are static, so signed-in users would still see "Sign In" and no sign-out.

| Property | Description |
| --- | --- |
| `editables` | `{"<editable id>": value}`. Value formats per editable type are below. |
| `config` | `{"<configuration field>": value}`. Select values must be one of the field's options. Checkbox values are `true`/`false`; text fields can be [Text values](#text-values). URL fields take `{"page": "<page ERC>"}` for a page of this site, or an external URL (see [Links](#links)). Navigation menu fields (`navigationMenuSelector`, e.g. in a custom header) take `{"menu": "<navigation menu ERC>"}`; the menu may be deployed after the page (the script warns). |
| `dropZones` | For fragments with drop zones (tabs, accordion, dropdown, custom fragments with `<lfr-drop-zone>`): `{"<drop zone id>": [elements]}`. Tabs use `"1"`, `"2"`, ... per tab. |
| `style`, `cssClasses` | See [Styles](#styles). |

Editable values by type (the type of every editable is listed in the catalog, or read from the custom fragment's HTML):

| Type | Value |
| --- | --- |
| `text`, `rich-text`, `html` | A [text value](#text-values). Rich text and HTML take markup (`"<p>...</p>"`). Or a [mapped value](#mapped-values). |
| `link` | `{"text": <text value>, <target>, "target": "Self" or "Blank"}`, with one target from [Links](#links). The text replaces everything inside the fragment's link, icons included; leave `text` out to keep the fragment's own link content and set only the target. |
| `image` | An [image](#images): `{"file": ...}`, `{"document": ...}`, an image field `{"field": ...}` or an external URL, each with an optional `"alt": <text value>`. |
| `date-time` | A date field, formatted: `{"field": "publishedOn", "format": "dd.MM.yyyy"}` (plus `object`, `space`, `entry` outside a Collection Display `item` or display page template, as in [Mapped values](#mapped-values)). `format` is a Java date pattern (`d. MMMM yyyy`, `MMM d, yyyy`), per language if needed; default `dd.MM.yyyy`. |

`action` editables are not supported. <!-- skill-rule page-creation.no-action-editables -->

### Widget (`"widget": "<name>"`)

A built-in widget from the catalog, e.g. `com_liferay_site_navigation_language_web_portlet_SiteNavigationLanguagePortlet`. Widgets marked *needs setup* in the catalog render nothing until configured in the page editor. `style` and `cssClasses` apply. <!-- skill-rule page-creation.no-needs-setup-widgets -->

`config` sets the widget's portlet preferences (`{"<preference>": "<string value>"}`, multi values comma separated; numbers and booleans are sent as strings). The verified keys for each widget are in the *Config keys* column of [BUILTIN_CATALOG.md](BUILTIN_CATALOG.md); the script warns on any other key, because Liferay stores a misspelled key without an error and it has no effect. Liferay applies `config` only to a new widget instance (a redeploy with the same instance id leaves the widget with empty preferences), so the script gives a configured widget a new instance id on every deploy, and after deploying reads every configured widget back and fails if its configuration was not stored. Value formats: Search Bar `searchScope` is `everything` or `this-site`, and `destination` is `{"page": "<page ERC>"}` (the script writes that page's current friendly URL, because the widget only stores a URL; redeploy this page if the search page's URL changes); Type Facet `assetTypes` takes class names; Category Facet `groupVocabularyExternalReferenceCodes` takes `L_CMS&&<vocabulary ERC>` (vocabularies live in the CMS group, `L_CMS`; the taxonomy script prints the value; for commerce product categories, which live in the Global site, `L_GLOBAL&&<vocabulary ERC>`; `vocabularyIds` is ignored; the facet shows each visitor only the categories they may view, and the taxonomy script makes a `public` vocabulary visible to guests); Blueprint Options `sxpBlueprintExternalReferenceCode` takes the ERC of an existing Search Blueprint.

`decoration` sets the widget's frame: `barebone` (no title or border, the usual choice inside designed pages), `borderless` or `decorate`. Widgets marked *one per page* in the catalog (Sign In, Language Selector, the commerce cart and checkout widgets, ...) are not instanceable: Liferay shows each of them once per page, so the script refuses a second one; their `decoration` and `config` work like any other widget's, wherever they are placed. Config values may also be `{"page": "<page ERC>"}` wherever a widget preference takes a page's friendly URL. The Sign-In widget has no setting for where users go after signing in; Liferay returns them to the page they came from.

### Object widget (`"objectWidget": "<object ERC>"`)

Liferay's own widget of a custom object: a table of its entries with search, an add button and actions. The object's definition must show the widget in the page builder (`portlet: true`); the script refuses the element otherwise. Its widget name is resolved from the live definition (it differs per environment). `decoration`, `style` and `cssClasses` apply, as for widgets. <!-- skill-rule page-creation.object-widget-enabled -->

Use it only when the spec asks for Liferay's object widget by name: its look is not demo quality. A list or table of entries is a Data Set or a Collection Display, an entry form a Form Container (see their sections), anything else a custom element; `--check` prints a notice for every object widget. <!-- skill-rule page-creation.object-widget-on-request -->

### Client extension widget (`"clientExtension": "<id>"`)

A custom element client extension from `liferay/client-extensions/<project>/client-extension.yaml`, by its id (the top-level key of the extension in that file). It must be deployed before the page. `properties` sets this instance's properties (`{"apiBase": "/o/c/tickets", "theme": "dark"}`): Liferay merges them over the extension's default properties and passes them to the element as attributes (verified in the browser on 2026.Q4.2: the same element on two pages shows each page's values), so one extension can serve several pages with different settings. `decoration`, `style` and `cssClasses` apply.

### Data Set (`"dataSet": "<ERC>"`)

An interactive table, list or card view (with filters, sorting, search and actions) defined by a data set file and deployed by the data-set-creation skill, by its ERC. It must be deployed before the page; the script refuses the page otherwise. `style` and `cssClasses` apply. Use it for back-office style lists users search and filter (tickets, orders, applications); use a Collection Display for designed lists of content. <!-- skill-rule page-creation.data-set-for-interactive-lists -->

### Menu Display (`"menu": "<ERC>"`)

A site navigation menu, by the ERC of the menu built by the administration-agent's navigation menu file. `displayStyle`: `horizontal` (default; submenus as dropdowns) or `stacked`; `sublevels`: `-1` (default, all levels) or `0`-`20`. Liferay resolves the menu when the page renders, so a master page can name a menu that is deployed later (the script warns). `style` and `cssClasses` apply. Put the site's main navigation on the master page.

### Collection Display (`"type": "CollectionDisplay"`)

Repeats elements for every item of a saved Collection (CMS content or object entries) or every entry of an object. Use it for any list (news, offers, partners) instead of repeating fragments by hand.

<!-- skill-rule page-creation.cms-lists-via-collection --> **CMS content is always listed through a Collection.** `{"object": "<structure ERC>"}` is refused: Liferay shows a structure's items that way only to administrators. It lists them from every Space connected to the site and drops the view permission a guest or user holds in one Space as soon as another connected Space (always the site's design library, on releases that have design libraries) grants none, so guests and most personas see an empty list (verified on 2026.Q4.3). A Collection of the structure (collection-creation skill: the structure, its Spaces, filters and sort order) checks each item and shows guests what they may view.

| Property | Description |
| --- | --- |
| `collection` | Either `{"collection": "<Collection ERC>"}`: a Collection deployed by the collection-creation skill, with its own filters, sort order, Spaces or hand-picked items (add `"space": "<Space ERC>"` when the Collection lives in a Space), the only form for CMS content; or `{"object": "<ERC>"}`: a custom object or a system object (e.g. `L_USER`). The Collection must be deployed before the page; the script refuses the page otherwise. |
| `item` | The elements repeated per entry. Inside them, editables can use `{"field": "<field name>"}`, images `{"field": "<image field>"}`, links `"content": "current"`. |
| `filter` | Only with `{"object": ...}`: which entries to show: `{"fields": {"<field>": value}, "tags": ["<tag>", ...]}`. `fields` takes boolean fields (`true`/`false`) and picklist fields (a picklist key). Categories cannot filter a Collection Display: Liferay stores such a filter for CMS taxonomy but ignores it, so the script refuses `categories`; a Collection with a `categories` rule filters them. Over an object, entries are always sorted newest first. A list that needs another order, other filters (categories, dates, numbers, text) or hand-picked items shows a Collection instead. A Collection brings its own filters: `filter` next to `{"collection": ...}` is refused; put the rules into the collection file. | <!-- skill-rule page-creation.collection-display-limits --> <!-- skill-rule page-creation.collection-filters-in-collection -->
| `listStyle` | `Grid` (default), `FlexColumn` or `FlexRow`. |
| `columns` | Columns of the grid, a number or per viewport. |
| `gutters` | Default `true`. |
| `maxItems` | Maximum number of entries. Default 20. |
| `pagination` | `None` (default), `Numeric` or `Simple`; `itemsPerPage` sets the page size. |
| `emptyMessage` | Text value shown when there are no entries, in the page's language; without it, Liferay shows "No Results Found". The script checks after the deploy that Liferay kept it. |

Visitors only see entries they have permission to view; for public pages, Guest needs view permission on the entries. CMS content items do not grant it by default (`guestView` in the content file), and their Space must be connected to the site.

### Form Container (`"type": "FormContainer"`)

A form that creates an entry of a custom object when visitors submit it (a contact request, an application, a claim). Its elements are form fragments mapped to the object's fields, a submit button, and any other elements for the layout (headings, containers, grids).

```json
{
  "id": "request-form",
  "type": "FormContainer",
  "object": "ACME_REQUEST",
  "success": {"page": "acme-thanks", "message": "Thanks, we will get back to you."},
  "elements": [
    {"id": "title", "fragment": "INPUTS-text-input", "field": "title", "label": "What do you need?", "helpText": "One line is enough."},
    {"id": "priority", "fragment": "INPUTS-select-from-list", "field": "priority", "required": true},
    {"id": "send", "fragment": "INPUTS-submit-button", "editables": {"submit-button-text": "Send request"}}
  ]
}
```

| Property | Description |
| --- | --- |
| `object` | ERC of the custom object the form creates entries of. |
| `success` | What visitors see after a successful submit. Default: a notification on the same page. `{"message": text}`: the same page with this notification. `{"page": "<page ERC>", "message": text}`: another page of the site, `message` optional. `{"url": "https://..."}`: a page outside this Liferay. `{"embeddedMessage": text}`: the message replaces the form. |
| `elements` | The form's elements. Form fragments only work here, also inside containers and grids within the form. A FormContainer cannot contain another one. |
| `style`, `cssClasses` | As on a container. |

Form fragments are the built-ins in the *Form Fragments* table of [BUILTIN_CATALOG.md](BUILTIN_CATALOG.md) and custom fragments of type `input`. Each takes these keys besides `id`, `fragment`, `config` and `editables`:

| Key | Description |
| --- | --- |
| `field` | The object field the input fills. The field's type must be one the fragment accepts (catalog column *Object field types*): `INPUTS-text-input` or `INPUTS-textarea` for Text and LongText, `INPUTS-numeric-input` for numbers, `INPUTS-date-input`, `INPUTS-date-time-input`, `INPUTS-checkbox` for Boolean, `INPUTS-select-from-list` for a picklist or a relationship, `INPUTS-multiple-select-from-list` for a multiselect picklist, `INPUTS-rich-text-input`, `INPUTS-file-upload` for an attachment. The submit button and `INPUTS-captcha` fill no field. |
| `label` | Text value; default: the field's label. |
| `helpText` | Text value shown below the input. |
| `required` | `true` makes an optional field required in this form. Fields the object requires are always required. |

The script refuses a form fragment outside a FormContainer, a form without a submit button, a field the object doesn't have or Liferay sets itself, a fragment that cannot fill the field's type, a field with two inputs, and a form without an input for every field the object requires, because every submit would fail. It warns about an attachment field that takes files from Documents and Media (`fileSource` `documentsAndMedia`): visitors then pick an existing file instead of uploading one. <!-- skill-rule page-creation.form-required-inputs -->

Who sees the form: Liferay shows it only to users who may add entries of the object, and hides it from everyone else without a message. Demo users need a role with `ADD_OBJECT_ENTRY` on `object:<ERC>` (role file); guests need `"guestAdd": true` in the object payload, and then every signed-in user sees the form too, because signed-in users also hold the Guest role's permissions. A select for a relationship lists only the related entries the visitor may view. After deploying, the script prints who sees each form. <!-- skill-rule page-creation.form-add-permission -->

### Drop Zone (`"type": "DropZone"`)

Master pages only, exactly one: marks where content pages place their elements. Everything before it and after it (header, footer) appears on every page that uses the master page. <!-- skill-rule page-creation.one-drop-zone -->

## Text values

Every text (names, friendly URLs, editables, messages) is either a plain string, stored in the site's default language, or a map of translations: `{"en-US": "Welcome", "de-DE": "Willkommen"}`. A map must include the site's default language; languages without a translation fall back to it.

Exception: for a site that inherits its languages from the instance (often the Guest site), the API can report a default language that is not the real one, so a map must cover every site language, and a plain string is stored in all of them.

## Mapped values

Text, rich text and HTML editables can show a field of a CMS content item or object entry instead of fixed text:

- Inside a Collection Display `item`: `{"field": "partnerName"}` shows the field of the current entry.
- On a display page template (outside a Collection Display): `{"field": "headline"}` shows the field of the item the page displays, from the content type named in `displays`.
- Anywhere: `{"object": "<ERC>", "space": "<Space ERC>", "entry": "<item ERC>", "field": "headline"}` shows the field of one CMS content item. For a custom object entry, leave out `space`. System objects such as users cannot be mapped this way.

Field names are the structure's or object's field names and are case-sensitive. Translated fields follow the page language.

### Product display page templates

`"displays": "L_COMMERCE_PRODUCT"` makes a display page template for the commerce products of the site's channel. Products open at `/web/<site>/p/<product URL>`.
- **Fields** for `{"field": ...}`: `name`, `shortDescription`, `description` (HTML: map it to an HTML or rich text editable), `finalPrice` (the visitor's price, formatted with the currency), `sku`, `availabilityStatus`, `inventory`, `productTypeName`, `categories`, `displayDate`, `expirationDate`. The script refuses others. Liferay offers shipping and dimension fields too, but they show stale values, because Liferay reads them from a different place than orders do.
- **Images, price, options, Add to Cart and specifications** come from the product fragments (BUILTIN_CATALOG.md, Product Fragments): Liferay's commerce fragments that show the displayed product with the visitor's prices and account. Place each one like any built-in fragment, by its key; they have no editables and no `config`. The script refuses them on other pages, where they render nothing. Use `finalPrice` as a mapped field only for a plain price line; the Price fragment also shows list price and discount. <!-- skill-rule page-creation.product-fragments -->
- **Not the Product Details widget** (`com_liferay_commerce_product_content_web_internal_portlet_CPContentPortlet`): it repeats the product name as its own heading under the template's H1, and its tier price table fails the contrast check. The script refuses it on a product display page template.
- **`"default": true`** makes it the site's template for products. Navigation menus need it: Liferay links a product menu item only when the site has one. On 2026.Q4.3 it also takes over the product URLs from the channel's product page (catalog-management's `productDisplayPage`), so one default template is the product page for links and menus alike.

A product page with the gallery beside the name, price, availability and Add to Cart, and the specifications below:

```json
{
  "site": "ACME_SITE", "page": "acme-product", "type": "DisplayPageTemplate", "name": "Product",
  "displays": "L_COMMERCE_PRODUCT", "default": true, "masterPage": "acme-master",
  "elements": [{"id": "main", "type": "Container", "width": "Fixed", "elements": [
    {"id": "top", "type": "Grid", "modules": [
      {"elements": [{"id": "gallery", "fragment": "com.liferay.commerce.product.content.web.internal.fragment.renderer.ImageGalleryFragmentRenderer"}]},
      {"elements": [
        {"id": "title", "fragment": "BASIC_COMPONENT-heading", "editables": {"element-text": {"field": "name"}}, "config": {"headingLevel": "h1"}},
        {"id": "price", "fragment": "com.liferay.commerce.product.content.web.internal.fragment.renderer.PriceFragmentRenderer"},
        {"id": "availability", "fragment": "com.liferay.commerce.product.content.web.internal.fragment.renderer.AvailabilityFragmentRenderer"},
        {"id": "cart", "fragment": "com.liferay.commerce.product.content.web.internal.fragment.renderer.AddToCartFragmentRenderer"}
      ]}
    ]},
    {"id": "specifications", "fragment": "com.liferay.commerce.product.content.web.internal.fragment.renderer.ProductSpecificationFragmentRenderer"}
  ]}]
}
```

## Links

Everything inside this Liferay is linked by reference, never by URL. A reference keeps working when a page's friendly URL changes, an item is renamed, or the demo moves to another host. The script rejects URLs that point into Liferay (paths starting with `/`, or the Liferay host). <!-- skill-rule page-creation.link-by-reference -->

| Target | Value |
| --- | --- |
| A content page of this site | `"page": "<page ERC>"`. Pages can link to each other in any order: until the linked page is deployed, the link points to `#` (the script warns). |
| A content page of another site | `"page": "<page ERC>", "site": "<site ERC>"`, e.g. a group site linking to its division sites. The site must exist; the page may be deployed later, as above. The link follows a change of the page's friendly URL. Also for a Container's `link` and for URL configuration fields (`{"page": ..., "site": ...}`). |
| A CMS content item or object entry (opens its display page) | `"content": {"object": "<ERC>", "space": "<Space ERC>", "entry": "<item ERC>"}` (leave out `space` for an object entry). Inside a Collection Display `item`, or on a display page template, `"content": "current"` links to the current entry. A display page template for the structure or object must exist on the site, otherwise the link is empty. | <!-- skill-rule page-creation.content-link-needs-display-page -->
| A file to download | `"file": "files/brochure.pdf"` (uploaded like [image files](#images)) or `"document": "<document ERC>"`, with an optional `"space"` (default: the page's `documentSpace`). |
| The file of an image or file field (a download) | `"field": "<field>"` for the current entry, plus `object`, `space`, `entry` for one specific item. Works for any file type (PDF, Word, images), e.g. `"field": "file"` for the file of a CMS file type. Visitors need the right to download it: for a CMS file type, the content file's `guestView` grants it to guests. |
| The URL a text field holds (e.g. a partner's website) | `"urlField": "<field>"` for the current entry (inside a Collection Display `item` or on a display page template), plus `object`, `space`, `entry` for one specific item. The field must be a `text` field (CMS content) or a Text field (objects) holding a full external URL (`https://...`); the link opens that URL, not the item's display page. Liferay renders an empty field as an empty link. | <!-- skill-rule page-creation.url-field-text -->
| Anything outside Liferay | `"href": "https://..."`, `"mailto:..."`, `"tel:..."` or `"#anchor"` (a section of the same page). |

## Images

Images are documents in a Space, referenced by ERC, never by URL. <!-- skill-rule page-creation.images-by-reference -->

- `{"file": "images/hero.jpg"}`: a local image file, relative to the layout file's folder (normally `liferay/specs/pages/images/`). Before sending the page, the script saves it as document `page-file-<path>` (the path in lowercase, with every run of other characters than letters and digits replaced by `-`: `images/hero.jpg` becomes `page-file-images-hero-jpg`) in the page's `documentSpace` (or the image's own `"space"`), uploads it again only when the file changed, and lets guests see it. Pages that use the same file share one document. SVG files work too (a logo in a header fragment, for example).
- `{"document": "<document ERC>", "space": "<Space ERC>"}`: an existing document of a Space. The script lets guests see it too.
- `{"field": "heroImage"}`: the image field of the current entry (inside a Collection Display `item` or on a display page template); add `object`, `space` and `entry` for one specific item (see [Mapped values](#mapped-values)).
- `"https://..."` or `{"url": "https://..."}`: only for images hosted outside Liferay.

Alt text (`"alt"`) goes with one of these images. A fragment's default image cannot get alt text: Liferay keeps no alt text without an image of the page, so an image value with only `alt` is refused; set the image too (verified on 2026.Q4.3). <!-- skill-rule page-creation.alt-needs-image -->

Look at every image before you use it (see the generate-images skill).

## Styles

`style` sets design properties for Desktop: `{"paddingTop": "6", "backgroundColor": "brandColor1"}`. For other viewports, nest per viewport: `{"Desktop": {...}, "Tablet": {...}, "LandscapeMobile": {...}, "PortraitMobile": {...}}`.

Properties: `backgroundColor`, `borderColor`, `borderRadius`, `borderWidth`, `fontFamily`, `fontSize`, `fontWeight`, `height`, `hidden`, `marginTop`, `marginBottom`, `marginLeft`, `marginRight`, `maxHeight`, `maxWidth`, `minHeight`, `minWidth`, `opacity`, `overflow`, `paddingTop`, `paddingBottom`, `paddingLeft`, `paddingRight`, `shadow`, `textAlign`, `textColor`, `width`.

Use Style Book tokens so pages follow the site design:
- Margins and paddings are always Style Book spacer steps `"0"` to `"10"` (`"6"` becomes `var(--spacer-6)`); the script rejects any other value. The Style Book's spacer tokens (`spacer0` ... `spacer10`) set the actual sizes, so to change the spacing of the whole site, change the Style Book, never the pages. <!-- skill-rule page-creation.spacer-steps -->
- Colors (`backgroundColor`, `borderColor`, `textColor`) are Style Book color tokens (`brandColor1` becomes `var(--brand-color-1)`) or hex values (`#FF0000`). The script checks token names against the Classic theme's list in `data/style-tokens.json` (a misspelled name such as `gray100` instead of `gray100Color` renders nothing).

`cssClasses` adds CSS classes: `["my-class"]`.

## Settings Liferay Does Not Have

Liferay has no setting for these, in the page editor or the API. Do not look for one; use the workaround.

| Setting | Workaround |
| --- | --- |
| HTML id of a container (anchor targets, skip links) | A custom fragment whose HTML carries the `id` (e.g. an anchor fragment placed at the start of the section). | <!-- skill-rule page-creation.no-container-id -->
| Aspect ratio of an image | Crop the image file to the ratio you need, or set `height`/`width` in `style` and object-fit through a CSS class. | <!-- skill-rule page-creation.no-image-aspect-ratio -->
| A form that writes into CMS content, a system object or a Liferay Forms form | A FormContainer creates entries of custom objects only. Model the submissions as a custom object. | <!-- skill-rule page-creation.form-custom-object-only -->

Where users land after signing in is set for the whole instance, not on a page or the Sign-In widget: `landingPage` in the instance file (space-site-management skill).
