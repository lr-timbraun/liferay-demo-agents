---
name: page-creation
description: Implementation guidance for programmatically creating Liferay Master Pages, Content Page Templates, and regular Content Pages inside a Site.
---

# Skill: Page Creation (Sub-Agent Assembly)

## Description
This skill provides implementation guidance for programmatically creating page hierarchies, Master templates, Content Pages, and assembling Page Fragments using standard browser automation (Playwright).

## STRICT EXECUTION PROTOCOL (MANDATORY READS)

You MUST NOT attempt to assemble page layouts from memory. You MUST load and read these files BEFORE executing page-creation tasks:
- **Page Assembly Guide**: Read **[references/LIFERAY_PAGE_CREATION_GUIDE.md](references/LIFERAY_PAGE_CREATION_GUIDE.md)** to obtain the exact visual layout schemas, editor selectors, and iframe targets.

## Supplemental Guidance

### 1. File Location
- Place all Page Assembly specification files under the `liferay/specs/pages/` directory.

### 2. DXP ERC Compliance & Inheritance
- Always utilize stable, persistent string-based External Reference Codes (ERCs) for all Sites, Spaces, Master Pages, and Content Pages to ensure container portability.
- Strictly leverage Liferay's parent-child Master Page inheritance model to pin Global Headers and Global Footers inside the Master template, preventing visual duplication on child content pages.

## Validation & Publication Verification
Before concluding any Page Assembly task, you MUST publish all Content Pages to the live portal and capture visual screenshot receipts to verify layout and dynamic collections rendering correctness:

1.  **Publish Pages:** Ensure all scaffolded Content Pages and Master templates are published to the live Site.
2.  **Screenshot Receipts:** Navigate headlessly to the live public URLs of the published pages (e.g. `/web/guest/home`) and capture clear, fullscreen screenshots.
3.  **Storage:** Save these PNG receipts inside `liferay/dist/receipts/` to serve as physical verification proof of successful page assembly.

## Available Resources
- Liferay Page Creation Guide: `references/LIFERAY_PAGE_CREATION_GUIDE.md`
