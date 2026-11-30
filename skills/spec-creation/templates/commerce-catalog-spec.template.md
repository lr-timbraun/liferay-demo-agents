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
*   **Depends on:** [Site friendly URL, account group ERCs, or `None`]

## 1. Catalog
*   **Name:** [Catalog name]
*   **ERC:** [CATALOG_ERC]
*   **Currency:** [USD | EUR | ...]
*   **Default Language:** [en_US]
*   **Languages:** [de_DE, ... | None]

## 2. Channel
*   **Name / ERC:** [Channel name] / [CHANNEL_ERC]
*   **Type:** site
*   **Site:** [/site-friendly-url]
*   **Currency:** [USD]
*   **Product Visibility:** [all products | product ERCs]

## 3. Categories
### [VOCABULARY_ERC]: [Vocabulary Name] (Global site)
| Category ERC | Name (per language) | Parent Category ERC |
| :--- | :--- | :--- |
| [CATEGORY_ERC] | [en_US: Name] | [-] |

## 4. Specifications
### Specification Groups
| Key | ERC | Title (per language) | Priority |
| :--- | :--- | :--- | :--- |
| [group-key] | [GROUP_ERC] | [en_US: Title] | [1] |

### Specifications
| Key | ERC | Title (per language) | Group Key | Facetable | Visible | Priority | Unit |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| [spec-key] | [SPEC_ERC] | [en_US: Title] | [group-key] | [yes] | [yes] | [1] | [bar / mm / -] |

## 5. Option Templates
### [option-key]: [Option Name]
*   **ERC:** [OPTION_ERC]
*   **Name (per language):** [en_US: Name]
*   **Field Type:** [select | radio | checkbox | checkbox_multiple | numeric | text | date]
*   **Required / SKU Contributor / Facetable:** [yes / yes / yes]

| Value Key | Name (per language) | Priority |
| :--- | :--- | :--- |
| [value-key] | [en_US: Name] | [1] |

## 6. Products
### [PRODUCT_ERC]: [Product Name]
*   **Name (per language):** [en_US: Name]
*   **Type:** [simple | grouped | virtual]
*   **Short Description (per language):** [Full text]
*   **Description (per language):** [Full text, simple HTML allowed]
*   **URL (per language):** [product-url-slug]
*   **Categories:** [CATEGORY_ERC, ...]
*   **Status:** [published | draft]
*   **Grouped Products:** [PRODUCT_ERC x quantity, ... | None]

| Specification Key | Value (per language) |
| :--- | :--- |
| [spec-key] | [en_US: 40 bar] |

*   **Options:** [option-key (value-key: price difference or `own SKU`), ... | None]

| SKU | SKU ERC | Option Values | Base Price | Promo Price | Cost | GTIN / MPN | Weight | Purchasable | Published |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| [SKU-CODE] | [SKU_ERC] | [option-key: value-key] | [189.00] | [-] | [92.00] | [-] | [1.4 kg] | [yes] | [yes] |

*   **Order Rules:** [min / max / multiple quantity, allowed quantities | default]
*   **Related Products:** [PRODUCT_ERC (related / up-sell / cross-sell), ... | None]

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

| SKU | Price | Tiers (minimum quantity: unit price) |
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
| Product ERC | Image | Brief | Aspect Ratio | Main |
| :--- | :--- | :--- | :--- | :--- |
| [PRODUCT_ERC] | [1] | [Subject, angle, background, lighting, style] | [1:1] | [yes] |

## Demo Requirements
*   [Concrete, verifiable outcome the demo depends on, e.g. "SKU BV-200-DN25-SS316 costs 164.43 USD for accounts in EVERFLOW_GOLD_PARTNERS", or `None`]

---

## Additional Instructions

## History
| Revision | Date | Author | Description of Changes |
| :--- | :--- | :--- | :--- |
| **v1.0** | YYYY-MM-DDTHH:MM:SSZ | Orchestrator | Initial specification draft |
