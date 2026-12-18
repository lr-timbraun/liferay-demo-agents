"""Unit tests for links to pages of other sites and alt text without an image in page_assembly_api.py (#310)."""

import importlib.util
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "page_assembly_api", ROOT / "skills/page-creation/scripts/page_assembly_api.py"
)
api = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(api)


def build(elements):
    layout = {
        "site": "ACME_GROUP",
        "page": "acme-home",
        "name": "Home",
        "friendlyUrl": "/home",
        "masterPage": "acme-master",
        "elements": elements,
    }
    assembler = api.Assembler(layout, None)
    return assembler, assembler.build() or {}


def scopes(built):
    """The scopes of every page reference (className Layout) in the request."""
    found = []

    def walk(node):
        if isinstance(node, dict):
            if node.get("className") == api.LAYOUT_CLASS:
                found.append(node["scope"])
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(built)
    return found


def test_a_link_to_a_page_of_another_site_has_that_site_as_scope():
    assembler, built = build(
        [
            {
                "id": "to-division",
                "fragment": "BASIC_COMPONENT-button",
                "editables": {"link": {"text": "Division", "page": "div-home", "site": "ACME_DIVISION"}},
            },
            {
                "id": "own",
                "fragment": "BASIC_COMPONENT-button",
                "editables": {"link": {"text": "About", "page": "acme-about"}},
            },
        ]
    )
    assert assembler.errors == []
    assert {"externalReferenceCode": "ACME_DIVISION", "type": "Site"} in scopes(built)
    assert {"externalReferenceCode": "ACME_GROUP", "type": "Site"} in scopes(built)


def test_a_container_link_takes_another_site():
    assembler, built = build(
        [{"id": "box", "type": "Container", "link": {"page": "div-home", "site": "ACME_DIVISION"}, "elements": []}]
    )
    assert assembler.errors == []
    assert scopes(built) and all(s == {"externalReferenceCode": "ACME_DIVISION", "type": "Site"} for s in scopes(built))


def test_site_without_page_is_refused():
    assembler, _ = build(
        [
            {
                "id": "bad",
                "fragment": "BASIC_COMPONENT-button",
                "editables": {"link": {"text": "x", "href": "https://example.com", "site": "ACME_DIVISION"}},
            }
        ]
    )
    assert any("'site' only goes with 'page'" in e for e in assembler.errors)


def test_alt_text_without_an_image_is_refused():
    assembler, built = build(
        [{"id": "img", "fragment": "BASIC_COMPONENT-image", "editables": {"image-square": {"alt": "Plant"}}}]
    )
    assert any("[page-creation.alt-needs-image]" in e for e in assembler.errors)
    assert "description_i18n" not in json.dumps(built)
