"""Unit tests for the catalog-management deploy script: channel and product settings (#21), shippable through
/configuration (#22), orders (#23), category discounts and bulk tier prices (#44)."""

import copy
import importlib.util
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
SKILL = ROOT / "skills/catalog-management"
sys.path.insert(0, str(ROOT / "lib"))

spec = importlib.util.spec_from_file_location("deploy_catalog", SKILL / "scripts/deploy_catalog.py")
deploy_catalog = importlib.util.module_from_spec(spec)
spec.loader.exec_module(deploy_catalog)

TEMPLATE = json.loads((ROOT / "tests/fixtures/catalog-management/catalog.json").read_text(encoding="utf-8"))


def problems_for(data):
    return "\n".join(deploy_catalog.Validator(data, SKILL / "templates").run())


class FakeLiferay:
    """Records every call; answers GETs from `stored` (path -> data) and everything else with 200."""

    def __init__(self, stored=None):
        self.stored = stored or {}
        self.calls = []

    def request(self, method, path, body=None, form=None, files=None):
        self.calls.append((method, path, body if form is None else form))
        if method == "GET":
            return (200, self.stored[path]) if path in self.stored else (404, {"status": "NOT_FOUND"})
        return 200, {"id": 7}

    def get(self, path):
        return self.request("GET", path)

    def jsonws(self, method_path, **params):
        return self.request("POST", f"/api/jsonws/{method_path}", form=params)

    def sent(self, method, fragment):
        return [body for m, path, body in self.calls if m == method and fragment in path]


# ---- validation -------------------------------------------------------------------------------------------------


def test_template_is_valid():
    assert problems_for(TEMPLATE) == ""


def test_payment_method_needs_an_engine_key_and_a_name():
    data = copy.deepcopy(TEMPLATE)
    data["channel"]["paymentMethods"] = [{"engine": "Money Order"}]
    problems = problems_for(data)
    assert "paymentMethods[0].engine" in problems
    assert "paymentMethods[0].name: is required" in problems


def test_payment_engine_only_once():
    data = copy.deepcopy(TEMPLATE)
    data["channel"]["paymentMethods"] = [{"engine": "money-order", "name": "A"}, {"engine": "money-order", "name": "B"}]
    assert "[catalog-management.payment-method-per-engine]" in problems_for(data)


def test_tax_category_must_be_in_the_file():
    data = copy.deepcopy(TEMPLATE)
    data["products"][0]["taxCategory"] = "ACME_TAX_MISSING"
    assert "[catalog-management.tax-category-in-file]" in problems_for(data)


def test_shippable_must_be_boolean():
    data = copy.deepcopy(TEMPLATE)
    data["products"][0]["shippable"] = "no"
    assert "products[0].shippable: must be true or false" in problems_for(data)


def test_order_rules():
    data = copy.deepcopy(TEMPLATE)
    data["orders"][0].update(status="shipped", paymentStatus="done", orderDate="03.10.2026")
    data["orders"][0]["items"] = [{"sku": "NOPE", "quantity": 0}]
    problems = problems_for(data)
    assert "orders[0].status: [catalog-management.order-status]" in problems
    assert "orders[0].paymentStatus: [catalog-management.order-status]" in problems
    assert "orders[0].orderDate" in problems
    assert "'NOPE' is not a SKU code or ERC of this file" in problems
    assert "items[0].quantity" in problems


def test_order_needs_items_and_a_channel():
    data = copy.deepcopy(TEMPLATE)
    del data["channel"]
    data["orders"][0]["items"] = []
    problems = problems_for(data)
    assert "[catalog-management.order-items]" in problems
    assert "[catalog-management.orders-need-channel]" in problems


# ---- deployment -------------------------------------------------------------------------------------------------


def deployer(data, stored=None):
    fake = FakeLiferay(stored)
    d = deploy_catalog.Deployer(fake, data, SKILL / "templates")
    d.channel_id = 11
    return fake, d


def test_category_discount_is_sent_with_the_category_id():
    data = copy.deepcopy(TEMPLATE)
    data["discounts"] = [d for d in data["discounts"] if d["target"] == "categories"]
    vocabulary, category = data["categoryVocabulary"], data["discounts"][0]["appliesTo"][0]
    # Product categories live in a vocabulary of the Global site (#392): the site, then the vocabulary, then the category.
    taxonomy = deploy_catalog.TAXONOMY
    fake, d = deployer(
        data,
        {
            "/o/headless-admin-user/v1.0/sites/by-friendly-url-path/global": {"id": 20},
            f"{taxonomy}/sites/20/taxonomy-vocabularies/by-external-reference-code/{vocabulary}": {"id": 300},
            f"{taxonomy}/taxonomy-vocabularies/300/taxonomy-categories/by-external-reference-code/{category}": {
                "id": "4711"
            },
            f"{deploy_catalog.ACCOUNT_GROUPS}/by-external-reference-code/ACME_AG_GOLD_PARTNERS": {},
        },
    )
    d.category_ids = {}
    data["priceLists"] = []
    d.deploy_prices()
    assert fake.sent("POST", "/discount-categories") == [{"categoryId": 4711}]


