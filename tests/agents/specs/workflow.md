---
id: AGT-workflow
title: AGT Two-Step Review
type: workflow
status: Planned
last_updated: 2026-12-20T00:00:00Z
---

# Specification: AGT Two-Step Review

## Build Target
*   **Output:** `liferay/workflows/agt-two-step-review/` (`workflow.xml` and `workflow.json`)
*   **Depends on:** the regular role `Claims Reviewer` (ERC `ACME_CLAIMS_REVIEWER`, held by `anna.berger@acme-industries.com`, already deployed) and Liferay's built-in site role `Site Administrator`. No backend actions, no content structures, no Spaces.

## 1. Identity
*   **Workflow Name:** agt-two-step-review
*   **Title and Description:** en-US: AGT Two-Step Review; de-DE: AGT Zweistufige Prüfung. A claims reviewer checks each submission first, then a site administrator gives the final approval; either can send it back to its creator.
*   **Applies To:** nothing yet. The workflow is deployed and published without links: `workflow.json` has `"links": []`. No object links it and no content structure is linked to it.

| Structure ERC | Space ERC |
| :--- | :--- |
| None | |

## 2. Nodes
| Node Name | Type | Label (per language, tasks) | Purpose |
| :--- | :--- | :--- | :--- |
| created | state, initial | - | The item is submitted. |
| first-review | task | en-US: First Review; de-DE: Erste Prüfung | A claims reviewer checks the submission. |
| second-review | task | en-US: Final Approval; de-DE: Endfreigabe | A site administrator gives the final approval. |
| revise | task | en-US: Revise Submission; de-DE: Einreichung überarbeiten | The creator revises a sent-back item and resubmits it, or withdraws it. |
| approved | state, end | - | The item is approved. |
| rejected | state, end | - | The creator withdrew the item. |

## 3. Task Assignments
| Task Node | Assigned To | Role Type |
| :--- | :--- | :--- |
| first-review | Claims Reviewer | regular |
| second-review | Site Administrator | site |
| revise | creator (the item's creator) | - |

## 4. Transitions
| From | Transition Name | Button Label (per language) | To | Default |
| :--- | :--- | :--- | :--- | :--- |
| created | submit | - | first-review | yes |
| first-review | approve | en-US: Approve; de-DE: Freigeben | second-review | yes |
| first-review | reject | en-US: Send Back; de-DE: Zurücksenden | revise | no |
| second-review | approve | en-US: Approve; de-DE: Freigeben | approved | yes |
| second-review | reject | en-US: Send Back; de-DE: Zurücksenden | revise | no |
| revise | resubmit | en-US: Resubmit; de-DE: Erneut einreichen | first-review | yes |
| revise | withdraw | en-US: Withdraw; de-DE: Zurückziehen | rejected | no |

## 5. Actions and Notifications
| Node | When | Action (status, backend action ERC) | Notify | Channel | Message (main language) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| revise | assigned | status denied, then pending (the item stays pending while the creator revises it) | creator | in-app | Your ${entryType} was sent back<#if taskComments?has_content>: ${taskComments}</#if>. Please revise and resubmit it. |
| approved | entry | status approved | creator | in-app | Your ${entryType} passed both reviews and is approved. |
| rejected | entry | status denied | - | - | - |

The main language is en-US. Both messages use FreeMarker; `taskComments` is guarded as shown because it is not always set.

## 6. Timers and Escalation
*   None

## 7. Seed States
None: nothing is linked to the workflow, so no item is seeded into it.

| Step | Transitions | Status |
| :--- | :--- | :--- |
| None | | |

## Demo Requirements
*   The workflow `agt-two-step-review` is published (active) with the title "AGT Two-Step Review" and appears in Process Builder.
*   An item that goes through it reaches a "First Review" task for every holder of Claims Reviewer, then a "Final Approval" task for Site Administrators.
*   "Send Back" in either review gives the item's creator a "Revise Submission" task and an in-app notification; approving the final review sends the creator an in-app notification.
*   The deploy script ends with `deployed and verified`.

---

## Additional Instructions
*   Do not link the workflow to any content structure or object: the ACME content structures already have their workflows, and a structure has only one workflow per Space.

## History

### v1.0 (2026-12-20, Orchestrator)
Initial specification.
