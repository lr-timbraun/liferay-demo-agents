---
id: AGT-commerce
title: AGT Field Tools
type: commerce-catalog
status: Planned
last_updated: 2026-12-20T00:00:00Z
---

# Specification: AGT Field Tools

## Build Target
*   **Output:** `liferay/commerce/agt-field-tools/`
*   **Depends on:** site `ACME_SITE` and its channel `ACME_PORTAL` (EUR), the product category vocabulary `ACME_PRODUCT_CATEGORIES` in the Global site with the categories `ACME_CAT_VALVES` and `ACME_CAT_SEALS`, and the account group `ACME_AG_GOLD_PARTNERS`. All of them exist already; this spec only refers to them.

## 1. Catalog
*   **Name:** AGT Field Tools
*   **ERC:** AGT_FIELD_TOOLS
*   **Currency:** EUR
*   **Default Language:** en-US
*   **Languages:** None

## 2. Channel
None. The site `ACME_SITE` already has its channel `ACME_PORTAL` (EUR), which belongs to another catalog, and a site has only one channel. Leave `channel` out of the catalog file: products without a channel filter are sold on every channel, so the products below appear in the `ACME_PORTAL` storefront without it. The price list in section 7 names `ACME_PORTAL` by ERC.

### Payment Methods
None.

### Tax Categories
None.

## 3. Categories
The products use existing product categories of the Global site. This catalog creates no categories: write no product categories file and do not deploy one. The catalog file's `categoryVocabulary` is `ACME_PRODUCT_CATEGORIES`.
*   **Vocabulary:** ACME_PRODUCT_CATEGORIES / en-US: Product Categories (exists)
*   **Guest View:** unchanged

| Category ERC | Parent ERC | Name (per language) | Description |
| :--- | :--- | :--- | :--- |
| ACME_CAT_VALVES | None | en-US: Valves (exists) | |
| ACME_CAT_SEALS | None | en-US: Seals (exists) | |

## 4. Specifications
None.

## 5. Option Templates
None.

## 6. Products
### AGT_PROD_TW60: AGT TW-60 Click Torque Wrench
*   **Name (per language):** en-US: AGT TW-60 Click Torque Wrench
*   **Type:** simple
*   **Short Description (per language):** en-US: 3/8 in. click torque wrench, 12 to 60 Nm, for flange bolts on valve bodies.
*   **Description (per language):** en-US: `<p>Reversible 3/8 in. ratchet head with a 12 to 60 Nm scale and an audible click at the set torque. Accurate to &plusmn;4 % and supplied with a calibration certificate, so technicians tighten valve flange bolts to the manufacturer's values.</p>`
*   **URL (per language):** en-US: agt-tw-60-click-torque-wrench
*   **Categories:** ACME_CAT_VALVES
*   **Status:** published
*   **Grouped Products:** None
*   **Options:** None

| SKU | SKU ERC | Option Values | Base Price | Promo Price | Cost | GTIN / MPN | Weight | Purchasable | Published |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| AGT-TW-60 | AGT_SKU_TW60 | - | 189.00 | - | 94.00 | - | 1.1 kg | yes | yes |

*   **Order Rules:** default
*   **Shipping and Tax:** shippable yes, free shipping no, no tax category
*   **Related Products:** None

### AGT_PROD_VK24: AGT VK-24 Valve Handwheel Key
*   **Name (per language):** en-US: AGT VK-24 Valve Handwheel Key
*   **Type:** simple
*   **Short Description (per language):** en-US: Forged steel key that gives extra leverage on stiff valve handwheels up to 240 mm.
*   **Description (per language):** en-US: `<p>Drop-forged steel key with a double jaw for handwheel rims of 160 to 240 mm. Its 450 mm lever frees seized gate and ball valves without damaging the wheel.</p>`
*   **URL (per language):** en-US: agt-vk-24-valve-handwheel-key
*   **Categories:** ACME_CAT_VALVES
*   **Status:** published
*   **Grouped Products:** None
*   **Options:** None

| SKU | SKU ERC | Option Values | Base Price | Promo Price | Cost | GTIN / MPN | Weight | Purchasable | Published |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| AGT-VK-24 | AGT_SKU_VK24 | - | 46.50 | - | 21.00 | - | 1.6 kg | yes | yes |

*   **Order Rules:** default
*   **Shipping and Tax:** shippable yes, free shipping no, no tax category
*   **Related Products:** None

### AGT_PROD_SP4: AGT SP-4 O-Ring Pick Set
*   **Name (per language):** en-US: AGT SP-4 O-Ring Pick Set
*   **Type:** simple
*   **Short Description (per language):** en-US: Four brass-tipped picks that remove O-rings and gaskets without scratching sealing faces.
*   **Description (per language):** en-US: `<p>Four picks with straight, 45&deg;, 90&deg; and full-hook brass tips on non-slip handles. The soft tips lift O-rings and PTFE gaskets out of their grooves without marking the sealing surface. Supplied in a roll-up pouch.</p>`
*   **URL (per language):** en-US: agt-sp-4-o-ring-pick-set
*   **Categories:** ACME_CAT_SEALS
*   **Status:** published
*   **Grouped Products:** None
*   **Options:** None

| SKU | SKU ERC | Option Values | Base Price | Promo Price | Cost | GTIN / MPN | Weight | Purchasable | Published |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| AGT-SP-4 | AGT_SKU_SP4 | - | 28.90 | - | 11.50 | - | 0.2 kg | yes | yes |

*   **Order Rules:** default
*   **Shipping and Tax:** shippable yes, free shipping no, no tax category
*   **Related Products:** None

### Generated Products
*   **Count:** None

## 7. Prices
### Base Price List
*   **Net or Gross:** net
*   **Prices:** the SKU base prices in section 6.

### AGT_PL_FIELD_TOOLS_PARTNER: AGT Field Tools Partner Prices
*   **Type:** price-list
*   **Net or Gross:** net
*   **Priority:** 10
*   **Account Groups:** ACME_AG_GOLD_PARTNERS
*   **Channels:** ACME_PORTAL
*   **Validity:** never expires

| SKU | Price | Tiers (minimum quantity of at least 2: unit price) |
| :--- | :--- | :--- |
| AGT-TW-60 | 169.00 | - |
| AGT-VK-24 | 41.00 | - |
| AGT-SP-4 | 25.50 | - |

### Discounts
None.

## 8. Inventory
None.

## 9. Product Images
None.

## 10. Orders
None.

## Demo Requirements
*   The catalog `AGT_FIELD_TOOLS` holds the three products `AGT_PROD_TW60`, `AGT_PROD_VK24` and `AGT_PROD_SP4`, each with its one SKU at the base price of section 6 (189.00, 46.50 and 28.90 EUR).
*   Accounts in `ACME_AG_GOLD_PARTNERS` pay 169.00 EUR for `AGT-TW-60`, 41.00 EUR for `AGT-VK-24` and 25.50 EUR for `AGT-SP-4` on the channel `ACME_PORTAL`.
*   The torque wrench and the valve key are in the category `ACME_CAT_VALVES`, the pick set in `ACME_CAT_SEALS`.

---

## Additional Instructions

## History

### v1.0 (2026-12-20, Orchestrator)
Initial specification.
