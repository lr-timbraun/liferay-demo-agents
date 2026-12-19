# Recipe: Add to Cart and Check Out from a Custom Element

How a custom element sells as the signed-in buyer: it finds the page's channel and the buyer's account, lists products with the account's prices, fills the cart and checks out, all with Liferay's delivery APIs and the user's session (`Liferay.Util.fetch`). Use it when a spec replaces or extends Liferay's own commerce widgets (quick order, reorder, a one-step purchase, a fee payment).

Checked on Liferay 2026.Q4.3 as a non-admin buyer of a business account (Buyer account role, site member), in the browser and through the APIs.

## The module

Create the project with `deploy_custom_element.py --new <name> --commerce`: the script copies **[`templates/commerce/commerce.js`](../templates/commerce/commerce.js)** into the element's `src/` (never copy plugin files by hand). Import from `./commerce`. It holds every call below, tested together; change the UI, not the calls.

| Function | Call |
|---|---|
| `commerceContext()` | `Liferay.CommerceContext`: `commerceChannelId`, `account.accountId`, `currency.currencyCode` |
| `products(context, search)` | `GET /o/headless-commerce-delivery-catalog/v1.0/channels/{channelId}/products?accountId=`, then `.../products/{productId}/skus?accountId=` per product |
| `product(context, erc)` | the same, with `filter=externalReferenceCode eq '<product ERC>'` |
| `openCart(context)` | `GET /o/headless-commerce-delivery-cart/v1.0/channels/{channelId}/account/{accountId}/carts` |
| `addToCart(context, {skuId, quantity, options})` | `POST /carts/{cartId}/items`, or `createCart` when there is no open cart; then refreshes the Mini Cart |
| `createCart(context, items)` | `POST /channels/{channelId}/carts` with `accountId`, `currencyCode` and `cartItems` |
| `cartItems(cartId)`, `paymentMethods(cartId)` | `GET /carts/{cartId}/items`, `GET /carts/{cartId}/payment-methods` |
| `addresses(context)` | `GET /o/headless-admin-user/v1.0/accounts/{accountId}/postal-addresses` |
| `checkout(cartId, {addressId, paymentMethod})` | `PATCH /carts/{cartId}` with `billingAddressId`, `shippingAddressId`, `paymentMethod` (the method's `key`), then `POST /carts/{cartId}/checkout` |
| `placedOrder(orderId)` | `GET /o/headless-commerce-delivery-order/v1.0/placed-orders/{orderId}` |
| `paymentURL(orderId, callbackURL)` | `GET /placed-orders/{orderId}/payment-url?callbackURL=`: where the browser pays the order (plain text) |
| `orderable(sku)` | whether Liferay will accept the SKU in a cart (below) |

The quick-order element used for the check: pick a SKU, add it (`addToCart`), list `cartItems`, choose an address and a payment method, `checkout`. The placed order keeps the cart's id.

## What a buyer can and cannot call

- **Channel and account come from the page.** For a buyer, the channel list (`/o/headless-commerce-delivery-catalog/v1.0/channels`) is empty and a channel by ERC answers 404; both work for an administrator, so a test as admin hides the problem. `Liferay.CommerceContext` has the channel (`commerceChannelId`, `commerceChannelGroupId`), the account the user selected (`account.accountId`, `account.accountName`), the currency, `commerceSiteType` and `accountEntryAllowedTypes`. Without a selected account (`accountId` missing or `-1`) there is nothing to sell to: say so in the UI.
- **Pass `accountId`** to the catalog calls, so the prices are those of the account the element sells to (its price lists and discounts). Without it, Liferay answered with the same prices for a buyer with one account; with several accounts, the parameter makes the choice explicit.
- **The SKU path takes `productId`,** the product's own field, not its `id` (they differ).
- **Prices:** a SKU's `price.finalPrice` is already formatted (`€ 238.50`) and includes the account's price list and discounts; `price.price` is the base price as a number. A cart item's `price.finalPriceFormatted` is its unit price after discounts; the cart's `summary` has `subtotalFormatted`, `totalFormatted` and the numbers.
- **One open cart:** the account's cart list holds only open carts (status `2`). `addToCart` adds to the first one, which is the cart Liferay's Mini Cart shows; adding a SKU that is already in it raises its quantity. Create a separate cart (`createCart`) only for an order that must hold nothing else, such as a fee: the account then has two open carts until it checks one out.
- **The Mini Cart** refreshes when the element fires `current-order-updated` with the order id (`addToCart` does it); without the event it shows the old cart until the page reloads.
- **Options:** for a product whose options are SKU contributors (one SKU per value), send only `skuId`: Liferay fills in the SKU's option values itself. Options that are not SKU contributors go into the item's `options` field as a JSON **string**: `JSON.stringify([{key: '<option key>', value: ['<value key>']}])`.
- **Availability:** Liferay refuses an item whose SKU is out of stock or at or below its low-stock threshold, unless back orders are allowed: HTTP 400 `CommerceOrderValidatorException`, with the reason in `detail` ("The specified quantity is unavailable."). The SKU says so in advance: `availability.label` is `unavailable` and `backOrderAllowed` is false. `orderable(sku)` checks both; disable such SKUs instead of letting the click fail. `request()` reports `detail`, so other refusals (order quantity rules) reach the UI with their reason.
- **Addresses:** the buyer reads the account's addresses through `headless-admin-user` (`addressType` `billing`, `shipping` or `billing-and-shipping`); the delivery cart API has no address list. Without an address the checkout cannot finish: the account needs one (users file, `addresses`).
- **Payment methods** are those active on the channel; pass the method's `key` (`money-order`). With none active the checkout fails.
- **Checkout** answers 200 with the order, now pending (`orderStatus` 1) with payment pending (1). A buyer cannot change an order's payment status (the order admin API answers 403). The payment runs when the browser opens the order's payment URL (`paymentURL`, then `window.location.assign`): Liferay runs the order's payment method there and sends the browser back to `callbackURL`. For an offline method such as `money-order` it only redirects; a payment integration calls its provider (catalog-management, [FEE_PAYMENT_GUIDE.md](../../catalog-management/references/FEE_PAYMENT_GUIDE.md)).
- **Person accounts:** a buyer of a person account also needs the Account Administrator account role, or Liferay refuses the cart with 403 (user-permission-management, `person-account-buyer`).

## Checking it

Test as the persona the demo uses, never as the administrator: open the page with the browser-use skill (`browse.py <page> --as <buyer email>`), add a SKU, watch the Mini Cart, check out, then read the order back through `/o/headless-commerce-admin-order/v1.0/orders/{id}?nestedFields=orderItems` as the administrator: account, items, quantities and status must match what the buyer did.
