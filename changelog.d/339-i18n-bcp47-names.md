### Fixed
- **Localized names in custom elements** (`create-custom-element`): the template's `src/i18n.js` has a `localized()` helper that reads headless `_i18n` maps, such as a picklist entry's `name_i18n`, by their BCP 47 keys, so widgets show names in Chinese (`zh-Hans-CN`) and other languages whose key is not the language ID with a hyphen.
