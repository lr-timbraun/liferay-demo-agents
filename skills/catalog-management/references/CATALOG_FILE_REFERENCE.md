# Catalog File Reference

A catalog file describes one Liferay Commerce catalog and everything sold from it: the channel with its payment methods, tax categories, specifications, option templates, products with SKUs, images and shipping and tax settings, price lists, discounts, warehouses, stock and orders. `scripts/deploy_catalog.py` creates or updates all of it by external reference code and verifies the result. Write the file to `liferay/commerce/<catalog-slug>/catalog.json`, with the product images in the same folder; the example is `templates/catalog.json`.

Text values are a plain string in the catalog's default language or a map per language: `{"en-US": "Ball Valve", "de-DE": "Kugelhahn"}`.

Every ERC in the file uses only uppercase letters, digits and `_`. <!-- skill-rule catalog-management.erc-format -->

## `catalog`

`erc`, `name`, `currency` (ISO 4217 code of an active currency, e.g. `EUR`), `defaultLanguage` (e.g. `en-US`), `languages` (all languages texts are written in, including the default). <!-- skill-rule catalog-management.currency-iso --> <!-- skill-rule catalog-management.catalog-languages -->

## `channel`

The storefront that sells the catalog: `erc`, `name`, `site` (ERC of the site; it must exist), `currency` (default: the catalog's). Every product is sold on the channel. <!-- skill-rule catalog-management.channel-site-first -->

- `productDisplayPage`: ERC of the content page of the site that shows a product (a page with the Product Details widget, built with the page-creation skill before the catalog). Product links (`/web/<site>/p/<product url>`) answer 404 until the channel has one, or until the site has a default product display page template (page-creation, `"displays": "L_COMMERCE_PRODUCT"`), which takes over product links from this page (verified on 2026.Q4.3). <!-- skill-rule catalog-management.display-page-first -->
- `categoryDisplayPage`: ERC of the content page of the site that lists the products of a category (Search Options with `allowEmptySearches` `"true"` and Product Search Results; see SKILL.md, *Storefront*), built before the catalog. Needs `categoryVocabulary`. The script makes it the channel's category page and assigns it to every category of the vocabulary, so that `/web/<site>/g/<category>` opens it with that category's products. A category added to the vocabulary later opens on the page after the catalog is deployed again.
- `paymentMethods`: `[{"engine": "money-order", "name": <text value>, "description": <text value>, "active": true, "priority": 1}]`, one per payment engine. `engine` is the key of a payment engine of the instance: `money-order` (pay by invoice, check or transfer; needs no provider account), `paypal`, `authorize-net`, `mercanet`, or the `key` of a payment integration client extension (a microservice: liferay-microservices, MICROSERVICE_GUIDE.md, "Payment integrations"; deploy it before the catalog; a fee paid through it: [FEE_PAYMENT_GUIDE.md](FEE_PAYMENT_GUIDE.md)). PayPal, Authorize.Net and Mercanet need the provider's credentials, which only the UI takes. With a single active method, Liferay skips the payment step at checkout. A method left out of the file keeps its state. <!-- skill-rule catalog-management.payment-method-per-engine -->

**Channel settings only the UI has.** No headless API sets them. If the spec names them, report them as a step for the User (*Commerce > Channels > <channel>*):
- **Business type** (*General*): `B2C` (preselected), `B2B` or `B2X`: which kinds of accounts the channel is meant for and how the account selector behaves.
- **Buyer Order Approval Workflow** and **Seller Order Acceptance Workflow** (*Orders*): `No Workflow` (the default) approves placed orders automatically.
- **Requested Delivery Date at Checkout**, **Guest Checkout**, **Purchase Order Number** (*Orders*).
- Shipping methods (*Shipping Methods*: Flat Rate, Variable Rate) and tax calculations (*Tax Calculations*). Without an active shipping method, the checkout of a shippable product asks for the shipping address and skips the shipping method step (verified on 2026.Q4.3).

There is no "auto-paid" setting. An order's payment status is set per order (see `orders`); a checkout with Money Order leaves the payment pending.

## `taxCategories`

`erc`, `name`, `description` (text values). Products refer to them with `taxCategory`. Tax rates are not set here: they belong to the channel's tax calculation (UI only). <!-- skill-rule catalog-management.tax-category-in-file -->

## `categoryVocabulary`

ERC of the product categories vocabulary (a product categories file, [PRODUCT_CATEGORIES_FILE_REFERENCE.md](PRODUCT_CATEGORIES_FILE_REFERENCE.md), deployed first). Products and category discounts refer to its categories by ERC. Product categories live in the Global site, never in a Space: only there do category pages open. <!-- skill-rule catalog-management.category-vocabulary -->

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
| `categories` | no | Category ERCs from the `categoryVocabulary`. A category's page lists only the products assigned to it: add the parent too when its page should list the product. |
| `specifications` | no | `{"<specification key>": <text value>}`. |
| `options` | no | Option keys the product uses. Options are added when missing; existing options are not changed (Liferay refuses re-sent option values). | <!-- skill-rule catalog-management.options-set-once -->
| `priceDifferences` | no | `{"<option key>": {"<value key>": 45.0}}`: surcharge per value for options that are not SKU contributors. Applied when the option is added. | <!-- skill-rule catalog-management.price-differences-set-once -->
| `skus` | yes | At least one: `erc`, `sku` (code, unique in the catalog), `options` (`{"<option key>": "<value key>"}` for SKU-contributing options), `price` (base price list), `promoPrice` (base promotion), `cost`, `gtin`, `mpn`, `weight`, `purchasable`, `published`. | <!-- skill-rule catalog-management.sku-required --> <!-- skill-rule catalog-management.sku-unique -->
| `orderRules` | no | `min`, `max`, `multiple` order quantity, `allowed` (fixed quantities, e.g. `[10, 25, 50]`). |
| `availability` | no | `showAvailability`, `showStockQuantity`, `backOrders`, `lowStockThreshold`. Liferay sells a SKU only while its stock is above `lowStockThreshold`: at or below it the storefront shows *Unavailable* and disables Add to Cart (unless `backOrders`). For a "few left" demo state, keep the threshold below that quantity and show the stock quantity. |
| `shippable` | no | `true` (default): the checkout asks for a shipping address and method. `false` for services, fees and downloads. Changing it does not change cart lines added earlier: remove them (or the open carts) after a change. |
| `freeShipping` | no | `true`: no shipping charge for this product. Default `false`. |
| `taxCategory` | no | ERC of a tax category of this file. |
| `related` | no | `[{"product": "<product ERC>", "type": "related" | "up-sell" | "cross-sell"}]`. |
| `grouped` | grouped products | `[{"product": "<product ERC>", "quantity": 2}]`. |
| `images` | no | `[{"file": "bv-300-front.jpg", "title": <text value>}]`, files next to the catalog file. The first image is the product's main image (search results, cart, product page). On a re-run, an image whose content is unchanged is kept; a changed file replaces the stored image, also under the same name. |

## `basePriceList`

`{"net": true}`: whether the catalog's base prices (the SKU prices) are net or gross. Liferay creates the base price list with the catalog.

## `priceLists`

`erc`, `name`, `type` (`price-list`, `contract`, `promotion`), `net`, `priority` (higher wins), `accountGroups` and `channels` (ERCs; leave out for all), `validFrom` / `validTo` (`2027-03-01`; leave out for no limit), and `entries`: `[{"sku": "<SKU code or ERC>", "price": 265.0, "tiers": [{"minQuantity": 25, "price": 249.0}]}]`. Tiers are bulk prices: from 25 units on, every unit costs 249.0. Account groups are defined in a users file (user-permission-management skill) and must exist first. Each tier's minimum quantity is at least 2. <!-- skill-rule catalog-management.price-list-types --> <!-- skill-rule catalog-management.tier-min-quantity --> <!-- skill-rule catalog-management.account-groups-first -->

## `discounts`

`erc`, `title`, `target` (`products`, `categories`, `skus` with `appliesTo` ERCs, or `subtotal`, `total`, `shipping`), exactly one of `percentage` or `amount`, `maxAmount`, `couponCode`, `usageLimit` (`"unlimited"` or `{"total": 100, "perAccount": 1}`), `accountGroups`, `channels`, `validFrom`, `validTo`. <!-- skill-rule catalog-management.discount-target --> <!-- skill-rule catalog-management.discount-value -->

## `warehouses` and `stock`

Warehouses: `erc`, `name`, `street`, `postalCode`, `city`, `region` (code), `country` (alpha-2), `latitude`, `longitude`, `active`, `channels` (channel ERCs it ships to). <!-- skill-rule catalog-management.country-alpha2 -->
Stock: `[{"sku": "<SKU code or ERC>", "warehouse": "<warehouse ERC>", "quantity": 240}]`. Include the states the demo shows (out of stock, low stock).

## `orders`

Orders the demo shows in order lists and account histories, placed on the channel (so the file needs `channel`). <!-- skill-rule catalog-management.orders-need-channel -->

| Property | Required | Description |
| --- | --- | --- |
| `erc` | yes | Order ERC. |
| `account` | yes | ERC of the account that placed it: a business or person account with its addresses, defined in a users file (user-permission-management skill) and deployed first. | <!-- skill-rule catalog-management.order-accounts-first -->
| `billingAddress`, `shippingAddress` | no | ERCs of addresses of that account. |
| `items` | yes | `[{"sku": "<SKU code or ERC>", "quantity": 30}]`, at least one. Prices come from the channel: the account's price lists, tiers and discounts, as in the storefront. | <!-- skill-rule catalog-management.order-items -->
| `status` | no | `completed` (default), `processing`, `pending` (placed, waiting for approval), `on-hold`, `cancelled` or `open` (a cart). There is no `shipped`: Liferay keeps an order without shipments at *partially shipped*. | <!-- skill-rule catalog-management.order-status -->
| `paymentStatus` | no | `paid` (default), `pending`, `authorized`, `failed` or `refunded`. |
| `orderDate` | no | `2026-10-03` or `2026-10-03T14:30:00Z`. Default: the time of the first deploy. |
| `purchaseOrderNumber` | no | The buyer's reference, e.g. `PO-2026-0815`. |
| `placedBy` | no | Email of the buyer who placed it, a user of a users file with `L_BUYER` on the account (for a person account also `L_ACCOUNT_ADMINISTRATOR`). Order lists show them as *Submitted By*; without it they show the admin who ran the script. The buyer opens the order and the script completes it, so it takes the account's prices like the others. | <!-- skill-rule catalog-management.order-placed-by -->

An order is created once, with its items and its author; a re-run sets its status, payment status, order date and purchase order number again but never changes its items or who placed it. To change them, delete the order in Liferay or give it a new ERC, and deploy again.

## Behavior

- Running the same file again updates everything in place; nothing is duplicated. Items removed from the file stay in Liferay. <!-- skill-rule catalog-management.removed-items-stay -->
- Order: catalog, channel (payment methods, product display page), tax categories, specifications, options, products, relations, prices, discounts, inventory, orders. Relations and grouped products may refer to products later in the file. <!-- skill-rule catalog-management.related-in-file -->
- **Guests on product pages:** with a `channel`, the script makes sure the Service Access Policy `LDA_GUEST_COMMERCE` lets guests read a product's SKU, and checks that call as a guest. Liferay's own guest policy leaves it out, but the Add to Cart fragment makes it on every product page, so guests got a 403 and a script error (verified on 2026.Q4.3). The policy opens only that call: what a guest sees still follows the products' visibility. It is company-wide and never removed.
- Success ends with `deployed and verified`. Any other outcome is a failure: report the script's message.
