---
id: AGT-page-assembly
title: AGT Service Overview
type: page-assembly
status: Planned
last_updated: 2026-12-20T00:00:00Z
---

# Specification: AGT Service Overview

## Build Target
*   **Output:** `liferay/specs/pages/AGT_SERVICE_OVERVIEW.layout.json`
*   **Depends on:** site `ACME_SITE`; master page `acme-master` (already deployed in the site); custom fragment `suite-teaser` of the fragment set `acme-components` (`liferay/fragments/acme-components/suite-teaser/`, already deployed in the design library `ACME_DESIGN`); Collection `ACME_FEATURED_NEWS` (`liferay/collections/acme/collection.json`, site-scoped in `ACME_SITE`, already deployed) of the CMS content structure `ACME_NEWS_ARTICLE` in the Space `ACME_NEWSROOM`

## 1. Page Identity
*   **Page Type:** Content Page
*   **Site ERC:** ACME_SITE
*   **Page ERC:** AGT_SERVICE_OVERVIEW
*   **Page Name:** en-US: AGT Service Overview; de-DE: AGT Serviceübersicht
*   **Friendly URL:** en-US: `/agt-service-overview`; de-DE: `/agt-service-overview`
*   **Master Page ERC:** acme-master
*   **Style Book Key:** Master page
*   **Global CSS / JS:** None
*   **Navigation:** top level; shown in navigation
*   **View Permissions:** everyone (public to guests; no page permissions of its own)
*   **Check As:** guest: sees

## 2. Page Structure
| Section | Building Blocks (top to bottom) | Content & Styling |
| :--- | :--- | :--- |
| Overview | Container (Section, fixed width, padding top 6, padding bottom 6) holding, in this order: `BASIC_COMPONENT-heading` (h1), `BASIC_COMPONENT-paragraph`, custom fragment `suite-teaser`, Collection Display (see section 3) | Heading text: en-US "AGT Service Overview", de-DE "AGT Serviceübersicht"; margin bottom 3. Paragraph text: en-US "<p>Acme services keep your plants running: planning, installation and maintenance from one partner.</p>", de-DE "<p>Acme-Services halten Ihre Anlagen am Laufen: Planung, Installation und Wartung aus einer Hand.</p>". `suite-teaser`: its editable `title` set to en-US "Featured news", de-DE "Ausgewählte Nachrichten"; margin top 4. |

## 3. Dynamic Content
| Section | Content Structure or Object ERC | Space ERC (CMS content) | Item ERC (single item only) | Fields Shown | Items / Columns |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Overview (Collection Display below the teaser) | Collection `ACME_FEATURED_NEWS` (site-scoped, not in a Space) over `ACME_NEWS_ARTICLE` | ACME_NEWSROOM | - | `headline` (built-in heading, h3), `summary` (built-in paragraph) | at most 3 items, Grid: 3 columns on desktop, 1 on portrait mobile; empty message en-US "No news yet", de-DE "Noch keine Nachrichten" |

The Collection Display shows the Collection by its ERC; it takes no filters of its own. Items carry no links (no display page template is part of this task).

## 4. Forms
None

## Demo Requirements
*   The page is published at `/web/acme/agt-service-overview` on the master page `acme-master` and a guest who is not signed in sees it.
*   The page shows the heading, the paragraph, the `suite-teaser` fragment and the featured news of the Collection `ACME_FEATURED_NEWS` (at least the item "Acme opens its new solar plant in Augsburg").

---

## Additional Instructions

## History

### v1.0 (2026-12-20, Orchestrator)
Initial specification.
