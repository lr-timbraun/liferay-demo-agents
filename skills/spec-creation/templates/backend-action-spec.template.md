---
id: SPEC-ACTION-[SLUG]
title: [Title]
type: backend-action
status: Planned
last_updated: YYYY-MM-DDTHH:MM:SSZ
---

# Specification: [Backend Action Name]

## Build Target
*   **Output:** `liferay/client-extensions/[project-name]/`
*   **Depends on:** [Object ERCs, workflow names, roles, users or notification template ERCs, or `None`]

## 1. Identity
*   **Project Name:** [project-name]
*   **Display Name and Description:** [Display name] / [One-line description]
*   **Runtime:** [Spring Boot 3 (Java 21) | Python (FastAPI)]

## 2. Triggers
| Extension ID | Type | Route | Trigger | Condition | Label (per language) | Error Message (per language) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| [project-name-on-add] | [objectAction] | [/object/entry-added] | [OBJECT_ERC, onAfterAdd] | [status == "submitted" / -] | [en_US: Label] | [-] |
| [project-name-review] | [workflowAction] | [/workflow/review] | [workflow-name, node [review], on entry; then transition [approve / None]] | [-] | [-] | [-] |
| [project-name-limit] | [objectValidationRule] | [/object/validate] | [OBJECT_ERC, rule ERC [OBJECT_LIMIT]] | [-] | [en_US: Label] | [en_US: Message shown when the save is blocked] |

## 3. Authorization
*   **OAuth2 Application:** [project-name]-oaua (user agent)
*   **Scopes:** [c_objectname.everything, Liferay.Headless.Admin.Workflow.everything, ...]
*   **External Credentials:** [ENV_VARIABLE_NAME, ... | None]

## 4. Input
| Handler | Field | Type | Used For | Compared With Previous Value |
| :--- | :--- | :--- | :--- | :--- |
| [extension-id] | [fieldName] | [Decimal] | [Purpose in the logic] | [yes / no] |

*   **Fetched Data:** [Related entry, account or user and the fields used | None]

## 5. Logic
1.  [Rule with exact thresholds, formulas and values]
2.  [Rule]
*   **Loop Guard:** [Condition under which the handler stops without writing | None]

| [Input A] | [Input B] | Result |
| :--- | :--- | :--- |
| [value] | [value] | [field = value] |

## 6. Outputs
*   **Field Updates:** [OBJECT_ERC.fieldName = value or formula | None]
*   **Created Entries:** [OBJECT_ERC with every field value and the relationship to the triggering entry | None]
*   **Workflow Transitions:** [transition name, comment text | None]
*   **Notifications:** [Recipient, channel, full text per language, sent via notification template ERC or mocked | None]

### External Calls
| System | Method and URL | Request Body | Response | Mode |
| :--- | :--- | :--- | :--- | :--- |
| [System name] | [POST https://...] | [JSON written out] | [JSON written out] | [mocked / real public endpoint] |

## 7. Error Handling
| Failure | Behavior | Log Message |
| :--- | :--- | :--- |
| [External call times out after 5 s] | [Write status = scoringFailed, no other changes] | [Exact text with placeholders] |

## 8. Verification
*   **Log Line:** [Exact text per handler, with placeholders]
*   **Visible Result:** [Field value, created entry or workflow task the presenter sees]
*   **Health Route:** [GET /ready returns 200]

## Demo Requirements
*   [Concrete, verifiable outcome the demo depends on, e.g. "a claim of 12500.00 gets riskLevel high within 5 seconds", or `None`]

---

## Additional Instructions

## History
| Revision | Date | Author | Description of Changes |
| :--- | :--- | :--- | :--- |
| **v1.0** | YYYY-MM-DDTHH:MM:SSZ | Orchestrator | Initial specification draft |
