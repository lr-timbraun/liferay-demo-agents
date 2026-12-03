---
name: style-book-creation
description: Schema definition and variable mapping for Stylebook JSON files in Liferay DXP.
---

# Skill: Stylebook Creation (Sub-Agent Implementation)

## Description
This skill provides implementation guidance for mapping corporate brand guidelines and color palettes into standard Liferay Stylebook import JSON payloads.

## STRICT EXECUTION PROTOCOL (MANDATORY READS)

You MUST NOT attempt to map Stylebook variables from memory. You MUST read this skill description and the associated references BEFORE generating any Stylebook files:

- **Token Mapping Guide**: Read **[references/TOKEN_MAPPING_GUIDE.md](references/TOKEN_MAPPING_GUIDE.md)** to obtain the exact logic for identifying and mapping semantic brand variables.

## Supplemental Guidance

### 1. Token Source Verification & Maximization
- **Always map brand colors dynamically.**
- **Token Maximization Rule:** To ensure Liferay's native widgets, out-of-the-box layout containers, and page editors automatically inherit the corporate brand style, you MUST prioritize and maximize the use of Stylebook variables inside `frontend-tokens-values.json` for all possible color themes, background containers, typography families, border-radii, and standard spacings. Global custom CSS overrides inside stylesheets must be kept to an absolute minimum, reserved only for custom layout rules that cannot be represented by Liferay's standard variable tokens.
- Refer directly to Liferay's Classic theme token schema (frontend-token-definition.json) to verify valid token names.
- **Spacing Lives Here:** The Style Book is the only place where spacing sizes are set. Set the eleven spacer tokens `spacer0` ... `spacer10` (CSS variables `--spacer-0` ... `--spacer-10`; Classic defaults `0`, `0.25rem`, `0.5rem`, `1rem`, `1.5rem`, `3rem`, `4.5rem`, `6rem`, `7.5rem`, `9rem`, `10rem`) to the brand's spacing scale. Pages use only spacer steps `0`-`10` for margins and paddings, and fragments only `var(--spacer-N)`, so changing a spacer here changes the spacing of the whole site; never ask for page changes to adjust spacing.

### 2. Implementation: Stylebook Assets
- **Location:** Place your Stylebook files under the `liferay/stylebooks/{stylebook_name}/` directory in the workspace.
- **Required Files:**
  1.  `style-book.json`: Defines the Stylebook name and base theme WAR ID (e.g. `classic_WAR_classictheme`).
  2.  `frontend-tokens-values.json`: Defines the actual variable values mapped to Liferay's standard Classic theme variable tokens.

## Available Resources
- Liferay Learn - Stylebooks: https://learn.liferay.com/w/dxp/sites/site-appearance/style-books
- Stylebook Schema Template: `templates/style-book.json`
- Token Values Template: `templates/frontend-tokens-values.json`
- Reference: Token Mapping Guide: `references/TOKEN_MAPPING_GUIDE.md`
