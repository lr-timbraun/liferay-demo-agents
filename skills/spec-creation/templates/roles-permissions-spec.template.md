---
id: SPEC-ROLE-[SLUG]
title: [Title]
type: roles-permissions
status: Planned
last_updated: YYYY-MM-DDTHH:MM:SSZ
---

# Specification: [Role Name]

## Build Target
*   **Output:** `liferay/roles/[slug]/`
*   **Depends on:** [Object / content structure ERCs, site or space ERCs, or `None`]

## 1. Definition
*   **Role Type:** [regular | site | organization | account | space] (fixed once built; another type needs a new role)
*   **Name:** [System name, e.g. Claims Reviewer]
*   **ERC:** [ROLE_ERC]
*   **Title:** [en-US: Title; de-DE: ...]
*   **Description:** [en-US: One sentence; de-DE: ...]

## 2. Permissions
| Resource | Resource Name | Actions | Scope |
| :--- | :--- | :--- | :--- |
| [Claim entries] | [object:OBJECT_ERC] | [VIEW, UPDATE] | [company | site:SITE_ERC | space:SPACE_ERC | own] |
| [Applications menu] | [90] | [VIEW_CONTROL_PANEL] | [company] |

## 3. Workflow Tasks
| Workflow Definition | Task Name |
| :--- | :--- |
| [Workflow name, or None] | [task name] |

## Demo Requirements
*   [Concrete, verifiable outcome the demo depends on, e.g. "a holder of this role sees the Approve action on claim entries", or `None`]

---

## Additional Instructions

## History
| Revision | Date | Author | Description of Changes |
| :--- | :--- | :--- | :--- |
| **v1.0** | YYYY-MM-DDTHH:MM:SSZ | Orchestrator | Initial specification draft |
