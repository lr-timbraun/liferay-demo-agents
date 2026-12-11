# Specification Guide: Site Design (`liferay/specs/site-design/`)

This reference document defines the mandatory sections and visual schemas for authoring Site Design (Styling Brief) specifications.

---

## Mandatory Markdown Structure

Every Site Design specification file MUST implement the following sections. The site-design-agent derives the Style Book and global styles from the brand material listed here; the spec fixes what must be produced and covered, and the brand facts it must stay true to.

### Build Target
*   **Output:** `liferay/stylebooks/<stylebook-key>/` and, for global styles or scripts, `liferay/client-extensions/<extension-name>/`.
*   **Depends on:** the site the design is applied to, by ERC.

### 1. Target and Deliverables
*   **Target Site:** name and ERC of the site the design is applied to.
*   **Style Book:** key (its folder name; pages refer to it by this key), display name, and the ERC of the design library it is deployed into (from the site spec).
*   **Global CSS / JS Extensions:** id and purpose of each global CSS or JS client extension to build, or `None`. For global CSS, list every class it defines (prefixed with the extension's initials, e.g. `agc-band`) and where pages or fragments use it; global CSS styles only these classes, never Liferay's components or bare elements. For global JS, list the classes and data attributes it acts on (same prefix rule) and what it does with them.
*   **Brand Files:** logo, favicon and fonts to install, each with its source path in `liferay/input/` and where it is used. The logo is shown by the header fragment on the master page (an image editable), never as Liferay's site logo, which rejects SVG; SVG logos are fine in the header.
*   **Sourced Branding Assets:** the folder in `liferay/input/` that holds the crawled logo, stylesheets and style guides.

### 2. Extracted Original Brand Assets (Tabular Schema)
The specification must list all pre-existing crawled assets using a single unified markdown table. Each entry must define:
*   `Asset Name`: The specific asset or property name crawled, such as Primary Brand Color, Logo Path, or Background SVG.
*   `Extracted Value`: The exact, crawled value, such as #0056B3 or liferay/input/logo.png.
*   `Description`: Detailed textual description of where the asset was located or its visual role, for human readers.
*   **CRITICAL BOUNDARY RULE:** The spec-authoring agent is strictly forbidden from injecting, inventing, or designing any custom styles, colors, or visual overloads into this original brand assets list. This section must strictly and exclusively contain only the literal, unmodified assets and parameters physically extracted from the original crawled site.

### 3. Design Brief
*   **Aesthetic & Archetype Brief:** A descriptive brief of the target visual design: overall styling direction, theme feel, color mood and typographic goals.
*   **Audience:** who uses the site (e.g. B2B buyers, field operators, support staff) and what that means for the design (density, tone, accessibility needs).

### 4. Required Coverage
*   **Token Groups:** the Style Book token groups that must be set from the brand: brand and neutral colors, state colors (success, warning, danger, info), typography (families, scale, weights), spacing, radius, shadows, buttons, forms.
*   **UI Overrides:** elements that need styling beyond tokens (e.g. header, footer, navigation, cards), each with the intended result.
*   **Constraints:** accessibility (e.g. WCAG AA contrast for text and buttons), dark areas, and anything that must not change.
