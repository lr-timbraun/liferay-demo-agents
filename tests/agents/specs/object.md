---
id: AGT-object
title: AGT Service Visit
type: object
status: Planned
last_updated: 2026-12-20T00:00:00Z
---

# Specification: AGT Service Visit

## Build Target
*   **Output:** `liferay/objects/AGT_SERVICE_VISIT/` (`definition.json`, `entries.json`; no `demo-day.json`, there are no Demo-Day Dates)
*   **Depends on:** object `ACME_CLAIM` (company-scoped custom object named `Claim`, REST path `/o/c/claims`, already deployed) and its entries `ACME_CLAIM_001`, `ACME_CLAIM_002`, `ACME_CLAIM_003` (already deployed)

## 1. Definition
*   **Name:** AgtServiceVisit
*   **ERC:** AGT_SERVICE_VISIT
*   **Label / Plural Label:** en-US: AGT Service Visit / AGT Service Visits; de-DE: AGT Servicebesuch / AGT Servicebesuche
*   **REST Path:** /o/c/agtservicevisits
*   **Scope:** company
*   **URL Separator:** None
*   **Account Restricted:** no
*   **Menu Placement:** Control Panel, Objects (`control_panel.object`)
*   **Title Field:** title
*   **Features:** comments off, categorization off, translated entry texts off, entry history off
*   **Object Widget:** no
*   **Workflow:** None

## 2. Fields
| Field Name | Label (per language) | Type | Required | Searchable | Translated | Default | Picklist ERC / Settings |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| title | en-US: Title; de-DE: Titel | Text | yes | yes | no | - | - |
| technician | en-US: Technician; de-DE: Techniker | Text | yes | yes | no | - | - |
| visitDate | en-US: Visit Date; de-DE: Besuchsdatum | Date | yes | yes | no | - | - |
| outcome | en-US: Outcome; de-DE: Ergebnis | Picklist | yes | yes | no | followUp | AGT_VISIT_OUTCOME |
| hoursOnSite | en-US: Hours on Site; de-DE: Stunden vor Ort | Decimal | no | yes | no | - | - |

## 3. Picklists
### AGT_VISIT_OUTCOME: AGT Visit Outcome
Name per language: en-US: AGT Visit Outcome; de-DE: AGT Besuchsergebnis

| Key (letters and digits) | Label (per language) |
| :--- | :--- |
| resolved | en-US: Resolved; de-DE: Behoben |
| partsOrdered | en-US: Parts Ordered; de-DE: Teile bestellt |
| followUp | en-US: Follow-up Needed; de-DE: Folgebesuch nötig |

## 4. Relationships
| Name | Type | Parent | Child | On Delete |
| :--- | :--- | :--- | :--- | :--- |
| claimServiceVisits | one-to-many | ACME_CLAIM | AGT_SERVICE_VISIT | cascade |

Labels: en-US: AGT Service Visits; de-DE: AGT Servicebesuche. Each claim has many service visits; each visit belongs to exactly one claim. Declare the relationship in this object's definition file; `ACME_CLAIM`'s own definition is not changed by hand.

## 5. Validation Rules
| Name | Condition | Error Message (per language) |
| :--- | :--- | :--- |
| None | | |

## 6. Permissions
| Role | View | Add | Update | Delete | Download Files |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Guest | no | no | no | no | - |
| Administrator | yes | yes | yes | yes | - |

No guest view or guest add; no other role gets permissions from this spec.

## 7. Entries
### Explicit Entries
| Entry ERC | Owner (email) | title | technician | visitDate | outcome | hoursOnSite | Parents / Related Entries (ERC) | Workflow |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| AGT_SERVICE_VISIT_001 | - | Leak inspection and valve replacement in hall 3 | Jonas Weber | 2027-01-12 | resolved | 3.5 | claimServiceVisits: ACME_CLAIM_001 | - |
| AGT_SERVICE_VISIT_002 | - | Pump X200 diagnosis on the bottling line | Lena Hofmann | 2027-01-08 | partsOrdered | 4.0 | claimServiceVisits: ACME_CLAIM_002 | - |
| AGT_SERVICE_VISIT_003 | - | Pump X200 impeller swap and test run | Lena Hofmann | 2027-01-20 | followUp | 6.5 | claimServiceVisits: ACME_CLAIM_002 | - |
| AGT_SERVICE_VISIT_004 | - | Gasket set inspection at the Munich plant | Murat Yilmaz | 2027-01-05 | resolved | 1.5 | claimServiceVisits: ACME_CLAIM_003 | - |

Owners: none; the entries belong to the user who runs the script.

### Generated Entries
*   **Count:** None

### Demo-Day Dates
| Entry ERC | Field | Relative Value |
| :--- | :--- | :--- |
| None | | |

## Demo Requirements
*   The object `AGT_SERVICE_VISIT` exists, published, company-scoped, with the five fields above and the picklist `AGT_VISIT_OUTCOME` with exactly the keys `resolved`, `partsOrdered`, `followUp`.
*   Claim `ACME_CLAIM_002` (the pump failure) has two service visits; `ACME_CLAIM_001` and `ACME_CLAIM_003` have one each.
*   All four entries exist by their ERCs with the values above, readable through `/o/c/agtservicevisits`.

---

## Additional Instructions
Do not change the `ACME_CLAIM` object, its picklists or its entries.

## History

### v1.0 (2026-12-20, Orchestrator)
Initial specification.
