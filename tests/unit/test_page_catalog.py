"""Unit tests for lib/lda/page_catalog.py: the built-in fragment and widget catalog (#71)."""

import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "lib"))
from lda import page_catalog as pc  # noqa: E402

CONFIGURATION = json.dumps(
    {
        "fieldSets": [
            {
                "fields": [
                    {"name": "headingLevel", "type": "select", "typeOptions": {"validValues": [{"value": "h1"}]}},
                    {"name": "textColor", "type": "colorPalette"},
                ]
            }
        ]
    }
)


def test_object_types_for_lists_the_mappable_business_types():
    assert pc.object_types_for(["number"]) == ["Integer", "LongInteger", "Decimal", "PrecisionDecimal"]
    assert pc.object_types_for(["formButton"]) == []


def test_templated_editable_ids_match_numbered_ids():
    pattern = pc.editable_pattern("${index}-01-image")
    assert pattern.match("1-01-image")
    assert pattern.match("12-01-image")
    assert not pattern.match("x-01-image")
    assert not pattern.match("1-01-image-2")


def test_find_editable_resolves_exact_and_templated_ids():
    editables = {"title": "rich-text", "${index}-02-title": "text"}
    assert pc.find_editable(editables, "title") == "rich-text"
    assert pc.find_editable(editables, "3-02-title") == "text"
    assert pc.find_editable(editables, "subtitle") is None


def test_parse_fragment_html_finds_editables_backgrounds_and_drop_zones():
    html = """
    <div data-lfr-background-image-id="bg"></div>
    <h1 data-lfr-editable-id="title" data-lfr-editable-type="text">Title</h1>
    <a data-lfr-editable-id="no-type">ignored</a>
    <lfr-editable id="image" type="image"><img></lfr-editable>
    <lfr-drop-zone data-lfr-drop-zone-id="main"></lfr-drop-zone>
    """
    assert pc.parse_fragment_html(html) == ({"title": "text", "image": "image"}, ["bg"], ["main"])


def test_configuration_fields_and_options():
    assert pc.configuration_fields(CONFIGURATION) == {"headingLevel": "select", "textColor": "colorPalette"}
    assert pc.configuration_options(CONFIGURATION) == {"headingLevel": ["h1"]}
    for empty in (None, "", "  "):
        assert pc.configuration_fields(empty) == {}
        assert pc.configuration_options(empty) == {}


def test_the_catalog_data_loads():
    fragments, widgets = pc.load_fragments(), pc.load_widgets()
    assert "BASIC_COMPONENT-heading" in fragments
    assert all("editables" in f and "dropZones" in f for f in fragments.values())
    assert all("label" in w for w in widgets.values())


def test_the_committed_catalog_is_up_to_date():
    assert pc.MARKDOWN_PATH.read_text(encoding="utf-8") == pc.render_markdown()
