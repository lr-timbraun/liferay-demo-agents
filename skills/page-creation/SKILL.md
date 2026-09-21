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

## Validation & Linting
Before beginning any browser-driven assembly operations, you MUST run the Page Spec linter on your target specification file to verify Markdown structure, ERC completeness, and human-readable pairing:

```bash
python skills/page-creation/scripts/lint_page_spec.py liferay/specs/pages/{composed_layout_spec_file}
```

## Available Resources
- Liferay Page Creation Guide: `references/LIFERAY_PAGE_CREATION_GUIDE.md`
- Code Linter: `scripts/lint_page_spec.py`
