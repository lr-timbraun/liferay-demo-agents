### Fixed
- **Product pages for guests** (`catalog-management`): a catalog with a channel now lets guests read a product's SKU, through the Service Access Policy `LDA_GUEST_COMMERCE`, and checks it as a guest. Before, the Add to Cart fragment got a 403 on every product page a guest opened and left a script error, because Liferay's own guest policy leaves that call out.
