---
id: SPEC-CATALOG-[SLUG]
title: [Title]
type: commerce-catalog
status: Planned
last_updated: YYYY-MM-DDTHH:MM:SSZ
---

# Specification: [Catalog Name]

## Build Target
*   **Output:** `liferay/commerce/[catalog-slug]/`
*   **Depends on:** [Site ERC, account group ERCs, account ERCs of the orders, product page ERC, category page ERC]

## 1. Catalog
*   **Name:** [Catalog name]
*   **ERC:** [CATALOG_ERC]
*   **Currency:** [USD | EUR | ...]
*   **Default Language:** [en-US]
*   **Languages:** [de-DE, ... | None]

## 2. Channel
*   **Name / ERC:** [Channel name] / [CHANNEL_ERC]
*   **Type:** site
*   **Site:** [SITE_ERC]
*   **Currency:** [USD]
*   **Product Page:** [page ERC | None]
*   **Category Page:** [page ERC | None]
*   **Settings Set in the UI:** [business type B2C / B2B / B2X, order approval workflow, requested delivery date, guest checkout, shipping method, tax calculation | None]

### Payment Methods
| Engine | Name (per language) | Description (per language) | Active | Priority |
| :--- | :--- | :--- | :--- | :--- |
| [money-order] | [en-US: Invoice] | [en-US: Pay within 30 days by bank transfer.] | [yes] | [1] |

### Tax Categories
| Tax Category ERC | Name (per language) | Description |
| :--- | :--- | :--- |
| [TAX_CATEGORY_ERC] | [en-US: Standard rate] | [19 % VAT] |

## 3. Categories
Product categories in the Global site, built before the catalog; products below name them by ERC.
*   **Vocabulary:** [VOCABULARY_ERC] / [en-US: Product Categories] / [description]
*   **Guest View:** [yes | no]

| Category ERC | Parent ERC | Name (per language) | Description |
| :--- | :--- | :--- | :--- |
| [CATEGORY_ERC] | [None] | [en-US: Valves] | [Ball, gate and check valves.] |
| [CHILD_CATEGORY_ERC] | [CATEGORY_ERC] | [en-US: Ball Valves] | [] |

## 4. Specifications
### Specification Groups
| Key | ERC | Title (per language) | Priority |
| :--- | :--- | :--- | :--- |
| [group-key] | [GROUP_ERC] | [en-US: Title] | [1] |

### Specifications
| Key | ERC | Title (per language) | Group Key | Facetable | Visible | Priority | Unit |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| [spec-key] | [SPEC_ERC] | [en-US: Title] | [group-key] | [yes] | [yes] | [1] | [bar / mm / -] |

## 5. Option Templates
### [option-key]: [Option Name]
*   **ERC:** [OPTION_ERC]
*   **Name (per language):** [en-US: Name]
*   **Field Type:** [select | radio | checkbox | checkbox_multiple | numeric | text | date]
*   **Required / SKU Contributor / Facetable:** [yes / yes / yes]

| Value Key | Name (per language) | Priority |
| :--- | :--- | :--- |
| [value-key] | [en-US: Name] | [1] |

## 6. Products
### [PRODUCT_ERC]: [Product Name]
*   **Name (per language):** [en-US: Name]
*   **Type:** [simple | grouped] (both need at least one SKU below)
*   **Short Description (per language):** [Full text]
*   **Description (per language):** [Full text, simple HTML allowed]
*   **URL (per language):** [product-url-slug]
*   **Categories:** [CATEGORY_ERC, ...]
*   **Status:** [published | draft]
*   **Grouped Products:** [PRODUCT_ERC of this spec x quantity, ... | None]

| Specification Key | Value (per language) |
| :--- | :--- |
| [spec-key] | [en-US: 40 bar] |

*   **Options:** [option-key (value-key: price difference or `own SKU`), ... | None] (fixed once the product has the option)

| SKU | SKU ERC | Option Values | Base Price | Promo Price | Cost | GTIN / MPN | Weight | Purchasable | Published |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| [SKU-CODE] | [SKU_ERC] | [option-key: value-key] | [189.00] | [-] | [92.00] | [-] | [1.4 kg] | [yes] | [yes] |

