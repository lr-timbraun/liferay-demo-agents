# Guide: Fee Payments Through a Payment Provider

How to demo a fee that a signed-in user pays in one step (a permit, a certificate, a membership, a registration fee) with a payment provider confirming the payment, instead of Liferay's shopping cart and checkout. The provider is a mock that runs as a microservice and is plugged into Liferay as a payment integration, so the order, the payment entry and the transaction code are Liferay's own. Checked on Liferay 2026.Q4.3 as a non-admin buyer of a business account.

## Why this pattern

- **The standard checkout does not fit a fee.** With nothing to ship it still asks for addresses, shows the order summary, and ends with a confirmation that says the order is not yet processed.
- **No provider without a merchant account.** Liferay's built-in online methods (PayPal, Authorize.Net, Mercanet) need real merchant accounts. The offline method `money-order` takes no payment: the order stays *payment pending*.
- **The buyer cannot confirm a payment.** A buyer may not change an order's payment status through any API (HTTP 403). Liferay's payment integration client extension (`commercePaymentIntegration`) is the supported way for a provider to do it: Liferay calls the provider and stores its answers.

So the pattern has three parts: the fee as a product with the provider as the channel's payment method, a microservice that is the provider, and a custom element that places the fee order and sends the browser to pay it.

## How the payment runs

1. The element places an order that holds only the fee, with the provider's payment method.
2. It asks for the order's payment URL (`GET /o/headless-commerce-delivery-order/v1.0/placed-orders/{id}/payment-url?callbackURL=<page URL>?order=<id>`) and sends the browser there. The URL points to Liferay's payment servlet (`/o/commerce-payment`).
3. The servlet finds the channel's payment integration with the order's payment method key, adds a payment entry, and calls the microservice: `POST /set-up-payment`, `/authorize`, `/capture`, one after the other for an online standard integration (`paymentIntegrationType: 3`). Each call carries a JWT and the payment entry (order id in `classPK`, `amount`, `currencyCode`).
4. Liferay stores each answer: `paymentStatus` on the payment entry and the order, `transactionCode` as the order's transaction id. After the capture the order's payment status is completed (`0`).
5. The servlet sends the browser to the callback URL; the element reads the placed order and shows the result.

The buyer sees one click, a short redirect and the receipt. No card data is asked for or sent: the provider is a mock, and a form that collects card details would be the real thing.

## 1. The fee in the catalog file (catalog-management)

- **A product with one SKU** and the fee as its price, e.g. `"erc": "NW_PROD_FEE_CERT"`, SKU `"NW_SKU_FEE_CERT"`, `"price": 120.0`.
- **`"shippable": false`:** nothing to ship.
- **`"availability": {"backOrders": true, "showAvailability": false}`:** a fee has no stock. Without back orders a SKU without stock is *Unavailable* and cannot be put in a cart.
- **`"orderRules": {"min": 1, "max": 1}`:** one fee per order.
- **The provider as a payment method** in `channel.paymentMethods`: `{"engine": "<the integration's key>", "name": "Northwind Pay"}`, besides the shop's other methods. The engine is the `key` of the microservice's `commercePaymentIntegration` entry, so deploy the microservice first.

## 2. The provider (liferay-microservices)

A Python or Spring Boot microservice whose `client-extension.yaml` has the project's user agent application and a payment integration that names it:

```yaml
northwind-fee-payments-provider:
    key: northwind-fee-payments-provider
    name: Northwind Pay
    oAuth2ApplicationExternalReferenceCode: northwind-fee-payments-oaua
    paymentIntegrationType: 3
    type: commercePaymentIntegration
```

Liferay calls the integration at the application's home page URL plus a fixed path, not at a `resourcePath`; the deploy script gives that application the container's address (MICROSERVICE_GUIDE.md, "Payment integrations"). The routes check the token with `liferay.verify` and answer at once:

| Route | Answer |
|---|---|
| `POST /set-up-payment` | `{"paymentStatus": 18}` (created) |
| `POST /authorize` | `{"paymentStatus": 2, "transactionCode": "NWPAY-<random>"}` (authorized) |
| `POST /capture` | `{"paymentStatus": 0}` (completed) |
| `POST /cancel` | `{"paymentStatus": 8}` (cancelled) |
| `POST /refund` | `{"paymentStatus": 17}` (refunded) |

Log one line per call with the order, amount and status.

## 3. The custom element (create-custom-element)

Build it with the create-custom-element skill (`deploy_custom_element.py --new <name> --commerce`) and its commerce module ([commerce.js](../../create-custom-element/templates/commerce/commerce.js), [COMMERCE_CART_RECIPE.md](../../create-custom-element/references/COMMERCE_CART_RECIPE.md)). Its properties name the fee product's ERC, the payment method key and the provider's display name.

- **On load:** `product(context, erc)` for the fee and its price, `addresses(context)` for the billing address. When the page URL has `?order=<id>`, read `placedOrder(id)`: `paymentStatus` `0` is paid (show "Payment received", `summary.totalFormatted` and the order id as the receipt number), `4` failed (show the error and the *Pay* button again), anything else pending.
- **On *Pay*:** `createCart(context, [{skuId, quantity: 1}])` (a **new** cart, so the buyer's shopping cart stays as it is), find the method with the configured key in `paymentMethods(cart.id)`, `checkout(cart.id, {addressId, paymentMethod})`, then `window.location.assign(await paymentURL(order.id, <this page>?order=<id>))`.

## Build order

The catalog's site and account (with an address) first, then the microservice, then the catalog (fee product and payment method), the custom element, and the page that places it.

**Liferay deletes the provider from the channel's payment methods** on every shutdown and every redeploy of the microservice (#393). The microservice's deploy script and its `--verify`, which runs after every Liferay start, put it back from the catalog file (`restored payment method ...`).

## Checking it

- As the buyer persona in the browser (browser-use skill): open the page, pay, and see "Payment received" with the receipt number after the redirect.
- The microservice's log has the set-up, authorize and capture lines for the order (`docker logs <container>`).
- As the administrator, read the order back: `GET /o/headless-commerce-admin-order/v1.0/orders/{id}?nestedFields=orderItems` shows the account, only the fee SKU, `paymentStatus` `0`, the payment method key and the transaction code in `transactionId`.
- The order appears in the buyer's orders; its order status stays *Pending* until the shop processes it, like any order.
- The buyer's shopping cart still holds what it held before.

## A real provider

Not checked here, from Liferay's documentation and code: to connect a real provider later, use `paymentIntegrationType: 4` (online redirect): `/set-up-payment` creates the payment at the provider and answers with the provider's `redirectURL`; Liferay sends the browser there, and the provider returns to the payment entry's `callbackURL` (or `cancelURL`), after which Liferay calls `/authorize` and `/capture`. The element, the catalog and the order stay the same.
