### Added
- **Product categories with storefront category pages** (`catalog-management`, `commerce-agent`): the Commerce Catalog spec defines its product categories, and the new product categories file (`categories.json`, `deploy_product_categories.py`) builds them in the Global site, visible to guests and buyers. A new channel setting, `categoryDisplayPage`, makes `/web/<site>/g/<category>` open a page that lists the category's products. Catalog files name the vocabulary with `categoryVocabulary`, which replaces `categorySpace`.
- **Product category menu items** (`space-site-management`): a `productCategory` item in a navigation menu links a product category's storefront page.

### Fixed
- **Navigation menu items that change their type** (`space-site-management`): an item whose type changes under the same ERC is now created anew; Liferay kept the old type, and the deploy failed verification.
