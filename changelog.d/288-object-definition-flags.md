### Fixed
- **Object feature switches** (`liferay-objects`): entry history, comments and categorization from the definition file are set after the object is created (Liferay's create call drops entry history), a re-run repairs them, and `--verify` compares them.
- **Regex validation rules** (`liferay-objects`): the recipes show `match(field, "regex")`, and `--check` refuses `matches(`, which Liferay answers with "Syntax Error".

### Changed
- **Object widget off by default** (`liferay-objects`, object-agent): an object gets its own page builder widget only when the definition file sets `"portlet": true`, which the object spec asks for explicitly; Liferay would switch it on for every object. Pages show entries with data sets, Form Containers, Collection Displays, display page templates or custom elements.
