"""Unit tests for the read-only --verify of catalog-management's scripts (#172): an unchanged catalog verifies without
a single write, and a change made in Liferay is named with the value found and the value expected."""

import base64
import copy
import importlib.util
import json
import pathlib
import sys
import urllib.parse

ROOT = pathlib.Path(__file__).resolve().parents[2]
SKILL = ROOT / "skills/catalog-management"
sys.path.insert(0, str(ROOT / "lib"))


def load(name):
    spec = importlib.util.spec_from_file_location(name, SKILL / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


deploy_catalog = load("deploy_catalog")
categories_script = load("deploy_product_categories")
language_id = deploy_catalog.language_id

TEMPLATE = json.loads((ROOT / "tests/fixtures/catalog-management/catalog.json").read_text(encoding="utf-8"))
CATEGORIES = json.loads((SKILL / "templates/categories.json").read_text(encoding="utf-8"))

# The JSON-WS services --verify may call: each one only reads.
JSONWS_READS = {
    "commerce.commercechannel/get-commerce-channel",
    "group/get-group",
    "commerce.commercepaymentmethodgrouprel/get-commerce-payment-method-group-rels",
    "commerce.cptaxcategory/get-cp-tax-categories",
    "sap.sapentry/get-company-sap-entries",
}


class ReadOnly:
    """A Liferay client that answers GETs from a table and fails the test on any write: a REST call other than GET,
    or a JSON-WS service that is not one of JSONWS_READS."""

    def __init__(self, answers):
        self.answers = answers
        self.calls = []

    def request(self, method, path, body=None, form=None, files=None):
        service = path.split("?")[0].removeprefix("/api/jsonws/") if path.startswith("/api/jsonws/") else None
        if method != "GET" and service not in JSONWS_READS:
            raise AssertionError(f"--verify wrote to Liferay: {method} {path}")
        self.calls.append((method, path))
        key = service if method == "POST" else path
        return (200, self.answers[key]) if key in self.answers else (404, {"status": "NOT_FOUND"})

    def get(self, path, headers=None):
        return self.request("GET", path)

    def jsonws(self, method_path, **params):
        return self.request("POST", f"/api/jsonws/{method_path}", form=params)

    def as_guest(self):
        return self


def en(value):
    """A file text as Liferay's commerce APIs return it: a map keyed by language id."""
    return {"en_US": value} if isinstance(value, str) else {language_id(k): v for k, v in value.items()}


def stored_catalog(data):
    """The GET answers of a Liferay that holds the file's catalog exactly as a deploy left it."""
    c = deploy_catalog
    q = urllib.parse.quote
    a = {}
    a[f"{c.CATALOG}/catalog/by-externalReferenceCode/ACME_PARTS"] = {
        "id": 1,
        "name": data["catalog"]["name"],
        "currencyCode": "EUR",
        "defaultLanguageId": "en_US",
    }
    a[f"{c.PRICING}/price-lists?pageSize=200&filter=" + q("catalogId eq 1", safe="")] = {
        "items": [{"id": 2, "catalogId": 1, "catalogBasePriceList": True, "netPrice": True}]
    }
    ch = data["channel"]
    channel = f"{c.CHANNEL}/channels/by-externalReferenceCode/{ch['erc']}"
    a[channel] = {"id": 11, "name": ch["name"], "currencyCode": "EUR", "siteGroupId": 30}
    a[f"{c.SITES}/{ch['site']}"] = {"id": 30}
    a[f"{c.SITES}/{ch['site']}/site-pages/{ch['categoryDisplayPage']}"] = {"uuid": "page-uuid"}
    a[f"{channel}/default-category-display-pages"] = {"pageUuid": "page-uuid"}
    a[f"{channel}/category-display-pages?pageSize=500"] = {
        "items": [{"id": 1, "categoryId": 70, "pageUuid": "page-uuid"}]
    }
    a["/api/jsonws/commerce.commercechannel/get-commerce-channel?commerceChannelId=11"] = {"companyId": 5}
    a["group/get-group"] = {"groupId": 99}
    a["commerce.commercepaymentmethodgrouprel/get-commerce-payment-method-group-rels"] = [
        {"paymentIntegrationKey": m["engine"], "active": True, "priority": float(m.get("priority", 0))}
        for m in ch["paymentMethods"]
    ]
    # Product categories in the Global site (#392)
    a["/o/headless-admin-user/v1.0/sites/by-friendly-url-path/global"] = {"id": 20}
    a[f"{c.TAXONOMY}/sites/20/taxonomy-vocabularies/by-external-reference-code/{data['categoryVocabulary']}"] = {
        "id": 300
    }
    a[f"{c.TAXONOMY}/taxonomy-vocabularies/300/taxonomy-categories?flatten=true&pageSize=500"] = {
        "items": [{"id": "70"}]
    }
    a[f"{c.TAXONOMY}/taxonomy-vocabularies/300/taxonomy-categories/by-external-reference-code/ACME_CAT_WATER"] = {
        "id": "70"
    }
    for tax in data["taxCategories"]:
        a[f"{c.TAX_CATEGORIES}/by-externalReferenceCode/{tax['erc']}"] = {"id": 80 + len(a)}
    for group in data["specificationGroups"]:
        a[f"{c.CATALOG}/optionCategories/by-externalReferenceCode/{group['erc']}"] = {
            "key": group["key"],
            "title": en(group["title"]),
            "priority": float(group.get("priority", 0)),
        }
    for spec in data["specifications"]:
        a[f"{c.CATALOG}/specifications/by-external-reference-code/{spec['erc']}"] = {
            "key": spec["key"],
            "title": en(spec["title"]),
            "facetable": bool(spec.get("facetable")),
            "visible": spec.get("visible", True),
            "priority": float(spec.get("priority", 0)),
            "optionCategory": {"key": spec["group"]},
        }
    for option in data["options"]:
        a[f"{c.CATALOG}/options/by-externalReferenceCode/{option['erc']}"] = {
            "key": option["key"],
            "name": en(option["name"]),
            "fieldType": option["fieldType"],
            "required": bool(option.get("required")),
            "skuContributor": bool(option.get("skuContributor")),
            "facetable": bool(option.get("facetable")),
            "priority": 0.0,
        }
        for value in option["values"]:
            a[f"{c.CATALOG}/optionValues/by-externalReferenceCode/{value['erc']}"] = {
                "key": value["key"],
                "name": en(value["name"]),
                "priority": float(value.get("priority", 0)),
            }
    for index, product in enumerate(data["products"]):
        path = f"{c.CATALOG}/products/by-externalReferenceCode/{product['erc']}"
        stored = {"productId": 31 + index, "name": en(product["name"]), "productType": product.get("type", "simple")}
        stored["productStatus"] = 0
        if product.get("shortDescription"):
            stored["shortDescription"] = en(product["shortDescription"])
        a[path] = stored
        skus = [
            {
                "id": 41 + index * 10 + n,
                "externalReferenceCode": sku["erc"],
                "sku": sku["sku"],
                "price": f"{sku['price']:.2f}",
                "promoPrice": sku.get("promoPrice", 0),
                "cost": sku.get("cost", 0),
                "weight": sku.get("weight", 0),
                "purchasable": True,
                "published": True,
                "skuOptions": [{"key": k, "value": v} for k, v in (sku.get("options") or {}).items()],
            }
            for n, sku in enumerate(product["skus"])
        ]
        a[f"{path}/skus?pageSize=200"] = {"items": skus}
        a[f"{path}/skus?pageSize=1"] = {"items": skus[:1]}
        for sku in skus:
            a[f"{c.CATALOG}/skus/by-externalReferenceCode/{sku['externalReferenceCode']}"] = sku
        a[f"{path}/product-specifications?pageSize=200"] = {
            "items": [{"specificationKey": k, "value": en(v)} for k, v in (product.get("specifications") or {}).items()]
        }
        a[f"{path}/categories?pageSize=200"] = {
            "items": [{"externalReferenceCode": e} for e in product.get("categories") or []]
        }
        a[f"{path}/productOptions?pageSize=100"] = {"items": [{"key": k} for k in product.get("options") or []]}
        a[f"{path}/relatedProducts?pageSize=200"] = {
            "items": [
                {"productExternalReferenceCode": r["product"], "type": r.get("type", "related")}
                for r in product.get("related") or []
            ]
        }
        a[f"{path}/grouped-products?pageSize=200"] = {
            "items": [{"entryProductExternalReferenceCode": g["product"]} for g in product.get("grouped") or []]
        }
        for n, image in enumerate(product.get("images") or []):
            file_id = 600 + index * 10 + n
            a[
                f"{c.CATALOG}/attachment/by-externalReferenceCode/{c.Deployer.image_erc(product['erc'], image['file'])}"
            ] = {"fileEntryId": file_id}
            content = base64.b64encode((SKILL / "templates" / image["file"]).read_bytes()).decode()
            a[f"/o/headless-delivery/v1.0/documents/{file_id}?nestedFields=contentValue"] = {"contentValue": content}
        rules, availability = product.get("orderRules") or {}, product.get("availability") or {}
        a[f"{path}/configuration"] = {
            "minOrderQuantity": float(rules.get("min", 1)),
            "maxOrderQuantity": float(rules.get("max", 10000)),
            "multipleOrderQuantity": float(rules.get("multiple", 1)),
            "allowBackOrder": bool(availability.get("backOrders", False)),
            "displayAvailability": bool(availability.get("showAvailability", True)),
            "displayStockQuantity": bool(availability.get("showStockQuantity", False)),
            "minStockQuantity": float(availability.get("lowStockThreshold", 0)),
            "productShippingConfiguration": c.Deployer.shipping(product),
            "productTaxConfiguration": {"taxCategoryExternalReferenceCode": product.get("taxCategory")},
        }
        a[f"{path}/shippingConfiguration"] = c.Deployer.shipping(product)
    a[f"{c.ACCOUNT_GROUPS}/by-external-reference-code/ACME_AG_GOLD_PARTNERS"] = {"id": 40}
    sku_ercs = {s["sku"]: s["erc"] for p in data["products"] for s in p["skus"]}
    sku_ercs.update({s["erc"]: s["erc"] for p in data["products"] for s in p["skus"]})
    for n, price_list in enumerate(data["priceLists"]):
        path = f"{c.PRICING}/price-lists/by-externalReferenceCode/{price_list['erc']}"
        a[path] = {
            "id": 50 + n,
            "name": price_list["name"],
            "type": price_list.get("type", "price-list"),
            "currencyCode": "eur",
            "priority": float(price_list.get("priority", 0)),
            "netPrice": price_list.get("net", True),
        }
        a[f"{path}/price-list-channels?pageSize=500"] = {
            "items": [{"channelId": 11} for _ in price_list.get("channels") or []]
        }
        a[f"{path}/price-list-account-groups?pageSize=500"] = {
            "items": [{"accountGroupId": 40} for _ in price_list.get("accountGroups") or []]
        }
        entries = []
        for m, entry in enumerate(price_list["entries"]):
            entry_id = 700 + n * 10 + m
            entries.append(
                {
                    "externalReferenceCode": f"{price_list['erc']}_{sku_ercs[entry['sku']]}",
                    "priceEntryId": entry_id,
                    "price": entry["price"],
                }
            )
            a[f"{c.PRICING}/price-entries/{entry_id}/tier-prices?pageSize=200"] = {
                "items": [
                    {"minimumQuantity": float(t["minQuantity"]), "price": t["price"]} for t in entry.get("tiers") or []
                ]
            }
        a[f"{path}/price-entries?pageSize=500"] = {"items": entries}
    for discount in data["discounts"]:
        path = f"{c.PRICING}/discounts/by-externalReferenceCode/{discount['erc']}"
        limit = discount.get("usageLimit", "unlimited")
        stored = {
            "title": discount["title"],
            "target": discount["target"],
            "usePercentage": "percentage" in discount,
            "percentageLevel1": discount.get("percentage", discount.get("amount")),
            "maximumDiscountAmount": 0,
            "useCouponCode": bool(discount.get("couponCode")),
            "couponCode": discount.get("couponCode") or "",
            "limitationType": "unlimited" if limit == "unlimited" else "limited-for-accounts-and-total",
        }
        if limit != "unlimited":
            stored.update(limitationTimes=limit["total"], limitationTimesPerAccount=limit["perAccount"])
        a[path] = stored
        a[f"{path}/discount-categories?pageSize=500"] = {"items": [{"categoryId": 70}]}
        a[f"{path}/discount-products?pageSize=500"] = {"items": [{"productId": 32}]}
        a[f"{path}/discount-channels?pageSize=500"] = {"items": [{"channelId": 11}]}
        a[f"{path}/discount-account-groups?pageSize=500"] = {"items": [{"accountGroupId": 40}]}
    for warehouse in data["warehouses"]:
        path = f"{c.INVENTORY}/warehouses/by-externalReferenceCode/{warehouse['erc']}"
        a[path] = {
            "id": 90,
            "name": en(warehouse["name"]),
            "active": True,
            "street1": warehouse["street"],
            "zip": warehouse["postalCode"],
            "city": warehouse["city"],
            "countryISOCode": warehouse["country"],
        }
        a[f"{path}/warehouse-channels?pageSize=500"] = {"items": [{"channelId": 11}]}
    for stock in data["stock"]:
        item = f"{stock['warehouse']}_{sku_ercs[stock['sku']]}"
        a[f"{c.INVENTORY}/warehouseItems/by-externalReferenceCode/{item}"] = {"quantity": f"{stock['quantity']}.0"}
    for order in data["orders"]:
        path = f"{c.ORDERS}/by-externalReferenceCode/{order['erc']}"
        a[path] = {
            "orderStatus": c.ORDER_STATUSES[order.get("status", "completed")],
            "paymentStatus": c.PAYMENT_STATUSES[order.get("paymentStatus", "paid")],
            "purchaseOrderNumber": order.get("purchaseOrderNumber"),
            "totalAmount": 100,
        }
        a[f"{path}/orderItems?pageSize=200"] = {
            "items": [
                {"externalReferenceCode": f"{order['erc']}_{i + 1}", "quantity": item["quantity"], "unitPrice": 10}
                for i, item in enumerate(order["items"])
            ]
        }
    a["sap.sapentry/get-company-sap-entries"] = [
        {
            "name": c.SKU_POLICY,
            "enabled": True,
            "defaultSAPEntry": True,
            "allowedServiceSignatures": "\n".join(c.SKU_SIGNATURES),
        }
    ]
    a[f"{c.DELIVERY}/channels/11/products/31/skus/41?currencyCode=EUR"] = {}
    return a


def verify_catalog(data, answers):
    liferay = ReadOnly(answers)
    deployer = deploy_catalog.Deployer(liferay, data, SKILL / "templates")
    deployer._company_id = "5"  # read from the Guest role, which the table leaves out
    return deployer.verify()


def test_an_unchanged_catalog_verifies_without_a_write():
    assert verify_catalog(TEMPLATE, stored_catalog(TEMPLATE)) == []


def test_a_renamed_product_is_named():
    answers = stored_catalog(TEMPLATE)
    answers[f"{deploy_catalog.CATALOG}/products/by-externalReferenceCode/ACME_PROD_GASKET"]["name"]["en_US"] = "Gaskets"
    assert verify_catalog(TEMPLATE, answers) == [
        "product 'ACME_PROD_GASKET': name (en_US) is 'Gaskets', expected 'PTFE Gasket Set'"
    ]


def test_changed_prices_stock_and_discount_are_named():
    answers = stored_catalog(TEMPLATE)
    c = deploy_catalog
    answers[f"{c.CATALOG}/products/by-externalReferenceCode/ACME_PROD_GASKET/skus?pageSize=200"]["items"][0][
        "price"
    ] = 19
    answers[f"{c.INVENTORY}/warehouseItems/by-externalReferenceCode/ACME_WH_MUC_ACME_SKU_BV300_F"]["quantity"] = 2
    answers[f"{c.PRICING}/discounts/by-externalReferenceCode/ACME_DISC_WATER"]["percentageLevel1"] = 15
    answers[f"{c.PRICING}/price-entries/700/tier-prices?pageSize=200"]["items"][1]["price"] = 230
    assert verify_catalog(TEMPLATE, answers) == [
        "SKU 'GS-PTFE-25' of product 'ACME_PROD_GASKET': price is 19, expected 24.5",
        "price of 'BV-300-T' in price list 'ACME_PL_PARTNER', tier from 100: price is 230, expected 235.0",
        "discount 'ACME_DISC_WATER': percentageLevel1 is 15, expected 10",
        "stock of 'BV-300-F' in 'ACME_WH_MUC': quantity is 2, expected 6",
    ]


def test_a_missing_catalog_stops_the_comparison():
    answers = stored_catalog(TEMPLATE)
    del answers[f"{deploy_catalog.CATALOG}/catalog/by-externalReferenceCode/ACME_PARTS"]
    assert verify_catalog(TEMPLATE, answers) == ["catalog 'ACME_PARTS' does not exist"]


def test_a_missing_channel_is_named_and_its_settings_are_skipped():
    answers = stored_catalog(TEMPLATE)
    del answers[f"{deploy_catalog.CHANNEL}/channels/by-externalReferenceCode/ACME_PORTAL"]
    problems = verify_catalog(TEMPLATE, answers)
    assert problems[0] == "channel 'ACME_PORTAL' does not exist"
    assert "price list 'ACME_PL_PARTNER': its channel 'ACME_PORTAL' does not exist" in problems
    assert not any("payment method" in p for p in problems)


def test_a_deactivated_payment_method_is_named():
    answers = stored_catalog(TEMPLATE)
    answers["commerce.commercepaymentmethodgrouprel/get-commerce-payment-method-group-rels"][0]["active"] = False
    assert verify_catalog(TEMPLATE, answers) == ["payment method 'money-order' is inactive, expected the opposite"]


def test_a_translation_changed_in_liferay_is_named():
    answers = stored_catalog(TEMPLATE)
    answers[f"{deploy_catalog.CATALOG}/options/by-externalReferenceCode/ACME_OPT_CONN"]["name"]["de_DE"] = "Verbindung"
    assert verify_catalog(TEMPLATE, answers) == [
        "option template 'ACME_OPT_CONN': name (de_DE) is 'Verbindung', expected 'Anschluss'"
    ]


def test_an_order_moved_on_in_the_demo_is_named():
    answers = stored_catalog(TEMPLATE)
    answers[f"{deploy_catalog.ORDERS}/by-externalReferenceCode/ACME_ORD_1002"]["orderStatus"] = 10
    assert verify_catalog(TEMPLATE, answers) == ["order 'ACME_ORD_1002' has status 10, expected pending"]


def test_main_verify_writes_nothing_and_reports(monkeypatch, tmp_path, capsys):
    data = copy.deepcopy(TEMPLATE)
    answers = stored_catalog(data)
    answers[f"{deploy_catalog.CATALOG}/products/by-externalReferenceCode/ACME_PROD_KIT"]["productType"] = "simple"
    file = SKILL / "templates" / "catalog.json"
    monkeypatch.setattr(deploy_catalog, "Liferay", lambda: ReadOnly(answers))
    monkeypatch.setattr(deploy_catalog.Deployer, "company_id", lambda self: "5")
    monkeypatch.setattr(sys, "argv", ["deploy_catalog.py", str(tmp_path / "catalog.json"), "--verify"])
    (tmp_path / "catalog.json").write_text(json.dumps(data), encoding="utf-8")
    for image in {i["file"] for p in data["products"] for i in p.get("images") or []}:
        (tmp_path / image).write_bytes((file.parent / image).read_bytes())
    try:
        deploy_catalog.main()
    except SystemExit as exit:
        assert exit.code == 1
    out = capsys.readouterr().out
    assert "Error: catalog 'ACME_PARTS' differs from the file in 1 point(s):" in out
    assert "  - product 'ACME_PROD_KIT': productType is 'simple', expected 'grouped'" in out


# ---- product categories ------------------------------------------------------------------------------------------


def stored_categories(data):
    t = categories_script.TAXONOMY
    a = {f"{categories_script.SITES}/by-friendly-url-path/global": {"id": 20}}
    vocabulary = data["vocabulary"]
    a[f"{t}/sites/20/taxonomy-vocabularies/by-external-reference-code/{vocabulary['erc']}"] = {
        "id": 300,
        "name_i18n": categories_script.i18n(vocabulary["name"], data.get("defaultLanguage", "en-US")),
    }
    view = {"items": [{"roleName": "Guest", "actionIds": ["VIEW"]}, {"roleName": "User", "actionIds": ["VIEW"]}]}
    a[f"{t}/taxonomy-vocabularies/300/permissions"] = view
    for n, category in enumerate(data["categories"]):
        a[f"{t}/taxonomy-vocabularies/300/taxonomy-categories/by-external-reference-code/{category['erc']}"] = {
            "id": str(70 + n),
            "name": categories_script.i18n(category["name"], data.get("defaultLanguage", "en-US")).get(
                data.get("defaultLanguage", "en-US")
            ),
            "parentTaxonomyCategory": {"externalReferenceCode": category["parent"]} if category.get("parent") else None,
        }
        a[f"{t}/taxonomy-categories/{70 + n}/permissions"] = view
    return a


def test_unchanged_product_categories_verify_without_a_write():
    deployer = categories_script.Deployer(ReadOnly(stored_categories(CATEGORIES)), CATEGORIES)
    assert deployer.verify() == []


def test_a_renamed_product_category_is_named():
    answers = stored_categories(CATEGORIES)
    first = CATEGORIES["categories"][0]
    t = categories_script.TAXONOMY
    answers[f"{t}/taxonomy-vocabularies/300/taxonomy-categories/by-external-reference-code/{first['erc']}"]["name"] = (
        "Renamed"
    )
    problems = categories_script.Deployer(ReadOnly(answers), CATEGORIES).verify()
    assert len(problems) == 1 and problems[0].startswith(f"category '{first['erc']}': name is 'Renamed', expected ")


def test_liferay_answer_forms_are_not_differences():
    """Seen live on 2026.Q4.3: discount targets come back capitalised, and the product configuration leaves out
    displayAvailability and displayStockQuantity."""
    answers = stored_catalog(TEMPLATE)
    for path, stored in answers.items():
        if isinstance(stored, dict) and "target" in stored and "/discounts/" in path:
            stored["target"] = stored["target"].capitalize()
        if isinstance(stored, dict):
            stored.pop("displayAvailability", None)
            stored.pop("displayStockQuantity", None)
    assert verify_catalog(TEMPLATE, answers) == []
