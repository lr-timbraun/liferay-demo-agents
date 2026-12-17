### Fixed
- **Shipping settings on the product screen** (`catalog-management`): a product the catalog file marks as not shippable, or without free shipping, now shows so in the admin's product screen too. Liferay keeps these settings twice, and the script set only the copy orders use; the other showed every product as shippable with free shipping. The script now sets both and checks both.
