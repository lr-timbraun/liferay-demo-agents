---
id: AGT-content
title: AGT Case Study
type: content-structure
status: Planned
last_updated: 2026-12-20T00:00:00Z
---

# Specification: AGT Case Study

## Build Target
*   **Output:** `liferay/content/agt-case-study/`
*   **Depends on:** Space `ACME_NEWSROOM` (already deployed, connected to site `ACME_SITE`, languages en-US and de-DE); tags `solar`, `augsburg` and `grid storage` (already deployed in the CMS). Create no new taxonomy.

## 1. Structure Identity
*   **Structure Name:** en-US: AGT Case Study; de-DE: AGT Fallstudie (plural: en-US: AGT Case Studies; de-DE: AGT Fallstudien)
*   **Kind:** content
*   **Structure ERC:** AGT_CASE_STUDY
*   **Space ERC:** ACME_NEWSROOM, connected to ACME_SITE
*   **URL Separator:** case-studies (items open at `/web/acme/case-studies/acme-newsroom/[item URL title]`)
*   **Item Pages:** no: items appear only in Collection Displays or mapped fields
*   **Languages:** en-US (default) and de-DE

## 2. Fields
| Field Name | Label | Type | Required | Translated | Title |
| :--- | :--- | :--- | :--- | :--- | :--- |
| title | en-US: Title; de-DE: Titel | text | yes | yes | yes |
| summary | en-US: Summary; de-DE: Zusammenfassung | long text | no | yes | no |
| customerName | en-US: Customer; de-DE: Kunde | text | yes | no | no |
| body | en-US: Body; de-DE: Text | rich text | no | yes | no |

No field is searchable beyond the defaults (text fields always are).

## 3. Content Items
| Item ERC | URL Title | title | summary | customerName | body | Tags |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| AGT_CASE_STUDY_ALPINE | en-US: alpine-logistics-solar-roofs; de-DE: alpine-logistics-solardaecher | en-US: Alpine Logistics powers its warehouses with rooftop solar; de-DE: Alpine Logistics versorgt seine Lager mit Solardächern | en-US: Four warehouse roofs now cover 60 percent of the site's power demand.; de-DE: Vier Lagerdächer decken jetzt 60 Prozent des Strombedarfs am Standort. | Alpine Logistics | en-US: `<p>Acme installed 2.4 MW of solar panels on four warehouse roofs in eight weeks, without stopping operations.</p>`; de-DE: `<p>Acme hat in acht Wochen 2,4 MW Solarmodule auf vier Lagerdächern installiert, ohne den Betrieb zu unterbrechen.</p>` | solar |
| AGT_CASE_STUDY_STADTWERKE | en-US: stadtwerke-lech-battery-storage; de-DE: stadtwerke-lech-batteriespeicher | en-US: Stadtwerke Lech stabilizes its grid with battery storage; de-DE: Stadtwerke Lech stabilisieren ihr Netz mit Batteriespeichern | en-US: A 20 MWh battery evens out the evening peak in Augsburg.; de-DE: Ein 20-MWh-Speicher gleicht die Abendspitze in Augsburg aus. | Stadtwerke Lech | en-US: `<p>The battery charges from midday solar surplus and feeds the grid between 6 and 9 p.m.</p>`; de-DE: `<p>Der Speicher lädt mit dem Solarüberschuss am Mittag und speist zwischen 18 und 21 Uhr ins Netz ein.</p>` | grid storage, augsburg |
| AGT_CASE_STUDY_ISAR | en-US: isar-transit-solar-charging; de-DE: isar-transit-solarladen | en-US: Isar Transit charges its electric buses with solar power; de-DE: Isar Transit lädt seine Elektrobusse mit Solarstrom | en-US: A solar carport at the depot charges 30 electric buses overnight.; de-DE: Ein Solar-Carport im Depot lädt über Nacht 30 Elektrobusse. | Isar Transit | en-US: `<p>The depot's solar carport and storage cut the fleet's charging costs by a third.</p>`; de-DE: `<p>Solar-Carport und Speicher im Depot senken die Ladekosten der Flotte um ein Drittel.</p>` | solar |

*   **Image Files:** None
*   **Generated Items:** None
*   **Item Files (file types):** None

## 4. Visibility
*   **Guest View:** yes: visitors who are not signed in see the items
*   **Check As:** guest: sees

## Demo Requirements
*   All 3 case studies are published in the Space `ACME_NEWSROOM` with their texts in en-US and de-DE.
*   A visitor who is not signed in finds all 3 case studies in the Space's list of approved items.
*   Each case study carries the tags listed for it, so pages can filter case studies by topic.

---

## Additional Instructions

## History

### v1.0 (2026-12-20, Orchestrator)
Initial specification.
