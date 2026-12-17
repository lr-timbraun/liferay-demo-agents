---
id: SPEC-USERS-[SLUG]
title: [Title]
type: users-accounts
status: Planned
last_updated: YYYY-MM-DDTHH:MM:SSZ
---

# Specification: [Directory Name]

## Build Target
*   **Output:** `liferay/users/[slug]/`
*   **Depends on:** [Role ERCs, site ERCs and space ERCs the users join, or `None`]

## 1. Directory Settings
*   **Email Domain:** [acme-industries.com]
*   **Default Language:** [en-US]
*   **Demo Password:** [Shared password for all demo logins]
*   **Login Behavior:** No password change at first login, terms of use accepted, no password reminder question (set by the LDM instance; the builder only checks that every user can sign in).

## 2. Organizations
| Name | ERC | Parent ERC | Country | Region | Description |
| :--- | :--- | :--- | :--- | :--- | :--- |
| [Organization Name] | [ORG_ERC] | [- or PARENT_ORG_ERC] | [DE] | [BY or -] | [What it stands for] |

## 3. Accounts
### [Account Name]
*   **ERC:** [ACC_ERC]
*   **Type:** [business | person]
*   **Description:** [One sentence]
*   **Tax ID:** [Tax ID or -]
*   **Email Domains:** [account-domain.com (a regular domain, never .example, .test, .invalid, .localhost or .local) or -]
*   **Parent Account:** [ACC_ERC or -]
*   **Organizations:** [ORG_ERC, ... or -]

| Address ERC | Name | Type | Street | Postal Code | City | Region | Country | Default Billing | Default Shipping |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| [ADDR_ERC] | [Head Office] | [billing-and-shipping] | [Street 1] | [12345] | [City] | [BY] | [DE] | [yes] | [yes] |

### Account Groups
| Name | ERC | Description | Accounts (ERC) |
| :--- | :--- | :--- | :--- |
| [Gold Partners] | [AG_ERC] | [Accounts with contract prices] | [ACC_ERC, ...] |

## 4. User Groups
| Name | ERC | Description | Space Memberships (Space ERC: Role ERCs) |
| :--- | :--- | :--- | :--- |
| [Group Name] | [UG_ERC] | [Description] | [SPACE_ERC: L_ASSET_LIBRARY_MEMBER, or -] |

## 5. Users
| ERC | Given Name | Family Name | Email | Screen Name | Job Title | Language | Profile Image | Persona |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| [USR_ERC] | [Anna] | [Berger] | [anna.berger@domain] | [anna.berger] | [Job Title] | [en-US] | [anna-berger.jpg: portrait description, or -] | [Role in the story, or -] |

## 6. Memberships & Role Assignments
| User (Email) | Container Type | Container ERC | Roles (ERC) |
| :--- | :--- | :--- | :--- |
| [anna.berger@domain] | [regular | site | space | organization | account | user group] | [ERC or -] | [ROLE_ERC, ... (at least one for regular); - for plain membership; always - for user group] |

## Demo Requirements
*   [Concrete, verifiable outcome the demo depends on, e.g. "anna.berger@domain logs in with the Demo Password without any prompt", or `None`]

---

## Additional Instructions

## History
| Revision | Date | Author | Description of Changes |
| :--- | :--- | :--- | :--- |
| **v1.0** | YYYY-MM-DDTHH:MM:SSZ | Orchestrator | Initial specification draft |
