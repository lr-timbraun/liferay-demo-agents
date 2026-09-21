# Liferay Page Management API Reference Guide

This reference guide provides the exact REST API endpoints, JSON payload structures, and programmatic schemas required to programmatically create, layout, and assemble Liferay pages using the native **Page Management API** inside the `headless-admin-site` application.

---

## 1. Single Unified REST Endpoint

Under the Page Management API, all page operations (creation, updates, and layout composition) are consolidated into a single, unified endpoint suffix:

- **Create or Update Page:** 
  `PUT /o/headless-admin-site/v1.0/sites/{siteExternalReferenceCode}/site-pages/{sitePageExternalReferenceCode}`
  *(Creates the page when no page carries that ERC, and updates it when one does).*

---

## 2. Core SitePage Properties & DTO Schema

Every `site-pages` payload requires setting localized maps for names and friendly URL paths, and matching the `type` parameter to the page entity:

### A. Page Type Mapping
- `ContentPage`: Content page
- `EmbeddedPage`: Embedded page
- `LinkToPagePage`: Link to a Page of This Site
- `LinkToURLPage`: Link to URL
- `PageSetPage`: Page Set
*(Note: A request body without a type defaults to creating a widget page, bypassing the Widget Pages flag check).*

### B. Localization Schema
Page titles and URL slugs must be mapped using standard BCP 47 language tags (using hyphens, e.g. `en-US`, NOT underscores `en_US`):
*   `name_i18n`: `{"en-US": "My Page Name"}`
*   `friendlyUrlPath_i18n`: `{"en-US": "/my-page"}`

---

## 3. Nested Page Specifications Schema

Page layouts (experiences, rows, columns, and fragment instances) are sent as a nested **`pageSpecifications`** array directly inside the main `site-page` payload.
- A Content Page always has a draft layout and a published layout, each with its own page specification.
- Creating a page allows sending one (Liferay derives the other).
- Updating an existing page requires sending **both** specifications in the payload.

### A. Page Management API Critical Validation Guardrails
To prevent DXP validation failures and server-side Java crashes during programmatic updates, you MUST strictly adhere to these six schema and verification constraints:

1.  **The `pageSettings` NullPointer Protection:** You MUST always supply the parent `"pageSettings"` configuration block with `"type": "ContentPageSettings"` inside your PUT payload. Omitting it causes Liferay's layout compiler (`LayoutUtil`) to crash on a null `typeSettingsUnicodeProperties` pointer (throwing a `500 Internal Server Error`).
2.  **The Draft/Published Relation Pointer:** When updating an existing page's layout, Liferay requires you to send both draft and published specifications simultaneously. Crucially, the published specification MUST declare its explicit relationship to the draft specification ERC using the **`draftContentPageSpecificationExternalReferenceCode`** property.
3.  **No `draft` Boolean inside `ContentPageSpecification`:** `draft` is NOT a valid property of the `ContentPageSpecification` object. Sending `"draft": true` or `"draft": false` inside the inner specification will crash Liferay's Jackson deserializer and cause a cascading API failure.
4.  **Strict Page Publication via Status:** To programmatically publish the page layout and prevent it from remaining as an unpublished draft (which returns a 404 at its friendly URL), you MUST explicitly send `"status": "Approved"` on both the draft and published layouts inside the `pageSpecifications` array of your PUT request.
5.  **Title Case Element Types:** Element definitions must use Title Case (Capitalized), NOT uppercase:
    *   `Container` (for rows/sections)
    *   `Grid` (for visual grid matrices)
    *   `Module` (for viewport columns)
    *   `BasicFragment` (for fragment instances)
6.  **Programmatic Publication Verification (The Draft Status Check):** To programmatically assert that a page is fully published and is **no longer a draft** (preventing 404 blocks), query the GET endpoint appending `?nestedFields=pageSpecifications`. In the returned JSON payload, iterate through the `pageSpecifications` array and locate the specification object whose `externalReferenceCode` exactly matches the page's parent `externalReferenceCode` (representing the published layout). You MUST verify that this specific object's **`"status"`** property is strictly set to **`"Approved"`**. If its status is `"Draft"`, the page remains unpublished.

---

## 4. Reference Resources

The exact, live DXP JSON payload schemas and fully functional python script assembly modules are stored as dedicated decoupled files inside the workspace:

*   **Complete Schema Blueprint:** Read **[PAGE_SPECIFICATION_EXAMPLE.json](PAGE_SPECIFICATION_EXAMPLE.json)** to obtain the exact, live-portal extracted JSON layout tree structure mapping grid experiences, container viewports, rows, columns, and fragment placements.
*   **Reusable Programmatic Script Module:** Utilize and execute the platform-wide python module **`scripts/page_assembly_api.py`** to programmatically compile and submit page specifications to Liferay over the network.
