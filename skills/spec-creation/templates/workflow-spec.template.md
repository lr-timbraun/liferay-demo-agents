---
id: SPEC-WORKFLOW-[SLUG]
title: [Title]
type: workflow
status: Planned
last_updated: YYYY-MM-DDTHH:MM:SSZ
---

# Specification: [Workflow Name]

## Build Target
*   **Output:** `liferay/workflows/[workflow-name]/`
*   **Depends on:** [Roles and the object or content structure it is attached to, by identifier]

## 1. Identity
*   **Workflow Name:** [workflow-name]
*   **Title and Description:** [en-US: Title, description; de-DE: ...]
*   **Applies To:** [Object ERC | content structure ERC in Space ERC | asset type], in [site or Space]

## 2. Nodes
| Node Name | Type | Label (per language) | Purpose |
| :--- | :--- | :--- | :--- |
| [created] | [state, initial] | [Created] | [Purpose] |
| [review] | [task] | [Review] | [Purpose] |
| [approved] | [state, terminal] | [Approved] | [Purpose] |

## 3. Task Assignments
| Task Node | Assigned To | Role Type |
| :--- | :--- | :--- |
| [review] | [Role name / user email / creator] | [regular / site / organization / account / -] |

## 4. Transitions
| From | Transition Name | Button Label (per language) | To | Default |
| :--- | :--- | :--- | :--- | :--- |
| [review] | [approve] | [Approve] | [approved] | [yes] |

## 5. Actions and Notifications
| Node | On | Action (exact values) | Notify | Channel | Message (per language) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| [approved] | [entry] | [Set status to approved] | [creator] | [in-app] | [Full text with placeholders] |

## 6. Timers and Escalation
*   [Task node: deadline and what happens when it expires, or `None`]

## Demo Requirements
*   [Concrete, verifiable outcome the demo depends on, e.g. "at least 3 entries with status Overdue", or `None`]

---

## Additional Instructions

## History
| Revision | Date | Author | Description of Changes |
| :--- | :--- | :--- | :--- |
| **v1.0** | YYYY-MM-DDTHH:MM:SSZ | Orchestrator | Initial specification draft |
