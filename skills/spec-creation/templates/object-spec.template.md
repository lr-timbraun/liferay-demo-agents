---
id: SPEC-OBJECT-[SLUG]
title: [Title]
type: object
status: Planned
last_updated: YYYY-MM-DDTHH:MM:SSZ
---

# Specification: [Object Name]

## Build Target
*   **Output:** `liferay/objects/[object-erc]/`
*   **Depends on:** [Related object ERCs, accounts, users or roles, or `None`]

## 1. Definition
*   **Name:** [CamelCase name, e.g. SupportTicket]
*   **ERC:** [OBJECT_ERC]
*   **Label / Plural Label:** [en-US: Label / Labels; de-DE: ...]
*   **REST Path:** [/o/c/pluralname]
*   **Scope:** [company | site]
*   **URL Separator:** [tickets | None] (entries open at `/web/[site]/[tickets]/[entry URL title]`)
*   **Account Restricted:** [no | relationship field]
*   **Menu Placement:** [Menu category | hidden]
*   **Title Field:** [fieldName]
*   **Features:** [comments, categorization, localized fields, entry history, drafts: on/off]

## 2. Fields
| Field Name | Label (per language) | Type | Required | Searchable | Localized | Default | Picklist ERC |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| [fieldName] | [Label] | [Text] | [yes] | [yes] | [no] | [-] | [-] |

## 3. Picklists
### [PICKLIST_ERC]: [Picklist Name]
| Key | Label (per language) |
| :--- | :--- |
| [key] | [Label] |

## 4. Relationships
| Name | Type | Related Object / Entity | Parent Side | On Delete | Field in Entries |
| :--- | :--- | :--- | :--- | :--- | :--- |
| [relationshipName] | [one-to-many] | [OBJECT_ERC or User / Account] | [this / related] | [cascade] | [r_relationshipName_...Id] |

## 5. Permissions
| Role | View | Add | Update | Delete |
| :--- | :--- | :--- | :--- | :--- |
| [Role] | [yes] | [no] | [no] | [no] |

## 6. Entries
### Explicit Entries
| Entry ERC | Owner (email) | [fieldName] | [fieldName] | Related Entries (ERC) |
| :--- | :--- | :--- | :--- | :--- |
| [entry-erc] | [user@domain] | [value] | [value] | [-] |

### Generated Entries
*   **Count:** [number, or `None`]
*   **Distributions:** [field: share per value, e.g. status: 60% resolved, 30% open, 10% overdue]
*   **Date Ranges:** [field: range]
*   **Owners / Accounts:** [who the generated entries belong to]

### Demo-Day Dates
| Entry ERC | Field | Relative Value |
| :--- | :--- | :--- |
| [entry-erc, or `None`] | [dateField] | [today, today+N, today-N, optionally with HH:MM for DateTime fields] |

## Demo Requirements
*   [Concrete, verifiable outcome the demo depends on, e.g. "at least 3 entries with status Overdue", or `None`]

---

## Additional Instructions

## History
| Revision | Date | Author | Description of Changes |
| :--- | :--- | :--- | :--- |
| **v1.0** | YYYY-MM-DDTHH:MM:SSZ | Orchestrator | Initial specification draft |
