### Fixed
- **Embedded images in fragments** (`create-fragment`): `deploy_fragments.py --check` refuses an image data URI over 1 KB (an embedded logo or photo) in a fragment's HTML, CSS, JavaScript or configuration, so images stay editables that the page sets. Small inline icons and placeholders still pass.
- **Link editables without text** (`page-creation`): a link that a layout file gives only a target now keeps the fragment's own label and icon. Before, the link came out empty.

### Added
- **Icons in link editables** (`create-fragment`): the guide says what happens to an icon inside a link editable when the page sets the link text (it disappears) and shows how to draw the icon in CSS instead.
