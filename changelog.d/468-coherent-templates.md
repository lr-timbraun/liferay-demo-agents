### Changed
- **Examples form one demo** (`liferay-objects`, `data-set-creation`, `catalog-management`, `page-creation`, `space-site-management`, `liferay-content`, `user-permission-management`):
  - The example files in each skill's `templates/` folder now build one ACME demo on `ACME_SITE`, with one name for each thing. Every name an example refers to is defined by another example, so agents copy consistent patterns and the examples deploy together.
  - The object example is the `ACME_CLAIM` claim, with stage and priority picklists, that the role, data set and microservice examples use.
  - page-creation has two new examples, a category page and a product display page template, for a store.
