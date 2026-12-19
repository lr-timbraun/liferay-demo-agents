"""Unit tests for display page templates of commerce products in page_assembly_api.py (#388):
"displays": "L_COMMERCE_PRODUCT" sends the product class and maps only the product fields Liferay renders."""

import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "page_assembly_api", ROOT / "skills/page-creation/scripts/page_assembly_api.py"
)
api = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(api)


def template(field="name", **keys):
    return {
        "type": "DisplayPageTemplate",
        "site": "ACME_SITE",
        "page": "acme-product",
        "name": "Product",
        "displays": "L_COMMERCE_PRODUCT",
        "masterPage": "acme-master",
        "elements": [
            {"id": "title", "fragment": "BASIC_COMPONENT-heading", "editables": {"element-text": {"field": field}}}
        ],
        **keys,
    }


def build(layout):
    assembler = api.Assembler(layout, None)
    return assembler, assembler.build()


def test_a_product_template_sends_the_product_class_and_a_display_page_mapping():
    assembler, body = build(template(default=True))
    assert assembler.errors == []
    assert body["contentTypeReference"] == {"className": "com.liferay.commerce.product.model.CPDefinition"}
    assert body["markedAsDefault"] is True
    assert '"contextSource": "DisplayPageItem"' in str(body).replace("'", '"')
    assert '"fieldKey": "name"' in str(body).replace("'", '"')


def test_a_product_field_liferay_shows_stale_is_refused():
    assembler, _ = build(template(field="shippable"))
    assert any("has no field 'shippable'" in problem for problem in assembler.errors)


def test_an_unknown_product_field_is_refused_and_the_fields_are_listed():
    assembler, _ = build(template(field="price"))
    [problem] = [p for p in assembler.errors if "price" in p]
    assert "finalPrice" in problem


# Product fragments (#479): Liferay's commerce fragments show what product fields cannot, without the Product Details
# widget's repeated name heading and low-contrast price table.
PRICE = "com.liferay.commerce.product.content.web.internal.fragment.renderer.PriceFragmentRenderer"
DETAILS = "com_liferay_commerce_product_content_web_internal_portlet_CPContentPortlet"


def with_element(layout, element):
    layout["elements"] = layout["elements"] + [element]
    return layout


def test_a_product_fragment_is_sent_by_its_renderer_key_on_a_product_template():
    assembler, body = build(with_element(template(), {"id": "price", "fragment": PRICE}))
    assert assembler.errors == []
    assert f'"defaultFragmentKey": "{PRICE}"' in str(body).replace("'", '"')


def test_a_product_fragment_is_refused_outside_a_product_template():
    layout = with_element(template(), {"id": "price", "fragment": PRICE})
    layout.update(type="ContentPage", page="acme-shop")
    del layout["displays"]
    layout["elements"] = layout["elements"][1:]
    assembler, _ = build(layout)
    assert any("[page-creation.product-fragments]" in problem and PRICE in problem for problem in assembler.errors)


def test_a_product_fragment_takes_no_config():
    assembler, _ = build(with_element(template(), {"id": "price", "fragment": PRICE, "config": {"x": "1"}}))
    assert any("has no configuration a layout file can set" in problem for problem in assembler.errors)


def test_the_product_details_widget_is_refused_on_a_product_template():
    assembler, _ = build(with_element(template(), {"id": "details", "widget": DETAILS}))
    assert any("[page-creation.product-fragments]" in problem for problem in assembler.errors)


def test_every_product_fragment_is_in_the_catalog_section():
    catalog = (ROOT / "skills/page-creation/references/BUILTIN_CATALOG.md").read_text(encoding="utf-8")
    section = catalog.split("## Product Fragments", 1)[1].split("\n## ", 1)[0]
    for key in api.page_catalog.PRODUCT_FRAGMENTS:
        assert f"`{key}`" in section
