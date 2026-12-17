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
*   **Kind:** [content | file: accepted extensions, e.g. pdf, or any]
*   **Structure ERC:** [STRUCTURE_ERC]
*   **Space ERC:** [Space ERC], connected to [site ERCs]
*   **URL Separator:** [news] (items open at `/web/[site]/[news]/[space friendly URL]/[item URL title]`)
*   **Item Pages:** [yes: default display page template [page spec / DPT ERC] on [site ERCs] | no: items appear only in Collection Displays or mapped fields]

## 2. Fields
| Field Name | Label | Type | Required | Translated | Title |
| :--- | :--- | :--- | :--- | :--- | :--- |
| [headline] | [Headline] | [text (always text for the title)] | [yes] | [yes] | [yes] |

## 3. Content Items
| Item ERC | URL Title | [field name] (per language if needed) | [field name] | Categories / Tags |
| :--- | :--- | :--- | :--- | :--- |
| [ITEM_ERC] | [new-plant-opens, or `None`] | [value] | [value] | [CATEGORY_ERC of this Space; tag] |

*   **Image Files:** [per item: file name (jpg, jpeg, png, webp, gif or svg), and source in `liferay/input/` or a description to generate it; or `None`]
*   **Generated Items:** [count, ERC prefix, topics, share per category or field value, date ranges, text lengths, images; or `None`]
*   **Item Files (file types):** [per item: file name, and source in `liferay/input/` or a description to write it; or `None`]

## 4. Visibility
*   **Guest View:** [yes: visitors who are not signed in see the items | no: signed-in users only]
*   **Check As:** [user@domain: sees; guest: does not see]

## Demo Requirements
*   [Concrete, verifiable outcome the demo depends on, e.g. "at least 3 entries with status Overdue", or `None`]

---

## Additional Instructions

## History
| Revision | Date | Author | Description of Changes |
| :--- | :--- | :--- | :--- |
| **v1.0** | YYYY-MM-DDTHH:MM:SSZ | Orchestrator | Initial specification draft |
