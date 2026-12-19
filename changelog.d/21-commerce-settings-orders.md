### Added
- **Payment methods, tax categories, shipping settings and the product page** (`catalog-management`): a catalog file sets the channel's payment methods (`channel.paymentMethods`) and the page products open on (`channel.productDisplayPage`), tax categories, and per product `shippable`, `freeShipping` and `taxCategory`. All of them are verified after the deploy. Channel settings without an API (business type, order approval workflows, requested delivery date, guest checkout, shipping methods) are listed with their place in the UI, and the commerce agent reports them as steps for you.
- **Orders** (`catalog-management`): a catalog file's `orders` creates orders for business and person accounts from a users file, with items at the channel's prices, status, payment status, order date and purchase order number.
- **Search Options widget** (`page-creation`): with `allowEmptySearches` it makes the Product Search Results widget list the catalog before anyone searches.

### Fixed
- **Category discounts** (`catalog-management`): a discount on a Space category no longer fails with 404.
- **Tier prices** (`catalog-management`): from a tier's minimum quantity on, every unit now costs the tier price. Before, only the units above the minimum did.
- **Person accounts that cannot buy** (`user-permission-management`): a users file is refused when a person account's buyer lacks Account Administrator on the account; without it, every add to cart failed with 403.
