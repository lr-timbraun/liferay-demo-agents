"""Unit tests for the catalog on 2026.Q3 and the 2026.Q1 LTS (#566): ids sent with every association, price entries
without a PUT by ERC, discounts the LTS will not PUT again, associations the LTS stores twice, and the product's own
shipping settings."""

import copy
import importlib.util
import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SKILL = ROOT / "skills/catalog-management"
sys.path.insert(0, str(ROOT / "lib"))

from lda import commerce  # noqa: E402

spec = importlib.util.spec_from_file_location("deploy_catalog_566", SKILL / "scripts/deploy_catalog.py")
deploy_catalog = importlib.util.module_from_spec(spec)
spec.loader.exec_module(deploy_catalog)

TEMPLATE = json.loads((ROOT / "tests/fixtures/catalog-management/catalog.json").read_text(encoding="utf-8"))
PRICING = deploy_catalog.PRICING
CATALOG = deploy_catalog.CATALOG


class Liferay:
    """GETs answer from `stored`; other calls answer from `answers` (method, path) -> (status, data), else 200."""

    def __init__(self, stored=None, answers=None):
        self.stored, self.answers, self.calls = stored or {}, answers or {}, []

    def request(self, method, path, body=None, form=None, files=None):
        self.calls.append((method, path, body))
        if method == "GET":
            return (200, self.stored[path]) if path in self.stored else (404, {"status": "NOT_FOUND"})
        return self.answers.get((method, path), (200, {"id": 7, "priceEntryId": 70}))

    def get(self, path):
        return self.request("GET", path)

    def sent(self, method, fragment):
        return [(path, body) for m, path, body in self.calls if m == method and fragment in path]


def deployer(data, liferay):
    d = deploy_catalog.Deployer(liferay, data, SKILL / "templates")
    d.channel_id = 11
    d.ids.update({("sku", erc): 500 + i for i, erc in enumerate(sorted(set(d.sku_ercs.values())))})
    return d


def pricing_openapi(put, tier_needs_entry=True):
    operations = {"get": {}, "patch": {}, "put": {}} if put else {"get": {}, "patch": {}}
    required = ["minimumQuantity", "price"] + (["priceEntryId"] if tier_needs_entry else [])
    return 200, {
        "paths": {commerce.PRICE_ENTRY_BY_ERC: operations},
        "components": {"schemas": {"TierPrice": {"required": required}}},
    }


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        (pricing_openapi(True, tier_needs_entry=False), (True, True)),  # one PUT with the tier prices
        (pricing_openapi(True), (True, False)),  # 2026.Q3
        (pricing_openapi(False), (False, False)),  # 2026.Q1 LTS
        ((404, None), (True, True)),
        ((200, []), (True, True)),
    ],
)
def test_price_entry_support(answer, expected):
    assert tuple(commerce.price_entry_support(lambda path: answer)) == expected


def price_list_data():
    data = copy.deepcopy(TEMPLATE)
    data["discounts"] = []
    data["priceLists"] = [next(p for p in data["priceLists"] if any(e.get("tiers") for e in p.get("entries") or []))]
    data["priceLists"][0]["accountGroups"] = []
    data["priceLists"][0]["channels"] = []
    return data


def test_price_list_associations_and_entries_carry_ids():
    data = price_list_data()
    price_list = data["priceLists"][0]
    price_list["channels"], price_list["accountGroups"] = ["ACME_PORTAL"], ["ACME_AG"]
    data["channel"]["erc"] = "ACME_PORTAL"
    liferay = Liferay({f"{deploy_catalog.ACCOUNT_GROUPS}/by-external-reference-code/ACME_AG": {"id": 33}})
    d = deployer(data, liferay)
    d.deploy_prices()
    [(_, channel)] = liferay.sent("POST", "/price-list-channels")
    assert channel == {"channelExternalReferenceCode": "ACME_PORTAL", "channelId": 11, "priceListId": 7}
    [(_, group)] = liferay.sent("POST", "/price-list-account-groups")
    assert group["accountGroupId"] == 33 and group["priceListId"] == 7
    entries = liferay.sent("PUT", "/price-entries/")
    assert entries and all(body["priceListId"] == 7 and body["skuId"] >= 500 for _, body in entries)


def test_one_put_with_the_tier_prices_where_liferay_takes_them():
    data = price_list_data()
    liferay = Liferay({f"{PRICING}/openapi.json": pricing_openapi(True, tier_needs_entry=False)[1]})
    deployer(data, liferay).deploy_prices()
    entries = liferay.sent("PUT", "/price-entries/")
    assert any(body["tierPrices"] for _, body in entries)
    assert not liferay.sent("POST", "/tier-prices")


def test_tier_prices_that_need_the_entry_id_follow_the_put():
    data = price_list_data()
    liferay = Liferay({f"{PRICING}/openapi.json": pricing_openapi(True)[1]})
    deployer(data, liferay).deploy_prices()
    entries = liferay.sent("PUT", "/price-entries/")
    assert entries and all("tierPrices" not in body for _, body in entries)
    tiers = liferay.sent("POST", "/price-entries/70/tier-prices")
    assert tiers and all(body["priceEntryId"] == 70 for _, body in tiers)


