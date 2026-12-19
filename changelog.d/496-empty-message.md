### Fixed
- **Empty lists show their own message** (`page-creation`): a Collection Display's `emptyMessage` was stored but never shown; empty lists showed Liferay's "No Results Found" instead. The page script now sends the message in the form Liferay renders, in every language, and fails the deploy when Liferay does not keep it.
