"""Unit tests for commerce product and product category items in deploy_navigation_menu.py (#25, #392).

A product item links a commerce product by its ERC (Liferay's display-page item type for CPDefinition). A product
category item links the commerce category URL (/web/<site>/g/<category>) of a category of the Global site's product
vocabulary, which the channel's category page opens; Liferay's own category item links /v/..., a 404 for them.
Category and vocabulary items of Space taxonomy are refused: their links answer 404 (verified on 2026.Q4.3).
"""

import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "deploy_navigation_menu", ROOT / "skills/space-site-management/scripts/deploy_navigation_menu.py"
)
menu = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(menu)

PRODUCT_CLASS = "com.liferay.commerce.product.model.CPDefinition"


def menu_file(*items):
    return {"site": "ACME_SITE", "erc": "ACME_SHOP_MENU", "name": "Shop", "items": list(items)}


class FakeLiferay:
    """Answers the product read and the display page template list; records nothing else."""

    def __init__(self, templates):
        self.templates = templates

    def get(self, path, headers=None):
        if "/products/by-externalReferenceCode/ACME_PROD_BV300" in path:
            return 200, {"name": {"en_US": "BV-300 Ball Valve", "de_DE": "BV-300 Kugelhahn"}}
        if path.endswith("/sites/ACME_SITE"):
            return 200, {
                "id": 1,
                "friendlyUrlPath": "/acme",
                "defaultLanguageId": "en_US",
                "locales": ["en-US", "de-DE"],
            }
        if path.endswith("/sites/by-friendly-url-path/global"):
            return 200, {"id": 20, "externalReferenceCode": None}
        if path.endswith("/sites/20/taxonomy-categories/by-external-reference-code/ACME_CAT_VALVES"):
            category = {"name": "Valves", "friendlyUrlPath": "valves"}
            if (headers or {}).get("X-Accept-All-Languages") == "true":
                category["name_i18n"] = {"en-US": "Valves", "de-DE": "Ventile"}
            return 200, category
        if "/display-page-templates" in path:
            return 200, {"items": self.templates}
        return 404, None


def test_product_item_without_label_is_valid():
    assert menu.validate(menu_file({"type": "product", "product": "ACME_PROD_BV300"})) == []


def test_product_item_needs_the_product_erc():
    problems = menu.validate(menu_file({"type": "product", "label": "Valve"}))
    assert any("product ERC is required" in p for p in problems)


def test_product_item_rejects_unknown_properties():
    problems = menu.validate(menu_file({"type": "product", "product": "ACME_PROD_BV300", "space": "ACME_SPACE"}))
    assert any("unknown property 'space'" in p for p in problems)


def test_category_items_are_refused_with_the_rule():
    for kind in ("category", "vocabulary"):
        problems = menu.validate(menu_file({"type": kind, "category": "ACME_CAT_VALVES", "label": "Valves"}))
        assert len(problems) == 1
        assert problems[0].startswith("items[0]: [space-site-management.menu-no-vocabulary-items]")


def test_product_item_erc_is_derived_from_the_product():
    assert menu.item_erc("ACME_SHOP_MENU", {"type": "product", "product": "ACME_PROD_BV300"}) == (
        "ACME_SHOP_MENU_ACME_PROD_BV300"
    )


def test_product_item_is_sent_as_display_page_item_without_scope():
    deployer = menu.Deployer(FakeLiferay([]), menu_file())
    entry = deployer.build({"type": "product", "product": "ACME_PROD_BV300"})
    assert entry["type"] == PRODUCT_CLASS
    assert entry["navigationMenuItemSettings"] == {
        "className": PRODUCT_CLASS,
        "externalReferenceCode": "ACME_PROD_BV300",
        "title": "BV-300 Ball Valve",
        "type": "Product",
    }
    # Liferay shows the title, one name in every language: the item carries the product's name per language (#545)
    assert entry["useCustomName"] is True
    assert entry["name_i18n"] == {"en_US": "BV-300 Ball Valve", "de_DE": "BV-300 Kugelhahn"}


def test_product_item_with_label_uses_a_custom_name():
    deployer = menu.Deployer(FakeLiferay([]), menu_file())
    entry = deployer.build({"type": "product", "product": "ACME_PROD_BV300", "label": {"en-US": "Valve"}})
    assert entry["useCustomName"] is True
    assert entry["name_i18n"] == {"en_US": "Valve", "de_DE": "Valve"}  # a language the map lacks gets its default


def test_missing_product_display_page_template_warns():
    deployer = menu.Deployer(FakeLiferay([]), menu_file())
    deployer.check_product_display_page()
    assert len(deployer.warnings) == 1
    assert deployer.warnings[0].startswith("[space-site-management.menu-product-display-page]")


def test_default_product_display_page_template_does_not_warn():
    templates = [{"contentTypeReference": {"className": PRODUCT_CLASS}, "markedAsDefault": True}]
    deployer = menu.Deployer(FakeLiferay(templates), menu_file())
    deployer.check_product_display_page()
    assert deployer.warnings == []


