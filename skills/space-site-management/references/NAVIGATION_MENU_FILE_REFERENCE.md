# Navigation Menu File Reference

A navigation menu file describes one site navigation menu and its item tree. `scripts/deploy_navigation_menu.py` creates or updates the menu by external reference code, replacing its items with the file's tree, and verifies the stored tree. Write the file to `liferay/navigation/<slug>/navigation-menu.json`; the example is `templates/navigation-menu.json`. Pages show the menu with a `{"menu": "<ERC>"}` element (page-creation skill).

Labels are a plain string in the default language or a map per language: `{"en-US": "Services", "de-DE": "Leistungen"}`.

## Properties

| Property | Required | Description |
| --- | --- | --- |
| `site` | yes | ERC of the site the menu belongs to. |
| `erc` | yes | Menu ERC, e.g. `ACME_MAIN_NAVIGATION`. Pages refer to the menu by it. |
| `name` | yes | Name editors see (a plain string, unique within the site). | <!-- skill-rule space-site-management.menu-name-unique -->
| `role` | no | `primary`, `secondary`, `social` or `none` (default). At most one menu per role and site. | <!-- skill-rule space-site-management.menu-role-unique -->
| `addNewPages` | no | `true` adds new top-level pages to this menu automatically. Default `false`. |
| `items` | yes | The item tree, top to bottom. |

## Items

Every item may have an `erc` (otherwise it is derived from its target or label) and `children` (items nested below it).

A `label` is a string or a map of translations (`{"en-US": "...", "de-DE": "..."}`). A string is the name in every language of the site; a map gives a site language it lacks the text of the site's default language. The script writes a name for each site language and fails when a stored item lacks one: Liferay shows "URL" for a link without a name in the visitor's language.

| `type` | Properties | Renders as |
| --- | --- | --- |
| `page` | `page` (page ERC), `label` (optional; default: the page's own name in each language) | A link to the page. Follows the page's view permissions. |
| `url` | `url` (`https://...`, `mailto:` or `tel:`), `label`, `newTab` | A link outside Liferay. Pages and content inside Liferay are always `page` or `content` items, never URLs: the script rejects paths starting with `/`. | <!-- skill-rule space-site-management.menu-url-external -->
| `submenu` | `label`, `children` | A heading without a link that groups its children (a dropdown in a horizontal menu). |
| `content` | CMS content: `structure` (content structure ERC), `item` (item ERC), `space` (Space ERC). Object entry: `object` (object ERC), `item` (entry ERC), and `site` for a site-scoped object. Both: `label`. | A link to the item's display page; a display page template for the structure or object must exist on the site. | <!-- skill-rule space-site-management.menu-content-item -->
| `product` | `product` (product ERC from a catalog file), `label` (optional; default: the product's own name in each language) | A link to the product's page (`/web/<site>/p/<product URL>`). | <!-- skill-rule space-site-management.menu-product-item -->
| `productCategory` | `category` (a category ERC from a product categories file, catalog-management), `label` (optional; default: the category's own name in each language) | A link to the category's storefront page (`/web/<site>/g/<category>`), the channel's `categoryDisplayPage`, which lists the category's products. Liferay's own category item would link the category's display page template instead, which answers 404 for product categories, so the script saves the item as a link to that path. Redeploy the menu when the site's friendly URL or the category's name changes. |

**Product items need a product display page template.** Liferay links a product item only when the menu's site has a default display page template for products: a page-creation layout file with `"displays": "L_COMMERCE_PRODUCT"` and `"default": true`, deployed before the menu. The channel's product display page setting does not count. Without the template, the item has no link and Liferay hides it from menus. The script then warns; the menu is still saved, and the links appear as soon as the template exists. <!-- skill-rule space-site-management.menu-product-display-page -->

Category and vocabulary items of CMS taxonomy are not supported. Liferay saves them, but their links lead nowhere: the category page URL answers 404, because Liferay looks the category up in the site or the company, never in the CMS or a Space (verified on 2026.Q4.3). The script refuses `category` and `vocabulary` items. For a shop category entry ("Shop > Valves"), use a `productCategory` item; for content, link a page that lists the category's content (a `page` item). <!-- skill-rule space-site-management.menu-no-vocabulary-items -->

## Behavior

- Running the same file again replaces the menu's items with the file's tree; items removed from the file disappear. An item whose `type` changed under the same ERC is removed and created anew, because Liferay keeps the type of a stored item.
- Pages, content items, products, product categories and the site must exist; the script stops and names what is missing. Deploy the menu after the pages it links to; a master page may show it before it exists. <!-- skill-rule space-site-management.menu-targets-exist -->
- Success ends with `deployed and verified`. Any other outcome is a failure: report the script's message.
