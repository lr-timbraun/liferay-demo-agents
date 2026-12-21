---
id: AGT-fragment
title: AGT KPI Band
type: fragment
status: Planned
last_updated: 2026-12-20T00:00:00Z
---

# Specification: AGT KPI Band

## Build Target
*   **Output:** `liferay/fragments/agt-components/agt-kpi-band/`
*   **Depends on:** site `ACME_SITE` (languages en-US, default, and de-DE) and its design library `ACME_DESIGN` (already deployed); Style Book "Acme Brand" in `ACME_DESIGN` (Classic theme tokens, already deployed)

## 1. Identity
*   **Fragment Set:** agt-components (AGT Components; description: Key figure fragments of the Acme site.; design library: ACME_DESIGN). The set does not exist yet: this fragment creates it and its `collection.json`.
*   **Fragment Key:** agt-kpi-band
*   **Display Name:** AGT KPI Band

## 2. Design
*   **Layout:** A full-width band with one row of three equal key figures, side by side on desktop and tablet, stacked on mobile (below 576 px). Each key figure shows a large number above a short label, both centered.
*   **Styling:** Clay grid (`container`, `row`, `col-sm-4`). Light background: `var(--light)` with text in `var(--gray-900)`; dark background: `var(--dark)` with text in `var(--white)`. Number in `var(--h2-font-size)` and `var(--font-weight-bold)`, label in `var(--font-size-sm)`. Padding `var(--spacer-5)` top and bottom, `var(--spacer-3)` between number and label and between stacked figures. No hard-coded colors or sizes; every rule scoped under `.agt-kpi-band`. No animation.
*   **Visual Reference:** A calm statistics strip as on corporate home pages: three big figures with captions on a plain band.
*   **Embedded Widgets:** None

## 3. Editables
| Editable ID | Type | Shows | Default Content (site's default language) |
| :--- | :--- | :--- | :--- |
| number-1 | text | First key figure | 98% |
| label-1 | text | Caption of the first key figure | Claims settled within 10 days |
| number-2 | text | Second key figure | 24/7 |
| label-2 | text | Caption of the second key figure | Customer support |
| number-3 | text | Third key figure | 120,000 |
| label-3 | text | Caption of the third key figure | Insured customers |

*   **Drop Zones:** None

## 4. Configuration
| Field Name | Label | Type | Localizable | Options | Default |
| :--- | :--- | :--- | :--- | :--- | :--- |
| background | Background | select | no | light (Light), dark (Dark) | light |

## 5. Data
None

## 6. Behavior
None. The number and label of each figure are plain text a screen reader reads in order (number, then label).

## Demo Requirements
*   The fragment set `agt-components` ("AGT Components") exists in design library `ACME_DESIGN` and contains the published fragment `agt-kpi-band` ("AGT KPI Band"); on a Liferay without design libraries (2026.Q1 LTS) the set is in the Global site instead.
*   Pages can set all six editables by their ids, in en-US and de-DE, and switch the band between light and dark with the `background` configuration field.

---

## Additional Instructions

## History

### v1.0 (2026-12-20, Orchestrator)
Initial specification.
