---
name: catalog-management
description: Creates or updates one Liferay Commerce catalog - product categories in the Global site, channel with payment methods, product and category pages, tax categories, specifications, option templates, products with SKUs, images, categories and shipping and tax settings, price lists with tier prices, discounts, warehouses, stock and orders - from a catalog file deployed and verified by a script.
---

# Skill: Commerce Catalog

## Description
A catalog and everything sold from it is described in a **catalog file** (`liferay/commerce/<catalog-slug>/catalog.json`) and deployed by `scripts/deploy_catalog.py`. The categories that classify its products are described in a **product categories file** (`liferay/commerce/<catalog-slug>/categories.json`) and deployed by `scripts/deploy_product_categories.py` into the Global site, before the catalog. Both scripts create or update everything by external reference code, in dependency order, and read the result back.

## STRICT EXECUTION PROTOCOL (MANDATORY READS)

Before writing a catalog file, read:
- **[references/CATALOG_FILE_REFERENCE.md](references/CATALOG_FILE_REFERENCE.md)**: the file format.
- **[templates/catalog.json](templates/catalog.json)**: the example.
- When the spec defines product categories: **[references/PRODUCT_CATEGORIES_FILE_REFERENCE.md](references/PRODUCT_CATEGORIES_FILE_REFERENCE.md)** and **[templates/categories.json](templates/categories.json)**.

Never create catalog items or orders with hand-written API calls: the script handles Liferay's pitfalls (SKU upserts, option values that cannot be re-sent, base price lists with generated codes, associations that need numeric ids, shipping settings that only `/configuration` reads truthfully, orders that lose their prices or totals when created or updated the wrong way).

## Workflow

1. **Product categories** (when the spec defines them): write the product categories file, check it with `python <skill_dir>/scripts/deploy_product_categories.py liferay/commerce/<catalog-slug>/categories.json --check`, then deploy it with the same command without `--check`. Product categories live only in the Global site and are built only this way, never with the liferay-content skill's taxonomy script: categories in a Space have no storefront category page.
2. **Write the catalog file** from the Commerce Catalog specification: every ERC, SKU, price, text and quantity exactly as the spec states; `categoryVocabulary` names the vocabulary of step 1.
3. **Product images:** generate each image the spec briefs with the `generate-images` skill (square, 1K, compressed JPEG) and save it next to the catalog file under the name the catalog file uses. <!-- skill-rule catalog-management.square-images -->
4. **Validate offline:**
   ```
   python <skill_dir>/scripts/deploy_catalog.py liferay/commerce/<catalog-slug>/catalog.json --check
   ```
   Fix every reported problem; the script lists them all at once.
5. **Deploy** (from the workspace root), the same command without `--check`. Success ends with `deployed and verified`. Any other outcome is a failure: report the script's message, do not work around it with manual API calls.

**Read-only check:** `--verify` (on `deploy_catalog.py` and `deploy_product_categories.py`) checks the file, then reads every item it describes back by its ERC and compares it with the file the same way a deploy run does, writing nothing. `deploy_catalog.py --verify` covers the catalog and base price list, the channel with its payment methods and display pages, tax categories, specification groups and specifications, option templates and their values, products (names, short descriptions, type, status, specification values, categories, options, related and grouped products, images by their stored content, shipping, tax, order rules and availability) with their SKUs (code, prices, cost, weight, options), price lists with prices, tier prices, channels and account groups, discounts with their targets and limits, warehouses with their channels, stock and orders (status, payment status, purchase order number, author, item quantities). `deploy_product_categories.py --verify` covers the vocabulary, the categories' names and parents and Guest and User VIEW. Each difference is printed with the item, the field, the value found and the value expected; the script exits 1 when anything differs or is missing, and ends with `Nothing was changed.` when everything matches. Ids, dates, generated keys and computed amounts (order totals, unit prices) are not compared, nor are descriptions, URLs, validity dates and order dates and addresses, which Liferay rewrites or converts. Orders move on in a demo: an order whose status changed since the deploy shows up as a difference until the demo is restored.

**Generated products:** when the spec asks for generated products, write them into the catalog file too, with the ERC, SKU code and URL patterns the spec gives (`ACME_GEN_001`). You may produce them with a small generator script of your own, kept in the catalog's folder; only `deploy_catalog.py` talks to Liferay. Names, part numbers, specifications and prices are realistic for the prospect's market, never "Product 1" or "lorem ipsum"; generate the images the spec briefs. Check the spec's Demo Requirements (facet counts, account prices) against the result. <!-- skill-rule catalog-management.generated-products -->

The site (channel), the account groups that prices and discounts target, the accounts and addresses that orders name (users file, user-permission-management skill), and the product and category pages the channel opens (page-creation skill) must exist first; the script stops and names what is missing.

**Channel settings without an API** (business type, order approval workflows, requested delivery date, guest checkout, shipping methods, tax calculations): the file reference lists them with their place in the UI. When the spec asks for one, deploy everything else and name the step for the User in your report's `Open:` line.

## Storefront

What a storefront page needs, verified on 2026.Q4.3 (build the pages with the page-creation skill):
- **Product list:** the Product Search Results widget lists nothing until a search runs. Put the Search Options widget with `allowEmptySearches` `"true"` on the same page, and the Category Facet with `groupVocabularyExternalReferenceCodes` `"L_GLOBAL&&<categoryVocabulary>"` next to it for filtering (`L_GLOBAL` is the Global site's ERC).
- **Product page:** a page with the Product Details widget, named as the channel's `productDisplayPage`; product links answer 404 without it. A site's default product display page template (page-creation, `"displays": "L_COMMERCE_PRODUCT"`) replaces it for product links and is what navigation menus need for product items: build that instead when the demo has a menu with products or designs its product page.
- **Category page:** a page with Search Options (`allowEmptySearches` `"true"`) and Product Search Results, named as the channel's `categoryDisplayPage`. On `/web/<site>/g/<category>` the results list that category's products; a parent category lists only the products assigned to it. Navigation menus link a category with a `productCategory` item (space-site-management).
- **Buyers:** each user sees the prices of their account's account groups. A person account's buyer also needs Account Administrator on that account (users file), or adding to the cart fails with 403.
- **Stock:** a SKU at or below its `lowStockThreshold` shows *Unavailable*, and so does a SKU without stock in any warehouse of the channel; the available quantity is the stock minus what open orders have booked.
- **Changed `shippable`:** carts keep the value of the moment an item was added; remove those items or carts after changing it.

## Available Resources
- Deployment scripts: `scripts/deploy_catalog.py`, `scripts/deploy_product_categories.py`
- File formats: `references/CATALOG_FILE_REFERENCE.md`, `references/PRODUCT_CATEGORIES_FILE_REFERENCE.md`
- A fee paid in one step through a mock payment provider (catalog, payment integration microservice, custom element): `references/FEE_PAYMENT_GUIDE.md`
- Examples: `templates/categories.json`, the product categories `templates/catalog.json` uses; `templates/catalog.json` (with `templates/bv-300-front.png`, `templates/gasket-set.png`): the common case, two products with one SKU each, stock and the channel; options, specifications, price lists, discounts and orders are described in `references/CATALOG_FILE_REFERENCE.md`. Its channel opens categories on the page `acme-category` of the page-creation skill's examples, which also has the site's product display page template.
