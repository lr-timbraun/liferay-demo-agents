---
id: AGT-custom-element
title: AGT Claim Counter
type: custom-element
status: Planned
last_updated: 2026-12-20T00:00:00Z
---

# Specification: AGT Claim Counter

## Build Target
*   **Output:** `liferay/client-extensions/agt-claim-counter/`
*   **Depends on:** object `ACME_CLAIM` (company-scoped custom object "Claim", already deployed with entries; REST path `/o/c/claims`; picklist field `stage` with the list `ACME_CLAIM_STAGE`, keys `open`, `inReview`, `closed`). No Style Book of its own: the element uses the Classic theme tokens of the page it is placed on.

## 1. Identity
*   **ERC:** agt-claim-counter (project folder, `client-extension.yaml` key and HTML element name)
*   **Display Name:** AGT Claim Counter (shows how many claims the signed-in user can see, per claim stage)
*   **Friendly URL Mapping:** agt-claim-counter
*   **Instanceable:** yes
*   **Placement:** widget category `category.client-extensions`; widget only

## 2. Properties
| Key | Allowed Values | Default | Effect |
| :--- | :--- | :--- | :--- |
| heading | any text | AGT Claim Counter | Heading shown above the counters; an empty value hides the heading |

*   **Modes Used by Pages:** None

## 3. User Interface
*   **Views and Components:** one view: the heading, then a row of three counter tiles in this fixed order: Open (`open`), In Review (`inReview`), Closed (`closed`). Each tile shows the count as a large number and the stage label below it. Below the tiles, a total line: "Total: <n>". A stage without entries shows 0, never disappears.
*   **Layout and Styling:** tiles side by side in a flex row that wraps; on viewports below 576px each tile takes the full width. Tiles use `var(--white)` background, a `var(--gray-300)` border, `var(--border-radius)` corners and `var(--spacer-3)` padding; the count uses `var(--h2-font-size)` and `var(--primary)`; labels use `var(--secondary)`. No hard-coded colors or sizes where a token exists.
*   **States:**
    *   loading: `ClayLoadingIndicator` while the entries are read.
    *   empty (no claims visible to the user): the three tiles with 0 and the text "No claims yet."
    *   error (any call fails or answers a non-2xx status): `alert alert-danger` with "The claims could not be loaded."
    *   guest (`Liferay.ThemeDisplay.isSignedIn()` is false): no API call; the text "Please sign in to see your claims."
    *   success: the tiles with their counts and the total line.
*   **Texts:**

| Key | en_US | de_DE |
| :--- | :--- | :--- |
| heading default | AGT Claim Counter | AGT Claim Counter |
| open | Open | Offen |
| inReview | In Review | In Prüfung |
| closed | Closed | Abgeschlossen |
| total | Total: | Gesamt: |
| empty | No claims yet. | Noch keine Schadenmeldungen. |
| error | The claims could not be loaded. | Die Schadenmeldungen konnten nicht geladen werden. |
| guest | Please sign in to see your claims. | Bitte melden Sie sich an, um Ihre Schadenmeldungen zu sehen. |

The stage labels come from these texts (keyed by the picklist key), not from the response.

## 4. Data and API Calls
| Method | Path | Purpose | Request Body | Response Fields Used |
| :--- | :--- | :--- | :--- | :--- |
| GET | `/o/c/claims?fields=stage&page=<n>&pageSize=100` | Read every claim the signed-in user may see, page by page (start with `page=1`, continue while `page < lastPage`), and count them per `stage.key` in the browser | - | `items[].stage.key`, `lastPage`, `totalCount` |

*   **Authentication:** signed-in session: `Liferay.Util.fetch` (Liferay's own API, no OAuth application). The API returns only the entries the user's roles allow, so the counts are per user.
*   **Uploads:** None
*   **Guest View:** the sign-in text only; no API call.

## 5. Behavior
*   Read-only: no interaction. The counts are read once when the element is shown. An entry whose `stage.key` is not one of the three keys counts only in the total.

## Demo Requirements
*   Signed in as the administrator, each of the three tiles shows at least 1 (the existing claims include one per stage) and the total equals the `totalCount` that `/o/c/claims` answers.
*   The element deploys with `deploy_custom_element.py` and the script prints `Custom element 'agt-claim-counter' deployed and verified`.

---

## Additional Instructions

## History

### v1.0 (2026-12-20, Orchestrator)
Initial specification.
