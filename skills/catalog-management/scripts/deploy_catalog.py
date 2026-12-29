#!/usr/bin/env python3
"""
Creates or updates one Liferay Commerce catalog from a catalog file: catalog, channel with payment methods,
tax categories, specifications, option templates, products with SKUs, images and shipping and tax settings,
price lists with tiers, discounts, warehouses, stock and orders. Then verifies the result.

  python <skill_dir>/scripts/deploy_catalog.py liferay/commerce/<slug>/catalog.json           Deploy and verify.
  python <skill_dir>/scripts/deploy_catalog.py liferay/commerce/<slug>/catalog.json --check   Validate offline.
  python <skill_dir>/scripts/deploy_catalog.py liferay/commerce/<slug>/catalog.json --verify  Compare, write nothing.

Run it from the workspace root. The file format is documented in references/CATALOG_FILE_REFERENCE.md.
Everything is matched by external reference code, so running the file again updates in place.
"""

import argparse
import base64
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import access_policies, commerce, guest, personas
from lda.languages import language_id
from lda.rest import Liferay, error_text, quote

CATALOG = "/o/headless-commerce-admin-catalog/v1.0"
CHANNEL = "/o/headless-commerce-admin-channel/v1.0"
PRICING = "/o/headless-commerce-admin-pricing/v2.0"
INVENTORY = "/o/headless-commerce-admin-inventory/v1.0"
ORDERS = "/o/headless-commerce-admin-order/v1.0/orders"
CART = "/o/headless-commerce-delivery-cart/v1.0"
TAX_CATEGORIES = "/o/headless-commerce-admin-channel/v1.0/tax-categories"
ACCOUNTS = "/o/headless-admin-user/v1.0/accounts"
TAXONOMY = "/o/headless-admin-taxonomy/v1.0"
SITES = "/o/headless-admin-site/v1.0/sites"
ACCOUNT_GROUPS = "/o/headless-admin-user/v1.0/account-groups"
ERC = re.compile(r"^[A-Z][A-Z0-9_]*$")
KEY = re.compile(r"^[a-z0-9][a-z0-9-]*$")
LANGUAGE = re.compile(r"^[a-z]{2,3}-[A-Z]{2}$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
FIELD_TYPES = ["select", "radio", "checkbox", "checkbox_multiple", "numeric", "text", "date"]
PRODUCT_TYPES = ["simple", "grouped"]
RELATION_TYPES = ["related", "up-sell", "cross-sell"]
PRICE_LIST_TYPES = ["price-list", "contract", "promotion"]
DISCOUNT_TARGETS = {
    "products": "discount-products",
    "categories": "discount-categories",
    "skus": "discount-skus",
    "subtotal": None,
    "total": None,
    "shipping": None,
}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
# Order and payment statuses a catalog file may set, with Liferay's codes. "shipped" is left out: Liferay
# stores it as "partially shipped" unless real shipments exist.
ORDER_STATUSES = {"open": 2, "pending": 1, "processing": 10, "completed": 0, "on-hold": 20, "cancelled": 8}
PAYMENT_STATUSES = {"paid": 0, "pending": 1, "authorized": 2, "failed": 4, "refunded": 17}
# Amounts an order keeps only when a status change sends them again (Liferay sets left-out totals to 0).
ORDER_AMOUNTS = {
    "subtotal": "subtotalAmount",
    "total": "totalAmount",
    "subtotalWithTaxAmount": "subtotalWithTaxAmountValue",
    "totalWithTaxAmount": "totalWithTaxAmountValue",
    "taxAmount": "taxAmountValue",
    "shippingAmount": "shippingAmountValue",
    "shippingWithTaxAmount": "shippingWithTaxAmountValue",
    "totalDiscountAmount": "totalDiscountAmountValue",
}
DELIVERY = "/o/headless-commerce-delivery-catalog/v1.0"
# Liferay's own guest policy COMMERCE_DEFAULT allows the delivery catalog's product calls but not the read of one SKU,
# which the Add to Cart fragment makes on every product page: guests got a 403 and a script error (verified on
# 2026.Q4.3, #473). This default policy entry opens that one method; permissions still decide what a guest sees.
SKU_POLICY = "LDA_GUEST_COMMERCE"
SKU_POLICY_TITLE = "LDA: guests read the SKUs of products they may see"
SKU_SIGNATURES = (
    "com.liferay.headless.commerce.delivery.catalog.internal.resource.v1_0.SkuResourceImpl#getChannelProductSku",
)
DATE_TIME = re.compile(r"^\d{4}-\d{2}-\d{2}(T\d{2}:\d{2}(:\d{2})?Z?)?$")


def differ(item, field, found, expected):
    """One difference between Liferay and the file: item, field, the value found and the value expected."""
    return f"{item}: {field} is {found!r}, expected {expected!r}"


def same_number(found, expected):
    """Amounts and quantities Liferay may return as 10, 10.0 or "10.00"; no value counts as 0."""
    try:
        return abs(float(found or 0) - float(expected)) <= 0.001
    except (TypeError, ValueError):
        return False


class Problems(list):
    def add(self, where, message):
        self.append(f"{where}: {message}")


class Validator:
    def __init__(self, data, base_dir):
        self.data = data
        self.base_dir = base_dir
        self.problems = Problems()
        catalog = data.get("catalog") if isinstance(data.get("catalog"), dict) else {}
        self.default = catalog.get("defaultLanguage", "en-US")
        self.languages = catalog.get("languages", [self.default])

    def keys(self, item, allowed, where):
        if not isinstance(item, dict):
            self.problems.add(where, "must be an object")
            return False
        for key in item:
            if key not in allowed:
                self.problems.add(where, f"unknown property '{key}' (allowed: {sorted(allowed)})")
        return True

    def erc(self, value, where):
        if not isinstance(value, str) or not ERC.match(value):
            self.problems.add(
                where, "[catalog-management.erc-format] must be an ERC of uppercase letters, digits and '_'"
            )

    def text(self, value, where, required=True):
        if value is None:
            if required:
                self.problems.add(where, "is required")
            return
        if isinstance(value, str) and value.strip():
            return
        if not isinstance(value, dict) or not value or not all(k in self.languages for k in value):
            self.problems.add(where, f"must be a string or a map of translations in {self.languages}")
        elif self.default not in value:
            self.problems.add(where, f"needs a value in the default language '{self.default}'")

    def number(self, value, where, required=False):
        if value is None:
            if required:
                self.problems.add(where, "is required")
        elif not isinstance(value, (int, float)) or isinstance(value, bool) or value < 0:
            self.problems.add(where, "must be a non-negative number")

    def validity(self, item, where):
        for field in ("validFrom", "validTo"):
            if item.get(field) is not None and not (isinstance(item[field], str) and DATE.match(item[field])):
                self.problems.add(f"{where}.{field}", "must be a date like '2027-03-01'")

    def run(self):
        d = self.data
        p = self.problems
        if not self.keys(
            d,
            {
                "catalog",
                "channel",
                "taxCategories",
                "categoryVocabulary",
                "specificationGroups",
                "specifications",
                "options",
                "products",
                "basePriceList",
                "priceLists",
                "discounts",
                "warehouses",
                "stock",
                "orders",
            },
            "file",
        ):
            return p
        catalog = d.get("catalog")
        if self.keys(catalog, {"erc", "name", "currency", "defaultLanguage", "languages"}, "catalog"):
            self.erc(catalog.get("erc"), "catalog.erc")
            if not isinstance(catalog.get("name"), str) or not catalog["name"].strip():
                p.add("catalog.name", "is required")
            if not re.match(r"^[A-Z]{3}$", str(catalog.get("currency", ""))):
                p.add("catalog.currency", "[catalog-management.currency-iso] must be an ISO 4217 code such as 'EUR'")
            if (
                not LANGUAGE.match(str(self.default))
                or not isinstance(self.languages, list)
                or self.default not in self.languages
            ):
                p.add(
                    "catalog",
                    "[catalog-management.catalog-languages] defaultLanguage must be a code like 'en-US' and part of 'languages'",
                )
        channel = d.get("channel")
        if channel is not None and self.keys(
            channel,
            {"erc", "name", "site", "currency", "paymentMethods", "productDisplayPage", "categoryDisplayPage"},
            "channel",
        ):
            self.erc(channel.get("erc"), "channel.erc")
            self.erc(channel.get("site"), "channel.site")
            if not isinstance(channel.get("name"), str):
                p.add("channel.name", "is required")
            for key in ("productDisplayPage", "categoryDisplayPage"):
                page = channel.get(key)
                if page is not None and not (isinstance(page, str) and re.match(r"^[A-Za-z0-9_-]+$", page)):
                    p.add(f"channel.{key}", "must be the ERC of a content page of the channel's site")  # builder-only
            if channel.get("categoryDisplayPage") and not d.get("categoryVocabulary"):
                p.add(
                    "channel.categoryDisplayPage",
                    "[catalog-management.category-vocabulary] category pages open only for product categories: add 'categoryVocabulary'",
                )
            engines = set()
            for i, method in enumerate(channel.get("paymentMethods") or []):
                w = f"channel.paymentMethods[{i}]"
                if not self.keys(method, {"engine", "name", "description", "active", "priority"}, w):
                    continue
                engine = method.get("engine")
                if not isinstance(engine, str) or not KEY.match(engine):
                    p.add(
                        f"{w}.engine", "must be a payment engine key such as 'money-order' or 'paypal'"
                    )  # builder-only
                elif engine in engines:
                    p.add(f"{w}.engine", f"[catalog-management.payment-method-per-engine] '{engine}' is listed twice")
                engines.add(engine)
                self.text(method.get("name"), f"{w}.name")
                self.text(method.get("description"), f"{w}.description", required=False)
                self.number(method.get("priority"), f"{w}.priority")
        tax_categories = set()
        for i, tax in enumerate(d.get("taxCategories") or []):
            w = f"taxCategories[{i}]"
            if self.keys(tax, {"erc", "name", "description"}, w):
                self.erc(tax.get("erc"), f"{w}.erc")
                self.text(tax.get("name"), f"{w}.name")
                self.text(tax.get("description"), f"{w}.description", required=False)
                tax_categories.add(tax.get("erc"))
        if d.get("categoryVocabulary") is not None:
            self.erc(d["categoryVocabulary"], "categoryVocabulary")

        group_keys = set()
        for i, group in enumerate(d.get("specificationGroups") or []):
            w = f"specificationGroups[{i}]"
            if self.keys(group, {"erc", "key", "title", "priority"}, w):
                self.erc(group.get("erc"), f"{w}.erc")
                if not KEY.match(str(group.get("key", ""))):
                    p.add(f"{w}.key", "[catalog-management.key-format] must be lowercase letters, digits and '-'")
                self.text(group.get("title"), f"{w}.title")
                group_keys.add(group.get("key"))
        spec_keys = set()
        for i, spec in enumerate(d.get("specifications") or []):
            w = f"specifications[{i}]"
            if self.keys(spec, {"erc", "key", "title", "group", "facetable", "visible", "priority"}, w):
                self.erc(spec.get("erc"), f"{w}.erc")
                if not KEY.match(str(spec.get("key", ""))):
                    p.add(f"{w}.key", "[catalog-management.key-format] must be lowercase letters, digits and '-'")
                self.text(spec.get("title"), f"{w}.title")
                if spec.get("group") is not None and spec["group"] not in group_keys:
                    p.add(f"{w}.group", f"'{spec['group']}' is not a specification group key in this file")
                spec_keys.add(spec.get("key"))
        options = {}
        for i, option in enumerate(d.get("options") or []):
            w = f"options[{i}]"
            if self.keys(
                option,
                {"erc", "key", "name", "fieldType", "required", "skuContributor", "facetable", "priority", "values"},
                w,
            ):
                self.erc(option.get("erc"), f"{w}.erc")
                if not KEY.match(str(option.get("key", ""))):
                    p.add(f"{w}.key", "[catalog-management.key-format] must be lowercase letters, digits and '-'")
                self.text(option.get("name"), f"{w}.name")
                if option.get("fieldType") not in FIELD_TYPES:
                    p.add(f"{w}.fieldType", f"[catalog-management.option-field-types] must be one of {FIELD_TYPES}")
                values = set()
                for j, value in enumerate(option.get("values") or []):
                    vw = f"{w}.values[{j}]"
                    if self.keys(value, {"erc", "key", "name", "priority"}, vw):
                        self.erc(value.get("erc"), f"{vw}.erc")
                        if not KEY.match(str(value.get("key", ""))):
                            p.add(
                                f"{vw}.key", "[catalog-management.key-format] must be lowercase letters, digits and '-'"
                            )
                        self.text(value.get("name"), f"{vw}.name")
                        values.add(value.get("key"))
                options[option.get("key")] = {"values": values, "skuContributor": bool(option.get("skuContributor"))}

        products, skus = set(), {}
        for product in d.get("products") or []:
            products.add(product.get("erc") if isinstance(product, dict) else None)
        for i, product in enumerate(d.get("products") or []):
            w = f"products[{i}]"
            if not self.keys(
                product,
                {
                    "erc",
                    "name",
                    "type",
                    "shortDescription",
                    "description",
                    "url",
                    "categories",
                    "status",
                    "specifications",
                    "options",
                    "priceDifferences",
                    "skus",
                    "orderRules",
                    "availability",
                    "shippable",
                    "freeShipping",
                    "taxCategory",
                    "related",
                    "grouped",
                    "images",
                },
                w,
            ):
                continue
            self.erc(product.get("erc"), f"{w}.erc")
            self.text(product.get("name"), f"{w}.name")
            self.text(product.get("shortDescription"), f"{w}.shortDescription", required=False)
            self.text(product.get("description"), f"{w}.description", required=False)
            url = product.get("url")
            if url is not None:
                urls = {self.default: url} if isinstance(url, str) else url
                if not isinstance(urls, dict) or not all(isinstance(u, str) and KEY.match(u) for u in urls.values()):
                    p.add(f"{w}.url", "must be a lowercase slug (or a map of slugs per language)")
            for field in ("shippable", "freeShipping"):
                if product.get(field) is not None and not isinstance(product[field], bool):
                    p.add(f"{w}.{field}", "must be true or false")  # builder-only
            if product.get("taxCategory") is not None and product["taxCategory"] not in tax_categories:
                p.add(
                    f"{w}.taxCategory",
                    f"[catalog-management.tax-category-in-file] '{product['taxCategory']}' is not a tax category of this file",
                )
            if product.get("type", "simple") not in PRODUCT_TYPES:
                p.add(f"{w}.type", f"[catalog-management.product-types] must be one of {PRODUCT_TYPES}")
            if product.get("status", "published") not in ("published", "draft"):
                p.add(f"{w}.status", "[catalog-management.product-status] must be 'published' or 'draft'")
            if product.get("categories") and d.get("categoryVocabulary") is None:
                p.add(
                    f"{w}.categories",
                    "[catalog-management.category-vocabulary] need 'categoryVocabulary': the product categories vocabulary (categories.json) that holds the categories",
                )
            for key, value in (product.get("specifications") or {}).items():
                if key not in spec_keys:
                    p.add(f"{w}.specifications", f"'{key}' is not a specification key in this file")
                self.text(value, f"{w}.specifications.{key}")
            product_options = product.get("options") or []
            for key in product_options:
                if key not in options:
                    p.add(f"{w}.options", f"'{key}' is not an option key in this file")
            for key, deltas in (product.get("priceDifferences") or {}).items():
                if key not in product_options or not isinstance(deltas, dict):
                    p.add(
                        f"{w}.priceDifferences",
                        f"'{key}' must be one of the product's options, mapping value keys to amounts",
                    )
            product_skus = product.get("skus") or []
            if not product_skus:
                p.add(f"{w}.skus", "[catalog-management.sku-required] every product needs at least one SKU")
            for j, sku in enumerate(product_skus):
                sw = f"{w}.skus[{j}]"
                if not self.keys(
                    sku,
                    {
                        "erc",
                        "sku",
                        "options",
                        "price",
                        "promoPrice",
                        "cost",
                        "gtin",
                        "mpn",
                        "weight",
                        "purchasable",
                        "published",
                    },
                    sw,
                ):
                    continue
                self.erc(sku.get("erc"), f"{sw}.erc")
                code = sku.get("sku")
                if not isinstance(code, str) or not code.strip():
                    p.add(f"{sw}.sku", "the SKU code is required")
                elif code in skus:
                    p.add(f"{sw}.sku", f"[catalog-management.sku-unique] '{code}' is used twice")
                skus[code] = sku.get("erc")
                skus[sku.get("erc")] = sku.get("erc")
                self.number(sku.get("price"), f"{sw}.price", required=True)
                for field in ("promoPrice", "cost", "weight"):
                    self.number(sku.get(field), f"{sw}.{field}")
                for key, value in (sku.get("options") or {}).items():
                    if key not in product_options:
                        p.add(f"{sw}.options", f"'{key}' is not an option of this product")
                    elif value not in options.get(key, {}).get("values", set()):
                        p.add(f"{sw}.options", f"'{value}' is not a value of option '{key}'")
            rules = product.get("orderRules")
            if rules is not None and self.keys(rules, {"min", "max", "multiple", "allowed"}, f"{w}.orderRules"):
                for field in ("min", "max", "multiple"):
                    self.number(rules.get(field), f"{w}.orderRules.{field}")
            availability = product.get("availability")
            if availability is not None:
                self.keys(
                    availability,
                    {"showAvailability", "showStockQuantity", "backOrders", "lowStockThreshold"},
                    f"{w}.availability",
                )
            for j, relation in enumerate(product.get("related") or []):
                if (
                    not isinstance(relation, dict)
                    or relation.get("product") not in products
                    or relation.get("type", "related") not in RELATION_TYPES
                ):
                    p.add(
                        f"{w}.related[{j}]",
                        f'[catalog-management.related-in-file] must be {{"product": "<product ERC of this file>", "type": one of {RELATION_TYPES}}}',
                    )
            if product.get("grouped") and product.get("type") != "grouped":
                p.add(f"{w}.grouped", "only products of type 'grouped' list grouped products")
            for j, entry in enumerate(product.get("grouped") or []):
                if (
                    not isinstance(entry, dict)
                    or entry.get("product") not in products
                    or not isinstance(entry.get("quantity", 1), int)
                ):
                    p.add(
                        f"{w}.grouped[{j}]",
                        '[catalog-management.related-in-file] must be {"product": "<product ERC of this file>", "quantity": 1}',
                    )
            for j, image in enumerate(product.get("images") or []):
                iw = f"{w}.images[{j}]"
                if not self.keys(image, {"file", "title"}, iw):
                    continue
                file = image.get("file")
                if not isinstance(file, str) or Path(file).suffix.lower() not in IMAGE_EXTENSIONS:
                    p.add(f"{iw}.file", f"must be an image file next to the catalog file ({sorted(IMAGE_EXTENSIONS)})")
                elif not (self.base_dir / file).is_file():
                    p.add(f"{iw}.file", f"{file} not found next to the catalog file")
        self.skus = skus

        base = d.get("basePriceList")
        if base is not None:
            self.keys(base, {"net"}, "basePriceList")
        for i, price_list in enumerate(d.get("priceLists") or []):
            w = f"priceLists[{i}]"
            if not self.keys(
                price_list,
                {
                    "erc",
                    "name",
                    "type",
                    "net",
                    "priority",
                    "accountGroups",
                    "channels",
                    "validFrom",
                    "validTo",
                    "entries",
                },
                w,
            ):
                continue
            self.erc(price_list.get("erc"), f"{w}.erc")
            if not isinstance(price_list.get("name"), str):
                p.add(f"{w}.name", "is required")
            if price_list.get("type", "price-list") not in PRICE_LIST_TYPES:
                p.add(f"{w}.type", f"[catalog-management.price-list-types] must be one of {PRICE_LIST_TYPES}")
            self.validity(price_list, w)
            for j, entry in enumerate(price_list.get("entries") or []):
                ew = f"{w}.entries[{j}]"
                if not self.keys(entry, {"sku", "price", "tiers"}, ew):
                    continue
                if entry.get("sku") not in skus:
                    p.add(f"{ew}.sku", f"'{entry.get('sku')}' is not a SKU code or ERC of this file")  # builder-only
                self.number(entry.get("price"), f"{ew}.price", required=True)
                for k, tier in enumerate(entry.get("tiers") or []):
                    if (
                        not isinstance(tier, dict)
                        or not isinstance(tier.get("minQuantity"), int)
                        or tier["minQuantity"] < 2
                    ):
                        p.add(
                            f"{ew}.tiers[{k}]",
                            '[catalog-management.tier-min-quantity] must be {"minQuantity": 25, "price": 158.0} (minimum quantity at least 2)',
                        )
                    else:
                        self.number(tier.get("price"), f"{ew}.tiers[{k}].price", required=True)
        for i, discount in enumerate(d.get("discounts") or []):
            w = f"discounts[{i}]"
            if not self.keys(
                discount,
                {
                    "erc",
                    "title",
                    "target",
                    "appliesTo",
                    "percentage",
                    "amount",
                    "maxAmount",
                    "couponCode",
                    "usageLimit",
                    "accountGroups",
                    "channels",
                    "validFrom",
                    "validTo",
                },
                w,
            ):
                continue
            self.erc(discount.get("erc"), f"{w}.erc")
            if not isinstance(discount.get("title"), str):
                p.add(f"{w}.title", "is required")
            if discount.get("target") not in DISCOUNT_TARGETS:
                p.add(f"{w}.target", f"[catalog-management.discount-target] must be one of {list(DISCOUNT_TARGETS)}")
            elif DISCOUNT_TARGETS[discount["target"]] and not discount.get("appliesTo"):
                p.add(
                    f"{w}.appliesTo",
                    f"[catalog-management.discount-target] a '{discount['target']}' discount needs the ERCs it applies to",
                )
            if ("percentage" in discount) == ("amount" in discount):
                p.add(w, "[catalog-management.discount-value] needs exactly one of 'percentage' or 'amount'")
            limit = discount.get("usageLimit", "unlimited")
            if limit != "unlimited" and not (
                isinstance(limit, dict) and set(limit) <= {"total", "perAccount"} and limit
            ):
                p.add(f"{w}.usageLimit", 'must be \'unlimited\' or {"total": 100, "perAccount": 1} (either or both)')
            self.validity(discount, w)
        warehouses = set()
        for i, warehouse in enumerate(d.get("warehouses") or []):
            w = f"warehouses[{i}]"
            if self.keys(
                warehouse,
                {
                    "erc",
                    "name",
                    "street",
                    "postalCode",
                    "city",
                    "region",
                    "country",
                    "latitude",
                    "longitude",
                    "active",
                    "channels",
                },
                w,
            ):
                self.erc(warehouse.get("erc"), f"{w}.erc")
                self.text(warehouse.get("name"), f"{w}.name")
                if not re.match(r"^[A-Z]{2}$", str(warehouse.get("country", ""))):
                    p.add(
                        f"{w}.country",
                        "[catalog-management.country-alpha2] must be an ISO 3166 alpha-2 code such as 'DE'",
                    )
                warehouses.add(warehouse.get("erc"))
        for i, stock in enumerate(d.get("stock") or []):
            w = f"stock[{i}]"
            if self.keys(stock, {"sku", "warehouse", "quantity"}, w):
                if stock.get("sku") not in skus:
                    p.add(f"{w}.sku", f"'{stock.get('sku')}' is not a SKU code or ERC of this file")
                if stock.get("warehouse") not in warehouses:
                    p.add(f"{w}.warehouse", f"'{stock.get('warehouse')}' is not a warehouse of this file")
                if not isinstance(stock.get("quantity"), int) or stock["quantity"] < 0:
                    p.add(f"{w}.quantity", "must be a whole number")
        order_ercs = set()
        for i, order in enumerate(d.get("orders") or []):
            w = f"orders[{i}]"
            if not self.keys(
                order,
                {
                    "erc",
                    "account",
                    "billingAddress",
                    "shippingAddress",
                    "items",
                    "status",
                    "paymentStatus",
                    "orderDate",
                    "purchaseOrderNumber",
                    "placedBy",
                },
                w,
            ):
                continue
            self.erc(order.get("erc"), f"{w}.erc")
            if order.get("erc") in order_ercs:
                p.add(f"{w}.erc", f"'{order.get('erc')}' is used twice")  # builder-only
            order_ercs.add(order.get("erc"))
            if not d.get("channel"):
                p.add(w, "[catalog-management.orders-need-channel] orders are placed on the channel: add 'channel'")
            self.erc(order.get("account"), f"{w}.account")
            for field in ("billingAddress", "shippingAddress"):
                if order.get(field) is not None:
                    self.erc(order[field], f"{w}.{field}")
            items = order.get("items")
            if not isinstance(items, list) or not items:
                p.add(f"{w}.items", "[catalog-management.order-items] an order needs at least one item")
            for j, item in enumerate(items or []):
                iw = f"{w}.items[{j}]"
                if self.keys(item, {"sku", "quantity"}, iw):
                    if item.get("sku") not in skus:
                        p.add(f"{iw}.sku", f"'{item.get('sku')}' is not a SKU code or ERC of this file")
                    if (
                        not isinstance(item.get("quantity"), int)
                        or isinstance(item.get("quantity"), bool)
                        or item["quantity"] < 1
                    ):
                        p.add(f"{iw}.quantity", "must be a whole number of at least 1")  # builder-only
            if order.get("status", "completed") not in ORDER_STATUSES:
                p.add(f"{w}.status", f"[catalog-management.order-status] must be one of {list(ORDER_STATUSES)}")
            if order.get("paymentStatus", "paid") not in PAYMENT_STATUSES:
                p.add(
                    f"{w}.paymentStatus",
                    f"[catalog-management.order-status] must be one of {list(PAYMENT_STATUSES)}",
                )
            if order.get("orderDate") is not None and not (
                isinstance(order["orderDate"], str) and DATE_TIME.match(order["orderDate"])
            ):
                p.add(f"{w}.orderDate", "must be a date like '2026-10-03' or '2026-10-03T14:30:00Z'")  # builder-only
            if order.get("placedBy") is not None and not (
                isinstance(order["placedBy"], str) and re.match(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$", order["placedBy"])
            ):
                p.add(
                    f"{w}.placedBy",
                    "[catalog-management.order-placed-by] must be the email of a buyer of the order's account (a user of a users file)",
                )
        return p


class Deployer:
    def __init__(self, liferay, data, base_dir):
        self.liferay = liferay
        self.data = data
        self.base_dir = base_dir
        self.default = data["catalog"].get("defaultLanguage", "en-US")
        self.currency = data["catalog"]["currency"]
        self.sku_ercs = {}
        for product in data.get("products") or []:
            for sku in product.get("skus") or []:
                self.sku_ercs[sku["sku"]] = sku["erc"]
                self.sku_ercs[sku["erc"]] = sku["erc"]
        self.sku_codes = {s["erc"]: s["sku"] for p in data.get("products") or [] for s in p.get("skus") or []}
        self.channel_id = None
        self.catalog_id = None
        self.tax_category_ids = {}
        self.category_ids = {}
        self.ids = {}

    def i18n(self, value):
        if value is None:
            return None
        return (
            {language_id(self.default): value}
            if isinstance(value, str)
            else {language_id(k): v for k, v in value.items()}
        )

    def call(self, method, path, body=None, what="", ok=(200, 201, 204)):
        status, data = self.liferay.request(method, path, body)
        if status not in ok:
            sys.exit(f"Error: {what} failed (HTTP {status}): {error_text(data)}")
        return data

    def link(self, path, body, what, key=None):
        """POSTs an association; repeats on a re-run are refused with 409 and count as done.

        With a key (an id field of the body), an association whose stored key matches is skipped first: the
        2026.Q1 LTS stores a repeated discount product or category link twice instead of refusing it (#566).
        """
        if key is not None:
            status, data = self.liferay.get(f"{path}?pageSize=500")
            if status == 200 and any(item.get(key) == body[key] for item in (data or {}).get("items", [])):
                return
        status, data = self.liferay.request("POST", path, body)
        if status not in (200, 201, 204, 409):
            sys.exit(f"Error: {what} failed (HTTP {status}): {error_text(data)}")

    def validity(self, item):
        body = {"neverExpire": not item.get("validTo")}
        if item.get("validFrom"):
            body["displayDate"] = f"{item['validFrom']}T00:00:00Z"
        if item.get("validTo"):
            body["expirationDate"] = f"{item['validTo']}T23:59:59Z"
        return body

    def deploy(self):
        d = self.data
        c = d["catalog"]
        self.call(
            "PUT",
            f"{CATALOG}/catalog/by-externalReferenceCode/{quote(c['erc'])}",
            {
                "externalReferenceCode": c["erc"],
                "name": c["name"],
                "currencyCode": self.currency,
                "defaultLanguageId": language_id(self.default),
            },
            f"saving catalog '{c['erc']}'",
        )
        catalog = self.call(
            "GET", f"{CATALOG}/catalog/by-externalReferenceCode/{quote(c['erc'])}", what="reading the catalog"
        )
        self.catalog_id = catalog["id"]
        print(f"Catalog '{c['erc']}' (id {self.catalog_id}) saved.")
        if d.get("basePriceList") is not None:
            for base in self.base_price_lists():
                self.call(
                    "PATCH",
                    f"{PRICING}/price-lists/{base['id']}",
                    {"netPrice": bool(d["basePriceList"].get("net", True))},
                    "updating the base price list",
                )

        if d.get("channel"):
            ch = d["channel"]
            status, site = self.liferay.get(f"{SITES}/{quote(ch['site'])}")
            if status != 200:
                sys.exit(
                    f"Error: [catalog-management.channel-site-first] site '{ch['site']}' does not exist; deploy it before the channel."
                )
            channel = self.call(
                "PUT",
                f"{CHANNEL}/channels/by-externalReferenceCode/{quote(ch['erc'])}",
                {
                    "externalReferenceCode": ch["erc"],
                    "name": ch["name"],
                    "type": "site",
                    "currencyCode": ch.get("currency", self.currency),
                    "siteGroupId": site["id"],
                },
                f"saving channel '{ch['erc']}'",
            )
            self.channel_id = channel["id"]
            print(f"Channel '{ch['erc']}' (id {channel.get('id')}) saved for site '{ch['site']}'.")
            self.open_skus_to_guests()
            if ch.get("paymentMethods"):
                self.deploy_payment_methods(ch)
            if ch.get("productDisplayPage"):
                self.call(
                    "POST",
                    f"{CHANNEL}/channels/by-externalReferenceCode/{quote(ch['erc'])}/default-product-display-page",
                    {"pageUuid": self.page_uuid(ch, "productDisplayPage")},
                    f"setting the product display page of channel '{ch['erc']}'",
                )
                print(f"Products of channel '{ch['erc']}' open on page '{ch['productDisplayPage']}'.")
            if ch.get("categoryDisplayPage"):
                self.call(
                    "POST",
                    f"{CHANNEL}/channels/by-externalReferenceCode/{quote(ch['erc'])}/default-category-display-pages",
                    {"pageUuid": self.page_uuid(ch, "categoryDisplayPage")},
                    f"setting the category display page of channel '{ch['erc']}'",
                )
                count = self.deploy_category_display_pages(ch)
                print(
                    f"Product categories of channel '{ch['erc']}' open on page '{ch['categoryDisplayPage']}' ({count} categories assigned)."
                )

        self.tax_category_ids = {}
        for tax in d.get("taxCategories") or []:
            body = {"externalReferenceCode": tax["erc"], "name": self.i18n(tax["name"])}
            if tax.get("description") is not None:
                body["description"] = self.i18n(tax["description"])
            if not self.tax_categories_writable():
                # The headless API is read-only here (2026.Q3, 2026.Q1 LTS): JSON-WS is the only API that writes (#566)
                try:
                    tax_id, _ = commerce.save_tax_category(
                        self.liferay, self.company_id(), tax["erc"], body["name"], body.get("description")
                    )
                except commerce.CommerceError as error:
                    sys.exit(f"Error: {error}")  # builder-only
                self.tax_category_ids[tax["erc"]] = tax_id
                continue
            path = f"{TAX_CATEGORIES}/by-externalReferenceCode/{quote(tax['erc'])}"
            if self.liferay.get(path)[0] == 200:
                saved = self.call("PATCH", path, body, f"updating tax category '{tax['erc']}'")
            else:
                saved = self.call("POST", TAX_CATEGORIES, body, f"creating tax category '{tax['erc']}'")
            self.tax_category_ids[tax["erc"]] = saved["id"]
        if d.get("taxCategories"):
            print(f"{len(d['taxCategories'])} tax categories saved.")

        for group in d.get("specificationGroups") or []:
            self.call(
                "PUT",
                f"{CATALOG}/optionCategories/by-externalReferenceCode/{quote(group['erc'])}",
                {
                    "externalReferenceCode": group["erc"],
                    "key": group["key"],
                    "title": self.i18n(group["title"]),
                    "priority": group.get("priority", 0),
                },
                f"saving specification group '{group['key']}'",
            )
        groups = {g["key"]: g["erc"] for g in d.get("specificationGroups") or []}
        for spec in d.get("specifications") or []:
            body = {
                "externalReferenceCode": spec["erc"],
                "key": spec["key"],
                "title": self.i18n(spec["title"]),
                "facetable": bool(spec.get("facetable")),
                "visible": spec.get("visible", True),
                "priority": spec.get("priority", 0),
            }
            if spec.get("group"):
                body["optionCategory"] = {"externalReferenceCode": groups[spec["group"]]}
            # Specifications use 'by-external-reference-code', unlike the rest of this API.
            self.call(
                "PUT",
                f"{CATALOG}/specifications/by-external-reference-code/{quote(spec['erc'])}",
                body,
                f"saving specification '{spec['key']}'",
            )
        if d.get("specifications"):
            print(
                f"{len(d.get('specificationGroups') or [])} specification groups and {len(d['specifications'])} specifications saved."
            )

        self.option_ids = {}
        for option in d.get("options") or []:
            saved = self.call(
                "PUT",
                f"{CATALOG}/options/by-externalReferenceCode/{quote(option['erc'])}",
                {
                    "externalReferenceCode": option["erc"],
                    "key": option["key"],
                    "name": self.i18n(option["name"]),
                    "fieldType": option["fieldType"],
                    "required": bool(option.get("required")),
                    "skuContributor": bool(option.get("skuContributor")),
                    "facetable": bool(option.get("facetable")),
                    "priority": option.get("priority", 0),
                },
                f"saving option '{option['key']}'",
            )
            self.option_ids[option["key"]] = saved["id"]
            for value in option.get("values") or []:
                body = {
                    "externalReferenceCode": value["erc"],
                    "key": value["key"],
                    "name": self.i18n(value["name"]),
                    "priority": value.get("priority", 0),
                }
                if self.liferay.get(f"{CATALOG}/optionValues/by-externalReferenceCode/{quote(value['erc'])}")[0] == 200:
                    self.call(
                        "PATCH",
                        f"{CATALOG}/optionValues/by-externalReferenceCode/{quote(value['erc'])}",
                        body,
                        f"updating option value '{value['key']}'",
                    )
                else:
                    self.call(
                        "POST",
                        f"{CATALOG}/options/by-externalReferenceCode/{quote(option['erc'])}/optionValues",
                        body,
                        f"creating option value '{value['key']}'",
                    )
        if d.get("options"):
            print(f"{len(d['options'])} option templates saved.")

        self.category_ids = {}
        for product in d.get("products") or []:
            self.deploy_product(product)
        for product in d.get("products") or []:
            self.deploy_relations(product)
        self.deploy_prices()
        self.deploy_inventory()
        self.deploy_orders()

    # Payment methods of a channel have no headless endpoint (the channel API only links existing ones to
    # order types and terms), so they go through JSON-WS. They live in the channel's own group, whose key is
    # the channel id.
    def open_skus_to_guests(self):
        """Lets guests read a product's SKU on the channel (SKU_POLICY). Never removed: the entry is company-wide,
        other channels rely on it, and it grants nothing by itself."""
        try:
            done = access_policies.ensure(self.liferay, self.company_id(), SKU_POLICY, SKU_POLICY_TITLE, SKU_SIGNATURES)
        except access_policies.PolicyError as error:
            sys.exit(f"Error: {error}")  # builder-only
        print(
            f"Service Access Policy '{SKU_POLICY}' lets guests read SKUs on product pages"
            + (f" ({done})." if done else " (already in place).")
        )

    def sku_has(self, prop):
        """Whether this Liferay's Sku schema defines a property; an unreadable schema counts as yes."""
        if not hasattr(self, "_sku_props"):
            status, data = self.liferay.get(f"{CATALOG}/openapi.json")
            try:
                self._sku_props = set(data["components"]["schemas"]["Sku"]["properties"]) if status == 200 else None
            except (KeyError, TypeError):
                self._sku_props = None
        return self._sku_props is None or prop in self._sku_props

    def price_entry_support(self):
        if not hasattr(self, "_entry_support"):
            self._entry_support = commerce.price_entry_support(self.liferay.get)
        return self._entry_support

    def save_price_entry(self, price_list_id, body, what):
        """Saves a price entry with its tier prices by ERC.

        2026.Q4 takes both in one PUT. 2026.Q3 and the 2026.Q1 LTS refuse a tier price without priceEntryId, so the
        entry is saved first and each tier price on its own with the entry's id; the LTS, without the PUT, creates
        the entry under its price list or patches it (#566).
        """
        erc = body["externalReferenceCode"]
        path = f"{PRICING}/price-entries/by-externalReferenceCode/{quote(erc)}"
        support = self.price_entry_support()
        if support.puttable and support.tiers_inline:
            self.call("PUT", path, body, what)
            return
        tiers = body.pop("tierPrices")
        if support.puttable:
            stored = self.call("PUT", path, body, what) or {}
        else:
            status, stored = self.liferay.get(path)
            if status == 200:
                self.call("PATCH", path, body, what)
            else:
                stored = self.call("POST", f"{PRICING}/price-lists/{price_list_id}/price-entries", body, what)
        if tiers and not stored.get("priceEntryId"):
            stored = self.call("GET", path, what=f"reading price entry '{erc}'")
        for tier in tiers:
            tier_path = f"{PRICING}/tier-prices/by-externalReferenceCode/{quote(tier['externalReferenceCode'])}"
            entry_id = stored["priceEntryId"]
            tier = dict(tier, priceEntryId=entry_id)
            if self.liferay.get(tier_path)[0] == 200:
                self.call("PATCH", tier_path, tier, f"{what} (tier from {tier['minimumQuantity']})")
            else:
                self.call(
                    "POST",
                    f"{PRICING}/price-entries/{entry_id}/tier-prices",
                    tier,
                    f"{what} (tier from {tier['minimumQuantity']})",
                )

    def tax_categories_writable(self):
        if not hasattr(self, "_tax_writable"):
            self._tax_writable = commerce.tax_categories_writable(self.liferay.get)
        return self._tax_writable

    def company_id(self):
        if not hasattr(self, "_company_id"):
            self._company_id = guest.GuestRule(self.liferay).company_id()
        return self._company_id

    def verify_guest_skus(self):
        """The SKU read the Add to Cart fragment makes as a guest: the policy entry, then the call itself."""
        try:
            entry = access_policies.find(self.liferay, self.company_id(), SKU_POLICY)
        except access_policies.PolicyError as error:
            return [str(error)]
        problems = access_policies.differences(entry, SKU_POLICY, SKU_SIGNATURES)
        product = next((p for p in self.data.get("products") or [] if p.get("skus")), None)
        if problems or product is None or self.channel_id is None:
            return problems
        status, stored = self.liferay.get(f"{CATALOG}/products/by-externalReferenceCode/{quote(product['erc'])}")
        sku_status, skus = self.liferay.get(
            f"{CATALOG}/products/by-externalReferenceCode/{quote(product['erc'])}/skus?pageSize=1"
        )
        items = (skus or {}).get("items") or []
        if status != 200 or sku_status != 200 or not items:
            return problems
        path = f"{DELIVERY}/channels/{self.channel_id}/products/{stored['productId']}/skus/{items[0]['id']}"
        status, _ = self.liferay.as_guest().get(f"{path}?currencyCode={quote(self.currency)}")
        if status != 200:
            problems.append(  # builder-only
                f"a guest cannot read SKU '{items[0].get('sku')}' of product '{product['erc']}' on the channel "
                f"(HTTP {status}); product pages log an error for guests"
            )
        return problems

    def channel_group_id(self):
        try:
            return commerce.channel_group_id(self.liferay, self.channel_id)
        except commerce.CommerceError as error:
            sys.exit(f"Error: {error}")  # builder-only

    def page_uuid(self, channel, key):
        status, page = self.liferay.get(
            f"/o/headless-admin-site/v1.0/sites/{quote(channel['site'])}/site-pages/{quote(channel[key])}"
        )
        if status != 200 or not isinstance(page, dict) or not page.get("uuid"):
            sys.exit(
                f"Error: [catalog-management.display-page-first] page '{channel[key]}' does not exist in site '{channel['site']}'; deploy it (page-creation skill) before the catalog."
            )
        return page["uuid"]

    # The channel's default category page alone is not enough: a site with a default display page template
    # for categories (any CMS vocabulary) takes /g/<category> URLs over and they end in 404. A page assigned
    # to the category itself wins over both, so every category of the vocabulary gets one; the default stays
    # for categories added later.
    def vocabulary_categories(self):
        status, data = self.liferay.get(
            f"{TAXONOMY}/taxonomy-vocabularies/{self.vocabulary_id()}/taxonomy-categories?flatten=true&pageSize=500"
        )
        if status != 200:
            sys.exit(
                f"Error: reading the product categories failed (HTTP {status}): {error_text(data)}"
            )  # builder-only
        return [int(item["id"]) for item in data.get("items") or []]

    def category_display_pages(self, channel):
        status, data = self.liferay.get(
            f"{CHANNEL}/channels/by-externalReferenceCode/{quote(channel['erc'])}/category-display-pages?pageSize=500"
        )
        if status != 200:
            sys.exit(  # builder-only
                f"Error: reading the category display pages of channel '{channel['erc']}' failed (HTTP {status}): {error_text(data)}"
            )
        return {int(item["categoryId"]): item for item in data.get("items") or [] if item.get("categoryId")}

    def deploy_category_display_pages(self, channel):
        uuid = self.page_uuid(channel, "categoryDisplayPage")
        present = self.category_display_pages(channel)
        categories = self.vocabulary_categories()
        for category_id in categories:
            item = present.get(category_id)
            if item is None:
                self.call(
                    "POST",
                    f"{CHANNEL}/channels/by-externalReferenceCode/{quote(channel['erc'])}/category-display-pages",
                    {"categoryId": category_id, "pageUuid": uuid},
                    f"assigning the category page to category {category_id}",
                )
            elif item.get("pageUuid") != uuid:
                self.call(
                    "PATCH",
                    f"{CHANNEL}/category-display-pages/{item['id']}",
                    {"pageUuid": uuid},
                    f"assigning the category page to category {category_id}",
                )
        return len(categories)

    def payment_methods(self, group_id):
        try:
            return commerce.payment_methods(self.liferay, group_id)
        except commerce.CommerceError as error:
            sys.exit(f"Error: {error}")  # builder-only

    def deploy_payment_methods(self, channel):
        try:
            commerce.save_payment_methods(
                self.liferay, self.channel_group_id(), channel["paymentMethods"], self.default
            )
        except commerce.CommerceError as error:
            sys.exit(f"Error: {error} on channel '{channel['erc']}'")  # builder-only
        print(f"{len(channel['paymentMethods'])} payment methods saved on channel '{channel['erc']}'.")

    def base_price_lists(self):
        status, data = self.liferay.get(
            f"{PRICING}/price-lists?pageSize=200&filter=" + quote(f"catalogId eq {self.catalog_id}")
        )
        items = (data or {}).get("items", []) if status == 200 else []
        if not items:
            status, data = self.liferay.get(f"{PRICING}/price-lists?pageSize=500")
            items = [x for x in (data or {}).get("items", []) if x.get("catalogId") == self.catalog_id]
        return [x for x in items if x.get("catalogBasePriceList")]

    def vocabulary_id(self):
        """The id of the product categories vocabulary (categoryVocabulary) in the Global site."""
        if getattr(self, "_vocabulary_id", None) is None:
            vocabulary = self.data["categoryVocabulary"]
            status, site = self.liferay.get("/o/headless-admin-user/v1.0/sites/by-friendly-url-path/global")
            if status != 200:
                sys.exit(f"Error: the Global site cannot be read (HTTP {status}): {error_text(site)}")  # builder-only
            status, data = self.liferay.get(
                f"{TAXONOMY}/sites/{site['id']}/taxonomy-vocabularies/by-external-reference-code/{quote(vocabulary)}"
            )
            if status != 200:
                sys.exit(
                    f"Error: [catalog-management.category-vocabulary] vocabulary '{vocabulary}' does not exist in the Global site; deploy its categories.json (deploy_product_categories.py) first."
                )
            self._vocabulary_id = data["id"]
        return self._vocabulary_id

    def category(self, erc):
        if erc not in self.category_ids:
            vocabulary = self.data["categoryVocabulary"]
            status, data = self.liferay.get(
                f"{TAXONOMY}/taxonomy-vocabularies/{self.vocabulary_id()}/taxonomy-categories/by-external-reference-code/{quote(erc)}"
            )
            if status != 200:
                sys.exit(
                    f"Error: [catalog-management.category-vocabulary] category '{erc}' does not exist in vocabulary '{vocabulary}'; add it to the categories.json and deploy that first."
                )
            self.category_ids[erc] = int(data["id"])
        return self.category_ids[erc]

    def deploy_product(self, product):
        erc = product["erc"]
        path = f"{CATALOG}/products/by-externalReferenceCode/{quote(erc)}"
        exists = self.liferay.get(path)[0] == 200
        urls = product.get("url")
        body = {
            "externalReferenceCode": erc,
            "catalogExternalReferenceCode": self.data["catalog"]["erc"],
            "active": True,
            "productType": product.get("type", "simple"),
            "productStatus": 0 if product.get("status", "published") == "published" else 2,
            "name": self.i18n(product["name"]),
            "categories": [{"id": self.category(c)} for c in product.get("categories") or []],
            "productSpecifications": [
                {"specificationKey": k, "value": self.i18n(v), "priority": i}
                for i, (k, v) in enumerate((product.get("specifications") or {}).items())
            ],
        }
        for field in ("shortDescription", "description"):
            if product.get(field) is not None:
                body[field] = self.i18n(product[field])
        if urls is not None:
            body["urls"] = self.i18n(urls)
        rules, availability = product.get("orderRules") or {}, product.get("availability") or {}
        configuration = {
            "minOrderQuantity": rules.get("min", 1),
            "maxOrderQuantity": rules.get("max", 10000),
            "multipleOrderQuantity": rules.get("multiple", 1),
            "allowBackOrder": bool(availability.get("backOrders", False)),
            "displayAvailability": bool(availability.get("showAvailability", True)),
            "displayStockQuantity": bool(availability.get("showStockQuantity", False)),
            "minStockQuantity": availability.get("lowStockThreshold", 0),
        }
        if rules.get("allowed"):
            configuration["allowedOrderQuantities"] = rules["allowed"]
        # Liferay keeps the shipping settings twice: on the product (the admin's product screen, the
        # /shippingConfiguration endpoint, display page fields) and on its configuration entry (orders). The PUT
        # writes both, and without them it resets the product's to shippable, free shipping and ship separately
        # (ProductResourceImpl defaults; #395).
        configuration["productShippingConfiguration"] = self.shipping(product)
        body["productConfiguration"] = configuration
        # Options are only sent when the product is created: Liferay rejects re-sent option values.
        if not exists and product.get("options"):
            body["productOptions"] = [self.product_option(product, key, i) for i, key in enumerate(product["options"])]
        saved_product = self.call("PUT", path, body, f"saving product '{erc}'") or {}
        # The configuration entry's shipping and tax settings: a tax category is taken by id only.
        self.call(
            "PATCH",
            f"{path}/configuration",
            self.product_configuration(product),
            f"saving the shipping and tax settings of product '{erc}'",
        )
        # The 2026.Q1 LTS's PUT leaves the product's own copy at its defaults (shippable, free shipping, ship
        # separately; #566): set it where it differs.
        shipping = self.shipping(product)
        status, own = self.liferay.get(f"{path}/shippingConfiguration")
        if status == 200 and any(bool(own.get(key)) != value for key, value in shipping.items()):
            self.call(
                "PATCH", f"{path}/shippingConfiguration", shipping, f"saving the shipping settings of product '{erc}'"
            )

        if exists and product.get("options"):
            status, data = self.liferay.get(f"{path}/productOptions?pageSize=100")
            present = {o.get("key") for o in (data or {}).get("items", [])}
            missing = [
                self.product_option(product, key, i) for i, key in enumerate(product["options"]) if key not in present
            ]
            if missing:
                self.call("POST", f"{path}/productOptions", missing, f"adding options to product '{erc}'")

        for sku in product.get("skus") or []:
            body = {
                "externalReferenceCode": sku["erc"],
                "sku": sku["sku"],
                "productExternalReferenceCode": erc,
                "price": sku["price"],
                "promoPrice": sku.get("promoPrice", 0),
                "cost": sku.get("cost", 0),
                "purchasable": sku.get("purchasable", True),
                "published": sku.get("published", True),
                "neverExpire": True,
                "skuOptions": [{"key": k, "value": v} for k, v in (sku.get("options") or {}).items()],
            }
            for field, target in (("gtin", "gtin"), ("mpn", "manufacturerPartNumber"), ("weight", "weight")):
                if sku.get(field) is not None:
                    body[target] = sku[field]
            if not self.sku_has("productExternalReferenceCode"):
                # 2026.Q3 and the 2026.Q1 LTS refuse the property (HTTP 400, #566); the path names the product anyway
                del body["productExternalReferenceCode"]
            # PUT by ERC returns 404 for a new SKU; POST under the product creates or updates it by ERC.
            self.call("POST", f"{path}/skus", body, f"saving SKU '{sku['sku']}'")

        for index, image in enumerate(product.get("images") or []):
            image_erc = self.image_erc(erc, image["file"])
            file = self.base_dir / image["file"]
            content = file.read_bytes()
            status, stored = self.liferay.get(f"{CATALOG}/attachment/by-externalReferenceCode/{quote(image_erc)}")
            if status == 200:
                # Every upload creates a new image: keep the stored one unless the local file's content changed.
                if self.stored_file(stored.get("fileEntryId")) in (content, None):
                    continue
                self.call(
                    "DELETE",
                    f"{CATALOG}/attachment/by-externalReferenceCode/{quote(image_erc)}",
                    None,
                    f"removing the outdated image {image['file']} of product '{erc}'",
                )
                print(f"Image {image['file']} of product '{erc}' changed; uploading it again.")
            self.call(
                "POST",
                f"{path}/images",
                {
                    "externalReferenceCode": image_erc,
                    "attachment": base64.b64encode(content).decode(),
                    "title": self.i18n(image.get("title") or product["name"]),
                    "priority": index,
                    "neverExpire": True,
                    "galleryEnabled": True,
                },
                f"uploading image {image['file']} of product '{erc}'",
            )
        print(
            f"Product '{erc}' (id {saved_product.get('productId') or saved_product.get('id')}) saved ({len(product.get('skus') or [])} SKUs)."
        )

    @staticmethod
    def shipping(product):
        return {
            "shippable": product.get("shippable", True),
            "freeShipping": bool(product.get("freeShipping", False)),
            "shippingSeparately": False,
        }

    def product_configuration(self, product):
        body = {"productShippingConfiguration": self.shipping(product)}
        if product.get("taxCategory"):
            body["productTaxConfiguration"] = {"id": self.tax_category_ids[product["taxCategory"]], "taxable": True}
        return body

    def stored_file(self, file_entry_id):
        """The bytes of a stored document, or None when they cannot be read (then the stored image is kept)."""
        if not file_entry_id:
            return None
        status, document = self.liferay.get(
            f"/o/headless-delivery/v1.0/documents/{file_entry_id}?nestedFields=contentValue"
        )
        if status != 200 or not document.get("contentValue"):
            return None
        return base64.b64decode(document["contentValue"])

    @staticmethod
    def image_erc(product_erc, file):
        return f"{product_erc}_IMG_" + re.sub(r"[^A-Z0-9]+", "_", Path(file).stem.upper()).strip("_")

    def product_option(self, product, key, priority):
        option = next(o for o in self.data["options"] if o["key"] == key)
        deltas = (product.get("priceDifferences") or {}).get(key, {})
        return {
            "optionId": self.option_ids[key],
            "key": key,
            "name": self.i18n(option["name"]),
            "fieldType": option["fieldType"],
            "required": bool(option.get("required")),
            "skuContributor": bool(option.get("skuContributor")),
            "facetable": bool(option.get("facetable")),
            "priority": priority,
            "priceType": "static" if deltas else None,
            "productOptionValues": [
                dict(
                    {"key": v["key"], "name": self.i18n(v["name"]), "priority": v.get("priority", 0)},
                    **({"deltaPrice": deltas[v["key"]]} if v["key"] in deltas else {}),
                )
                for v in option.get("values") or []
            ],
        }

    def deploy_relations(self, product):
        path = f"{CATALOG}/products/by-externalReferenceCode/{quote(product['erc'])}"
        if product.get("related"):
            status, data = self.liferay.get(f"{path}/relatedProducts?pageSize=200")
            present = {(r.get("productExternalReferenceCode"), r.get("type")) for r in (data or {}).get("items", [])}
            for relation in product["related"]:
                kind = relation.get("type", "related")
                if (relation["product"], kind) in present:
                    continue
                target = self.call(
                    "GET",
                    f"{CATALOG}/products/by-externalReferenceCode/{quote(relation['product'])}",
                    what=f"reading product '{relation['product']}'",
                )
                self.call(
                    "POST",
                    f"{path}/relatedProducts",
                    {
                        "productId": target["productId"],
                        "productExternalReferenceCode": relation["product"],
                        "type": kind,
                        "priority": 0,
                    },
                    f"relating '{relation['product']}' to '{product['erc']}'",
                )
        if product.get("grouped"):
            status, data = self.liferay.get(f"{path}/grouped-products?pageSize=200")
            present = {g.get("entryProductExternalReferenceCode") for g in (data or {}).get("items", [])}
            for priority, entry in enumerate(product["grouped"]):
                if entry["product"] in present:
                    continue
                self.call(
                    "POST",
                    f"{path}/grouped-products",
                    {
                        "entryProductExternalReferenceCode": entry["product"],
                        "quantity": entry.get("quantity", 1),
                        "priority": priority,
                    },
                    f"adding '{entry['product']}' to grouped product '{product['erc']}'",
                )

    def deploy_prices(self):
        for price_list in self.data.get("priceLists") or []:
            erc = price_list["erc"]
            body = dict(
                {
                    "externalReferenceCode": erc,
                    "name": price_list["name"],
                    "type": price_list.get("type", "price-list"),
                    "catalogExternalReferenceCode": self.data["catalog"]["erc"],
                    # 2026.Q3 and the 2026.Q1 LTS require the id and ignore the ERC ("catalogId must not be null", #566)
                    "catalogId": self.catalog_id,
                    "currencyCode": self.currency,
                    "priority": price_list.get("priority", 0),
                    "netPrice": price_list.get("net", True),
                    "active": True,
                },
                **self.validity(price_list),
            )
            saved_list = (
                self.call(
                    "PUT",
                    f"{PRICING}/price-lists/by-externalReferenceCode/{quote(erc)}",
                    body,
                    f"saving price list '{erc}'",
                )
                or {}
            )
            # Associations send the ids as well as the ERCs: 2026.Q3 and the 2026.Q1 LTS require them (#566).
            for channel in price_list.get("channels") or []:
                self.link(
                    f"{PRICING}/price-lists/by-externalReferenceCode/{quote(erc)}/price-list-channels",
                    {
                        "channelExternalReferenceCode": channel,
                        "channelId": self.channel_id_of(channel),
                        "priceListId": saved_list.get("id"),
                    },
                    f"limiting price list '{erc}' to channel '{channel}'",
                    key="channelId",
                )
            for group in price_list.get("accountGroups") or []:
                self.link(
                    f"{PRICING}/price-lists/by-externalReferenceCode/{quote(erc)}/price-list-account-groups",
                    {
                        "accountGroupExternalReferenceCode": group,
                        "accountGroupId": self.require_account_group(group),
                        "priceListId": saved_list.get("id"),
                    },
                    f"limiting price list '{erc}' to account group '{group}'",
                    key="accountGroupId",
                )
            for entry in price_list.get("entries") or []:
                sku_erc = self.sku_ercs[entry["sku"]]
                entry_erc = f"{erc}_{sku_erc}"
                self.save_price_entry(
                    saved_list.get("id"),
                    {
                        "externalReferenceCode": entry_erc,
                        "priceListExternalReferenceCode": erc,
                        "priceListId": saved_list.get("id"),
                        "skuExternalReferenceCode": sku_erc,
                        "skuId": self.item_id("sku", sku_erc),
                        "price": entry["price"],
                        "active": True,
                        "neverExpire": True,
                        # From a tier's minimum quantity on, every unit costs the tier price (Liferay's default
                        # charges only the units above the minimum that price).
                        "bulkPricing": True,
                        "tierPrices": [
                            {
                                "externalReferenceCode": f"{entry_erc}_T{t['minQuantity']}",
                                "minimumQuantity": t["minQuantity"],
                                "price": t["price"],
                                "active": True,
                                "neverExpire": True,
                            }
                            for t in entry.get("tiers") or []
                        ],
                    },
                    f"saving the price of '{entry['sku']}' in '{erc}'",
                )
            print(
                f"Price list '{erc}' (id {saved_list.get('id')}) saved ({len(price_list.get('entries') or [])} prices)."
            )

        for discount in self.data.get("discounts") or []:
            erc = discount["erc"]
            limit = discount.get("usageLimit", "unlimited")
            if limit == "unlimited":
                limitation = {"limitationType": "unlimited"}
            elif "total" in limit and "perAccount" in limit:
                limitation = {
                    "limitationType": "limited-for-accounts-and-total",
                    "limitationTimes": limit["total"],
                    "limitationTimesPerAccount": limit["perAccount"],
                }
            elif "perAccount" in limit:
                limitation = {
                    "limitationType": "limited-for-accounts",
                    "limitationTimesPerAccount": limit["perAccount"],
                }
            else:
                limitation = {"limitationType": "limited", "limitationTimes": limit["total"]}
            body = dict(
                {
                    "externalReferenceCode": erc,
                    "title": discount["title"],
                    "target": discount["target"],
                    "level": "L1",
                    "usePercentage": "percentage" in discount,
                    "percentageLevel1": discount.get("percentage", discount.get("amount")),
                    "maximumDiscountAmount": discount.get("maxAmount", 0),
                    "active": True,
                    "useCouponCode": bool(discount.get("couponCode")),
                    "couponCode": discount.get("couponCode") or "",
                },
                **limitation,
                **self.validity(discount),
            )
            discount_path = f"{PRICING}/discounts/by-externalReferenceCode/{quote(erc)}"
            status, saved_discount = self.liferay.request("PUT", discount_path, body)
            if status == 404 and self.liferay.get(discount_path)[0] == 200:
                # The 2026.Q1 LTS's PUT creates a discount but answers 404 for one that exists; a PATCH with the
                # whole body updates it (#566).
                status, saved_discount = self.liferay.request("PATCH", discount_path, body)
            if status not in (200, 201, 204):
                sys.exit(
                    f"Error: saving discount '{erc}' failed (HTTP {status}): {error_text(saved_discount)}"
                )  # builder-only
            saved_discount = saved_discount or {}
            association = DISCOUNT_TARGETS[discount["target"]]
            for target in discount.get("appliesTo") or []:
                key = {
                    "discount-products": "productExternalReferenceCode",
                    "discount-categories": "categoryExternalReferenceCode",
                    "discount-skus": "skuExternalReferenceCode",
                }[association]
                body = {key: target}
                if association == "discount-products":
                    body["productId"] = self.item_id("product", target)
                elif association == "discount-skus":
                    body["skuId"] = self.item_id("sku", self.sku_ercs.get(target, target))
                if association == "discount-categories":
                    # Liferay looks the category ERC up in the wrong group and answers 404: send its id.
                    body = {"categoryId": self.category(target)}
                self.link(
                    f"{PRICING}/discounts/by-externalReferenceCode/{quote(erc)}/{association}",
                    body,
                    f"applying discount '{erc}' to '{target}'",
                    key={
                        "discount-products": "productId",
                        "discount-categories": "categoryId",
                        "discount-skus": "skuId",
                    }[association],
                )
            for channel in discount.get("channels") or []:
                self.link(
                    f"{PRICING}/discounts/by-externalReferenceCode/{quote(erc)}/discount-channels",
                    {"channelExternalReferenceCode": channel, "channelId": self.channel_id_of(channel)},
                    f"limiting discount '{erc}' to channel '{channel}'",
                    key="channelId",
                )
            for group in discount.get("accountGroups") or []:
                self.link(
                    f"{PRICING}/discounts/by-externalReferenceCode/{quote(erc)}/discount-account-groups",
                    {"accountGroupExternalReferenceCode": group, "accountGroupId": self.require_account_group(group)},
                    f"limiting discount '{erc}' to account group '{group}'",
                    key="accountGroupId",
                )
            print(f"Discount '{erc}' (id {saved_discount.get('id')}) saved.")

    def require_account_group(self, erc):
        """Returns the account group's id; exits when it does not exist."""
        status, data = self.liferay.get(f"{ACCOUNT_GROUPS}/by-external-reference-code/{quote(erc)}")
        if status != 200:
            sys.exit(
                f"Error: [catalog-management.account-groups-first] account group '{erc}' does not exist; deploy the users file that defines it first."
            )
        return (data or {}).get("id")

    def channel_id_of(self, erc):
        """The id of a channel, read once by its ERC (the file's own channel is known after its save)."""
        if ("channel", erc) not in self.ids:
            if self.channel_id and erc == (self.data.get("channel") or {}).get("erc"):
                self.ids[("channel", erc)] = self.channel_id
            else:
                channel = self.call(
                    "GET",
                    f"{CHANNEL}/channels/by-externalReferenceCode/{quote(erc)}",
                    what=f"reading channel '{erc}'",
                )
                self.ids[("channel", erc)] = channel["id"]
        return self.ids[("channel", erc)]

    def item_id(self, kind, erc):
        """The numeric id of a product (its productId) or SKU, read once by its ERC.

        2026.Q3 and the 2026.Q1 LTS refuse a price entry or discount link with only the ERC ("skuId must not be
        null", #566); 2026.Q4 takes the id as well, so every release gets both.
        """
        if (kind, erc) not in self.ids:
            path, key = {
                "product": (f"{CATALOG}/products/by-externalReferenceCode/{quote(erc)}", "productId"),
                "sku": (f"{CATALOG}/skus/by-externalReferenceCode/{quote(erc)}", "id"),
            }[kind]
            self.ids[(kind, erc)] = self.call("GET", path, what=f"reading {kind} '{erc}'")[key]
        return self.ids[(kind, erc)]

    def deploy_inventory(self):
        for warehouse in self.data.get("warehouses") or []:
            erc = warehouse["erc"]
            body = {
                "externalReferenceCode": erc,
                "name": self.i18n(warehouse["name"]),
                "active": warehouse.get("active", True),
                "street1": warehouse.get("street", ""),
                "zip": warehouse.get("postalCode", ""),
                "city": warehouse.get("city", ""),
                "countryISOCode": warehouse["country"],
                "regionISOCode": warehouse.get("region", ""),
                "latitude": warehouse.get("latitude", 0),
                "longitude": warehouse.get("longitude", 0),
            }
            saved = self.call(
                "PUT",
                f"{INVENTORY}/warehouses/by-externalReferenceCode/{quote(erc)}",
                body,
                f"saving warehouse '{erc}'",
            )
            for channel in warehouse.get("channels") or []:
                # This association needs the numeric ids in the body, despite the ERC in the path.
                self.link(
                    f"{INVENTORY}/warehouses/by-externalReferenceCode/{quote(erc)}/warehouse-channels",
                    {
                        "warehouseId": saved["id"],
                        "channelId": self.channel_id_of(channel),
                        "channelExternalReferenceCode": channel,
                    },
                    f"linking warehouse '{erc}' to channel '{channel}'",
                )
        for stock in self.data.get("stock") or []:
            sku_code = self.sku_codes.get(stock["sku"], stock["sku"])
            item_erc = f"{stock['warehouse']}_{self.sku_ercs[stock['sku']]}"
            self.call(
                "PUT",
                f"{INVENTORY}/warehouseItems/by-externalReferenceCode/{quote(item_erc)}",
                {
                    "externalReferenceCode": item_erc,
                    "sku": sku_code,
                    "quantity": stock["quantity"],
                    "warehouseExternalReferenceCode": stock["warehouse"],
                },
                f"saving the stock of '{sku_code}' in '{stock['warehouse']}'",
            )
        if self.data.get("warehouses"):
            print(
                f"{len(self.data['warehouses'])} warehouses and {len(self.data.get('stock') or [])} stock entries saved."
            )

    def deploy_orders(self):
        for order in self.data.get("orders") or []:
            erc = order["erc"]
            path = f"{ORDERS}/by-externalReferenceCode/{quote(erc)}"
            if self.liferay.get(f"{ACCOUNTS}/by-external-reference-code/{quote(order['account'])}")[0] != 200:
                sys.exit(
                    f"Error: [catalog-management.order-accounts-first] account '{order['account']}' of order '{erc}' does not exist; deploy the users file that defines it first."
                )
            status, stored = self.liferay.get(path)
            if status != 200 and order.get("placedBy"):
                stored = self.create_as_buyer(order)
            elif status != 200:
                # Created once, open (a cart) and with its items inline: only then does Liferay apply the
                # channel's prices; items added to an order of another status get price 0. A second POST would
                # add the quantities again, so an existing order's items are never sent again.
                body = {
                    "externalReferenceCode": erc,
                    "accountExternalReferenceCode": order["account"],
                    # The channel ERC alone is refused ("channelId must not be null").
                    "channelId": self.channel_id,
                    "currencyCode": self.data["channel"].get("currency", self.currency),
                    "orderStatus": ORDER_STATUSES["open"],
                    "orderItems": [
                        {
                            "externalReferenceCode": f"{erc}_{index + 1}",
                            "skuExternalReferenceCode": self.sku_ercs[item["sku"]],
                            "quantity": item["quantity"],
                        }
                        for index, item in enumerate(order["items"])
                    ],
                }
                for field, target in (
                    ("billingAddress", "billingAddressExternalReferenceCode"),
                    ("shippingAddress", "shippingAddressExternalReferenceCode"),
                ):
                    if order.get(field):
                        body[target] = order[field]
                if order.get("orderDate"):
                    body["orderDate"] = self.date_time(order["orderDate"])
                self.call("POST", ORDERS, body, f"creating order '{erc}'")
                stored = self.call("GET", path, what=f"reading order '{erc}'")
                print(f"Order '{erc}' (id {stored.get('id')}) created for account '{order['account']}'.")
            if order.get("purchaseOrderNumber") and stored.get("purchaseOrderNumber") != order["purchaseOrderNumber"]:
                # The POST ignores the purchase order number; a PATCH keeps it (and the totals).
                stored = self.call(
                    "PATCH",
                    path,
                    {"purchaseOrderNumber": order["purchaseOrderNumber"]},
                    f"saving the purchase order number of order '{erc}'",
                )
            target = (
                ORDER_STATUSES[order.get("status", "completed")],
                PAYMENT_STATUSES[order.get("paymentStatus", "paid")],
            )
            date = self.date_time(order["orderDate"]) if order.get("orderDate") else None
            if (stored.get("orderStatus"), stored.get("paymentStatus")) == target and (
                date is None or str(stored.get("orderDate") or "").startswith(date[:19])
            ):
                continue
            # A PATCH of the status is refused ("Invalid order status"); a PUT works, but it must name the
            # account, channel, currency, addresses and texts again, and every amount: Liferay clears what is left
            # out (totals become 0, the purchase order number empty).
            body = {
                key: stored[key]
                for key in (
                    "accountId",
                    "channelId",
                    "currencyCode",
                    "billingAddressId",
                    "shippingAddressId",
                    "purchaseOrderNumber",
                    "printedNote",
                )
                if stored.get(key) is not None
            }
            body.update(
                {
                    target_key: stored[source]
                    for target_key, source in ORDER_AMOUNTS.items()
                    if stored.get(source) is not None
                }
            )
            body.update({"orderStatus": target[0], "paymentStatus": target[1]})
            if date:
                # An order created as its buyer gets its date here: the cart API takes none, a PATCH ignores it.
                body["orderDate"] = date
            self.call("PUT", path, body, f"setting the status of order '{erc}'")
            print(
                f"Order '{erc}' set to {order.get('status', 'completed')}, payment {order.get('paymentStatus', 'paid')}."
            )

    def create_as_buyer(self, order):
        """Creates an order as its buyer, who becomes its author (Submitted By), and returns it.

        The admin order API makes the caller the author and takes no other. So the buyer opens an empty cart with
        the cart API (which takes no ERC, and checks stock and order rules for items, as at a real checkout); the
        admin then names it and adds the items, which an open order prices for the account (verified on
        2026.Q4.3, #391). The date and status follow in deploy_orders.
        """
        erc, email = order["erc"], order["placedBy"]
        try:
            buyer = self.liferay.as_user(email, personas.password(email))
        except personas.PersonaError as error:
            sys.exit(f"Error: [catalog-management.order-placed-by] order '{erc}': {error}")
        status, account = self.liferay.get(f"{ACCOUNTS}/by-external-reference-code/{quote(order['account'])}")
        status, data = self.liferay.get(
            f"{ACCOUNTS}/by-external-reference-code/{quote(order['account'])}/postal-addresses?pageSize=200"
        )
        addresses = (
            {a.get("externalReferenceCode"): a["id"] for a in (data or {}).get("items", [])} if status == 200 else {}
        )
        body = {"accountId": account["id"], "currencyCode": self.data["channel"].get("currency", self.currency)}
        for field, target in (("billingAddress", "billingAddressId"), ("shippingAddress", "shippingAddressId")):
            if order.get(field):
                if order[field] not in addresses:
                    sys.exit(  # builder-only
                        f"Error: order '{erc}': account '{order['account']}' has no address '{order[field]}'."
                    )
                body[target] = addresses[order[field]]
        status, cart = buyer.request("POST", f"{CART}/channels/{self.channel_id}/carts", body)
        if status not in (200, 201):
            sys.exit(
                f"Error: [catalog-management.order-placed-by] '{email}' cannot open a cart for account '{order['account']}' "
                f"(HTTP {status}): {error_text(cart)}. They need L_BUYER on it (a person account: also L_ACCOUNT_ADMINISTRATOR)."
            )
        self.call("PATCH", f"{ORDERS}/{cart['id']}", {"externalReferenceCode": erc}, f"naming order '{erc}'")
        path = f"{ORDERS}/by-externalReferenceCode/{quote(erc)}"
        for index, item in enumerate(order["items"]):
            self.call(
                "POST",
                f"{path}/orderItems",
                {
                    "externalReferenceCode": f"{erc}_{index + 1}",
                    "skuExternalReferenceCode": self.sku_ercs[item["sku"]],
                    "quantity": item["quantity"],
                },
                f"adding '{item['sku']}' to order '{erc}'",
            )
        stored = self.call("GET", path, what=f"reading order '{erc}'")
        print(f"Order '{erc}' (id {stored.get('id')}) created by '{email}' for account '{order['account']}'.")
        return stored

    @staticmethod
    def date_time(value):
        if "T" not in value:
            return f"{value}T10:00:00Z"
        return value if value.endswith("Z") else f"{value}Z"

    # ---- verification ----------------------------------------------------------------------------
    # The deploy run's read-back and --verify both call verify(): it reads every item of the file by its ERC, compares
    # what the file sets and writes nothing. Ids, dates, generated keys and computed amounts are not compared.

    def text_differences(self, item, field, stored, expected):
        """A text the file sets (a string or a map of translations) against Liferay's: a map keyed by language id, or
        a plain string in one language, which then must be one of the file's translations."""
        if expected is None:
            return []
        wanted = {key: value.strip() for key, value in self.i18n(expected).items()}
        if isinstance(stored, dict):
            return [
                differ(item, f"{field} ({key})", stored.get(key), value)
                for key, value in wanted.items()
                if str(stored.get(key) or "").strip() != value
            ]
        if str(stored or "").strip() in wanted.values():
            return []
        return [differ(item, field, stored, wanted.get(language_id(self.default)))]

    def field_differences(self, item, stored, fields):
        """(stored field, expected value, kind) triples the file sets; kind is 'text', 'number', 'bool', 'code' (case
        does not matter) or 'value'. An expected value of None is not compared."""
        problems = []
        for field, expected, kind in fields:
            if expected is None:
                continue
            if kind == "bool" and field not in stored:
                continue  # Liferay leaves some flags out of its answer (displayAvailability, 2026.Q4.3)
            found = stored.get(field)
            if kind == "text":
                problems += self.text_differences(item, field, found, expected)
            elif (
                (kind == "number" and not same_number(found, expected))
                or (kind == "bool" and bool(found) != bool(expected))
                or (kind == "code" and str(found or "").upper() != str(expected).upper())
                or (kind == "value" and found != expected)
            ):
                problems.append(differ(item, field, found, expected))
        return problems

    def read(self, path):
        """A stored item, or None when Liferay does not answer it with 200."""
        status, data = self.liferay.get(path)
        return data if status == 200 and isinstance(data, dict) else None

    def items(self, path):
        """The items of a list endpoint, or None when it cannot be read."""
        status, data = self.liferay.get(path)
        return (data or {}).get("items") or [] if status == 200 and isinstance(data, dict) else None

    def verify(self):
        c = self.data["catalog"]
        item = f"catalog '{c['erc']}'"
        catalog = self.read(f"{CATALOG}/catalog/by-externalReferenceCode/{quote(c['erc'])}")
        if catalog is None:
            return [f"{item} does not exist"]  # builder-only
        self.catalog_id = catalog.get("id")
        problems = self.field_differences(
            item,
            catalog,
            [
                ("name", c["name"], "value"),
                ("currencyCode", self.currency, "code"),
                ("defaultLanguageId", language_id(self.default), "value"),
            ],
        )
        if self.data.get("basePriceList") is not None:
            for base in self.base_price_lists():
                problems += self.field_differences(
                    f"base price list of {item}",
                    base,
                    [("netPrice", bool(self.data["basePriceList"].get("net", True)), "bool")],
                )
        problems += self.verify_channel()
        problems += self.verify_specifications()
        problems += self.verify_options()
        for product in self.data.get("products") or []:
            problems += self.verify_product(product)
        problems += self.verify_price_lists()
        problems += self.verify_discounts()
        problems += self.verify_settings() + self.verify_orders()
        if self.data.get("channel") and self.channel_id is not None:
            problems += self.verify_guest_skus()
        problems += self.verify_inventory()
        return problems

    def verify_channel(self):
        ch = self.data.get("channel")
        if not ch:
            return []
        item = f"channel '{ch['erc']}'"
        channel = self.read(f"{CHANNEL}/channels/by-externalReferenceCode/{quote(ch['erc'])}")
        if channel is None:
            return [f"{item} does not exist"]  # builder-only
        self.channel_id = channel.get("id")
        problems = self.field_differences(
            item,
            channel,
            [("name", ch["name"], "value"), ("currencyCode", ch.get("currency", self.currency), "code")],
        )
        site = self.read(f"{SITES}/{quote(ch['site'])}")
        if site is None:
            problems.append(f"{item}: its site '{ch['site']}' does not exist")  # builder-only
        elif channel.get("siteGroupId") is not None and str(channel["siteGroupId"]) != str(site.get("id")):
            problems.append(differ(item, "siteGroupId", channel["siteGroupId"], site.get("id")))
        return problems

    def verify_specifications(self):
        problems = []
        groups = {}
        for group in self.data.get("specificationGroups") or []:
            item = f"specification group '{group['erc']}'"
            stored = self.read(f"{CATALOG}/optionCategories/by-externalReferenceCode/{quote(group['erc'])}")
            if stored is None:
                problems.append(f"{item} does not exist")  # builder-only
                continue
            groups[group["key"]] = group["erc"]
            problems += self.field_differences(
                item,
                stored,
                [
                    ("key", group["key"], "value"),
                    ("title", group["title"], "text"),
                    ("priority", group.get("priority", 0), "number"),
                ],
            )
        for spec in self.data.get("specifications") or []:
            item = f"specification '{spec['erc']}'"
            stored = self.read(f"{CATALOG}/specifications/by-external-reference-code/{quote(spec['erc'])}")
            if stored is None:
                problems.append(f"{item} does not exist")  # builder-only
                continue
            fields = [
                ("key", spec["key"], "value"),
                ("title", spec["title"], "text"),
                ("facetable", bool(spec.get("facetable")), "bool"),
                ("priority", spec.get("priority", 0), "number"),
            ]
            if "visible" in stored:
                fields.append(("visible", spec.get("visible", True), "bool"))
            problems += self.field_differences(item, stored, fields)
            held = (stored.get("optionCategory") or {}).get("key")
            if spec.get("group") and held is not None and held != spec["group"]:
                problems.append(differ(item, "group", held, spec["group"]))
        return problems

    def verify_options(self):
        problems = []
        for option in self.data.get("options") or []:
            item = f"option template '{option['erc']}'"
            stored = self.read(f"{CATALOG}/options/by-externalReferenceCode/{quote(option['erc'])}")
            if stored is None:
                problems.append(f"{item} does not exist")  # builder-only
                continue
            problems += self.field_differences(
                item,
                stored,
                [
                    ("key", option["key"], "value"),
                    ("name", option["name"], "text"),
                    ("fieldType", option["fieldType"], "value"),
                    ("required", bool(option.get("required")), "bool"),
                    ("skuContributor", bool(option.get("skuContributor")), "bool"),
                    ("facetable", bool(option.get("facetable")), "bool"),
                    ("priority", option.get("priority", 0), "number"),
                ],
            )
            for value in option.get("values") or []:
                value_item = f"value '{value['erc']}' of {item}"
                held = self.read(f"{CATALOG}/optionValues/by-externalReferenceCode/{quote(value['erc'])}")
                if held is None:
                    problems.append(f"{value_item} does not exist")  # builder-only
                    continue
                problems += self.field_differences(
                    value_item,
                    held,
                    [
                        ("key", value["key"], "value"),
                        ("name", value["name"], "text"),
                        ("priority", value.get("priority", 0), "number"),
                    ],
                )
        return problems

    def verify_product(self, product):
        erc = product["erc"]
        item = f"product '{erc}'"
        path = f"{CATALOG}/products/by-externalReferenceCode/{quote(erc)}"
        stored = self.read(path)
        if stored is None:
            return [f"{item} does not exist"]  # builder-only
        problems = self.field_differences(
            item,
            stored,
            [
                ("name", product["name"], "text"),
                ("shortDescription", product.get("shortDescription"), "text"),
                ("productType", product.get("type", "simple"), "value"),
                ("productStatus", 0 if product.get("status", "published") == "published" else 2, "value"),
            ],
        )
        skus = self.items(f"{path}/skus?pageSize=200")
        held = {s.get("externalReferenceCode"): s for s in skus or []}
        for sku in product.get("skus") or []:
            sku_item = f"SKU '{sku['sku']}' of {item}"
            found = held.get(sku["erc"])
            if found is None:
                problems.append(f"{sku_item} does not exist")  # builder-only
                continue
            problems += self.field_differences(
                sku_item,
                found,
                [
                    ("sku", sku["sku"], "value"),
                    ("price", sku["price"], "number"),
                    ("promoPrice", sku.get("promoPrice"), "number"),
                    ("cost", sku.get("cost"), "number"),
                    ("purchasable", sku.get("purchasable"), "bool"),
                    ("published", sku.get("published"), "bool"),
                    ("gtin", sku.get("gtin"), "value"),
                    ("manufacturerPartNumber", sku.get("mpn"), "value"),
                    ("weight", sku.get("weight"), "number"),
                ],
            )
            problems += self.sku_option_differences(sku_item, found, sku)
        if product.get("specifications"):
            values = {
                s.get("specificationKey"): s for s in self.items(f"{path}/product-specifications?pageSize=200") or []
            }
            for key, value in product["specifications"].items():
                if key not in values:
                    problems.append(f"{item}: specification '{key}' is not set")  # builder-only
                else:
                    problems += self.text_differences(item, f"specification '{key}'", values[key].get("value"), value)
        if product.get("categories"):
            held = {c.get("externalReferenceCode") for c in self.items(f"{path}/categories?pageSize=200") or []}
            for category in product["categories"]:
                if category not in held:
                    problems.append(f"{item}: category '{category}' is not assigned")  # builder-only
        if product.get("options"):
            held = {o.get("key") for o in self.items(f"{path}/productOptions?pageSize=100") or []}
            for key in product["options"]:
                if key not in held:
                    problems.append(f"{item}: option '{key}' is not assigned")  # builder-only
        for image in product.get("images") or []:
            attachment = self.read(
                f"{CATALOG}/attachment/by-externalReferenceCode/{quote(self.image_erc(erc, image['file']))}"
            )
            if attachment is None:
                problems.append(f"{item}: image {image['file']} does not exist")  # builder-only
                continue
            content = self.stored_file(attachment.get("fileEntryId"))
            if content is not None and content != (self.base_dir / image["file"]).read_bytes():
                problems.append(f"{item}: image {image['file']} differs from the local file")  # builder-only
        if product.get("related"):
            held = {
                (r.get("productExternalReferenceCode"), r.get("type"))
                for r in self.items(f"{path}/relatedProducts?pageSize=200") or []
            }
            for relation in product["related"]:
                if (relation["product"], relation.get("type", "related")) not in held:
                    problems.append(  # builder-only
                        f"{item}: {relation.get('type', 'related')} product '{relation['product']}' is not related"
                    )
        if product.get("grouped"):
            held = {
                g.get("entryProductExternalReferenceCode")
                for g in self.items(f"{path}/grouped-products?pageSize=200") or []
            }
            for entry in product["grouped"]:
                if entry["product"] not in held:
                    problems.append(f"{item}: grouped product '{entry['product']}' is not in it")  # builder-only
        return problems

    def sku_option_differences(self, item, stored, sku):
        """The SKU's option values. Liferay names a value by its key or, on some releases, by its name; an option the
        stored SKU does not list by key is not compared."""
        held = {o.get("key"): o.get("value") for o in stored.get("skuOptions") or [] if isinstance(o, dict)}
        problems = []
        for key, value in (sku.get("options") or {}).items():
            if key not in held or held[key] == value:
                continue
            option = next((o for o in self.data.get("options") or [] if o["key"] == key), {})
            names = next((self.i18n(v["name"]).values() for v in option.get("values") or [] if v["key"] == value), ())
            if held[key] not in names:
                problems.append(differ(item, f"option '{key}'", held[key], value))
        return problems

    def verify_price_lists(self):
        problems = []
        for price_list in self.data.get("priceLists") or []:
            erc = price_list["erc"]
            item = f"price list '{erc}'"
            path = f"{PRICING}/price-lists/by-externalReferenceCode/{quote(erc)}"
            stored = self.read(path)
            if stored is None:
                problems.append(f"{item} does not exist")  # builder-only
                continue
            problems += self.field_differences(
                item,
                stored,
                [
                    ("name", price_list["name"], "value"),
                    ("type", price_list.get("type", "price-list"), "value"),
                    ("currencyCode", self.currency, "code"),
                    ("priority", price_list.get("priority", 0), "number"),
                    ("netPrice", price_list.get("net", True), "bool"),
                ],
            )
            problems += self.link_differences(
                item, f"{path}/price-list-channels", "channelId", "channel", price_list.get("channels")
            )
            problems += self.link_differences(
                item,
                f"{path}/price-list-account-groups",
                "accountGroupId",
                "account group",
                price_list.get("accountGroups"),
            )
            entries = {
                e.get("externalReferenceCode"): e for e in self.items(f"{path}/price-entries?pageSize=500") or []
            }
            for entry in price_list.get("entries") or []:
                entry_erc = f"{erc}_{self.sku_ercs[entry['sku']]}"
                entry_item = f"price of '{entry['sku']}' in {item}"
                found = entries.get(entry_erc)
                if found is None:
                    problems.append(f"{entry_item} does not exist")  # builder-only
                    continue
                problems += self.field_differences(entry_item, found, [("price", entry["price"], "number")])
                problems += self.tier_differences(entry_item, entry_erc, found, entry.get("tiers") or [])
        return problems

    def tier_differences(self, item, entry_erc, entry, tiers):
        """The tier prices of a price entry, matched by minimum quantity. A list Liferay does not answer is skipped."""
        if not tiers:
            return []
        entry_id = entry.get("priceEntryId")
        if entry_id is None:
            entry_id = (self.read(f"{PRICING}/price-entries/by-externalReferenceCode/{quote(entry_erc)}") or {}).get(
                "priceEntryId"
            )
        stored = self.items(f"{PRICING}/price-entries/{entry_id}/tier-prices?pageSize=200") if entry_id else None
        if stored is None:
            return []
        by_quantity = {}
        for tier in stored:
            try:
                by_quantity[int(float(tier.get("minimumQuantity")))] = tier
            except (TypeError, ValueError):
                continue
        problems = []
        for tier in tiers:
            found = by_quantity.get(int(tier["minQuantity"]))
            if found is None:
                problems.append(f"{item}: the tier from {tier['minQuantity']} does not exist")  # builder-only
            elif not same_number(found.get("price"), tier["price"]):
                problems.append(
                    differ(f"{item}, tier from {tier['minQuantity']}", "price", found.get("price"), tier["price"])
                )
        return problems

    def link_differences(self, item, path, key, kind, ercs):
        """Associations the file lists (channels, account groups, discount targets), matched by id."""
        if not ercs:
            return []
        held = self.items(f"{path}?pageSize=500")
        if held is None:
            return [f"{item}: its {kind}s cannot be read"]  # builder-only
        ids = {str(link.get(key)) for link in held}
        problems = []
        for erc in ercs:
            wanted = self.stored_id(kind, erc)
            if wanted is None:
                problems.append(f"{item}: its {kind} '{erc}' does not exist")  # builder-only
            elif str(wanted) not in ids:
                problems.append(f"{item}: {kind} '{erc}' is not linked")  # builder-only
        return problems

    def stored_id(self, kind, erc):
        """The id of a linked item by its ERC, or None when it does not exist (reads only, never exits)."""
        if kind == "category":
            return self.category(erc)
        if kind == "SKU":
            kind, erc = "sku", self.sku_ercs.get(erc, erc)
        if (kind, erc) not in self.ids:
            if kind == "channel" and self.channel_id and erc == (self.data.get("channel") or {}).get("erc"):
                self.ids[(kind, erc)] = self.channel_id
            else:
                path, key = {
                    "channel": (f"{CHANNEL}/channels/by-externalReferenceCode/{quote(erc)}", "id"),
                    "account group": (f"{ACCOUNT_GROUPS}/by-external-reference-code/{quote(erc)}", "id"),
                    "product": (f"{CATALOG}/products/by-externalReferenceCode/{quote(erc)}", "productId"),
                    "sku": (f"{CATALOG}/skus/by-externalReferenceCode/{quote(erc)}", "id"),
                }[kind]
                stored = self.read(path)
                if stored is None:
                    return None
                self.ids[(kind, erc)] = stored.get(key)
        return self.ids[(kind, erc)]

    def verify_discounts(self):
        problems = []
        for discount in self.data.get("discounts") or []:
            erc = discount["erc"]
            item = f"discount '{erc}'"
            path = f"{PRICING}/discounts/by-externalReferenceCode/{quote(erc)}"
            stored = self.read(path)
            if stored is None:
                problems.append(f"{item} does not exist")  # builder-only
                continue
            limit = discount.get("usageLimit", "unlimited")
            if limit == "unlimited":
                limitation = [("limitationType", "unlimited", "value")]
            else:
                kind = {
                    (True, True): "limited-for-accounts-and-total",
                    (False, True): "limited-for-accounts",
                    (True, False): "limited",
                }[("total" in limit, "perAccount" in limit)]
                limitation = [
                    ("limitationType", kind, "value"),
                    ("limitationTimes", limit.get("total"), "number"),
                    ("limitationTimesPerAccount", limit.get("perAccount"), "number"),
                ]
            problems += self.field_differences(
                item,
                stored,
                [
                    ("title", discount["title"], "value"),
                    ("target", discount["target"], "code"),  # Liferay answers Categories, Products
                    ("usePercentage", "percentage" in discount, "bool"),
                    ("percentageLevel1", discount.get("percentage", discount.get("amount")), "number"),
                    ("maximumDiscountAmount", discount.get("maxAmount"), "number"),
                    ("useCouponCode", bool(discount.get("couponCode")), "bool"),
                    ("couponCode", discount.get("couponCode"), "value"),
                ]
                + limitation,
            )
            association = DISCOUNT_TARGETS[discount["target"]]
            if association:
                kind, key = {
                    "discount-products": ("product", "productId"),
                    "discount-categories": ("category", "categoryId"),
                    "discount-skus": ("SKU", "skuId"),
                }[association]
                problems += self.link_differences(item, f"{path}/{association}", key, kind, discount.get("appliesTo"))
            problems += self.link_differences(
                item, f"{path}/discount-channels", "channelId", "channel", discount.get("channels")
            )
            problems += self.link_differences(
                item,
                f"{path}/discount-account-groups",
                "accountGroupId",
                "account group",
                discount.get("accountGroups"),
            )
        return problems

    def verify_inventory(self):
        problems = []
        for warehouse in self.data.get("warehouses") or []:
            erc = warehouse["erc"]
            item = f"warehouse '{erc}'"
            path = f"{INVENTORY}/warehouses/by-externalReferenceCode/{quote(erc)}"
            stored = self.read(path)
            if stored is None:
                problems.append(f"{item} does not exist")  # builder-only
                continue
            problems += self.field_differences(
                item,
                stored,
                [
                    ("name", warehouse["name"], "text"),
                    ("active", warehouse.get("active", True), "bool"),
                    ("street1", warehouse.get("street"), "value"),
                    ("zip", warehouse.get("postalCode"), "value"),
                    ("city", warehouse.get("city"), "value"),
                    ("countryISOCode", warehouse["country"], "code"),
                ],
            )
            problems += self.link_differences(
                item, f"{path}/warehouse-channels", "channelId", "channel", warehouse.get("channels")
            )
        for stock in self.data.get("stock") or []:
            item_erc = f"{stock['warehouse']}_{self.sku_ercs[stock['sku']]}"
            stored = self.read(f"{INVENTORY}/warehouseItems/by-externalReferenceCode/{quote(item_erc)}")
            item = f"stock of '{stock['sku']}' in '{stock['warehouse']}'"
            if stored is None:
                problems.append(f"{item} does not exist")  # builder-only
            elif not same_number(stored.get("quantity"), stock["quantity"]):
                problems.append(differ(item, "quantity", stored.get("quantity"), stock["quantity"]))
        return problems

    def verify_settings(self):
        problems = []
        # A channel that does not exist is reported by verify_channel; its settings cannot be read then.
        channel = (self.data.get("channel") or {}) if self.channel_id is not None else {}
        if channel.get("productDisplayPage"):
            status, data = self.liferay.get(
                f"{CHANNEL}/channels/by-externalReferenceCode/{quote(channel['erc'])}/default-product-display-page"
            )
            if status != 200 or data.get("pageUuid") != self.page_uuid(channel, "productDisplayPage"):
                problems.append(  # builder-only
                    f"channel '{channel['erc']}' does not open products on page '{channel['productDisplayPage']}'"
                )
        if channel.get("categoryDisplayPage"):
            status, data = self.liferay.get(
                f"{CHANNEL}/channels/by-externalReferenceCode/{quote(channel['erc'])}/default-category-display-pages"
            )
            if status != 200 or data.get("pageUuid") != self.page_uuid(channel, "categoryDisplayPage"):
                problems.append(  # builder-only
                    f"channel '{channel['erc']}' does not open product categories on page '{channel['categoryDisplayPage']}'"
                )
            uuid = self.page_uuid(channel, "categoryDisplayPage")
            present = self.category_display_pages(channel)
            for category_id in self.vocabulary_categories():
                if (present.get(category_id) or {}).get("pageUuid") != uuid:
                    problems.append(  # builder-only
                        f"category {category_id} does not open on page '{channel['categoryDisplayPage']}' in channel '{channel['erc']}'"
                    )
        if channel.get("paymentMethods"):
            present = self.payment_methods(self.channel_group_id())
            for method in channel["paymentMethods"]:
                stored = present.get(method["engine"])
                if stored is None:
                    problems.append(
                        f"payment method '{method['engine']}' is missing on channel '{channel['erc']}'"
                    )  # builder-only
                elif bool(stored.get("active")) != method.get("active", True):
                    problems.append(  # builder-only
                        f"payment method '{method['engine']}' is {'active' if stored.get('active') else 'inactive'}, expected the opposite"
                    )
                elif not same_number(stored.get("priority"), method.get("priority", 0)):
                    problems.append(
                        differ(
                            f"payment method '{method['engine']}' of channel '{channel['erc']}'",
                            "priority",
                            stored.get("priority"),
                            method.get("priority", 0),
                        )
                    )
        for tax in self.data.get("taxCategories") or []:
            if not self.tax_categories_writable():
                try:
                    found = commerce.tax_category_by_erc(self.liferay, self.company_id(), tax["erc"])
                except commerce.CommerceError as error:
                    found, problems = None, problems + [str(error)]
                if found is None:
                    problems.append(f"tax category '{tax['erc']}' cannot be read back")  # builder-only
                else:
                    self.tax_category_ids.setdefault(tax["erc"], found.get("CPTaxCategoryId"))
                continue
            found = self.read(f"{TAX_CATEGORIES}/by-externalReferenceCode/{quote(tax['erc'])}")
            if found is None:
                problems.append(f"tax category '{tax['erc']}' cannot be read back")  # builder-only
            else:
                self.tax_category_ids.setdefault(tax["erc"], found.get("id"))
        for product in self.data.get("products") or []:
            status, configuration = self.liferay.get(
                f"{CATALOG}/products/by-externalReferenceCode/{quote(product['erc'])}/configuration"
            )
            if status != 200:
                problems.append(f"the configuration of product '{product['erc']}' cannot be read back")  # builder-only
                continue
            # Order rules and availability: only what the file sets (the deploy sends defaults for the rest).
            rules, availability = product.get("orderRules") or {}, product.get("availability") or {}
            problems += self.field_differences(
                f"configuration of product '{product['erc']}'",
                configuration,
                [
                    ("minOrderQuantity", rules.get("min"), "number"),
                    ("maxOrderQuantity", rules.get("max"), "number"),
                    ("multipleOrderQuantity", rules.get("multiple"), "number"),
                    ("allowBackOrder", availability.get("backOrders"), "bool"),
                    ("displayAvailability", availability.get("showAvailability"), "bool"),
                    ("displayStockQuantity", availability.get("showStockQuantity"), "bool"),
                    ("minStockQuantity", availability.get("lowStockThreshold"), "number"),
                ],
            )
            shipping = configuration.get("productShippingConfiguration") or {}
            if shipping.get("shippable") != product.get("shippable", True):
                problems.append(  # builder-only
                    f"product '{product['erc']}' is {'shippable' if shipping.get('shippable') else 'not shippable'}, expected the opposite"
                )
            if bool(shipping.get("freeShipping")) != bool(product.get("freeShipping", False)):
                problems.append(f"free shipping of product '{product['erc']}' does not match the file")  # builder-only
            # The product's own copy, which the admin's product screen shows (#395)
            status, own = self.liferay.get(
                f"{CATALOG}/products/by-externalReferenceCode/{quote(product['erc'])}/shippingConfiguration"
            )
            expected = self.shipping(product)
            if status != 200 or any(bool(own.get(key)) != expected[key] for key in expected):
                problems.append(  # builder-only
                    f"the product screen of '{product['erc']}' shows other shipping settings than its orders use: "
                    + ", ".join(f"{key} {own.get(key)}" for key in expected)
                )
            stored_tax = configuration.get("productTaxConfiguration") or {}
            tax = stored_tax.get("taxCategoryExternalReferenceCode")
            if (
                tax is None
                and stored_tax.get("id")
                and stored_tax.get("id") == self.tax_category_ids.get(product.get("taxCategory"))
            ):
                # 2026.Q1 LTS names the tax category by id only (#566)
                tax = product["taxCategory"]
            if product.get("taxCategory") and tax != product["taxCategory"]:
                problems.append(  # builder-only
                    f"product '{product['erc']}' has tax category '{tax}', expected '{product['taxCategory']}'"
                )
        return problems

    def verify_orders(self):
        problems = []
        for order in self.data.get("orders") or []:
            erc = order["erc"]
            status, stored = self.liferay.get(f"{ORDERS}/by-externalReferenceCode/{quote(erc)}")
            if status != 200:
                problems.append(f"order '{erc}' cannot be read back")  # builder-only
                continue
            if stored.get("orderStatus") != ORDER_STATUSES[order.get("status", "completed")]:
                problems.append(  # builder-only
                    f"order '{erc}' has status {stored.get('orderStatus')}, expected {order.get('status', 'completed')}"
                )
            if stored.get("paymentStatus") != PAYMENT_STATUSES[order.get("paymentStatus", "paid")]:
                problems.append(  # builder-only
                    f"order '{erc}' has payment status {stored.get('paymentStatus')}, expected {order.get('paymentStatus', 'paid')}"
                )
            if order.get("purchaseOrderNumber") and stored.get("purchaseOrderNumber") != order["purchaseOrderNumber"]:
                problems.append(
                    f"order '{erc}' has purchase order number '{stored.get('purchaseOrderNumber')}'"
                )  # builder-only
            if order.get("placedBy") and stored.get("author") != self.author_name(order["placedBy"]):
                problems.append(  # builder-only
                    f"order '{erc}' was submitted by '{stored.get('author')}', not by '{order['placedBy']}' (an order keeps "
                    "its author: give it a new ERC to create it again by its buyer)"
                )
            status, data = self.liferay.get(f"{ORDERS}/by-externalReferenceCode/{quote(erc)}/orderItems?pageSize=200")
            items = {i.get("externalReferenceCode"): i for i in (data or {}).get("items", [])} if status == 200 else {}
            for index, item in enumerate(order["items"]):
                held = items.get(f"{erc}_{index + 1}")
                if held is None:
                    problems.append(f"order '{erc}' lacks its item '{item['sku']}'")  # builder-only
                elif int(float(held.get("quantity") or 0)) != item["quantity"]:
                    problems.append(  # builder-only
                        f"order '{erc}' has {held.get('quantity')} of '{item['sku']}', expected {item['quantity']} (items are set when the order is created)"
                    )
                elif not float(held.get("unitPrice") or 0) and self.base_price(item["sku"]):
                    problems.append(  # builder-only
                        f"order '{erc}' has price 0 for '{item['sku']}': the channel's prices were not applied"
                    )
            if (
                order["items"]
                and not float(stored.get("totalAmount") or 0)
                and any(self.base_price(i["sku"]) for i in order["items"])
            ):
                problems.append(f"order '{erc}' has a total of 0")  # builder-only
        return problems

    def author_name(self, email):
        status, users = self.liferay.get(
            "/o/headless-admin-user/v1.0/user-accounts?filter=" + quote(f"emailAddress eq '{email}'")
        )
        items = (users or {}).get("items", []) if status == 200 else []
        return items[0].get("name") if items else None

    def base_price(self, sku):
        erc = self.sku_ercs[sku]
        return next(s["price"] for p in self.data.get("products") or [] for s in p.get("skus") or [] if s["erc"] == erc)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", help="the catalog file (liferay/commerce/<slug>/catalog.json)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="validate the file offline, without Liferay")
    mode.add_argument("--verify", action="store_true", help="compare Liferay with the file and write nothing")
    args = parser.parse_args()
    path = Path(args.file)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        sys.exit(f"Error: cannot read {args.file}: {error}")
    problems = Validator(data, path.parent).run()
    if problems:
        print(f"Error: {args.file} has {len(problems)} problem(s):")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    products = data.get("products") or []
    summary = f"{len(products)} products, {sum(len(p.get('skus') or []) for p in products)} SKUs, {len(data.get('priceLists') or [])} price lists, {len(data.get('discounts') or [])} discounts, {len(data.get('orders') or [])} orders"
    if args.check:
        print(f"OK: {args.file} is valid ({summary}). Liferay was not contacted.")
        return
    erc = data["catalog"]["erc"]
    deployer = Deployer(Liferay(), data, path.parent)
    if not args.verify:
        deployer.deploy()
    # --verify: the deploy run's read-back alone. It reads (REST GETs and the JSON-WS reads of payment methods, tax
    # categories and the guest policy) and writes nothing.
    problems = deployer.verify()
    if problems:
        heading = "differs from the file" if args.verify else "was sent but does not match the file"
        print(f"Error: catalog '{erc}' {heading} in {len(problems)} point(s):")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    if args.verify:
        print(f"Catalog '{erc}' matches {args.file} ({summary}). Nothing was changed.")
        return
    print(f"Catalog '{erc}' deployed and verified ({summary}).")


if __name__ == "__main__":
    main()
