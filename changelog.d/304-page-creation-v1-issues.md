### Added
- **Utility pages** (`page-creation`, `page-assembly-agent`, `spec-creation`): layout files build branded sign-in, account, error, cookie policy and terms pages (`"type": "UtilityPage"`, `utilityType`, `default`), which become the site's default page of their kind.
- **Links to pages of other sites and to URLs in text fields** (`page-creation`): a link takes `{"page": ..., "site": ...}` for a page of another site, and `urlField` opens the URL a text field of each entry holds, e.g. a partner's website on a card.
- **Object widget** (`page-creation`): `{"objectWidget": "<object ERC>"}` places an object's own widget when a spec asks for it; lists, tables and forms still use data sets, Collection Displays and Form Containers.

### Fixed
- **Visibility checks on pages with a design library Style Book** (`page-creation`): `checkAs` no longer reports a demo user as not seeing a page because Liferay failed to read the page; a Liferay error is reported as "cannot check".
- **Widget decoration and settings of the Sign-In widget** (`page-creation`): the Sign-In widget and other widgets that Liferay shows once per page keep `"decoration": "barebone"` and their configuration.
- **Alt text without an image** (`page-creation`): an image value with only `alt` is refused with a clear message, since Liferay keeps no alt text for a fragment's default image.