def test_without_put_the_entry_is_created_and_each_tier_saved_with_its_entry_id():
    data = price_list_data()
    liferay = Liferay({f"{PRICING}/openapi.json": pricing_openapi(False)[1]})
    d = deployer(data, liferay)
    d.deploy_prices()
    assert not liferay.sent("PUT", "/price-entries/")
    created = liferay.sent("POST", "/price-lists/7/price-entries")
    assert created and all("tierPrices" not in body for _, body in created)
    tiers = liferay.sent("POST", "/price-entries/70/tier-prices")
    expected = sum(len(e.get("tiers") or []) for e in data["priceLists"][0]["entries"])
    assert len(tiers) == expected > 0
    assert all(body["priceEntryId"] == 70 for _, body in tiers)


def test_without_put_an_existing_entry_and_tier_are_patched():
    data = price_list_data()
    price_list = data["priceLists"][0]
    entry = next(e for e in price_list["entries"] if e.get("tiers"))
    price_list["entries"] = [entry]
    entry["tiers"] = entry["tiers"][:1]
    entry_erc = f"{price_list['erc']}_{deployer(data, Liferay()).sku_ercs[entry['sku']]}"
    tier_erc = f"{entry_erc}_T{entry['tiers'][0]['minQuantity']}"
    liferay = Liferay(
        {
            f"{PRICING}/openapi.json": pricing_openapi(False)[1],
            f"{PRICING}/price-entries/by-externalReferenceCode/{entry_erc}": {"priceEntryId": 81},
            f"{PRICING}/tier-prices/by-externalReferenceCode/{tier_erc}": {"id": 90},
        }
    )
    deployer(data, liferay).deploy_prices()
    assert [p for p, _ in liferay.sent("PATCH", "/price-entries/")] == [
        f"{PRICING}/price-entries/by-externalReferenceCode/{entry_erc}"
    ]
    [(path, tier)] = liferay.sent("PATCH", "/tier-prices/")
    assert tier["priceEntryId"] == 81
    assert not liferay.sent("POST", "/price-entries")


def discount_data(target):
    data = copy.deepcopy(TEMPLATE)
    data["priceLists"] = []
    data["discounts"] = [next(d for d in data["discounts"] if d["target"] == target)]
    data["discounts"][0]["accountGroups"] = []
    return data


def test_a_discount_the_put_will_not_update_is_patched():
    data = discount_data("products")
    erc = data["discounts"][0]["erc"]
    path = f"{PRICING}/discounts/by-externalReferenceCode/{erc}"
    liferay = Liferay(
        {path: {"id": 5}, **{f"{CATALOG}/products/by-externalReferenceCode/{p}": {"productId": 61} for p in data["discounts"][0]["appliesTo"]}},
        {("PUT", path): (404, {"status": "NOT_FOUND"})},
    )  # fmt: skip
    deployer(data, liferay).deploy_prices()
    [(_, body)] = liferay.sent("PATCH", path)
    assert body["title"] == data["discounts"][0]["title"]


def test_a_discount_that_does_not_exist_still_fails_on_404():
    data = discount_data("products")
    path = f"{PRICING}/discounts/by-externalReferenceCode/{data['discounts'][0]['erc']}"
    liferay = Liferay(answers={("PUT", path): (404, {"status": "NOT_FOUND"})})
    with pytest.raises(SystemExit, match="saving discount"):
        deployer(data, liferay).deploy_prices()


def test_a_discount_product_link_is_sent_once_with_the_product_id():
    data = discount_data("products")
    discount = data["discounts"][0]
    links = f"{PRICING}/discounts/by-externalReferenceCode/{discount['erc']}/discount-products"
    products = {f"{CATALOG}/products/by-externalReferenceCode/{p}": {"productId": 61} for p in discount["appliesTo"]}
    liferay = Liferay(products)
    deployer(data, liferay).deploy_prices()
    sent = liferay.sent("POST", "/discount-products")
    assert sent and all(body["productId"] == 61 for _, body in sent)

    # A re-run: the LTS would store the link a second time instead of answering 409.
    liferay = Liferay({**products, f"{links}?pageSize=500": {"items": [{"productId": 61}]}})
    deployer(data, liferay).deploy_prices()
    assert not liferay.sent("POST", "/discount-products")


def test_the_products_own_shipping_settings_are_patched_where_they_differ():
    data = copy.deepcopy(TEMPLATE)
    product = next(p for p in data["products"] if not p.get("categories") and not p.get("options"))
    product.update(shippable=True, freeShipping=False, images=[], skus=[])
    path = f"{CATALOG}/products/by-externalReferenceCode/{product['erc']}"
    lts_defaults = {"shippable": True, "freeShipping": True, "shippingSeparately": True}
    liferay = Liferay({f"{path}/shippingConfiguration": lts_defaults})
    d = deployer(data, liferay)
    d.tax_category_ids = {k: 31 for k in ("ACME_TAX_STANDARD", "ACME_TAX_SERVICES", "ACME_TAX_REDUCED")}
    d.deploy_product(product)
    [(_, body)] = liferay.sent("PATCH", "/shippingConfiguration")
    assert body == {"shippable": True, "freeShipping": False, "shippingSeparately": False}

    liferay = Liferay(
        {f"{path}/shippingConfiguration": {"shippable": True, "freeShipping": False, "shippingSeparately": False}}
    )
    d = deployer(data, liferay)
    d.tax_category_ids = {k: 31 for k in ("ACME_TAX_STANDARD", "ACME_TAX_SERVICES", "ACME_TAX_REDUCED")}
    d.deploy_product(product)
    assert not liferay.sent("PATCH", "/shippingConfiguration")
