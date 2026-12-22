---
id: SPEC-PAGE-[SLUG]
title: [Page Name]
type: page-assembly
status: Planned
last_updated: YYYY-MM-DDTHH:MM:SSZ
---

# Specification: [Page Name]

## Build Target
*   **Output:** `liferay/specs/pages/[page-erc].layout.json`
*   **Depends on:** [Master page / fragment set / client extension / Style Book / content structure / object that must be deployed first, by identifier]

## 1. Page Identity
*   **Page Type:** [Master Page | Content Page | Display Page Template | Utility Page: kind (Login, ErrorCode404, ...), default yes/no]
*   **Site ERC:** [Site ERC]
*   **Page ERC:** [Page ERC]
*   **Page Name:** [Name, per language if needed]
*   **Friendly URL:** [/url, per language if needed; content pages only]
*   **Master Page ERC:** [the site's Master Page ERC; required for content pages and display page templates, never the blank master]
*   **Displays:** [Object or content structure ERC, or L_COMMERCE_PRODUCT for commerce products; default template: yes | no; display page templates only]
*   **Style Book Key:** [master page: the site's default Style Book key; other pages: a key only when the page must differ from its master page, otherwise `Master page`]
*   **Global CSS / JS:** [master pages only: global CSS and JS client extension ids for the whole site, or `None`]
*   **Navigation:** [parent page ERC or top level; shown in | hidden from navigation; content pages only]
*   **View Permissions:** [everyone | signed-in users | role names]
*   **Check As:** [email: sees | guest: does not see; content pages only]

## 2. Page Structure
| Section | Building Blocks (top to bottom) | Content & Styling |
| :--- | :--- | :--- |
| [Section] | [Container / Grid / fragment key / widget / client extension id] | [Texts, links, images, Style Book tokens] |

## 3. Dynamic Content
| Section | Content Structure or Object ERC | Space ERC (CMS content) | Item ERC (single item only) | Fields Shown | Items / Columns |
| :--- | :--- | :--- | :--- | :--- | :--- |
| [Section] | [ERC] | [Space ERC or -] | [Item ERC or -] | [Field names] | [Count / columns] |

## 4. Forms
[Forms that create object entries, or `None`. One table per form.]
*   **Object ERC:** [custom object the form creates entries of]
*   **After Submit:** [message | page ERC (+ message) | external URL | message replacing the form]
*   **Submitted By:** [demo users by role | guests (Guest add permission in the object spec)]

| Input | Form Fragment | Object Field | Label / Help Text | Required |
| :--- | :--- | :--- | :--- | :--- |
| [Input] | [INPUTS-text-input] | [field name] | [Label / help text] | [object requires it / form makes it required / no] |
| Submit | INPUTS-submit-button | - | [Button text] | - |

## Demo Requirements
*   [Concrete, verifiable outcome the demo depends on, e.g. "at least 3 entries with status Overdue", or `None`]

---

## Additional Instructions

## History

### v1.0 (YYYY-MM-DD, Orchestrator)
Initial specification.
