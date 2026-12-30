# Collection File Reference

A collection file describes one Collection: a saved list of CMS content items or site-scoped object entries that a Collection Display on a page shows. `scripts/deploy_collection.py` validates it (`--check`), compares Liferay with it without writing (`--verify`), creates or updates the Collection by its ERC, reads back the items it lists in its order, and fails when they do not match the file. Write it to `liferay/collections/<slug>/collection.json`. Examples: `templates/collection.json` (dynamic) and `templates/manual-collection.json` (manual). Verified on 2026.Q4.3.

Collections use the filter and sort model of Liferay 2026.Q4 ([Collection filter and ordering reference](https://learn.liferay.com/w/dxp/sites/displaying-content/collections-and-collection-pages/creating-collections/collection-filter-and-ordering-reference)). Liferay has no REST API that creates Collections, so the script uses the JSON-WS service `assetlist.assetlistentry`.

## Collection

| Property | Required | Description |
| --- | --- | --- |
| `erc` | yes | External reference code: uppercase letters, digits and `_`, starting with a letter, e.g. `ACME_FEATURED_NEWS`. Pages show the Collection by it. | <!-- skill-rule collection-creation.erc-format -->
| `title` | yes | The name editors see, one plain string (Liferay stores no translations for it). Each Collection of a site or Space needs its own title: Liferay refuses a second one with the same title. | <!-- skill-rule collection-creation.unique-title -->
| `site` or `space` | yes, one | Where the Collection lives. **In a site** (`site`): it can list the items of several Spaces connected to the site, or a site-scoped object's entries of that site. **In a Space** (`space`): it lists only that Space's items, even when other Spaces are named (verified on 2026.Q4.3), and every site connected to the Space can show it. A Collection of object entries lives in a site. | <!-- skill-rule collection-creation.objects-in-sites -->
| `type` | yes | `dynamic` (items chosen by `filters` and sorted by `sort`) or `manual` (the `items` listed, in their order). The type is fixed in Liferay: changing it in the file replaces the Collection under the same ERC, which pages keep showing. |
| `structure` or `object` | yes, one | What the Collection lists: the ERC of a CMS content structure, or of a **site-scoped** object. Liferay does not offer company-scoped objects in Collections, and a Collection of their entries stays empty; the script refuses them. Show company-scoped entries with a Collection Display over the object or with a data set. |
| `spaces` | dynamic, CMS content in a site | The Spaces whose items the Collection lists, by ERC; each must be connected to the site. Leave it out for a Collection in a Space and for object entries. | <!-- skill-rule collection-creation.spaces-in-scope -->
| `filters` | no | Dynamic only: the rules an item must match, all of them (below). Without filters, the Collection lists every item. |
| `sort` | no | Dynamic only: one or two levels, `[{"field": "publishedOn", "direction": "desc"}, {"field": "title", "direction": "asc"}]`. Without it, Liferay's default: modified date (newest first), then title. | <!-- skill-rule collection-creation.two-sort-levels -->
| `expect` | no | Dynamic only: what the Collection must list after the deploy, from the spec's demo requirements: the item ERCs in order (`["ACME_NEWS_1", "ACME_NEWS_2"]`) or `{"count": 3}`. The deploy fails when it lists something else. |
| `items` | manual | The items, in order: `{"item": "<item ERC>", "space": "<Space ERC>"}` for CMS content (`space` may be left out in a Collection that lives in that Space), `{"item": "<entry ERC>"}` for object entries of the site. |

## Filter rules

```json
"filters": [
  {"field": "featured", "value": true},
  {"field": "publishedOn", "operator": "ge", "value": "past-month"},
  {"field": "eventDate", "operator": "between", "value": ["2027-03-01", "2027-03-31"]},
  {"field": "region", "operator": "contains", "value": ["north", "east"], "match": "any"},
  {"field": "tags", "operator": "not-contains", "value": ["internal"], "match": "any"},
  {"field": "categories", "operator": "contains", "value": ["ACME_INDUSTRY_SOLAR"], "match": "any"},
  {"field": "title", "operator": "contains", "value": "\"solar plant\" battery", "match": "all"}
]
```

An item must match every rule; there is no "or" between rules. `field` is a field of the structure or object (case-sensitive), or a common field. A structure field with the same name as a common field wins.

| Field type | Operators | `value` |
| --- | --- | --- |
| Boolean | none (leave out `operator`) | `true` or `false` |
| Date, date and time | `eq`, `not-eq`, `gt`, `ge`, `lt`, `le`, `between` | A date `2027-03-15` (date and time fields: `2027-03-15 09:00`), or a relative date `now`, `past-day`, `past-24-hours`, `past-week`, `past-month`, `past-year`, `next-month`, `last-year`; `between` takes two dates `[from, to]`. `gt` and `lt` exclude the day itself, `ge` and `le` include it. |
| Integer, decimal | the same | A number; `between` takes `[from, to]`. |
| Text, long text, rich text | `contains`, `not-contains` with `match` | One or more terms in one string; a quoted phrase counts as one term. `match`: `any` (one term matches) or `all` (every term). Liferay's full-text match: no wildcards. |
| Text indexed as keyword | `eq`, `not-eq` | The whole value, ignoring case. |
| Picklist, multiselect picklist | `contains`, `not-contains` with `match` | A list of picklist keys. |
| `tags` | `contains`, `not-contains` with `match` | A list of tag names. |
| `categories` | `contains`, `not-contains` with `match` | `["<category ERC>", ...]`: categories from the CMS (taxonomy files). |
| `keywords` | `contains`, `not-contains` with `match` | Terms matched against the item's title, content, tags and categories. |
| Common fields | | `title` and `userName` (author) like text; `createDate`, `modified`, `displayDate`, `publishDate`, `expirationDate`, `reviewDate` like dates; `priority` and `viewCount` like numbers; `externalReferenceCode` with `eq` or `not-eq`. CMS items have no publish date and a priority of 0, so these two filter nothing useful there. |

<!-- skill-rule collection-creation.operators --> Each field type takes only its operators, and `match` only goes with text, picklist, tag, category and keyword rules.

<!-- skill-rule collection-creation.one-rule-per-operator --> A field has at most one rule per operator and `match`: put every value into that one rule (`"value": ["north", "east"]`), as Liferay's editor does.

<!-- skill-rule collection-creation.filterable-fields --> Attachments (images, files), relationships, aggregations, formulas, auto-increment, encrypted, email and location fields cannot filter or sort a Collection.

<!-- skill-rule collection-creation.filters-by-version --> **Before 2026.Q4 (2026.Q3, the 2026.Q1 LTS), a Collection filters only by `tags`, `categories` and `keywords`.** Those releases store rules in an older model that has no rules for fields of the structure or object, common fields or dates; they would ignore such rules without an error and list every item. On those releases the script refuses such a rule before saving anything and writes the others in the older model. Sorting works as described below. Filter by a tag or category the items carry instead (#567).

<!-- skill-rule collection-creation.searchable-fields --> **A field of the structure or object filters and sorts only when it is searchable (indexed):** otherwise Liferay finds nothing, without an error. Text and boolean fields of CMS content structures always are; a date, date and time, integer or decimal field needs `"searchable": true` in the content file (liferay-content skill), an object field `"indexed": true` in the definition file (liferay-objects skill). Mark only the fields a Collection uses. The script checks this before saving anything and names the file to change.

## Sorting

`sort` takes one or two levels. `field` is a field of the structure or object, or a common field: `title`, `userName`, `createDate`, `modified`, `displayDate`, `publishDate`, `expirationDate`, `reviewDate`, `priority`, `viewCount`. Long text, rich text and multiselect picklist fields, `externalReferenceCode`, `tags`, `categories` and `keywords` cannot sort. A field of the structure or object must be searchable, as for filters. | <!-- skill-rule collection-creation.sortable-fields -->

To list items by a date the demo controls (an event date, a "published on" date), give the structure a date field, mark it searchable and sort by it: the CMS sets no publish date on its items.

## What the script checks

- Offline (`--check`): the file's shape, the rules and sort levels on common fields, values per operator.
- Against Liferay, before writing anything: the site or Space, the structure or object (site-scoped), each Space is connected to the site, every field exists, may filter or sort and is searchable, operators fit the field's type, picklist keys and categories exist, the title is free, every hand-picked item exists.
- After saving: the Collection's type and item type, its title, and the items it lists in its order (read as the admin): a manual Collection must list exactly `items`, a dynamic one `expect` when given. A dynamic Collection that lists nothing is reported as a warning.
- Read only (`--verify`): the same read-back as after saving, without saving first; nothing is written. Each difference is printed with what Liferay has and what the file expects, and the script exits 1. Liferay serves no API that reads a Collection's filters, sort or Spaces, so a dynamic Collection's rules are checked only by the items they select (`expect`); without `expect` the script says so.
- A manual Collection whose items differ from the file gets all of its items replaced in the file's order (Liferay removes hand-picked items only by position).

Visitors see only the items they may view: for public pages the content structure or object needs guest view (content or definition file).
