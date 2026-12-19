"""Unit tests for link editables in page_assembly_api.py (#311): a link without "text" sends no text, so Liferay keeps
the fragment's own link content (an icon and a label); an empty text emptied the link (verified on 2026.Q4.3)."""

import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "page_assembly_api", ROOT / "skills/page-creation/scripts/page_assembly_api.py"
)
api = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(api)


def link_value(editable):
    layout = {
        "site": "L_GUEST",
        "page": "acme-home",
        "name": "Home",
        "masterPage": "acme-master",
        "elements": [{"id": "cta", "fragment": "BASIC_COMPONENT-button", "editables": {"link": editable}}],
    }
    built = api.Assembler(layout, None).build()
    stack = [built]
    while stack:
        item = stack.pop()
        if isinstance(item, dict):
            if "fragmentLinkTextValue" in item:
                return item["fragmentLinkTextValue"]
            stack.extend(item.values())
        elif isinstance(item, list):
            stack.extend(item)
    raise AssertionError("no link value built")


def test_link_without_text_keeps_the_fragment_content():
    value = link_value({"href": "https://www.example.com"})
    assert "textFragmentValue" not in value
    assert value["fragmentEditableElementValueFragmentLink"]["fragmentLink"]


def test_link_with_text_sets_it():
    value = link_value({"text": "Request a quote", "href": "https://www.example.com"})
    assert "Request a quote" in str(value["textFragmentValue"])
