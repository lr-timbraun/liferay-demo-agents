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
*   **Style Book:** key (its folder name; pages refer to it by this key), display name, and the ERC of the design library it is deployed into (from the site spec; name it on every release, also on the 2026.Q1 LTS, where the Style Book goes into the library's connected sites instead). It becomes the site's default Style Book through the site's master page, whose page spec names it as its **Style Book Key**; pages without their own use it. Never ask for it as a site setting (style-book-creation skill, [SKILL.md](../../style-book-creation/SKILL.md#4-the-sites-default-style-book)). <!-- covers style-book-creation.key --> <!-- covers style-book-creation.design-library -->
*   **Global CSS / JS Extensions:** id and purpose of each global CSS or JS client extension to build, or `None`. For global CSS, list every class it defines (prefixed with the extension's initials, e.g. `agc-band`) and where pages or fragments use it; global CSS styles only these classes, never Liferay's components or bare elements. For global JS, list the classes and data attributes it acts on (same prefix rule) and what it does with them. Global JS only adds behavior that pages opt into with these classes; interactive UI with its own state is a custom element, and visual states are classes styled in a global CSS extension (global-js-creation skill, [GLOBAL_JS_GUIDE.md](../../global-js-creation/references/GLOBAL_JS_GUIDE.md)). Pages get the extensions through the site's master page: its page spec lists them under **Global CSS / JS**. <!-- covers global-css-creation.own-classes --> <!-- covers global-css-creation.not-liferay-ui --> <!-- covers global-css-creation.document-classes --> <!-- covers global-css-creation.master-page --> <!-- covers global-js-creation.opt-in-behavior --> <!-- covers global-js-creation.style-through-css --> <!-- covers global-js-creation.document-classes --> <!-- covers global-js-creation.master-page -->
*   **Brand Files:** the logo, with its source path in `liferay/input/`. The logo is shown by the header fragment on the master page (an image editable that the master page sets), never as Liferay's site logo, which rejects SVG; SVG logos are fine in the header. No skill installs font files or sets a favicon: fonts are font-family stacks in the Style Book (`fontFamilyBase`, `fontFamilySansSerif`), and global CSS never loads remote fonts. <!-- covers global-css-creation.no-remote-import -->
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
*   **Token Groups:** the Style Book token groups that must be set from the brand, from those of the Classic theme (style-book-creation skill, [TOKEN_MAPPING_GUIDE.md](../../style-book-creation/references/TOKEN_MAPPING_GUIDE.md)): brand colors, grays, theme colors (primary, secondary, success, info, warning, danger, light, dark), body, typography (families, sizes, weights, headings), spacing, borders and radius, box shadows, buttons (primary, secondary, outline, link). Name only these groups: the deploy script refuses any token it does not know. Brand values with no Classic token (heading font family or color, line heights, link color and underline, form inputs) go under **UI Overrides**, where [TOKEN_MAPPING_GUIDE.md, Brand Values Without a Token](../../style-book-creation/references/TOKEN_MAPPING_GUIDE.md#brand-values-without-a-token) puts them. <!-- covers style-book-creation.classic-tokens -->
*   **UI Overrides:** styling beyond tokens, each with the intended result, including the brand values without a Classic token. Each override names its own prefixed class (e.g. `agc-header`) and the master page container or fragment that carries it; never bare elements, Clay classes (`.btn`, `.card`, `.navbar`) or Liferay's classes. <!-- covers global-css-creation.own-classes --> <!-- covers global-css-creation.not-liferay-ui -->
*   **Constraints:** accessibility (e.g. WCAG AA contrast for text and buttons), dark areas, and anything that must not change.
