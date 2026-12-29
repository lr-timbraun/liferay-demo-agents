---
name: style-book-creation
description: Builds one Liferay Style Book (Classic theme token values for brand colors, typography, shapes and spacing) and deploys and verifies it into the site's design library with a script.
---

# Skill: Style Book Creation

A Style Book sets the values of the Classic theme's tokens. Pages that use it (and every fragment, built-in component and widget on them) take their colors, fonts, radii and spacing from it through CSS variables.

## Mandatory Read

Read **[references/TOKEN_MAPPING_GUIDE.md](references/TOKEN_MAPPING_GUIDE.md)** before writing any token: it has the file format, how to map a brand, and every token name. Never map tokens from memory; the script refuses unknown names.

## 1. Mapping the Brand

- **Token Maximization:** Express the brand through tokens as far as possible: theme and brand colors, buttons, typography, border radii, shadows and spacing. Liferay's widgets, layout containers and the page editor then follow the brand on their own. Global CSS (a client extension) is only for what no token covers (see section 5).
- **Only What Differs:** Set the tokens whose value differs from the Classic default; the rest keep their defaults.
- **Spacing Lives Here:** The Style Book is the only place where spacing sizes are set. Set the eleven spacer tokens `spacer0` ... `spacer10` (CSS variables `--spacer-0` ... `--spacer-10`) to the brand's spacing scale. Pages use only spacer steps `0`-`10` for margins and paddings, and fragments only `var(--spacer-N)`, so changing a spacer here changes the spacing of the whole site; never ask for page changes to adjust spacing.

## 2. Files

Write them to `liferay/stylebooks/{stylebook-key}/`. The folder name is the Style Book's key; pages pick it with `"styleBook": "{stylebook-key}"`. <!-- skill-rule style-book-creation.key -->

1. `style-book.json` (template: `templates/style-book.json`):
   ```json
   {"name": "Acme Brand", "themeId": "classic_WAR_classictheme", "frontendTokensValuesPath": "frontend-tokens-values.json", "designLibrary": "ACME_DESIGN"}
   ```
   `designLibrary` is the ERC of the design library from the site spec. <!-- skill-rule style-book-creation.design-library -->
2. `frontend-tokens-values.json` (template: `templates/frontend-tokens-values.json`): `{"<token name>": {"cssVariableMapping": "<css variable>", "value": "<value>"}}`.

## 3. Deploy and Verify

Run from the workspace root:

```bash
python <skill_dir>/scripts/deploy_style_book.py liferay/stylebooks/{stylebook-key} --check   # offline
python <skill_dir>/scripts/deploy_style_book.py liferay/stylebooks/{stylebook-key}
python <skill_dir>/scripts/deploy_style_book.py liferay/stylebooks/{stylebook-key} --verify  # read only
```

The script checks every token (name, CSS variable, color and length values) against the Classic theme's token definition (`data/classic-tokens.json`), creates or updates the Style Book in the design library and reads it back. Success ends with `deployed and verified`; any other outcome is a failure: fix the files and run it again, or report the script's message.

Some Liferay releases (the 2026.Q1 LTS) have no design libraries. There the script prints a note and puts the Style Book into each site that the site files connect its design library to (`connectedSites`); success then says `deployed and verified in site(s) ...`. That is the expected result, not a mismatch: keep `designLibrary` in `style-book.json` as the spec names it, and pages pick the Style Book by its key as usual.

**Read-only check:** `--verify` checks the files, then reads the Style Book back from the design library (or from each connected site on a Liferay without design libraries) and compares it with the files the same way a deploy does: its name, key, theme and every token value, including tokens set in Liferay that the files leave at the Classic default. It writes nothing, prints each difference (token or field, the value found and the value expected) and exits 1 when anything differs or the Style Book is missing; when everything matches it ends with `Nothing was changed.` Ids, dates and the preview image are not compared, since Liferay sets them itself.

To change the Style Book, edit the files and run the script again. Pages that use it show the change at once; they are never redeployed for it.

## 4. The Site's Default Style Book

The script only puts the Style Book into the design library; no page uses it yet. A site's default Style Book is the one its master page names: `"styleBook": "{stylebook-key}"` in the master page's layout file (page-creation skill, [LAYOUT_FILE_REFERENCE.md](../page-creation/references/LAYOUT_FILE_REFERENCE.md)). Every content page, display page template and utility page built on that master page without a `styleBook` of its own uses it; a page with its own `styleBook` uses that one instead (verified on 2026.Q4.3). No script sets a Style Book in the site's settings, so ask for the master page with the key, not for a site setting. Deploy the Style Book before the master page: the page script refuses a key that is not in a design library connected to the site.

## 5. Brand Values Without a Token

The Classic theme has no token for some common brand values: a heading font family or color, line heights, link underlines, form inputs. [TOKEN_MAPPING_GUIDE.md, Brand Values Without a Token](references/TOKEN_MAPPING_GUIDE.md#brand-values-without-a-token) says where each one goes instead (a class in the site's global CSS, fragment CSS or a page style). Never put them into the Style Book under another token's name.

## Available Resources
- Liferay Learn - Style Books: https://learn.liferay.com/w/dxp/sites/site-appearance/style-books
- Token reference: `references/TOKEN_MAPPING_GUIDE.md`
- Templates: `templates/style-book.json`, `templates/frontend-tokens-values.json`
