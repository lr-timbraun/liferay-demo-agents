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
*   **Display Name:** [en-US: Name; de-DE: ...]
*   **Fragment Type:** [component | input]

## 2. Design
*   **Layout:** [Structure per viewport]
*   **Styling:** [Style Book tokens for colors, spacing, typography, radius; hover, focus, animation]
*   **Visual Reference:** [Description, and path in liferay/input/ if any]

## 3. Editables
| Editable ID | Type | Shows | Default Content (per language) |
| :--- | :--- | :--- | :--- |
| [title] | [text] | [Headline] | [en-US: Real text; de-DE: ...] |

*   **Drop Zones:** [drop zone id: what belongs in it, or `None`]

## 4. Configuration
| Field Name | Label | Type | Options | Default |
| :--- | :--- | :--- | :--- | :--- |
| [fieldName] | [Label] | [select] | [option-a, option-b] | [option-a] |

## 5. Data
*   **Source:** [REST path with filter, sort and page size, or `None`]
*   **Fields Shown:** [response field: where and how it is formatted]
*   **Audience:** [signed-in user specific? what guests see]
*   **Empty and Error States:** [texts]

## 6. Form Input
*   [Accepted field types, control, label, help text, validation, or `None`]

## 7. Behavior
*   [Client-side interactions, keyboard and screen-reader behavior, or `None`]

## Demo Requirements
*   [Concrete, verifiable outcome the demo depends on, e.g. "at least 3 entries with status Overdue", or `None`]

---

## Additional Instructions

## History
| Revision | Date | Author | Description of Changes |
| :--- | :--- | :--- | :--- |
| **v1.0** | YYYY-MM-DDTHH:MM:SSZ | Orchestrator | Initial specification draft |