*   **Order Rules:** [min / max / multiple quantity, allowed quantities | default]
*   **Shipping and Tax:** [shippable yes / no, free shipping yes / no, TAX_CATEGORY_ERC]
*   **Related Products:** [PRODUCT_ERC of this spec (related / up-sell / cross-sell), ... | None]

### Generated Products
*   **Count:** [number, or `None`]
*   **ERC, SKU and URL Patterns:** [EVF_GEN_001, EVF-GEN-001, evf-gen-001]
*   **Categories and Prices:** [CATEGORY_ERC: share, price range]
*   **Specifications and Options:** [spec-key: value range; options used, or one SKU each]
*   **Stock:** [per warehouse: quantity range]
*   **Images:** [shared style brief, as in section 9]

## 7. Prices
### Base Price List
*   **Net or Gross:** [net | gross]
*   **Prices:** the SKU base prices in section 6.

### [PRICE_LIST_ERC]: [Price List Name]
*   **Type:** [price-list | contract | promotion]
*   **Net or Gross:** [net | gross]
*   **Priority:** [10]
*   **Account Groups:** [ACCOUNT_GROUP_ERC, ... | all]
*   **Channels:** [CHANNEL_ERC, ... | all]
*   **Validity:** [YYYY-MM-DD to YYYY-MM-DD | never expires]

| SKU | Price | Tiers (minimum quantity of at least 2: unit price) |
| :--- | :--- | :--- |
| [SKU-CODE] | [164.43] | [25: 158.00; 100: 149.00 | -] |

### Discounts
| Discount ERC | Title | Applies To (ERCs) | Amount | Max Amount | Coupon Code | Usage Limit | Account Groups | Channels | Validity |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| [DISCOUNT_ERC] | [Title] | [categories: CATEGORY_ERC] | [10%] | [-] | [None] | [unlimited] | [ACCOUNT_GROUP_ERC] | [CHANNEL_ERC] | [never expires] |

## 8. Inventory
### Warehouses
| Warehouse ERC | Name | Address | Latitude / Longitude | Active | Channels |
| :--- | :--- | :--- | :--- | :--- | :--- |
| [WAREHOUSE_ERC] | [Name] | [Street, Postal Code City, Region Code, Country ISO Code] | [lat / long] | [yes] | [CHANNEL_ERC] |

### Stock
| SKU | Warehouse ERC | Quantity |
| :--- | :--- | :--- |
| [SKU-CODE] | [WAREHOUSE_ERC] | [240] |

### Availability Display
*   **Show Availability / Stock Quantity:** [yes / no]
*   **Back Orders:** [allowed | not allowed]
*   **Low-Stock Threshold:** [10 | None]

## 9. Product Images
Product images are always square (1:1).

| Product ERC | File Name | Brief | Main |
| :--- | :--- | :--- | :--- |
| [PRODUCT_ERC] | [bv-200-front.jpg] | [Subject, angle, background, lighting, style] | [yes] |

## 10. Orders
### [ORDER_ERC]
*   **Account:** [ACCOUNT_ERC]
*   **Billing / Shipping Address:** [ADDRESS_ERC / ADDRESS_ERC]
*   **Status / Payment Status:** [completed | processing | pending | on-hold | cancelled | open] / [paid | pending | authorized | failed | refunded]
*   **Order Date:** [YYYY-MM-DD]
*   **Purchase Order Number:** [PO-2026-0815 | None]
*   **Placed By:** [buyer's email from the Users & Accounts spec | None]

| SKU | Quantity |
| :--- | :--- |
| [SKU-CODE] | [30] |

## Demo Requirements
*   [Concrete, verifiable outcome the demo depends on, e.g. "SKU BV-200-DN25-SS316 costs 164.43 USD for accounts in EVERFLOW_GOLD_PARTNERS", or `None`]

---

## Additional Instructions

## History
| Revision | Date | Author | Description of Changes |
| :--- | :--- | :--- | :--- |
| **v1.0** | YYYY-MM-DDTHH:MM:SSZ | Orchestrator | Initial specification draft |
