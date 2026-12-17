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