def test_product_display_page_template_that_is_not_default_warns():
    templates = [{"contentTypeReference": {"className": PRODUCT_CLASS}, "markedAsDefault": False}]
    deployer = menu.Deployer(FakeLiferay(templates), menu_file())
    deployer.check_product_display_page()
    assert len(deployer.warnings) == 1


def test_product_category_item_links_the_commerce_category_url():
    deployer = menu.Deployer(FakeLiferay([]), menu_file())
    entry = deployer.build({"type": "productCategory", "category": "ACME_CAT_VALVES"})
    assert entry["type"] == "url"
    assert entry["navigationMenuItemSettings"] == {"url": "/web/acme/g/valves", "useNewTab": False}
    # A URL item has no name of its own: without one in a language Liferay shows "URL" there (#545)
    assert entry["name_i18n"] == {"en_US": "Valves", "de_DE": "Ventile"}


def test_product_category_item_with_label_keeps_it():
    deployer = menu.Deployer(FakeLiferay([]), menu_file())
    entry = deployer.build({"type": "productCategory", "category": "ACME_CAT_VALVES", "label": {"de-DE": "Ventile"}})
    assert entry["name_i18n"] == {"de_DE": "Ventile", "en_US": "Ventile"}


def test_product_category_item_erc_is_derived_from_the_category():
    assert menu.item_erc("ACME_SHOP_MENU", {"type": "productCategory", "category": "ACME_CAT_VALVES"}) == (
        "ACME_SHOP_MENU_ACME_CAT_VALVES"
    )


def test_product_category_item_needs_a_category():
    problems = menu.validate(menu_file({"type": "productCategory", "label": "Valves"}))
    assert any("product category ERC is required" in p for p in problems)


def test_items_that_change_their_type_are_found_and_left_out_of_the_first_put():
    stored = [
        {"externalReferenceCode": "A", "type": "layout"},
        {
            "externalReferenceCode": "B",
            "type": "node",
            "navigationMenuItems": [{"externalReferenceCode": "C", "type": "x"}],
        },
    ]
    sent = [
        {"externalReferenceCode": "A", "type": "url"},
        {
            "externalReferenceCode": "B",
            "type": "node",
            "navigationMenuItems": [{"externalReferenceCode": "C", "type": "url"}],
        },
        {"externalReferenceCode": "D", "type": "url"},
    ]
    assert menu.retyped(stored, sent) == {"A", "C"}
    assert menu.without(sent, {"A", "C"}) == [
        {"externalReferenceCode": "B", "type": "node", "navigationMenuItems": []},
        {"externalReferenceCode": "D", "type": "url"},
    ]


def test_a_string_label_is_the_name_in_every_site_language():
    deployer = menu.Deployer(FakeLiferay([]), menu_file())
    entry = deployer.build({"type": "url", "url": "https://www.linkedin.com/company/acme", "label": "LinkedIn"})
    assert entry["name_i18n"] == {"en_US": "LinkedIn", "de_DE": "LinkedIn"}


def test_items_without_a_name_in_a_site_language_are_found():
    stored = [
        {"externalReferenceCode": "A", "useCustomName": True, "name_i18n": {"en-US": "LinkedIn"}},
        {"externalReferenceCode": "B", "useCustomName": False, "name_i18n": {}},
        {
            "externalReferenceCode": "C",
            "useCustomName": True,
            "name_i18n": {"en-US": "Shop", "de-DE": "Shop"},
            "navigationMenuItems": [{"externalReferenceCode": "D", "useCustomName": True, "name_i18n": {"de-DE": "x"}}],
        },
    ]
    assert menu.missing_names(stored, ["en_US", "de_DE"]) == ["A", "D"]


class LtsLiferay(FakeLiferay):
    """The 2026.Q1 LTS: the category has no friendlyUrlPath; the category page answers at the given paths (#578)."""

    def __init__(self, pages):
        super().__init__([])
        self.pages = pages

    def get(self, path, headers=None):
        if path in self.pages:
            return 200, "<html>"
        status, data = super().get(path, headers)
        if isinstance(data, dict):
            data = {k: v for k, v in data.items() if not (k == "friendlyUrlPath" and "taxonomy-categories" in path)}
        return status, data


def test_product_category_url_without_friendly_url_path_is_its_name():
    deployer = menu.Deployer(LtsLiferay({"/web/acme/g/valves"}), menu_file())
    entry = deployer.build({"type": "productCategory", "category": "ACME_CAT_VALVES"})
    assert entry["navigationMenuItemSettings"]["url"] == "/web/acme/g/valves"


def test_product_category_url_that_does_not_answer_is_refused():
    deployer = menu.Deployer(LtsLiferay(set()), menu_file())
    try:
        deployer.build({"type": "productCategory", "category": "ACME_CAT_VALVES"})
    except SystemExit as stop:
        assert "does not answer at /web/acme/g/valves" in str(stop)
    else:
        raise AssertionError("the item was built without a working URL")


def test_friendly_url_title_normalizes_like_liferay():
    assert menu.friendly_url_title("Ball Valves & Fittings") == "ball-valves-fittings"
    assert menu.friendly_url_title("Schläuche (DN 50)") == "schlauche-dn-50"
