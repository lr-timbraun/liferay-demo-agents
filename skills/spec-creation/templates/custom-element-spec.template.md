---
id: SPEC-CUSTOM-ELEMENT-[SLUG]
title: [Title]
type: custom-element
status: Planned
last_updated: YYYY-MM-DDTHH:MM:SSZ
---

# Specification: [Extension Name]

## Build Target
*   **Output:** `liferay/client-extensions/[acme-element-name]/`
*   **Depends on:** [Objects, content structures, APIs and the Style Book it uses, by identifier, or `None`]

## 1. Identity
*   **ERC:** [acme-element-name] (project folder, `client-extension.yaml` key and HTML element name; lowercase words joined by `-`, at least two)
*   **Display Name:** [Name] ([one-line description])
*   **Friendly URL Mapping:** [acme-element-name]
*   **Instanceable:** [yes | no]
*   **Placement:** [widget category; application menu category and order, or `widget only`]

## 2. Properties
| Key | Allowed Values | Default | Effect |
| :--- | :--- | :--- | :--- |
| [view] | [compact, full] | [full] | [What it changes] |
| [entryErc] | [ERC of an entry, never its friendly URL] | [-] | [Which entry the element shows] |

*   **Modes Used by Pages:** [mode name: property values (settings of the one purpose), or `None`]

## 3. User Interface
*   **Views and Components:** [Screens and states, and the components on each]
*   **Layout and Styling:** [Layout per viewport; Style Book tokens]
*   **States:** [loading / empty / error / success: text for each]
*   **Texts:** [Every label, button and message per language]

## 4. Data and API Calls
| Method | Path | Purpose | Request Body | Response Fields Used |
| :--- | :--- | :--- | :--- | :--- |
| [GET] | [/o/c/pluralname?filter=...] | [Purpose] | [-] | [fields] |
| [POST] | [/o/c/pluralname] | [Purpose] | [fields and their sources; no `externalReferenceCode` (Liferay generates it)] | [fields] |

*   **Authentication:** [signed-in session (Liferay APIs) | microservice's user agent application ERC]
*   **Uploads:** [per upload: file name with a generated id before the original name; who must open it: owner / members / anyone, or `None`]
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
