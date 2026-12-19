# Product Categories File Reference

A product categories file describes the categories that classify the products of a catalog: one vocabulary with its category tree. `scripts/deploy_product_categories.py` creates or updates it in the Global site by external reference code and verifies the result. Write the file to `liferay/commerce/<catalog-slug>/categories.json`, next to the catalog file; the example is `templates/categories.json`. Deploy it before the catalog, which names the vocabulary as `categoryVocabulary`.

**Why the Global site.** The storefront opens a category at `/web/<site>/g/<category>` (a page that lists the category's products, the channel's `categoryDisplayPage`). Liferay looks that URL up only among the categories of the Global site: a category of a Space or of the CMS group answers 404 there (verified on 2026.Q4.3). All other taxonomy (content categories, tags) stays in Spaces and is built with the liferay-content skill. Product categories are built only with this file.

Text values are a plain string in the default language or a map per language: `{"en-US": "Valves", "de-DE": "Ventile"}`.

| Property | Required | Description |
| --- | --- | --- |
| `defaultLanguage` | no | The language of plain-string texts and the one every map must contain. Default `en-US`. |
| `vocabulary` | yes | `erc`, `name`, `description` (optional). |
| `categories` | yes | The category tree, parents first: `[{"erc", "parent", "name", "description"}]`. `parent` is the ERC of a category listed earlier; leave it out for a top-level category. |
| `guestView` | no | `true` (default): guests and every signed-in user may view the vocabulary and its categories. `false` keeps them to administrators. |

Every ERC uses only uppercase letters, digits and `_`, and does not start with `L_` (Liferay reserves that prefix). <!-- skill-rule catalog-management.product-category-erc -->

A category's `parent` must be listed before it. <!-- skill-rule catalog-management.product-category-parents-first -->

## Behavior

- **Visibility:** categories of the Global site are invisible to guests and buyers unless they may view them: the category facet leaves them out and the category page answers 404. `guestView` gives Guest and User the VIEW permission on this vocabulary and its categories only, never on the rest of the Global site.
- **Friendly URLs:** Liferay derives each category's URL from its name in the default language (`Ball Valves` becomes `/g/ball-valves`). The script prints the categories it saved.
- **Category pages:** set the channel's `categoryDisplayPage` in the catalog file. The catalog script assigns that page to every category of the vocabulary. Deploy the catalog again after adding categories here, so that the new ones open on the page too.
- **Parents list only their own products.** The page of a category lists the products assigned to that category, not those of its subcategories. Assign a product to the parent as well when the parent's page should list it.
- Running the file again updates names, descriptions and parents in place; categories removed from the file stay in Liferay.
- Success ends with `deployed and verified`. Any other outcome is a failure: report the script's message.
