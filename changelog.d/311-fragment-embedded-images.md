### Fixed
- **Embedded images in fragments** (`create-fragment`): `deploy_fragments.py --check` refuses an image data URI over 1 KB (an embedded logo or photo) in a fragment's HTML, CSS, JavaScript or configuration, so images stay editables that the page sets. Small inline icons and placeholders still pass.
