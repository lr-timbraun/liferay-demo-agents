# Guide: Style Book Tokens

A Style Book sets values for the tokens of Liferay's Classic theme. Every page whose style book it is (and every fragment, built-in component and widget on it) uses the values through CSS variables, so brand colors, fonts, radii and spacing are set here once instead of in CSS.

## File Format

`frontend-tokens-values.json` maps token names to values. Each entry names the token's CSS variable (without `--`) and the value:

```json
{
  "brandColor1": {"cssVariableMapping": "brand-color-1", "value": "#0B5FFF"},
  "fontFamilyBase": {"cssVariableMapping": "font-family-base", "value": "'Inter', system-ui, sans-serif"},
  "borderRadius": {"cssVariableMapping": "border-radius", "value": "0.5rem"},
  "spacer3": {"cssVariableMapping": "spacer-3", "value": "1rem"}
}
```

- Only token names from the table below exist; `deploy_style_book.py` refuses any other name and a wrong `cssVariableMapping`. The data behind the check is `data/classic-tokens.json`. <!-- skill-rule style-book-creation.classic-tokens -->
- Set only tokens whose value differs from the theme default; every other token keeps the default.
- Colors (*ColorPicker* tokens) are hex values (`#0B5FFF`) or another token's CSS variable (`var(--brand-color-1)`). *Length* tokens take CSS lengths (`1rem`, `24px`).

## How to Map a Brand

1. **Brand colors** `brandColor1` ... `brandColor4`: the brand's main colors.
2. **Theme colors** (`primaryColor`, `secondaryColor`, `successColor`, ...): base them on the brand colors (`var(--brand-color-1)`), including their darker (`D1`, `D2`) and lighter (`L0` ... `L2`) steps, so buttons, alerts and links follow the brand.
3. **Buttons** (`btnPrimary...`, `btnSecondary...`, outline and link): background, border and text, each with its hover state.
4. **Typography:** `fontFamilyBase` (and `fontFamilySansSerif`), heading sizes `h1FontSize` ... `h6FontSize`, `fontSizeBase`, weights.
5. **Shape:** `borderRadius`, `borderRadiusSm`, `borderRadiusLg`, box shadows.
6. **Spacing** `spacer0` ... `spacer10`: the brand's spacing scale (Classic defaults `0`, `0.25rem`, `0.5rem`, `1rem`, `1.5rem`, `3rem`, `4.5rem`, `6rem`, `7.5rem`, `9rem`, `10rem`). Pages and fragments use only these steps.
7. **Body and layout:** `bodyBgColor`, `bodyColor`, container max widths.

## Brand Values Without a Token

The Classic theme has no token for these brand values. Never write them into the Style Book under another token's name (a heading font into `fontFamilyMonospace`); put them where the table says.

| Brand value | What Classic does without it | Where it goes |
| --- | --- | --- |
| Heading font family | Headings use `fontFamilyBase`. | Same family as the body: nothing to do. Otherwise a heading class in the site's global CSS (below). |
| Heading color | Headings use `bodyColor`. | A heading class in the site's global CSS, or the fragment's own CSS (`color: var(--brand-color-1)`); for one element, `textColor` in its page `style`. |
| Heading weight, letter spacing, text transform | Clay's heading weight. | The heading class. Heading sizes have tokens: `h1FontSize` ... `h6FontSize`. |
| Line heights (body text, headings) | Clay's defaults. Only display headings have a token, `displayLineHeight`. | A text class in the site's global CSS (`.agc-prose`) on the containers that hold running text, or the fragment's own CSS. |
| Link color | Links in text keep Classic's own blue (`#0B5FFF`, hover `#004AD7`): `primaryColor` does not change them. | A text class in global CSS: `.agc-prose a { color: var(--primary); }` and its `:hover`. Link buttons have tokens: `btnLinkColor`, `btnLinkHoverColor`. |
| Link underline | No underline; underlined on hover. | The text class (`.agc-prose a`), or the fragment's own CSS for its links. |
| Form inputs (border, radius, background, focus ring, labels) | Inputs follow only `fontFamilyBase`; their border, radius, background, focus ring and label color are fixed, whatever `borderRadius`, the grays or `primaryColor` say. | A form class in global CSS on the container around the form (`.agc-form .form-control`, `.agc-form .form-control:focus`, `.agc-form label`). |

