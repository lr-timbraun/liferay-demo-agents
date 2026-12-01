# Taxonomy File Reference

A taxonomy file describes one vocabulary with its category tree, the tags of one Space or site, or both. `scripts/deploy_taxonomy.py` creates or updates them by external reference code and verifies the result. Write the file to `liferay/taxonomy/<slug>/taxonomy.json`; examples are `templates/taxonomy.json` (vocabulary) and `templates/tags.json` (tags only).

Text values are a plain string in the default language or a map per language.

## `vocabulary`

| Property | Required | Description |
| --- | --- | --- |
| `erc` | yes | Vocabulary ERC, e.g. `ACME_INDUSTRY`. |
| `name` | yes | Text value. |
| `description` | no | Text value. |
| `location` | no | `Global` (default; usable by every site and Space) or a site ERC. |
| `visibility` | no | `public` (default; visitors see the categories, e.g. in facets) or `internal` (editors only). |
| `multiValued` | no | `true` (default): an item can carry several categories of this vocabulary. |
| `contentTypes` | no | `[{"type": "<structure or object ERC>", "required": false}]`: limit the vocabulary to these content types. Leave out for all content types. The structures and objects must exist and allow categories. |

The script prints the vocabulary's Category Facet reference (`<group ERC>&&<vocabulary ERC>`, e.g. `L_GLOBAL&&ACME_INDUSTRY`), which pages use to filter search results.

## `categories`

Parents before children: `erc`, `parent` (ERC of a category listed earlier, or none for top level), `name`, `description`. Items refer to categories by their ERC.

## `tags`

`{"space": "<Space ERC>", "names": ["solar", "grid storage"]}`, or `"site"` instead of `"space"`. Names are lowercase. Items can also use tags that are not listed here; listing them creates them up front.

## Behavior

- Running the same file again updates in place; nothing is duplicated. Categories removed from the file stay in Liferay.
- Limiting a vocabulary to specific Spaces is not supported by the API: a Global vocabulary is available in every Space.
- Success ends with `deployed and verified`. Any other outcome is a failure: report the script's message.
