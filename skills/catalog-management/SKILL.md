---
name: catalog-management
description: Creates or updates one Liferay Commerce catalog - channel with payment methods and product page, tax categories, specifications, option templates, products with SKUs, images, categories and shipping and tax settings, price lists with tier prices, discounts, warehouses, stock and orders - from a catalog file deployed and verified by a script.
---

# Skill: Commerce Catalog

## Description
A catalog and everything sold from it is described in a **catalog file** (`liferay/commerce/<catalog-slug>/catalog.json`) and deployed by `scripts/deploy_catalog.py`. The script creates or updates everything by external reference code, in dependency order, and reads the result back.

## STRICT EXECUTION PROTOCOL (MANDATORY READS)

Before writing a catalog file, read:
- **[references/CATALOG_FILE_REFERENCE.md](references/CATALOG_FILE_REFERENCE.md)**: the file format.
- **[templates/catalog.json](templates/catalog.json)**: the example.

Never create catalog items or orders with hand-written API calls: the script handles Liferay's pitfalls (SKU upserts, option values that cannot be re-sent, base price lists with generated codes, associations that need numeric ids, shipping settings that only `/configuration` reads truthfully, orders that lose their prices or totals when created or updated the wrong way).

## Workflow

1. **Write the catalog file** from the Commerce Catalog specification: every ERC, SKU, price, text and quantity exactly as the spec states.
2. **Product images:** generate each image the spec briefs with the `generate-images` skill (square, 1K, compressed JPEG) and save it next to the catalog file under the name the catalog file uses. <!-- skill-rule catalog-management.square-images -->
3. **Validate offline:**
   ```
   python <skill_dir>/scripts/deploy_catalog.py liferay/commerce/<catalog-slug>/catalog.json --check
   ```
   Fix every reported problem; the script lists them all at once.
4. **Deploy** (from the workspace root), the same command without `--check`. Success ends with `deployed and verified`. Any other outcome is a failure: report the script's message, do not work around it with manual API calls.

**Generated products:** when the spec asks for generated products, write them into the catalog file too, with the ERC, SKU code and URL patterns the spec gives (`EVF_GEN_001`). You may produce them with a small generator script of your own, kept in the catalog's folder; only `deploy_catalog.py` talks to Liferay. Names, part numbers, specifications and prices are realistic for the prospect's market, never "Product 1" or "lorem ipsum"; generate the images the spec briefs. Check the spec's Demo Requirements (facet counts, account prices) against the result. <!-- skill-rule catalog-management.generated-products -->

The site (channel), the Space taxonomy holding the product categories, the account groups that prices and discounts target, the accounts and addresses that orders name (users file, user-permission-management skill), and the product page the channel opens products on (page-creation skill) must exist first; the script stops and names what is missing.

**Channel settings without an API** (business type, order approval workflows, requested delivery date, guest checkout, shipping methods, tax calculations): the file reference lists them with their place in the UI. When the spec asks for one, deploy everything else and name the step for the User in your report's `Open:` line.

## Storefront

What a storefront page needs, verified on 2026.Q4.3 (build the pages with the page-creation skill):
- **Product list:** the Product Search Results widget lists nothing until a search runs. Put the Search Options widget with `allowEmptySearches` `"true"` on the same page, and the Category Facet with the category Space's vocabulary next to it for filtering.
- **Product page:** a page with the Product Details widget, named as the channel's `productDisplayPage`; product links answer 404 without it. A site's default product display page template (page-creation, `"displays": "L_COMMERCE_PRODUCT"`) replaces it for product links and is what navigation menus need for product items: build that instead when the demo has a menu with products or designs its product page.
- **Buyers:** each user sees the prices of their account's account groups. A person account's buyer also needs Account Administrator on that account (users file), or adding to the cart fails with 403.
- **Stock:** a SKU at or below its `lowStockThreshold` shows *Unavailable*, and so does a SKU without stock in any warehouse of the channel; the available quantity is the stock minus what open orders have booked.
- **Changed `shippable`:** carts keep the value of the moment an item was added; remove those items or carts after changing it.

## Available Resources
- Deployment script: `scripts/deploy_catalog.py`
- File format: `references/CATALOG_FILE_REFERENCE.md`
- A fee paid in one step through a mock payment provider (catalog, payment integration microservice, custom element): `references/FEE_PAYMENT_GUIDE.md`
- Example: `templates/catalog.json` (with `templates/bv-300-front.png`, `templates/gasket-set.png`); its orders name the accounts `EVERFLOW_ACC_HOFMANN` and `EVERFLOW_ACC_LENA_WOLF` of a users file.
