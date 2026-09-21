---
name: page-creation
description: Implementation guidance for programmatically creating Liferay Master Pages, Content Page Templates, and regular Content Pages inside a Site using Headless REST APIs.
---

# Skill: Page Creation (Sub-Agent Assembly)

## Description
This skill provides implementation guidance for programmatically creating page hierarchies, Master templates, Content Pages, and assembling Page Fragments strictly over the network using Liferay's standard Headless REST APIs.

## STRICT EXECUTION PROTOCOL (MANDATORY READS)

You MUST NOT attempt to assemble page layouts from memory. You MUST load and read these files BEFORE executing page-creation tasks:
- **Headless Page Assembly Guide**: Read **[references/LIFERAY_PAGE_CREATION_GUIDE.md](references/LIFERAY_PAGE_CREATION_GUIDE.md)** to obtain the exact `pageDefinition` JSON schema, row/column nestings, and API endpoints.

## Supplemental Guidance

### 1. File Location
- Place all Page Assembly specification files under the `liferay/specs/pages/` directory.

### 2. DXP ERC Compliance & Inheritance
- Always utilize stable, persistent string-based External Reference Codes (ERCs) for all Sites, Spaces, Master Pages, and Content Pages to ensure container portability.
- Strictly leverage Liferay's parent-child Master Page inheritance model to pin Global Headers and Global Footers inside the Master template, preventing visual duplication on child content pages.

## Validation & Publication Verification
Before concluding any Page Assembly task, you MUST verify that the pages were successfully created and published by querying Liferay's Headless Delivery API:

1.  **Retrieve Page Layout:** Execute a `GET` request to `/o/headless-delivery/v1.0/site-pages/{sitePageId}` to retrieve the active structure.
2.  **Verify Placements:** Parse the returned `pageDefinition` JSON tree to confirm that all specified Page Fragments (matched strictly by their stable `fragmentEntryKey` ERCs) are correctly nested inside their respective row and column children blocks.

## Available Resources
- Liferay Page Creation Guide: `references/LIFERAY_PAGE_CREATION_GUIDE.md`
