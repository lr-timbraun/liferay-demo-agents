"""Unit tests for commerce product items in deploy_navigation_menu.py (#25).

A product item links a commerce product by its ERC (Liferay's display-page item type for CPDefinition). Category and
vocabulary items are refused: with taxonomy in Spaces their links answer 404 (verified on 2026.Q4.3).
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

    def get(self, path):
        if "/products/by-externalReferenceCode/ACME_PROD_BV300" in path:
            return 200, {"name": {"en_US": "BV-300 Ball Valve", "de_DE": "BV-300 Kugelhahn"}}
        if path.endswith("/sites/ACME_SITE"):
            return 200, {"id": 1}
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
    assert "useCustomName" not in entry  # without a label Liferay shows the product's own name per language


def test_product_item_with_label_uses_a_custom_name():
    deployer = menu.Deployer(FakeLiferay([]), menu_file())
    entry = deployer.build({"type": "product", "product": "ACME_PROD_BV300", "label": {"en-US": "Valve"}})
    assert entry["useCustomName"] is True
    assert entry["name_i18n"] == {"en_US": "Valve"}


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
