# Taxonomy File Reference

A taxonomy file describes the taxonomy of one Space: one vocabulary with its category tree, the Space's tags, or both. Taxonomy lives only in Spaces: the items of a Space use the vocabularies and tags of that Space. `scripts/deploy_taxonomy.py` creates or updates everything by external reference code and verifies the result. Write the file to `liferay/taxonomy/<slug>/taxonomy.json`; examples are `templates/taxonomy.json` (vocabulary) and `templates/tags.json` (tags only).

Text values are a plain string in the default language or a map per language.

## Top level

| Property | Required | Description |
| --- | --- | --- |
| `space` | yes | ERC of the Space that holds the vocabulary and tags. It must exist (site file). |
| `defaultLanguage` | no | e.g. `en-US` (default). |
| `guestView` | no | Whether visitors who are not signed in see the Space's vocabularies and categories. Default: `true` when the file has a `public` vocabulary, otherwise left as it is. `false` takes it away again, unless the Space is public (site file). Not allowed as `true` with an `internal` vocabulary. <!-- skill-rule liferay-content.internal-vocabulary-editors-only --> |
| `vocabulary`, `categories`, `tags` | at least one | Described below. |

## `vocabulary`

| Property | Required | Description |
| --- | --- | --- |
| `erc` | yes | Vocabulary ERC, e.g. `ACME_REGION`. Vocabulary and category ERCs use only uppercase letters, digits and `_`; a vocabulary ERC never starts with `L_` (Liferay's own prefix). | <!-- skill-rule liferay-content.taxonomy-erc-format -->
| `name` | yes | Text value, at most 75 characters in every language (Liferay answers a longer vocabulary name with a bare HTTP 500). | <!-- skill-rule liferay-content.taxonomy-names -->
| `description` | no | Text value. |
| `visibility` | no | `public` (default; visitors see the categories, e.g. in facets) or `internal` (editors only). A `public` vocabulary makes the Space's taxonomy visible to guests (`guestView`, below): Liferay gives taxonomy in a Space no Guest view, and a Category Facet shows visitors only the categories they may view (without it, the facet renders nothing for guests). |
| `multiValued` | no | `true` (default): an item can carry several categories of this vocabulary. |
| `contentTypes` | no | `[{"type": "<structure ERC>", "required": false}]`: limit the vocabulary to these content structures. Leave out for all content types. The structures must exist. <!-- skill-rule liferay-content.content-types-exist --> |

The script prints the vocabulary's Category Facet reference, `<Space ERC>&&<vocabulary ERC>` (e.g. `ACME_NEWSROOM&&ACME_REGION`), which pages use to filter search results.

## `categories`

Parents before children: `erc`, `parent` (ERC of a category listed earlier, or none for top level), `name`, `description`. Items of the Space refer to categories by their ERC. <!-- skill-rule liferay-content.categories-parents-first -->

A category name has at most 255 characters (Liferay cuts a longer one without notice) and differs from the names of the other categories under the same parent (Liferay refuses a second one with HTTP 409). Any character is allowed. `--check` refuses a vocabulary or category name that breaks these rules.

## `tags`

A list of lowercase tag names: `["solar", "grid storage"]`. Items can also use tags that are not listed; listing them creates them up front. <!-- skill-rule liferay-content.tags-lowercase -->

Tag names have at most 75 characters and none of these characters: `& ' @ \ ] } : , = > / < [ { % | + # ? " ; * ~`, the backtick or line breaks (Liferay's `AssetTagLocalServiceImpl`). Write `and` instead of `&`: `food and beverage`, not `food & beverage`. `--check` refuses a tag that breaks a rule and names the character; Liferay would refuse it, and the object entry API reports that only as HTTP 500. <!-- skill-rule liferay-content.tag-names -->

## Behavior

- Running the same file again updates in place; nothing is duplicated. Categories removed from the file stay in Liferay. <!-- skill-rule liferay-content.categories-stay -->
- Guest visibility is a rule on the Space, not a grant on each vocabulary and category: Guest gets `VIEW` on the Space's vocabularies and categories with the Space's scope. It covers categories created later (by editors or other files) and every vocabulary of the Space; an `internal` vocabulary stays out of visitors' views through its visibility. `true` adds the rule, `false` removes it (unless the Space is public: then the script keeps it and says so), and without `guestView` an `internal` vocabulary or a tags-only file leaves it as it is.
- The script writes no permission on the vocabulary or its categories. Guest grants that earlier LDA versions put on them are removed; other roles stay as they are.
- Success ends with `deployed and verified`. Any other outcome is a failure: report the script's message.