**One class per value, defined once.** A value used across the site goes into the site's global CSS client extension (global-css-creation skill) as a class of its own, which pages set with `cssClasses` on containers and built-in fragments, and custom fragments put on their elements. A value used by one fragment goes into that fragment's CSS (create-fragment skill). A page `style` (`fontFamily`, `fontWeight`, `textColor`) changes one element only. A class on a container or fragment reaches the elements inside it, and the rules below win over Clay's defaults (checked on 2026.Q4.3). In every place, colors stay tokens (`var(--brand-color-1)`); font stacks and line heights are plain values.

The global CSS check accepts Clay classes and elements below a class of your own, never on their own:

```css
:where(#wrapper) .agc-heading {
	color: var(--brand-color-1);
	font-family: 'Playfair Display', Georgia, serif;
	line-height: 1.2;
}

:where(#wrapper) .agc-prose {
	line-height: 1.7;
}

:where(#wrapper) .agc-prose a {
	color: var(--primary);
	text-decoration: underline;
}

:where(#wrapper) .agc-prose a:hover {
	color: var(--primary-d1);
}

:where(#wrapper) .agc-form .form-control {
	border-color: var(--gray-400);
	border-radius: var(--border-radius);
}

:where(#wrapper) .agc-form .form-control:focus {
	border-color: var(--primary);
}
```

The site design spec names each class and where it is used (spec-creation skill, `SITE_DESIGN_SPEC_GUIDE.md`, **UI Overrides**).

## Classic Theme Tokens

Liferay DXP 2026.Q4.1, Classic theme (`classic_WAR_classictheme`).

