---
id: AGT-microservice
title: AGT Claim Triage
type: backend-action
status: Planned
last_updated: 2026-12-20T00:00:00Z
---

# Specification: AGT Claim Triage

## Build Target
*   **Output:** `liferay/client-extensions/agt-claim-triage/`
*   **Depends on:** object `ACME_CLAIM` (company-scoped custom object `Claim`, already deployed, REST path `/o/c/claims`) with its fields `claimedAmount` (PrecisionDecimal) and `priority` (picklist `ACME_CLAIM_PRIORITY`, keys `normal` and `high`, default `normal`)

## 1. Identity
*   **Project Name:** agt-claim-triage
*   **Display Name and Description:** AGT Claim Triage / Sets the priority of every new claim from its claimed amount.
*   **Runtime:** Python (FastAPI)

## 2. Triggers
| Extension ID | Type | Route | Trigger | Condition | Label (per language) | Error Message (per language) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| agt-claim-triage-on-add | objectAction | /claims/agt-triage | ACME_CLAIM, onAfterAdd; object action name `agtClaimTriage` | - | en_US: AGT Triage claim; de_DE: AGT Schadenmeldung priorisieren | en_US: The claim could not be triaged.; de_DE: Die Schadenmeldung konnte nicht priorisiert werden. |

The project serves only this handler and `GET /ready`: remove the template's other example functions (workflow action, validation rule) and its example custom route. Liferay does not wait for the answer of the object action and always shows it as successful; Verification names the log line.

## 3. Authorization
*   **OAuth2 Application:** agt-claim-triage-oaua (user agent)
*   **Scopes:** c_claim.everything
*   **Triggered By:** Anyone who can add a Claim entry

| Handler | Step | Call | Token | Why | Background Task Check |
| :--- | :--- | :--- | :--- | :--- | :--- |
| agt-claim-triage-on-add | Update the new claim's priority | PATCH /o/c/claims/{classPK} | caller | the user who added the claim may edit it | - |

*   **Service Application:** None
*   **Entry Access:** agt-claim-triage-on-add: the token of the user who added the claim; it writes only that claim, which its creator may update (the Administrator in this demo).
*   **External Credentials:** None

## 4. Input
| Handler | Field | Type | Used For | Compared With Previous Value |
| :--- | :--- | :--- | :--- | :--- |
| agt-claim-triage-on-add | classPK | Long | id of the new claim, for the update | no |
| agt-claim-triage-on-add | claimedAmount | Decimal (from `objectEntry.values`) | decides the priority | no |
| agt-claim-triage-on-add | priority | Picklist key (from `objectEntry.values`) | skips the write when it already has the result | no |

*   **Fetched Data:** None

## 5. Logic
1.  Read `claimedAmount`; a missing or empty value counts as 0.
2.  `claimedAmount` >= 5000 sets `priority` to `high`; any lower amount sets `priority` to `normal`.
3.  Write `priority` only when it differs from the value the claim already has.
*   **Loop Guard:** the handler runs only on `onAfterAdd`, so its own update does not trigger it again; it writes only `priority`, and only when the value changes.

| claimedAmount | Result |
| :--- | :--- |
| 4999.99 or less, or empty | priority = normal |
| 5000.00 or more | priority = high |

## 6. Outputs
*   **Field Updates:** ACME_CLAIM.priority = `high` if `claimedAmount` >= 5000, else `normal`
*   **Created Entries:** None
*   **Workflow Transitions:** None
*   **Notifications:** None

### External Calls
| System | Method and URL | Request Body | Response | Mode |
| :--- | :--- | :--- | :--- | :--- |
| None | - | - | - | - |

## 7. Error Handling
| Failure | Behavior | Log Message |
| :--- | :--- | :--- |
| The token does not verify | Answer 401, no update | `AGT triage refused: invalid token` |
| `claimedAmount` is not a number | Treat it as 0 (priority `normal`) and continue | `AGT triage claim {id}: claimedAmount '{value}' is not a number, using 0` |
| The PATCH fails (any HTTP error) | No retry, the claim keeps its priority | `AGT triage claim {id} failed: HTTP {status}` |

## 8. Verification
*   **Log Line:** `AGT triage claim {id}: amount {claimedAmount} -> priority {priority}` when it writes; `AGT triage claim {id}: priority already {priority}` when it skips the write
*   **Visible Result:** a new Claim with a claimed amount of 7500 shows Priority "High" a few seconds after it is saved; one of 1200 keeps "Normal".
*   **Health Route:** GET /ready returns 200

## Demo Requirements
*   The object action `agtClaimTriage` on `ACME_CLAIM` is active and runs the function `agt-claim-triage-on-add` on add.
*   Adding a claim with `claimedAmount` 7500 sets its `priority` to `high` within 10 seconds.
*   The deploy script reports `deployed and verified`.

---

## Additional Instructions

## History

### v1.0 (2026-12-20, Orchestrator)
Initial specification.
