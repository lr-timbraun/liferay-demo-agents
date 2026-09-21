---
name: page-creation
description: Implementation guidance for programmatically creating Liferay Master Pages, Content Page Templates, and regular Content Pages inside a Site using Liferay's native Page Management API (Feature Flag LPD-35443).
---

# Skill: Page Creation (Sub-Agent Assembly)

## Description
This skill provides implementation guidance for programmatically creating page hierarchies, Master templates, and assembling Page Fragments strictly over the network using Liferay's standard **Page Management API (Feature Flag LPD-35443)**.

## STRICT EXECUTION PROTOCOL (MANDATORY READS)

You MUST NOT attempt to assemble page layouts from memory. You MUST load and read these files BEFORE executing page-creation tasks:
- **Headless Page Assembly Guide**: Read **[references/LIFERAY_PAGE_CREATION_GUIDE.md](references/LIFERAY_PAGE_CREATION_GUIDE.md)** to obtain the exact `ContentPageSpecification` and `PageElement` JSON schemas, row/column nestings, and LPD-35443 API endpoints.

## Supplemental Guidance

### 1. File Location
- Place all Page Assembly specification files under the `liferay/specs/pages/` directory.

### 2. DXP ERC Compliance & Inheritance
- Always utilize stable, persistent string-based External Reference Codes (ERCs) for all Sites, Spaces, Master Pages, and Content Pages to ensure container portability.
- Directly post `ContentPageSpecification` payloads to bind layouts programmatically, fully utilizing stable `fragmentEntryKey` ERCs inside `PageElement` nodes.

## Validation & Publication Verification
Before concluding any Page Assembly task, you MUST verify that the pages and their spec layouts were successfully published and are **no longer drafts** by querying Liferay's Page Specification Version API:

1.  **Retrieve Layout Specs (With Nested Specs):** Execute a `GET` request to `/o/headless-admin-site/v1.0/sites/{siteId}/site-pages/{sitePageId}?nestedFields=pageSpecifications` to retrieve the active layout structure.
2.  **Verify Active Publication (The Draft Status Check):** Parse the returned `pageSpecifications` JSON array. Find the specification object whose `externalReferenceCode` exactly matches the page's main `externalReferenceCode` (representing the published layout). You MUST verify that this specific object's **`"status"`** property is strictly set to **`"Approved"`**. If its status is `"Draft"`, the page remains an unpublished draft (returning 404s).
3.  **Verify Placements:** Parse the `pageElements` tree inside the approved specification to confirm that all specified Page Fragment nodes (matched strictly by their stable `fragmentEntryKey` ERCs) are correctly nested inside their respective parent `PageElement` containers.

## Available Resources
- Liferay Page Creation Guide (LPD-35443): `references/LIFERAY_PAGE_CREATION_GUIDE.md`
