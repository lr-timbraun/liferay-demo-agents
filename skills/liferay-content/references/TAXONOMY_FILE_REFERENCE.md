# Taxonomy File Reference

A taxonomy file describes one vocabulary with its category tree, a set of tags, or both. Taxonomy lives in the CMS, outside any Space, the way the CMS's own Categorization screen stores it: vocabularies, categories and tags are created in the CMS group and made available to all Spaces or to the Spaces the file lists. Only there does the CMS editor's category picker (and "Add Categories With AI") find them; a vocabulary inside a Space is never offered to editors. `scripts/deploy_taxonomy.py` creates or updates everything by external reference code and verifies the result. Write the file to `liferay/taxonomy/<slug>/taxonomy.json`; examples are `templates/taxonomy.json` (vocabulary) and `templates/tags.json` (tags only).

Text values are a plain string in the default language or a map per language.

## Top level

| Property | Required | Description |
| --- | --- | --- |
| `spaces` | no | ERCs of the Spaces whose items may use the vocabulary and tags, e.g. `["ACME_NEWSROOM", "ACME_PRESS"]`. Leave it out for all Spaces, also those created later. The Spaces must exist (site file). Each run sets the list to exactly these Spaces. A file never names an owning `space`: the script refuses it. |
| `defaultLanguage` | no | e.g. `en-US` (default). |
| `guestView` | no | Whether visitors who are not signed in see the vocabulary and its categories. Default: `true` for a `public` vocabulary, otherwise left as it is. `false` takes it away again. Not allowed as `true` with an `internal` vocabulary. <!-- skill-rule liferay-content.internal-vocabulary-editors-only --> |
| `vocabulary`, `categories`, `tags` | at least one | Described below. |

## `vocabulary`

| Property | Required | Description |
| --- | --- | --- |
| `erc` | yes | Vocabulary ERC, e.g. `ACME_REGION`. Vocabulary and category ERCs use only uppercase letters, digits and `_`; a vocabulary ERC never starts with `L_` (Liferay's own prefix). | <!-- skill-rule liferay-content.taxonomy-erc-format -->
| `name` | yes | Text value, at most 75 characters in every language (Liferay answers a longer vocabulary name with a bare HTTP 500). | <!-- skill-rule liferay-content.taxonomy-names -->
| `description` | no | Text value. |
| `visibility` | no | `public` (default; visitors see the categories, e.g. in facets) or `internal` (editors only). A `public` vocabulary is visible to guests (`guestView`, above): a Category Facet shows visitors only the categories they may view. |
| `multiValued` | no | `true` (default): an item can carry several categories of this vocabulary. |
| `contentTypes` | no | `[{"type": "<structure ERC>", "required": false}]`: limit the vocabulary to these content structures. Leave out for all content types. The structures must exist. <!-- skill-rule liferay-content.content-types-exist --> |

The script prints the vocabulary's Category Facet reference, `L_CMS&&<vocabulary ERC>` (e.g. `L_CMS&&ACME_REGION`; `L_CMS` is the CMS group), which pages use to filter search results.

## `categories`

Parents before children: `erc`, `parent` (ERC of a category listed earlier, or none for top level), `name`, `description`. Items refer to categories by their ERC; an item may use a category only when its vocabulary is available to the item's Space. <!-- skill-rule liferay-content.categories-parents-first -->

A category name has at most 255 characters (Liferay cuts a longer one without notice) and differs from the names of the other categories under the same parent (Liferay refuses a second one with HTTP 409). Any character is allowed. `--check` refuses a vocabulary or category name that breaks these rules.

## `tags`

A list of lowercase tag names: `["solar", "grid storage"]`, available to the file's `spaces` (or all Spaces). Items can also use tags that are not listed: Liferay then creates them in the CMS. Listing a tag creates it up front, or takes over a tag of that name an item created earlier. List each tag in one file only: the last file deployed sets its Spaces. <!-- skill-rule liferay-content.tags-lowercase -->

Tag names have at most 75 characters and none of these characters: `& ' @ \ ] } : , = > / < [ { % | + # ? " ; * ~`, the backtick or line breaks (Liferay's `AssetTagLocalServiceImpl`). Write `and` instead of `&`: `food and beverage`, not `food & beverage`. `--check` refuses a tag that breaks a rule and names the character; Liferay would refuse it, and the object entry API reports that only as HTTP 500. <!-- skill-rule liferay-content.tag-names -->

## Behavior

- Running the same file again updates in place; nothing is duplicated. Categories removed from the file stay in Liferay. <!-- skill-rule liferay-content.categories-stay -->
- Visibility is set on the vocabulary and on every category of it, also on categories editors added in the CMS: signed-in users (role User) always get `VIEW`, because editors who are Space members see no category in the CMS editor without it; Guest gets `VIEW` when `guestView` is true and loses it when `guestView` is false. Categories an editor creates in the CMS get the CMS's own default (viewable by anyone) until the file is deployed again.
- After the deploy, the script looks the categories up the way the CMS editor does, in every Space of the instance: they must be offered in each Space the vocabulary is available to, and in no other.
- Success ends with `deployed and verified`. Any other outcome is a failure: report the script's message.
- Taxonomy that earlier LDA versions created inside a Space stays there, unused: the CMS editor never offered it. Content files and pages now look categories up in the CMS group only.
