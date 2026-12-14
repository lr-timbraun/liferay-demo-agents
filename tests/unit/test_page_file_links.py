"""Unit tests for links to the file of a file field in page_assembly_api.py (#272): Liferay fills '#fileURL' only for
images, so links map '#downloadURL', which works for any file type; image editables keep '#fileURL'."""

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
        "type": "DisplayPageTemplate",
        "site": "L_GUEST",
        "page": "acme-data-sheet-display",
        "name": "Data Sheet",
        "displays": "ACME_DATA_SHEET",
        "masterPage": "acme-master",
        "elements": elements,
    }
    assembler = api.Assembler(layout, None)
    return assembler, json.dumps(assembler.build() or {})


def test_link_to_a_file_field_maps_the_download_url():
    _, built = build(
        [
            {
                "id": "download",
                "fragment": "BASIC_COMPONENT-button",
                "editables": {"link": {"text": "PDF", "field": "file"}},
            }
        ]
    )
    assert "#downloadURL" in built
    assert "#fileURL" not in built


def test_image_from_an_image_field_keeps_the_file_url():
    _, built = build(
        [{"id": "hero", "fragment": "BASIC_COMPONENT-image", "editables": {"image-square": {"field": "photo"}}}]
    )
    assert "#fileURL" in built
    assert "#downloadURL" not in built