def test_tier_prices_are_bulk_prices():
    data = copy.deepcopy(TEMPLATE)
    data["discounts"] = []
    data["priceLists"] = [data["priceLists"][1]]
    fake, d = deployer(data)
    d.deploy_prices()
    assert all(body["bulkPricing"] is True for body in fake.sent("PUT", "/price-entries/"))


def test_shipping_and_tax_go_to_configuration():
    data = copy.deepcopy(TEMPLATE)
    product = data["products"][1]
    _, d = deployer(data)
    d.tax_category_ids = {"ACME_TAX_STANDARD": 31}
    assert d.product_configuration(product) == {
        "productShippingConfiguration": {"shippable": True, "freeShipping": False, "shippingSeparately": False},
        "productTaxConfiguration": {"id": 31, "taxable": True},
    }
    product.update(shippable=False, freeShipping=True)
    del product["taxCategory"]
    assert d.product_configuration(product) == {
        "productShippingConfiguration": {"shippable": False, "freeShipping": True, "shippingSeparately": False}
    }


def test_the_product_put_carries_the_shipping_settings():
    # Without them Liferay resets the product's own copy, which the admin's product screen shows, to shippable,
    # free shipping and ship separately (#395).
    data = copy.deepcopy(TEMPLATE)
    product = next(p for p in data["products"] if not p.get("categories") and not p.get("options"))
    product.update(shippable=False, images=[])
    fake, d = deployer(data)
    d.tax_category_ids = {"ACME_TAX_STANDARD": 31}
    d.deploy_product(product)
    [put] = fake.sent("PUT", f"/products/by-externalReferenceCode/{product['erc']}")
    assert put["productConfiguration"]["productShippingConfiguration"] == {
        "shippable": False,
        "freeShipping": False,
        "shippingSeparately": False,
    }


def order_paths(erc):
    path = f"{deploy_catalog.ORDERS}/by-externalReferenceCode/{erc}"
    return path, f"{deploy_catalog.ACCOUNTS}/by-external-reference-code/ACME_ACC_ALPINE"


def test_existing_order_is_never_posted_again_and_the_put_keeps_its_totals():
    data = copy.deepcopy(TEMPLATE)
    data["orders"] = data["orders"][:1]
    order = data["orders"][0]
    path, account = order_paths(order["erc"])
    stored = {
        "accountId": 1,
        "channelId": 11,
        "currencyCode": "EUR",
        "billingAddressId": 2,
        "shippingAddressId": 2,
        "purchaseOrderNumber": order["purchaseOrderNumber"],
        "orderStatus": 2,
        "paymentStatus": 1,
        "subtotalAmount": 578.0,
        "totalAmount": 520.2,
        "taxAmountValue": 0.0,
    }
    fake, d = deployer(data, {path: stored, account: {}})
    d.deploy_orders()
    assert fake.sent("POST", deploy_catalog.ORDERS) == []
    [body] = fake.sent("PUT", path)
    assert body["subtotal"] == 578.0 and body["total"] == 520.2
    assert body["orderStatus"] == 0 and body["paymentStatus"] == 0
    assert body["purchaseOrderNumber"] == order["purchaseOrderNumber"]
    assert body["accountId"] == 1 and body["billingAddressId"] == 2


def test_order_in_its_target_status_is_left_alone():
    data = copy.deepcopy(TEMPLATE)
    data["orders"] = data["orders"][:1]
    order = data["orders"][0]
    path, account = order_paths(order["erc"])
    stored = {
        "orderStatus": 0,
        "paymentStatus": 0,
        "purchaseOrderNumber": order["purchaseOrderNumber"],
        "orderDate": f"{order['orderDate']}T10:00:00Z",
    }
    fake, d = deployer(data, {path: stored, account: {}})
    d.deploy_orders()
    assert [c for c in fake.calls if c[0] != "GET"] == []


def test_new_order_is_posted_open_with_its_items_and_the_channel_id():
    data = copy.deepcopy(TEMPLATE)
    data["orders"] = data["orders"][:1]
    order = data["orders"][0]
    path, account = order_paths(order["erc"])
    fake, d = deployer(data, {account: {}})
    fake.request = _creates(fake, path)
    d.deploy_orders()
    [body] = fake.sent("POST", deploy_catalog.ORDERS)
    assert body["orderStatus"] == 2 and body["channelId"] == 11
    assert body["orderItems"][0] == {
        "externalReferenceCode": f"{order['erc']}_1",
        "skuExternalReferenceCode": "ACME_SKU_BV300_T",
        "quantity": order["items"][0]["quantity"],
    }
    assert body["orderDate"] == f"{order['orderDate']}T10:00:00Z"


def _creates(fake, path):
    """After the POST, the order can be read: open, without a purchase order number."""
    original = FakeLiferay.request.__get__(fake)

    def request(method, p, body=None, form=None, files=None):
        if method == "POST" and p == deploy_catalog.ORDERS:
            fake.stored[path] = {"orderStatus": 2, "paymentStatus": 1, "totalAmount": 1.0, "subtotalAmount": 1.0}
        return original(method, p, body, form, files)

    return request


