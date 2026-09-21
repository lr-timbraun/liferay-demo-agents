---
name: page-creation
description: Implementation guidance for programmatically creating Liferay Master Pages, Content Page Templates, and regular Content Pages inside a Site using Liferay's native Page Management API.
---

# Skill: Page Creation (Sub-Agent Assembly)

## Description
This skill provides implementation guidance for programmatically creating page hierarchies, Master templates, and assembling Page Fragments strictly over the network using Liferay's standard **Page Management API**.

## STRICT EXECUTION PROTOCOL (MANDATORY READS)

You MUST NOT attempt to assemble page layouts from memory. You MUST load and read these files BEFORE executing page-creation tasks:
- **Headless Page Assembly Guide**: Read **[references/LIFERAY_PAGE_CREATION_GUIDE.md](references/LIFERAY_PAGE_CREATION_GUIDE.md)** to obtain the exact `ContentPageSpecification` and `PageElement` JSON schemas, row/column nestings, and Page Management API endpoints.

## Supplemental Guidance

### 1. File Location
- Place all Page Assembly specification files under the `liferay/specs/pages/` directory.

### 2. DXP ERC Compliance & Inheritance
- Always utilize stable, persistent string-based External Reference Codes (ERCs) for all Sites, Spaces, Master Pages, and Content Pages to ensure container portability.
- Directly post `ContentPageSpecification` payloads to bind layouts programmatically, fully utilizing stable `fragmentEntryKey` ERCs inside `PageElement` nodes.

## Validation & Publication Verification
Before concluding any Page Assembly task, you MUST verify that Liferay successfully compiled, created, and published your page layouts strictly by inspecting the HTTP response returned directly from the PUT site-pages call:

1.  **Inspect PUT Response:** Assert that Liferay returned an `HTTP 200` or `HTTP 201` success status code.
2.  **Verify Active Publication (The Draft Status Check):** Parse the returned JSON response body. Locate the main published specification object inside the `pageSpecifications` array, and verify that its **`"status"`** property is strictly set to **`"Approved"`** to confirm the page has been successfully published (and is no longer an unpublished draft returning 404s).
3.  **Verify Placements:** Parse the `pageElements` tree inside the approved specification to confirm that all specified Page Fragment nodes (matched strictly by their stable `fragmentEntryKey` ERCs) are correctly nested inside their respective parent `PageElement` containers.

## Available Resources
- Liferay Page Creation Guide (Page Management API): `references/LIFERAY_PAGE_CREATION_GUIDE.md`
- Complete Schema Blueprint: `references/PAGE_SPECIFICATION_EXAMPLE.json`
- Reusable Programmatic Assembly Script: `scripts/page_assembly_api.py`
