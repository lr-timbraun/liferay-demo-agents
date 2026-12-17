---
name: catalog-management
description: Creates or updates one Liferay Commerce catalog - channel, specifications, option templates, products with SKUs, images and categories, price lists with tier prices, discounts, warehouses and stock - from a catalog file deployed and verified by a script.
---

# Skill: Commerce Catalog

## Description
A catalog and everything sold from it is described in a **catalog file** (`liferay/commerce/<catalog-slug>/catalog.json`) and deployed by `scripts/deploy_catalog.py`. The script creates or updates everything by external reference code, in dependency order, and reads the result back.

## STRICT EXECUTION PROTOCOL (MANDATORY READS)

Before writing a catalog file, read:
- **[references/CATALOG_FILE_REFERENCE.md](references/CATALOG_FILE_REFERENCE.md)**: the file format.
- **[templates/catalog.json](templates/catalog.json)**: the example.

Never create catalog items with hand-written API calls: the script handles Liferay's pitfalls (SKU upserts, option values that cannot be re-sent, base price lists with generated codes, associations that need numeric ids).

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

The site (channel), the Space taxonomy holding the product categories, and the account groups that prices and discounts target must exist first; the script stops and names what is missing.

## Available Resources
- Deployment script: `scripts/deploy_catalog.py`
- File format: `references/CATALOG_FILE_REFERENCE.md`
- Example: `templates/catalog.json` (with `templates/bv-300-front.png`, `templates/gasket-set.png`)
