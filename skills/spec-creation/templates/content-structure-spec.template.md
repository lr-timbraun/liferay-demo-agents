---
id: SPEC-CONTENT-[SLUG]
title: [Structure Name]
type: content-structure
status: Planned
last_updated: YYYY-MM-DDTHH:MM:SSZ
---

# Specification: [Structure Name]

## Build Target
*   **Output:** `liferay/content/[structure-erc]/`
*   **Depends on:** [Deployed items this one uses, by identifier (ERC, key, URL), or `None`]

## 1. Structure Identity
*   **Structure Name:** [Display name]
*   **Structure ERC:** [STRUCTURE_ERC]
*   **Space ERC:** [Space ERC], connected to [site ERCs]
*   **URL Separator:** [news] (items open at `/web/[site]/[news]/[space friendly URL]/[item URL title]`)

## 2. Fields
| Field Name | Label | Type | Required | Translated | Title |
| :--- | :--- | :--- | :--- | :--- | :--- |
| [headline] | [Headline] | [text] | [yes] | [yes] | [yes] |

## 3. Content Items
| Item ERC | [field name] (per language if needed) | [field name] | Categories / Tags |
| :--- | :--- | :--- | :--- |
| [item-erc] | [value] | [value] | [VOCABULARY_ERC/CATEGORY_ERC; tag] |

*   **Image Files:** [image field value: source path or URL, alt text, Space folder, or `None`]
*   **Publication:** [published directly | workflow name]; [publish dates if they matter]

## 4. Visibility
*   [Guest can view all items / restricted to signed-in users]

## Demo Requirements
*   [Concrete, verifiable outcome the demo depends on, e.g. "at least 3 entries with status Overdue", or `None`]

---

## Additional Instructions

## History
| Revision | Date | Author | Description of Changes |
| :--- | :--- | :--- | :--- |
| **v1.0** | YYYY-MM-DDTHH:MM:SSZ | Orchestrator | Initial specification draft |
