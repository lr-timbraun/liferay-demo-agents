---
id: SPEC-CUSTOM-ELEMENT-[SLUG]
title: [Title]
type: custom-element
status: Planned
last_updated: YYYY-MM-DDTHH:MM:SSZ
---

# Specification: [Extension Name]

## Build Target
*   **Output:** `liferay/client-extensions/[project-name]/`
*   **Depends on:** [Objects, content structures, APIs and the Style Book it uses, by identifier, or `None`]

## 1. Identity
*   **Project Name:** [project-name]
*   **Extension ID:** [extension-id]
*   **Display Name:** [Name] ([one-line description])
*   **HTML Element Name:** [acme-element-name]
*   **Friendly URL Mapping:** [acme-element-name]
*   **Instanceable:** [yes | no]
*   **Placement:** [widget category; application menu category and order, or `widget only`]

## 2. Properties
| Key | Allowed Values | Default | Effect |
| :--- | :--- | :--- | :--- |
| [view] | [compact, full] | [full] | [What it changes] |

*   **Modes Used by Pages:** [mode name: property values, or `None`]

## 3. User Interface
*   **Views and Components:** [Screens and states, and the components on each]
*   **Layout and Styling:** [Layout per viewport; Style Book tokens]
*   **States:** [loading / empty / error / success: text for each]
*   **Texts:** [Every label, button and message per language]

## 4. Data and API Calls
| Method | Path | Purpose | Request Body | Response Fields Used |
| :--- | :--- | :--- | :--- | :--- |
| [GET] | [/o/c/pluralname?filter=...] | [Purpose] | [-] | [fields] |

*   **Authentication:** [signed-in session (Liferay APIs) | microservice's user agent application ERC]
*   **Guest View:** [What a guest sees]

## 5. Behavior
*   [Interactions, validation, events, navigation, what happens after a write, or `None`]

## Demo Requirements
*   [Concrete, verifiable outcome the demo depends on, e.g. "at least 3 entries with status Overdue", or `None`]

---

## Additional Instructions

## History
| Revision | Date | Author | Description of Changes |
| :--- | :--- | :--- | :--- |
| **v1.0** | YYYY-MM-DDTHH:MM:SSZ | Orchestrator | Initial specification draft |
