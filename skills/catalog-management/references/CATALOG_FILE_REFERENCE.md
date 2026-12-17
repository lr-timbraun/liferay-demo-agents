# Catalog File Reference

A catalog file describes one Liferay Commerce catalog and everything sold from it: the channel, specifications, option templates, products with SKUs and images, price lists, discounts, warehouses and stock. `scripts/deploy_catalog.py` creates or updates all of it by external reference code and verifies the result. Write the file to `liferay/commerce/<catalog-slug>/catalog.json`, with the product images in the same folder; the example is `templates/catalog.json`.

Text values are a plain string in the catalog's default language or a map per language: `{"en-US": "Ball Valve", "de-DE": "Kugelhahn"}`.

Every ERC in the file uses only uppercase letters, digits and `_`. <!-- skill-rule catalog-management.erc-format -->

## `catalog`

`erc`, `name`, `currency` (ISO 4217 code of an active currency, e.g. `EUR`), `defaultLanguage` (e.g. `en-US`), `languages` (all languages texts are written in, including the default). <!-- skill-rule catalog-management.currency-iso --> <!-- skill-rule catalog-management.catalog-languages -->

## `channel`

The storefront that sells the catalog: `erc`, `name`, `site` (ERC of the site; it must exist), `currency` (default: the catalog's). Every product is sold on the channel. <!-- skill-rule catalog-management.channel-site-first -->

## `categorySpace`

ERC of the Space whose taxonomy holds the product categories (taxonomy lives only in Spaces; deploy it with the liferay-content skill first). Products and category discounts refer to categories by ERC. <!-- skill-rule catalog-management.category-space -->

## `specificationGroups` and `specifications`

Groups order the specification table on the product page: `erc`, `key` (lowercase, `-`), `title`, `priority`. <!-- skill-rule catalog-management.key-format -->
Specifications: `erc`, `key`, `title`, `group` (a group key), `facetable` (the storefront can filter by it), `visible`, `priority`. Products give each specification a value, including its unit (`"63 bar"`).

## `options`

Option templates products use: `erc`, `key`, `name`, `fieldType` (`select`, `radio`, `checkbox`, `checkbox_multiple`, `numeric`, `text`, `date`), `required`, `skuContributor` (each value combination is its own SKU), `facetable`, `priority`, and `values` (`erc`, `key`, `name`, `priority`). <!-- skill-rule catalog-management.option-field-types -->

## `products`

| Property | Required | Description |
| --- | --- | --- |
| `erc` | yes | Product ERC. |
| `name`, `shortDescription`, `description` | name | Text values; the description may use simple HTML. |
| `url` | no | URL slug, or a map of slugs per language. |
| `type` | no | `simple` (default) or `grouped` (a bundle of other products, listed in `grouped`). | <!-- skill-rule catalog-management.product-types -->
| `status` | no | `published` (default) or `draft`. | <!-- skill-rule catalog-management.product-status -->
| `categories` | no | Category ERCs from the `categorySpace`. |
| `specifications` | no | `{"<specification key>": <text value>}`. |
| `options` | no | Option keys the product uses. Options are added when missing; existing options are not changed (Liferay refuses re-sent option values). | <!-- skill-rule catalog-management.options-set-once -->
| `priceDifferences` | no | `{"<option key>": {"<value key>": 45.0}}`: surcharge per value for options that are not SKU contributors. Applied when the option is added. | <!-- skill-rule catalog-management.price-differences-set-once -->
| `skus` | yes | At least one: `erc`, `sku` (code, unique in the catalog), `options` (`{"<option key>": "<value key>"}` for SKU-contributing options), `price` (base price list), `promoPrice` (base promotion), `cost`, `gtin`, `mpn`, `weight`, `purchasable`, `published`. | <!-- skill-rule catalog-management.sku-required --> <!-- skill-rule catalog-management.sku-unique -->
| `orderRules` | no | `min`, `max`, `multiple` order quantity, `allowed` (fixed quantities, e.g. `[10, 25, 50]`). |
| `availability` | no | `showAvailability`, `showStockQuantity`, `backOrders`, `lowStockThreshold`. |
| `related` | no | `[{"product": "<product ERC>", "type": "related" | "up-sell" | "cross-sell"}]`. |
| `grouped` | grouped products | `[{"product": "<product ERC>", "quantity": 2}]`. |
| `images` | no | `[{"file": "bv-300-front.jpg", "title": <text value>}]`, files next to the catalog file. On a re-run, an image whose content is unchanged is kept; a changed file replaces the stored image, also under the same name. |

## `basePriceList`

`{"net": true}`: whether the catalog's base prices (the SKU prices) are net or gross. Liferay creates the base price list with the catalog.

## `priceLists`

`erc`, `name`, `type` (`price-list`, `contract`, `promotion`), `net`, `priority` (higher wins), `accountGroups` and `channels` (ERCs; leave out for all), `validFrom` / `validTo` (`2027-03-01`; leave out for no limit), and `entries`: `[{"sku": "<SKU code or ERC>", "price": 265.0, "tiers": [{"minQuantity": 25, "price": 249.0}]}]`. Account groups are defined in a users file (user-permission-management skill) and must exist first. Each tier's minimum quantity is at least 2. <!-- skill-rule catalog-management.price-list-types --> <!-- skill-rule catalog-management.tier-min-quantity --> <!-- skill-rule catalog-management.account-groups-first -->

## `discounts`

`erc`, `title`, `target` (`products`, `categories`, `skus` with `appliesTo` ERCs, or `subtotal`, `total`, `shipping`), exactly one of `percentage` or `amount`, `maxAmount`, `couponCode`, `usageLimit` (`"unlimited"` or `{"total": 100, "perAccount": 1}`), `accountGroups`, `channels`, `validFrom`, `validTo`. <!-- skill-rule catalog-management.discount-target --> <!-- skill-rule catalog-management.discount-value -->

## `warehouses` and `stock`

Warehouses: `erc`, `name`, `street`, `postalCode`, `city`, `region` (code), `country` (alpha-2), `latitude`, `longitude`, `active`, `channels` (channel ERCs it ships to). <!-- skill-rule catalog-management.country-alpha2 -->
Stock: `[{"sku": "<SKU code or ERC>", "warehouse": "<warehouse ERC>", "quantity": 240}]`. Include the states the demo shows (out of stock, low stock).

## Behavior

- Running the same file again updates everything in place; nothing is duplicated. Items removed from the file stay in Liferay. <!-- skill-rule catalog-management.removed-items-stay -->
- Order: catalog, channel, specifications, options, products, relations, prices, discounts, inventory. Relations and grouped products may refer to products later in the file. <!-- skill-rule catalog-management.related-in-file -->
- Success ends with `deployed and verified`. Any other outcome is a failure: report the script's message.
