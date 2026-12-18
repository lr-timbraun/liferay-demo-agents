---
id: SPEC-COLLECTION-[SLUG]
title: [Title]
type: collection
status: Planned
last_updated: YYYY-MM-DDTHH:MM:SSZ
---

# Specification: [Collection Title]

## Build Target
*   **Output:** `liferay/collections/[slug]/`
*   **Built by:** [content-agent | object-agent]
*   **Depends on:** [Site or Space ERC; structure or object ERC; Space ERCs; items, tags, categories, picklists by ERC]

## 1. Collection Identity
*   **Title:** [Title, unique in its site or Space]
*   **ERC:** [COLLECTION_ERC]
*   **Type:** [dynamic | manual]

## 2. Source and Scope
*   **Items:** [structure STRUCTURE_ERC | site-scoped object OBJECT_ERC]
*   **Lives In:** [site SITE_ERC | Space SPACE_ERC]
*   **Spaces:** [SPACE_ERC, SPACE_ERC | -]

## 3. Filter Rules
| # | Field | Operator | Value | Match |
| :--- | :--- | :--- | :--- | :--- |
| 1 | [featured] | - | [true] | - |
| 2 | [publishedOn] | [ge] | [past-year] | - |
| 3 | [tags] | [not-contains] | [internal] | [any] |

*   **Searchable fields this Collection needs:** [publishedOn (structure STRUCTURE_ERC) | None]

## 4. Sort Order
| Level | Field | Direction |
| :--- | :--- | :--- |
| 1 | [publishedOn] | [desc] |
| 2 | [title] | [asc] |

## 5. Hand-Picked Items
| # | Item ERC | Space ERC |
| :--- | :--- | :--- |
| 1 | [ITEM_ERC or -] | [SPACE_ERC or -] |

## Demo Requirements
*   [Lists ITEM_ERC_1, ITEM_ERC_2, ITEM_ERC_3 in this order]

---

## Additional Instructions

## History
| Revision | Date | Author | Description of Changes |
| :--- | :--- | :--- | :--- |
| **v1.0** | YYYY-MM-DDTHH:MM:SSZ | Orchestrator | Initial specification draft |
