# Taxonomy File Reference

A taxonomy file describes the taxonomy of one Space: one vocabulary with its category tree, the Space's tags, or both. Taxonomy lives only in Spaces: the items of a Space use the vocabularies and tags of that Space. `scripts/deploy_taxonomy.py` creates or updates everything by external reference code and verifies the result. Write the file to `liferay/taxonomy/<slug>/taxonomy.json`; examples are `templates/taxonomy.json` (vocabulary) and `templates/tags.json` (tags only).

Text values are a plain string in the default language or a map per language.

## Top level

| Property | Required | Description |
| --- | --- | --- |
| `space` | yes | ERC of the Space that holds the vocabulary and tags. It must exist (site file). |
| `defaultLanguage` | no | e.g. `en-US` (default). |
| `vocabulary`, `categories`, `tags` | at least one | Described below. |

## `vocabulary`

| Property | Required | Description |
| --- | --- | --- |
| `erc` | yes | Vocabulary ERC, e.g. `ACME_REGION`. |
| `name` | yes | Text value. |
| `description` | no | Text value. |
| `visibility` | no | `public` (default; visitors see the categories, e.g. in facets) or `internal` (editors only). For `public`, the script grants Guest view on the vocabulary and its categories: Liferay gives taxonomy in a Space no Guest view, and a Category Facet shows visitors only the categories they may view (without it, the facet renders nothing for guests). |
| `multiValued` | no | `true` (default): an item can carry several categories of this vocabulary. |
| `contentTypes` | no | `[{"type": "<structure ERC>", "required": false}]`: limit the vocabulary to these content structures. Leave out for all content types. The structures must exist. |

The script prints the vocabulary's Category Facet reference, `<Space ERC>&&<vocabulary ERC>` (e.g. `ACME_NEWSROOM&&ACME_REGION`), which pages use to filter search results.

## `categories`

Parents before children: `erc`, `parent` (ERC of a category listed earlier, or none for top level), `name`, `description`. Items of the Space refer to categories by their ERC.

## `tags`

A list of lowercase tag names: `["solar", "grid storage"]`. Items can also use tags that are not listed; listing them creates them up front.

## Behavior

- Running the same file again updates in place; nothing is duplicated. Categories removed from the file stay in Liferay.
- Guest view is added to the existing permissions of a public vocabulary and of each category in the file; nothing else is changed, and an `internal` vocabulary is left as it is.
- Success ends with `deployed and verified`. Any other outcome is a failure: report the script's message.
