---
id: SPEC-NAVIGATION-[SLUG]
title: [Title]
type: navigation-menu
status: Planned
last_updated: YYYY-MM-DDTHH:MM:SSZ
---

# Specification: [Menu Name]

## Build Target
*   **Output:** `liferay/navigation/[slug]/`
*   **Depends on:** [Site ERC; page ERCs; content structure or object ERCs with item ERCs and Space ERCs; vocabulary ERCs; display page template ERCs]

## 1. Menu Identity
*   **Name:** [Main Navigation]
*   **ERC:** [MENU_ERC]
*   **Site ERC:** [SITE_ERC]
*   **Menu Role:** [Primary | Secondary | Social | None]
*   **Add New Pages:** [yes | no]

## 2. Item Tree
| # | Item ERC | Type | Target | Label (per language) | New Tab |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | [ITEM_ERC] | [Page] | [page ERC] | [page name] | - |
| 2 | [ITEM_ERC] | [Submenu] | - | [en-US: Services; de-DE: Leistungen] | - |
| 2.1 | [ITEM_ERC] | [Page] | [page ERC] | [en-US: ...; de-DE: ...] | - |
| 2.2 | [ITEM_ERC] | [Content item] | [STRUCTURE_ERC / ITEM_ERC in SPACE_ERC] | [en-US: ...] | - |
| 3 | [ITEM_ERC] | [Vocabulary] | [VOCABULARY_ERC in SPACE_ERC; vocabulary level shown: yes / no] | [en-US: ...] | - |
| 4 | [ITEM_ERC] | [URL] | [https://...] | [en-US: ...] | [yes] |

## 3. Visibility
| Audience | Items Shown |
| :--- | :--- |
| [Guest] | [1, 2, 2.1, 4] |
| [Signed-in user / role] | [all] |

## Demo Requirements
*   [Concrete, verifiable outcome the demo depends on, e.g. "Services opens a dropdown with 3 entries", or `None`]

---

## Additional Instructions

## History
| Revision | Date | Author | Description of Changes |
| :--- | :--- | :--- | :--- |
| **v1.0** | YYYY-MM-DDTHH:MM:SSZ | Orchestrator | Initial specification draft |
