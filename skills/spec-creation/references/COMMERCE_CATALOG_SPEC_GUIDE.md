# Specification Guide: Commerce Catalogs (`liferay/specs/commerce/`)

A Commerce Catalog specification describes one Liferay Commerce catalog and everything sold from it: the categories it uses, its specifications, option templates, products with their SKUs, prices, stock and images, the channel that sells it on a site with its payment methods, and the orders the demo shows in order lists. Write one when the demo shows a storefront, product search, ordering or account-specific prices. For editorial content about products (articles, guides), write a CMS Content specification instead.

Name the file after the catalog: `liferay/specs/commerce/<catalog-slug>-spec.md`. The commerce-agent builds everything from this file alone, so write every name, ERC, SKU, price and text out. Products must be industry-realistic: real product names, plausible part numbers, prices and specifications for the prospect's market, never "Product 1" or "lorem ipsum".

A revision of the spec can add and change items, but products, price lists and discounts it removes stay in Liferay: the builder does not delete them. <!-- covers catalog-management.removed-items-stay -->

---

## Mandatory Markdown Structure

### Build Target
*   **Output:** `liferay/commerce/<catalog-slug>/`, where the commerce-agent writes the product categories file (`categories.json`, when section 3 defines categories), the catalog file (`catalog.json`) and the product images it deploys.
*   **Depends on:** the site the channel sells on, the account groups that price lists and discounts target, the accounts and addresses that orders name, and the product and category pages, all by ERC. Account groups, accounts and their addresses are defined in a Users & Accounts spec and the pages in Page specs; this spec only refers to them. All are built before the catalog. <!-- covers catalog-management.channel-site-first --> <!-- covers catalog-management.account-groups-first --> <!-- covers catalog-management.order-accounts-first --> <!-- covers catalog-management.display-page-first -->

### 1. Catalog
*   **Name:** as administrators see it, e.g. `Everflow Spare Parts`.
*   **ERC:** stable External Reference Code (uppercase letters, digits, `_`), e.g. `EVERFLOW_SPARE_PARTS`. Every price list, product and channel in this spec refers to it. Every other ERC in this spec (channel, groups, specifications, options, products, SKUs, price lists, discounts, warehouses) is written the same way; every key (groups, specifications, options and option values) is lowercase letters, digits and `-`. <!-- covers catalog-management.erc-format -->
*   **Currency:** ISO 4217 code of an active commerce currency, e.g. `USD`, `EUR`. The catalog's base price list uses it. <!-- covers catalog-management.currency-iso -->
*   **Default Language:** BCP 47 code, e.g. `en-US`, `de-DE`. Localized values in this spec are keyed by these codes. <!-- covers catalog-management.catalog-languages -->
*   **Languages:** every further language that names and descriptions are translated into, or `None`.

