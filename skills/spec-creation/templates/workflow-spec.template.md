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
*   **Depends on:** [Roles and users it assigns or notifies; backend actions by ERC; content structure and Space for CMS content]

## 1. Identity
*   **Workflow Name:** [workflow-name]
*   **Title and Description:** [en-US: Title; de-DE: Titel]. [One description sentence.]
*   **Applies To:** [Objects: object ERC (linked by the object spec) | CMS: one row per structure and Space; for all content of a Space, one row for every structure used in it]

| Structure ERC | Space ERC |
| :--- | :--- |
| [ACME_NEWS] | [ACME_NEWSROOM] |

## 2. Nodes
| Node Name | Type | Label (per language, tasks) | Purpose |
| :--- | :--- | :--- | :--- |
| [created] | [state, initial] | - | [Purpose] |
| [review] | [task] | [en-US: Review; de-DE: Prüfen] | [Purpose] |
| [approved] | [state, end] | - | [Purpose] |
| [rejected] | [state, end] | - | [Purpose] |

## 3. Task Assignments
| Task Node | Assigned To | Role Type |
| :--- | :--- | :--- |
| [review] | [Role name / user email / creator] | [regular / site / depot / -] |

## 4. Transitions
| From | Transition Name | Button Label (per language) | To | Default |
| :--- | :--- | :--- | :--- | :--- |
| [created] | [submit] | - | [review] | [yes] |
| [review] | [approve] | [en-US: Approve; de-DE: Freigeben] | [approved] | [yes] |
| [review] | [reject] | [en-US: Reject; de-DE: Ablehnen] | [rejected] | [no] |

## 5. Actions and Notifications
| Node | When | Action (status, backend action ERC) | Notify | Channel | Message (main language) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| [review] | [assigned] | - | [assignees] | [in-app] | [Full text; may name the item type, the user who acted last, the task's node name, the reviewer's comment] |
| [approved] | [entry] | [status approved] | [creator] | [in-app] | [Full text] |
| [rejected] | [entry] | [status denied] | - | - | - |

## 6. Timers and Escalation
*   [Task node: after how long, repeating or not, reminder (to whom, text) or reassignment (to whom), or `None`]

## 7. Seed States
[Object entries: any step, by transitions. CMS items: only approved (saved before the workflow is linked) or waiting at the first task (saved after it).]

| Step | Transitions | Status |
| :--- | :--- | :--- |
| [approved] | [approve] | [approved] |
| [waiting for review] | - | [pending] |

## Demo Requirements
*   [Concrete, verifiable outcome the demo depends on, or `None`]

---

## Additional Instructions

## History

### v1.0 (YYYY-MM-DD, Orchestrator)
Initial specification.