def test_missing_account_stops_before_any_order_is_sent():
    data = copy.deepcopy(TEMPLATE)
    fake, d = deployer(data)
    try:
        d.deploy_orders()
    except SystemExit as error:
        assert "[catalog-management.order-accounts-first]" in str(error)
    else:
        raise AssertionError("expected the script to stop")
    assert [c for c in fake.calls if c[0] != "GET"] == []


# ---- orders placed by their buyer (#391) -------------------------------------------------------------------------


def test_placed_by_must_be_an_email():
    data = copy.deepcopy(TEMPLATE)
    data["orders"][0]["placedBy"] = "Lena Wolf"
    assert "[catalog-management.order-placed-by]" in problems_for(data)


def test_order_placed_by_its_buyer_is_opened_by_the_buyer_and_completed_by_the_admin(monkeypatch):
    """The buyer opens the cart (and becomes its author); the admin names it, adds the items and sets date and
    status. Without placedBy the admin POSTs the order and is its author."""
    data = copy.deepcopy(TEMPLATE)
    data["orders"] = data["orders"][:1]
    order = data["orders"][0]
    order["placedBy"] = "anna.hofmann@hofmann-water.com"
    path, account = order_paths(order["erc"])
    addresses = f"{account}/postal-addresses?pageSize=200"
    fake, d = deployer(
        data,
        {
            account: {"id": 5},
            addresses: {
                "items": [
                    {"externalReferenceCode": order["billingAddress"], "id": 8},
                    {"externalReferenceCode": order["shippingAddress"], "id": 9},
                ]
            },
        },
    )
    buyer = FakeLiferay()
    buyer.request = lambda method, p, body=None, form=None, files=None: (
        buyer.calls.append((method, p, body)),
        (200, {"id": 77}),
    )[1]
    fake.as_user = lambda email, password: buyer
    monkeypatch.setattr(deploy_catalog.personas, "password", lambda email, root=".": "secret")
    original = FakeLiferay.request.__get__(fake)

    def request(method, p, body=None, form=None, files=None):
        if method == "PATCH" and p == f"{deploy_catalog.ORDERS}/77":
            fake.stored[path] = {
                "orderStatus": 2,
                "paymentStatus": 1,
                "totalAmount": 1.0,
                "orderDate": "2026-12-17T20:00:00Z",
            }
        return original(method, p, body, form, files)

    fake.request = request
    d.deploy_orders()
    [(method, cart_path, cart)] = buyer.calls
    assert cart_path == f"{deploy_catalog.CART}/channels/11/carts"
    assert cart == {"accountId": 5, "currencyCode": "EUR", "billingAddressId": 8, "shippingAddressId": 9}
    assert [c for c in fake.calls if c[:2] == ("POST", deploy_catalog.ORDERS)] == []  # the admin never creates it
    assert fake.sent("PATCH", f"{deploy_catalog.ORDERS}/77") == [{"externalReferenceCode": order["erc"]}]
    assert fake.sent("POST", f"{path}/orderItems")[0] == {
        "externalReferenceCode": f"{order['erc']}_1",
        "skuExternalReferenceCode": "ACME_SKU_BV300_T",
        "quantity": order["items"][0]["quantity"],
    }
    [put] = fake.sent("PUT", path)
    assert put["orderDate"] == f"{order['orderDate']}T10:00:00Z"  # the cart API takes no date


# ---- category display pages (#392) -------------------------------------------------------------------------------


def test_every_category_of_the_vocabulary_gets_the_category_page():
    """The channel default alone leaves /g/<category> at 404 when the site has a category display page template:
    each category gets the page itself; a missing one is added, one on another page is moved."""
    channels = "/o/headless-commerce-admin-channel/v1.0"
    categories = "/o/headless-admin-taxonomy/v1.0/taxonomy-vocabularies/5/taxonomy-categories?flatten=true&pageSize=500"
    stored = {
        "/o/headless-admin-site/v1.0/sites/ACME_SITE/site-pages/acme-category": {"uuid": "PAGE"},
        categories: {"items": [{"id": "11"}, {"id": "12"}, {"id": "13"}]},
        f"{channels}/channels/by-externalReferenceCode/ACME_PORTAL/category-display-pages?pageSize=500": {
            "items": [
                {"id": 91, "categoryId": 12, "pageUuid": "OTHER"},
                {"id": 92, "categoryId": 13, "pageUuid": "PAGE"},
            ]
        },
    }
    fake, d = deployer(copy.deepcopy(TEMPLATE), stored)
    d._vocabulary_id = 5
    assert d.deploy_category_display_pages(TEMPLATE["channel"]) == 3
    assert fake.sent("POST", "/category-display-pages") == [{"categoryId": 11, "pageUuid": "PAGE"}]
    assert fake.sent("PATCH", f"{channels}/category-display-pages/91") == [{"pageUuid": "PAGE"}]
    assert fake.sent("PATCH", "/category-display-pages/92") == []
