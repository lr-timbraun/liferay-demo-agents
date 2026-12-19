/* global Liferay */

// Add to cart and check out as the signed-in buyer, with Liferay's delivery APIs. Every call runs with the user's
// session (Liferay.Util.fetch), so the account's prices, discounts and permissions apply.

const CART = '/o/headless-commerce-delivery-cart/v1.0';
const CATALOG = '/o/headless-commerce-delivery-catalog/v1.0';
const ADMIN_USER = '/o/headless-admin-user/v1.0';

const OPEN = 2;

async function request(path, options = {}) {
	const response = await Liferay.Util.fetch(path, {
		...options,
		body: options.body === undefined ? undefined : JSON.stringify(options.body),
		headers: {'Content-Type': 'application/json'},
	});

	if (!response.ok) {
		let detail = '';

		try {
			const body = await response.json();

			// Liferay puts the reason in detail, e.g. "The specified quantity is unavailable."
			detail = body.detail || body.title || body.message || '';
		}
		catch (error) {
			detail = '';
		}

		throw new Error(`HTTP ${response.status}${detail ? `: ${detail}` : ''}`);
	}

	return response.status === 204 ? null : response.json();
}

// The page's channel, the user's selected account and the channel's currency. A buyer cannot read the channel
// list or a channel by ERC (empty list, 404): the page's commerce context is the only source.
export function commerceContext() {
	const context = Liferay.CommerceContext || {};
	const accountId = context.account && context.account.accountId;

	if (!context.commerceChannelId) {
		throw new Error('This site has no commerce channel');
	}

	if (!accountId || accountId <= 0) {
		throw new Error('No account is selected');
	}

	return {
		accountId,
		channelId: context.commerceChannelId,
		currencyCode: context.currency && context.currency.currencyCode,
	};
}

// The channel's products with their SKUs and the account's prices. The SKU path takes the product's productId,
// not its id.
export async function products({accountId, channelId}, search = '') {
	const query = new URLSearchParams({accountId, pageSize: '50'});

	if (search) {
		query.set('search', search);
	}

	const page = await request(
		`${CATALOG}/channels/${channelId}/products?${query}`
	);

	return Promise.all(
		page.items.map(async (product) => {
			const skus = await request(
				`${CATALOG}/channels/${channelId}/products/${product.productId}/skus?accountId=${accountId}`
			);

			return {...product, skus: skus.items};
		})
	);
}

// One product by its external reference code, with its SKUs, or null.
export async function product({accountId, channelId}, externalReferenceCode) {
	const query = new URLSearchParams({
		accountId,
		filter: `externalReferenceCode eq '${externalReferenceCode}'`,
	});
	const page = await request(`${CATALOG}/channels/${channelId}/products?${query}`);

	if (!page.items.length) {
		return null;
	}

	const skus = await request(
		`${CATALOG}/channels/${channelId}/products/${page.items[0].productId}/skus?accountId=${accountId}`
	);

	return {...page.items[0], skus: skus.items};
}

// The account's open cart in this channel (the one the Mini Cart shows), or null. The list holds open carts only.
export async function openCart({accountId, channelId}) {
	const page = await request(
		`${CART}/channels/${channelId}/account/${accountId}/carts?pageSize=1`
	);

	return (
		page.items.find(
			(cart) => cart.orderStatusInfo && cart.orderStatusInfo.code === OPEN
		) || null
	);
}

// Adds a SKU: to the open cart, or to a new cart created with it. Adding a SKU that is already in the cart adds to
// its quantity. `options` is only needed for options that are not SKU contributors: Liferay fills a SKU's own
// option values in itself.
export async function addToCart(context, {options, quantity, skuId}) {
	const item = {quantity, skuId};

	if (options) {
		item.options = JSON.stringify(options);
	}

	const cart = await openCart(context);

	if (cart) {
		await request(`${CART}/carts/${cart.id}/items`, {body: item, method: 'POST'});

		notifyMiniCart(cart.id);

		return cart.id;
	}

	const created = await createCart(context, [item]);

	notifyMiniCart(created.id);

	return created.id;
}

// A new cart with these items, beside any open cart the account has (for an order that must hold only these items,
// such as a fee).
export function createCart({accountId, channelId, currencyCode}, items) {
	return request(`${CART}/channels/${channelId}/carts`, {
		body: {accountId, cartItems: items, currencyCode},
		method: 'POST',
	});
}

// Refreshes Liferay's Mini Cart and cart widgets on the page.
function notifyMiniCart(orderId) {
	if (Liferay.fire) {
		Liferay.fire('current-order-updated', {order: {id: orderId}});
	}
}

export async function cartItems(cartId) {
	const page = await request(`${CART}/carts/${cartId}/items?pageSize=100`);

	return page.items;
}

// Whether the storefront would let the buyer add the SKU: Liferay refuses an unavailable SKU without back orders
// with HTTP 400 "The specified quantity is unavailable."
export function orderable(sku) {
	return (
		sku.purchasable &&
		(sku.backOrderAllowed ||
			!sku.availability ||
			sku.availability.label !== 'unavailable')
	);
}

// The placed order as the buyer sees it (status, payment status, totals).
export function placedOrder(orderId) {
	return request(`/o/headless-commerce-delivery-order/v1.0/placed-orders/${orderId}`);
}

// Where the buyer pays a placed order: Liferay's payment servlet (/o/commerce-payment), which runs the order's
// payment method (a payment integration calls its provider) and then sends the browser to callbackURL. The answer
// is the URL as plain text; navigate to it with window.location.assign.
export async function paymentURL(orderId, callbackURL) {
	const response = await Liferay.Util.fetch(
		`/o/headless-commerce-delivery-order/v1.0/placed-orders/${orderId}/payment-url?callbackURL=${encodeURIComponent(callbackURL)}`
	);

	if (!response.ok) {
		throw new Error(`HTTP ${response.status}`);
	}

	return response.text();
}

// The account's addresses; the buyer can read them through the account API.
export async function addresses({accountId}) {
	const page = await request(
		`${ADMIN_USER}/accounts/${accountId}/postal-addresses?pageSize=50`
	);

	return page.items;
}

export async function paymentMethods(cartId) {
	const page = await request(`${CART}/carts/${cartId}/payment-methods`);

	return page.items;
}

// Sets the addresses and the payment method, then checks out. The cart's id stays the placed order's id.
export async function checkout(cartId, {addressId, paymentMethod}) {
	await request(`${CART}/carts/${cartId}`, {
		body: {
			billingAddressId: addressId,
			paymentMethod,
			shippingAddressId: addressId,
		},
		method: 'PATCH',
	});

	return request(`${CART}/carts/${cartId}/checkout`, {method: 'POST'});
}
