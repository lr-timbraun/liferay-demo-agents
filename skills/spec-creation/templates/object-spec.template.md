---
id: SPEC-OBJECT-[SLUG]
title: [Title]
type: object
status: Planned
last_updated: YYYY-MM-DDTHH:MM:SSZ
---

# Specification: [Object Name]

## Build Target
*   **Output:** `liferay/objects/[object-erc]/` (`definition.json`, `entries.json`, `demo-day.json`)
*   **Depends on:** [Related object ERCs, the workflow, users who own entries and their role, accounts, or `None`]

## 1. Definition
*   **Name:** [CamelCase name, e.g. SupportTicket]
*   **ERC:** [OBJECT_ERC]
*   **Label / Plural Label:** [en-US: Label / Labels; de-DE: ...]
*   **REST Path:** [/o/c/pluralname]
*   **Scope:** [company | site]
*   **URL Separator:** [tickets | None] (entries open at `/web/[site]/[tickets]/[entry URL title]`)
*   **Account Restricted:** [no | yes (relationship from Account in section 4)]
*   **Menu Placement:** [Menu category | hidden]
*   **Title Field:** [fieldName]
*   **Features:** [comments, categorization, translated entry texts, entry history: on/off]
*   **Workflow:** [Single Approver | workflow spec name | None]

## 2. Fields
| Field Name | Label (per language) | Type | Required | Searchable | Translated | Default | Picklist ERC / Settings |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| [fieldName] | [Label] | [Text] | [yes] | [yes] | [no] | [- (Picklist: a key)] | [Picklist ERC; Attachment: extensions, MB, page form upload; PhoneNumber: user picks country or fixed country; DateTime: viewer's time zone or as entered; AutoIncrement: start, prefix; or -] |

## 3. Picklists
### [PICKLIST_ERC]: [Picklist Name]
| Key (letters and digits) | Label (per language) |
| :--- | :--- |
| [key] | [Label] |

## 4. Relationships
| Name | Type | Parent | Child | On Delete |
| :--- | :--- | :--- | :--- | :--- |
| [customerTickets] | [one-to-many] | [OBJECT_ERC or Account] | [this object] | [cascade] |

## 5. Validation Rules
| Name | Condition | Error Message (per language) |
| :--- | :--- | :--- |
| [Amount limit, or `None`] | [amount <= 10000] | [Amounts above 10,000 need a purchase order.] |

## 6. Permissions
| Role | View | Add | Update | Delete | Download Files |
| :--- | :--- | :--- | :--- | :--- | :--- |
| [Role] | [yes] | [no] | [no] | [no] | [-] |

## 7. Entries
### Explicit Entries
| Entry ERC | Owner (email) | [fieldName] | [fieldName] | Parents / Related Entries (ERC) | Workflow |
| :--- | :--- | :--- | :--- | :--- | :--- |
| [entry-erc] | [user@domain] | [value] | [value] | [customerTickets: CUSTOMER_ERC] | [approve -> approved / waits for review] |

### Generated Entries
*   **Count:** [number, or `None`]
*   **Distributions:** [field: share per value, e.g. stage: 60% resolved, 30% open, 10% overdue]
*   **Date Ranges:** [field: range]
*   **Owners / Accounts:** [who the generated entries belong to]

### Demo-Day Dates
| Entry ERC | Field | Relative Value |
| :--- | :--- | :--- |
| [entry-erc, or `None`] | [dateField] | [today, today+N, today-N, optionally with HH:MM for DateTime fields] |

## Demo Requirements
*   [Concrete, verifiable outcome the demo depends on, e.g. "at least 3 entries in stage overdue", or `None`]

---

## Additional Instructions

## History
| Revision | Date | Author | Description of Changes |
| :--- | :--- | :--- | :--- |
| **v1.0** | YYYY-MM-DDTHH:MM:SSZ | Orchestrator | Initial specification draft |