| Category / set | Editor | Tokens |
| --- | --- | --- |
| color-system / brand-colors | ColorPicker | `brandColor1`, `brandColor2`, `brandColor3`, `brandColor4` |
| color-system / grays | ColorPicker | `whiteColor`, `gray100Color`, `gray200Color`, `gray300Color`, `gray400Color`, `gray500Color`, `gray600Color`, `gray700Color`, `gray800Color`, `gray900Color`, `blackColor` |
| color-system / colors | ColorPicker | `blueD4Color`, `blueD3Color`, `blueD2Color`, `blueD1Color`, `blueColor`, `blueL1Color`, `blueL2Color`, `blueL3Color`, `blueL4Color`, `blueL5Color`, `indigoD4Color`, `indigoD3Color`, `indigoD2Color`, `indigoD1Color`, `indigoColor`, `indigoL1Color`, `indigoL2Color`, `indigoL3Color`, `indigoL4Color`, `indigoL5Color`, `purpleD4Color`, `purpleD3Color`, `purpleD2Color`, `purpleD1Color`, `purpleColor`, `purpleL1Color`, `purpleL2Color`, `purpleL3Color`, `purpleL4Color`, `purpleL5Color`, `pinkD4Color`, `pinkD3Color`, `pinkD2Color`, `pinkD1Color`, `pinkColor`, `pinkL1Color`, `pinkL2Color`, `pinkL3Color`, `pinkL4Color`, `pinkL5Color`, `redD4Color`, `redD3Color`, `redD2Color`, `redD1Color`, `redColor`, `redL1Color`, `redL2Color`, `redL3Color`, `redL4Color`, `redL5Color`, `orangeD4Color`, `orangeD3Color`, `orangeD2Color`, `orangeD1Color`, `orangeColor`, `orangeL1Color`, `orangeL2Color`, `orangeL3Color`, `orangeL4Color`, `orangeL5Color`, `yellowD4Color`, `yellowD3Color`, `yellowD2Color`, `yellowD1Color`, `yellowColor`, `yellowL1Color`, `yellowL2Color`, `yellowL3Color`, `yellowL4Color`, `yellowL5Color`, `greenD4Color`, `greenD3Color`, `greenD2Color`, `greenD1Color`, `greenColor`, `greenL1Color`, `greenL2Color`, `greenL3Color`, `greenL4Color`, `greenL5Color`, `tealD4Color`, `tealD3Color`, `tealD2Color`, `tealD1Color`, `tealColor`, `tealL1Color`, `tealL2Color`, `tealL3Color`, `tealL4Color`, `tealL5Color`, `cyanD4Color`, `cyanD3Color`, `cyanD2Color`, `cyanD1Color`, `cyanColor`, `cyanL1Color`, `cyanL2Color`, `cyanL3Color`, `cyanL4Color`, `cyanL5Color` |
| color-system / theme-colors | ColorPicker | `primaryColor`, `primaryD1Color`, `primaryD2Color`, `primaryL0Color`, `primaryL1Color`, `primaryL2Color`, `primaryL3Color`, `secondaryColor`, `secondaryD1Color`, `secondaryD2Color`, `secondaryL0Color`, `secondaryL1Color`, `secondaryL2Color`, `secondaryL3Color`, `successColor`, `successD1Color`, `successD2Color`, `successL1Color`, `successL2Color`, `infoColor`, `infoD1Color`, `infoD2Color`, `infoL1Color`, `infoL2Color`, `warningColor`, `warningD1Color`, `warningD2Color`, `warningL1Color`, `warningL2Color`, `dangerColor`, `dangerD1Color`, `dangerD2Color`, `dangerL1Color`, `dangerL2Color`, `grayDarkColor`, `darkColor`, `darkD1Color`, `darkD2Color`, `darkL1Color`, `darkL2Color`, `lightColor`, `lightD1Color`, `lightD2Color`, `lightL1Color`, `lightL2Color`, `lighterColor` |
| color-system / chart-colors | ColorPicker | `chartColor1`, `chartColor2`, `chartColor3`, `chartColor4`, `chartColor5`, `chartColor6`, `chartColor7`, `chartColor8`, `chartColor9`, `chartColor10` |
| color-system / chart-trend-colors | ColorPicker | `chartTrendNegative`, `chartTrendNeutral`, `chartTrendPositive` |
| color-system / chart-blue-colors | ColorPicker | `chartBlueD1`, `chartBlueD2`, `chartBlueD3`, `chartBlueD4`, `chartBlueL1`, `chartBlueL2`, `chartBlueL3`, `chartBlueL4`, `chartBlueL5` |
| spacing / spacing | Length | `spacer0`, `spacer1`, `spacer2`, `spacer3`, `spacer4`, `spacer5`, `spacer6`, `spacer7`, `spacer8`, `spacer9`, `spacer10` |
| general / body | ColorPicker | `bodyBgColor`, `bodyColor` |
| general / borders | Length | `borderRadius`, `borderRadiusSm`, `borderRadiusLg`, `borderRadiusCircle`, `roundedPill` |
| general / box-shadows | Text | `boxShadow`, `boxShadowSm`, `boxShadowLg` |
| general / aspect-ratios | Length | `aspectRatio`, `aspectRatio4To3`, `aspectRatio8To3`, `aspectRatio16To9` |
| general / transitions | Text | `transitionCollapse`, `transitionFade` |
| layout / container-max-widths | Length | `containerMaxSm`, `containerMaxMd`, `containerMaxLg`, `containerMaxXl` |
| typography / font-family | Text | `fontFamilySansSerif`, `fontFamilyMonospace`, `fontFamilyBase` |
| typography / font-size | Length | `fontSizeBase`, `fontSizeSm`, `fontSizeLg` |
| typography / font-weight | Text | `fontWeightLighter`, `fontWeightLight`, `fontWeightNormal`, `fontWeightSemiBold`, `fontWeightBold`, `fontWeightBolder` |
| typography / headings | Length | `h1FontSize`, `h2FontSize`, `h3FontSize`, `h4FontSize`, `h5FontSize`, `h6FontSize` |
| typography / displays | Length/Text | `display1Size`, `display2Size`, `display3Size`, `display4Size`, `display1Weight`, `display2Weight`, `display3Weight`, `display4Weight`, `displayLineHeight` |
| typography / other | ColorPicker/Length/Text | `leadFontSize`, `leadFontWeight`, `textMuted`, `blockquoteFontSize`, `blockquoteSmallColor`, `blockquoteSmallFontSize`, `hrBorderColor`, `hrBorderWidth`, `hrBorderMarginY` |
| buttons / button-primary | ColorPicker | `btnPrimaryBackgroundColor`, `btnPrimaryBorderColor`, `btnPrimaryColor`, `btnPrimaryHoverBackgroundColor`, `btnPrimaryHoverBorderColor`, `btnPrimaryHoverColor` |
| buttons / button-outline-primary | ColorPicker | `btnOutlinePrimaryBorderColor`, `btnOutlinePrimaryColor`, `btnOutlinePrimaryHoverBackgroundColor`, `btnOutlinePrimaryHoverBorderColor`, `btnOutlinePrimaryHoverColor` |
| buttons / button-secondary | ColorPicker | `btnSecondaryBackgroundColor`, `btnSecondaryBorderColor`, `btnSecondaryColor`, `btnSecondaryHoverBackgroundColor`, `btnSecondaryHoverBorderColor`, `btnSecondaryHoverColor` |
| buttons / button-outline-secondary | ColorPicker | `btnOutlineSecondaryBorderColor`, `btnOutlineSecondaryColor`, `btnOutlineSecondaryHoverBackgroundColor`, `btnOutlineSecondaryHoverBorderColor`, `btnOutlineSecondaryHoverColor` |
| buttons / button-link | ColorPicker | `btnLinkColor`, `btnLinkHoverColor` |
