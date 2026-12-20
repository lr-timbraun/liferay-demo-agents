---
id: AGT-administration
title: AGT Claims Viewer
type: roles-permissions
status: Planned
last_updated: 2026-12-20T00:00:00Z
---

# Specification: AGT Claims Viewer

## Build Target
*   **Output:** `liferay/roles/agt-claims-viewer/`
*   **Depends on:** object `ACME_CLAIM` (company-scoped custom object, already deployed)

## 1. Definition
*   **Role Type:** regular (fixed once built; another type needs a new role)
*   **Name:** AGT Claims Viewer
*   **ERC:** AGT_CLAIMS_VIEWER
*   **Title:** en-US: AGT Claims Viewer; de-DE: AGT Schadenmeldungen-Leser
*   **Description:** en-US: Views insurance claims without changing them.; de-DE: Sieht Schadenmeldungen ein, ohne sie zu ändern.

## 2. Permissions
| Resource | Resource Name | Actions | Scope |
| :--- | :--- | :--- | :--- |
| Claim entries | object:ACME_CLAIM | VIEW | company |
| Applications menu | 90 | VIEW_CONTROL_PANEL | company |

The Claim object has picklist fields (claim stage, priority); `VIEW` on the object includes reading them, so no picklist row is needed.

## 3. Workflow Tasks
| Workflow Definition | Task Name |
| :--- | :--- |
| None | |

## Demo Requirements
*   A holder of this role sees every Claim entry, including entries created later, with their stage and priority labels.
*   A holder of this role cannot update, delete or add Claim entries.

---

## Additional Instructions

## History

### v1.0 (2026-12-20, Orchestrator)
Initial specification.