### 2. Channel
*   **Name / ERC:** the channel, e.g. `Everflow Partner Portal` / `EVERFLOW_PARTNER_PORTAL`.
*   **Type:** `site` (the only channel type in a standard installation).
*   **Site:** the ERC of the site the storefront runs on, e.g. `EVERFLOW_SITE`.
*   **Currency:** ISO 4217 code; usually the catalog currency.
*   **Product Page:** the ERC of the site's content page with the Product Details widget, where product links open (its Page spec builds it first), or `None` when the demo never opens a product page or uses a default product display page template (a Page spec with Displays `L_COMMERCE_PRODUCT`), which navigation menus with product items need.
*   **Category Page:** the ERC of the site's content page that lists a category's products (Search Options and Product Search Results), where category links open (its Page spec builds it first), or `None` when the demo never opens a category page. Needs product categories (section 3).
*   **Payment Methods:** one row per payment engine (each engine at most once): engine (`money-order` for invoice or bank transfer, needs no provider account; `paypal`, `authorize-net`, `mercanet`, or the key of a payment integration microservice that plays the payment provider; a fee paid in one step uses one, see catalog-management's FEE_PAYMENT_GUIDE.md), name and description per language, active, priority. With one active method the checkout skips the payment step. `None` when the demo does not check out. <!-- covers catalog-management.payment-method-per-engine -->
*   **Settings Set in the UI:** business type (`B2C`, `B2B`, `B2X`), buyer and seller order approval workflows (`No Workflow` approves orders automatically), requested delivery date at checkout, guest checkout, shipping methods and tax calculation, only those the demo depends on. No API sets them: the commerce-agent reports them as steps for the User. There is no "paid automatically" setting; seeded orders carry their payment status (section 10).
*   **Tax Categories:** one row per tax category: ERC, name per language, description, or `None`. Products name them by ERC. <!-- covers catalog-management.tax-category-in-file -->

### 3. Categories
Products are classified with product categories, which this spec defines and the commerce-agent builds before the catalog. They live in the Global site, not in a Space: only there does Liferay open a category's storefront page (`/web/<site>/g/<category>`). Never put product categories in a Taxonomy spec; Taxonomy specs are for content in Spaces. <!-- covers catalog-management.category-vocabulary -->
*   **Vocabulary:** ERC (uppercase letters, digits and `_`, never starting with `L_`), name and description per language. <!-- covers catalog-management.product-category-erc -->
*   **Categories:** one row per category, parents before their children: ERC, parent ERC (or `None`), name per language, description. Keep the tree to at most three levels; storefront navigation and category filters are built from it. A category's page lists only the products assigned to it, so a product that a parent's page should list names the parent too (section 6). <!-- covers catalog-management.product-category-parents-first -->
*   **Guest View:** `yes` when guests and buyers browse the categories (the facet and category pages); `no` keeps them to administrators.
*   `None` for the whole section when the products have no categories.

### 4. Specifications
Specifications are the technical attributes shown on the product page and used as search facets.
*   **Specification Groups:** one row per group (Liferay calls them option categories): key (lowercase, `-`), ERC, title per language, priority. Groups order the specification table on the product page, e.g. `Dimensions`, `Performance`.
*   **Specifications:** one row per specification: key (lowercase, `-`), ERC, title per language, group key, facetable (yes when the storefront filters by it), visible, priority, and the unit written into values (e.g. `bar`, `mm`). <!-- covers catalog-management.key-format -->

### 5. Option Templates
Options are the choices a buyer makes (size, voltage, material). One block per option: key (lowercase, `-`), ERC, name per language, field type (`select`, `radio`, `checkbox`, `checkbox_multiple`, `numeric`, `text`, `date`), required, SKU contributor (yes when each combination of values is its own SKU), facetable, and every value as key (lowercase, `-`) + name per language + priority. Products reuse these templates; a product may limit or reprice values (section 6). A product's options and their price differences take effect only when the product first gets the option: a revision cannot change them for that product. <!-- covers catalog-management.option-field-types --> <!-- covers catalog-management.options-set-once --> <!-- covers catalog-management.price-differences-set-once -->

### 6. Products
One block per product, in the order the storefront should list them:
*   **Product ERC / Name:** e.g. `EVF_BV_200` / `BV-200 Stainless Ball Valve`, name per language.
*   **Type:** `simple` or `grouped` (a bundle of other products of this spec, listed by ERC and quantity). Every product, grouped ones included, has at least one SKU. <!-- covers catalog-management.product-types --> <!-- covers catalog-management.sku-required --> <!-- covers catalog-management.related-in-file -->
*   **Short Description / Description:** full text per language. The description may use simple HTML (paragraphs, lists, bold).
*   **URL:** friendly URL slug per language, e.g. `bv-200-stainless-ball-valve`.
*   **Categories:** category ERCs from section 3.
*   **Status:** `published` or `draft`. <!-- covers catalog-management.product-status -->
*   **Specifications:** one row per specification key with its value per language, including the unit.
*   **Options:** the option template keys the product uses, and per value any price difference (`+ 45.00`) when it does not have its own SKU.
*   **SKUs:** one row per SKU: SKU code (unique in the catalog, e.g. `BV-200-DN25-SS316`), SKU ERC, option values (option key: value key), base price, promotional price (or `-`), cost, GTIN or manufacturer part number if shown, weight, purchasable, and published. <!-- covers catalog-management.sku-unique -->
*   **Order Rules:** minimum, maximum and multiple order quantity, and allowed order quantities if fixed (e.g. `10, 25, 50`), or `default`.
*   **Shipping and Tax:** shippable (`no` for services, fees and downloads: the checkout then asks for no shipping address), free shipping, and the tax category ERC from section 2.
*   **Related Products:** ERCs of other products of this spec with the relation type (`related`, `up-sell`, `cross-sell`), or `None`. <!-- covers catalog-management.related-in-file -->

**Generated Products:** when the storefront needs more products than the demo shows one by one, the number of further products and the rules that shape them: the product ERC, SKU code and URL patterns (numbered, e.g. `EVF_GEN_001`, `EVF-GEN-001`), the share per category, the price range per category, the range of each specification's values, the options they use (or none: one SKU each), stock per warehouse, and the image brief, in the style of section 9. Generated products use real product names and part numbers for the prospect's market, never "Product 1" or "lorem ipsum", and keep every Demo Requirement true: a facet value that must return exactly 3 products, or a price an account must see, is never given to or changed by a generated product. `None` when every product is listed. <!-- covers catalog-management.generated-products -->

### 7. Prices
*   **Base Price List:** Liferay creates it with the catalog. The SKU base prices in section 6 fill it; state whether its prices are net or gross of tax.
*   **Further Price Lists:** one block per price list: name, ERC, type (`price-list` for regular prices or `contract` for negotiated account prices), net or gross, priority (higher wins when several apply), the account groups (ERC) and channels (ERC) it applies to, validity dates or `never expires`, and one row per SKU with its price and, for volume pricing, its tiers (minimum quantity + unit price, which every unit costs from that quantity on; each tier's minimum quantity is at least 2). <!-- covers catalog-management.price-list-types --> <!-- covers catalog-management.tier-min-quantity -->
*   **Promotions:** price lists of type `promotion`, written the same way, for time-limited reduced prices shown next to the regular price.
*   **Discounts:** one block per discount: title, ERC, what it applies to (`products`, `categories`, `skus`, `subtotal`, `total`, `shipping`) and the product, category or SKU ERCs, percentage or fixed amount (currency), maximum discount amount, coupon code or `None`, usage limit (`unlimited` or a number per account), account groups (ERC) and channels (ERC), and validity dates. <!-- covers catalog-management.discount-target --> <!-- covers catalog-management.discount-value -->
Write `None` for every subsection the demo does not use.

### 8. Inventory
*   **Warehouses:** one row per warehouse: name, ERC, address (street, city, postal code, ISO country code, region code), latitude/longitude, active, and the channels (ERC) it ships to. <!-- covers catalog-management.country-alpha2 -->
*   **Stock:** one row per SKU and warehouse with the quantity on hand. Use realistic numbers and include the states the demo shows (e.g. one SKU out of stock, one with fewer than 10 left).
*   **Availability Display:** per product or for all products: whether the storefront shows availability and stock quantity, whether back orders are allowed, and the low-stock threshold. At or below the threshold a SKU shows *Unavailable* and cannot be ordered, so for a "few left" state keep the threshold below that stock.
Write `None` when the demo does not show stock.

### 9. Product Images
One row per image: product ERC, file name (e.g. `bv-200-front.jpg`), the image brief (subject, angle, background, lighting and style, e.g. "BV-200 valve, three-quarter view, on seamless light grey background, studio lighting, photorealistic"), and which image is the main one (listed first). Product images are always square (1:1). The commerce-agent generates, compresses and attaches them. Keep the style identical across products so the catalog looks consistent. <!-- covers catalog-management.square-images -->

### 10. Orders
Orders the demo shows in order lists, account histories or dashboards, placed on the channel of section 2. One block per order: ERC, the account (ERC) that placed it, billing and shipping address ERCs of that account, the items (SKU and quantity, at least one), status (`completed`, `processing`, `pending`, `on-hold`, `cancelled` or `open` for a cart; there is no `shipped`), payment status (`paid`, `pending`, `authorized`, `failed`, `refunded`), order date, purchase order number, and the buyer who placed it (the email of a user of the Users & Accounts spec who buys for that account; order lists show them as *Submitted By*, otherwise the administrator). <!-- covers catalog-management.order-placed-by --> Prices are not written: the order takes the account's prices, tiers and discounts from sections 7. Items are fixed once the order exists; a revision can change status, payment status and purchase order number. Write `None` when the demo shows no orders. <!-- covers catalog-management.orders-need-channel --> <!-- covers catalog-management.order-items --> <!-- covers catalog-management.order-status -->

### Demo Requirements
Concrete outcomes the demo relies on, e.g. "the SKU `BV-200-DN25-SS316` costs 189.00 USD on the base price list and 164.43 USD for accounts in `EVERFLOW_GOLD_PARTNERS`", "filtering by `operating-pressure` = `40 bar` returns exactly 3 products", "the SKU `PMP-60-400V` shows Out of Stock".
