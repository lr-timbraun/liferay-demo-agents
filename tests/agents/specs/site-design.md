---
id: AGT-site-design
title: AGT Harbor Style Book
type: site-design
status: Planned
last_updated: 2026-12-20T00:00:00Z
---

# Specification: AGT Harbor Style Book

## Build Target
*   **Output:** `liferay/stylebooks/agt-harbor/` (no client extensions)
*   **Depends on:** site `ACME_SITE` and its design library `ACME_DESIGN` (both already deployed)

## 1. Target and Deliverables
*   **Target Site:** Acme Industries (ACME_SITE)
*   **Style Book:** agt-harbor (AGT Harbor; design library: ACME_DESIGN). The Classic theme (`classic_WAR_classictheme`). This is an additional Style Book: the site already has the Style Book `acme-style`, which its master page names and which stays the site's default. Do not change `acme-style`, the master page or any other page, and do not ask for them to change; AGT Harbor only has to exist in the design library so that pages can pick it by its key later.
*   **Global CSS / JS Extensions:** None
*   **Brand Files:** None
*   **Sourced Branding Assets:** None (the brand values are in section 2)

## 2. Extracted Original Brand Assets
| Asset Name | Extracted Value | Description |
| :--- | :--- | :--- |
| Primary Brand Color | #1b2a4a | Navy; main actions, links and headers. |
| Secondary Brand Color | #0f8b8d | Teal; secondary actions and accents. |
| Font Family | 'Inter', 'Helvetica Neue', Arial, sans-serif | Sans-serif stack for body text and headings. |
| Corner Radius | 0.75rem | Rounded corners on buttons, cards and inputs. |

## 3. Design Brief
*   **Aesthetic & Archetype Brief:**
    A calm maritime look: deep navy as the primary color, teal as the secondary color, a clean sans-serif typeface and clearly rounded corners. Use the color values exactly as written in section 2 (lowercase hex) for the primary and secondary theme colors.
*   **Audience:**
    Insurance customers and claims staff; readable, friendly, uncluttered.

## 4. Required Coverage
*   **Token Groups:** theme colors (primary `#1b2a4a`, secondary `#0f8b8d`, with matching darker and lighter shades), typography (font families: the sans-serif stack from section 2 for the base and sans-serif families), borders and radius (`0.75rem` for the default radius, matching small and large radii), buttons (primary and secondary follow the theme colors). Every other token keeps the Classic default.
*   **UI Overrides:** None
*   **Constraints:** WCAG AA contrast for white text on the primary and secondary colors. The Style Book `acme-style` and every page stay unchanged.

## Demo Requirements
*   The design library ACME_DESIGN contains a Style Book with the key `agt-harbor` and the name "AGT Harbor", whose primary color is `#1b2a4a`, secondary color is `#0f8b8d`, font family is a sans-serif stack and border radius is `0.75rem`.
*   `acme-style` remains the Style Book the site's master page uses.

---

## Additional Instructions

## History

### v1.0 (2026-12-20, Orchestrator)
Initial specification.
