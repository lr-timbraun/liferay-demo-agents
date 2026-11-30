# Guide: Sites and Spaces (Liferay 2026.Q4)

Build a site and its Spaces exactly as the Site & Space specification states: every name, ERC, friendly URL and language comes from the spec. All requests use the admin credentials from `lda.env`.

## Sites

*   **Create:** `POST /o/headless-admin-site/v1.0/sites` with `name`, `name_i18n`, `externalReferenceCode`, `friendlyUrlPath`, `membershipType` (`open`, `restricted`, `private`), `defaultLanguageId`, `locales`, `inheritLocales`.
*   **Read / update by ERC:** `/o/headless-admin-site/v1.0/sites/{siteERC}`. Check whether the site exists first, so a re-run updates it instead of failing.
*   **Languages:** always set the spec's languages explicitly. A site that inherits its languages from the instance can report a default language through the API that is not the real one, which later breaks page deployment.

## Spaces

*   **Create:** `POST /o/headless-asset-library/v1.0/asset-libraries` with `"type": "Space"` (verified; without it Liferay creates a different library type), `name`, `name_i18n`, `externalReferenceCode`, `friendlyURL` and `settings` (`useCustomLanguages`, `availableLanguageIds`, `defaultLanguageId`).
*   **Read / update by ERC:** `/o/headless-asset-library/v1.0/asset-libraries/{spaceERC}`.
*   **Friendly URL:** set the spec's value at creation. It is part of the URL of every CMS item in the Space (`/web/<site>/<separator>/<space friendly URL>/<item URL title>`).
*   **Connect a site:** `PUT /o/headless-asset-library/v1.0/asset-libraries/{spaceERC}/connected-sites/{siteERC}`, body `{"searchable": true}` (verified). Pages of a site only show items from Spaces connected to it.

## Space Members

*   **Add a user:** `PUT /o/headless-asset-library/v1.0/asset-libraries/{spaceERC}/user-accounts/{userERC}`; **set roles:** `PUT .../user-accounts/{userERC}/roles`.
*   **User groups:** the same with `/user-groups/{userGroupERC}`.
*   **Space roles:** `L_ASSET_LIBRARY_OWNER`, `L_ASSET_LIBRARY_ADMINISTRATOR`, `L_ASSET_LIBRARY_CONTENT_REVIEWER`, `L_ASSET_LIBRARY_MEMBER`.

Users and user groups must exist before they can become members; when the spec lists members that a users task creates, add them once that task is done.
