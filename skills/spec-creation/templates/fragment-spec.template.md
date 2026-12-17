---
id: SPEC-FRAGMENT-[SLUG]
title: [Title]
type: fragment
status: Planned
last_updated: YYYY-MM-DDTHH:MM:SSZ
---

# Specification: [Fragment Name]

## Build Target
*   **Output:** `liferay/fragments/[set-key]/[fragment-key]/`
*   **Depends on:** [The site spec that creates the design library; objects, content structures, APIs and the Style Book it uses, by identifier]

## 1. Identity
*   **Fragment Set:** [set-key] ([Set Display Name]; description: [Description]; design library: [DESIGN_LIBRARY_ERC])
*   **Fragment Key:** [fragment-key]
*   **Display Name:** [Name in the site's default language]
*   **Form Input:** [field types it fills, e.g. `select`; only for a custom form input, otherwise delete this line]

## 2. Design
*   **Layout:** [Structure per viewport]
*   **Styling:** [Style Book tokens for colors, spacing, typography, radius; hover, focus, animation]
*   **Visual Reference:** [Description, and path in liferay/input/ if any; a design to look at only, its images are set by the page]
*   **Embedded Widgets:** [widget alias or portlet id, never Sign-In, `asset-list`, `web-content` or `rss`; or `None`]
*   **Site Header:** [logo image editable in a link to the site home, `navigationMenuSelector` field, sign-in and sign-out links; header fragments only, otherwise delete this line]

## 3. Editables
| Editable ID | Type | Shows | Default Content (site's default language) |
| :--- | :--- | :--- | :--- |
| [title] | [text] | [Headline] | [Real text] |
| [image] | [image] | [Photo or logo; background it sits on: Style Book token] | [Neutral placeholder; the page sets the real image] |

*   **Drop Zones:** [drop zone id: what belongs in it, or `None`]

## 4. Configuration
| Field Name | Label | Type | Localizable | Options | Default |
| :--- | :--- | :--- | :--- | :--- | :--- |
| [fieldName] | [Label] | [select] | [no] | [option-a, option-b] | [option-a] |

## 5. Data
*   **Source:** [REST path after /o (e.g. /c/tickets) with filter, sort and page size, or `None`]
*   **Fields Shown:** [response field: where and how it is formatted]
*   **Audience:** [signed-in user specific? what guests see]
*   **Empty and Error States:** [texts, each an editable or a Liferay translation key]

## 6. Behavior
*   [Client-side interactions, keyboard and screen-reader behavior, or `None`]

## Demo Requirements
*   [Concrete, verifiable outcome the demo depends on, e.g. "at least 3 entries with status Overdue", or `None`]

---

## Additional Instructions

## History
| Revision | Date | Author | Description of Changes |
| :--- | :--- | :--- | :--- |
| **v1.0** | YYYY-MM-DDTHH:MM:SSZ | Orchestrator | Initial specification draft |
