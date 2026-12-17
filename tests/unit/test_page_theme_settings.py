"""Unit tests for switching off the Classic theme's header and footer on master pages in page_assembly_api.py (#237)."""

import importlib.util
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "page_assembly_api", ROOT / "skills/page-creation/scripts/page_assembly_api.py"
)
api = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(api)

HEADER = "lfr-theme:regular:show-header"
FOOTER = "lfr-theme:regular:show-footer"


def master(**keys):
    return {
        "type": "MasterPage",
        "site": "L_GUEST",
        "page": "acme-master",
        "name": "Acme Master",
        "elements": [{"id": "content", "type": "DropZone"}],
        **keys,
    }


def build(layout):
    assembler = api.Assembler(layout, None)
    return assembler, assembler.build()


def test_master_pages_switch_off_the_theme_header_and_footer_by_default():
    assembler, body = build(master())
    assert assembler.errors == []
    for specification in body["pageSpecifications"]:
        assert specification["settings"]["themeSettings"] == {HEADER: "false", FOOTER: "false"}


def test_layout_file_keeps_the_theme_header_or_footer():
    assembler, body = build(master(themeHeader=True))
    assert assembler.errors == []
    assert body["pageSpecifications"][0]["settings"]["themeSettings"] == {HEADER: "true", FOOTER: "false"}
    _, body = build(master(themeFooter=True))
    assert body["pageSpecifications"][1]["settings"]["themeSettings"] == {HEADER: "false", FOOTER: "true"}


def test_theme_keys_must_be_booleans():
    assembler, _ = build(master(themeHeader="no"))
    assert "themeHeader: must be true or false" in assembler.errors


@pytest.mark.parametrize("page_type", ["ContentPage", "DisplayPageTemplate"])
def test_only_master_pages_take_theme_keys(page_type):
    layout = {
        "type": page_type,
        "site": "L_GUEST",
        "page": "acme-page",
        "name": "Acme Page",
        "friendlyUrl": "/acme",
        "masterPage": "acme-master",
        "displays": "C_ACME",
        "elements": [],
        "themeHeader": True,
        "themeFooter": False,
    }
    assembler, body = build(layout)
    for key in ("themeHeader", "themeFooter"):
        assert any(e.startswith(f"{key}: ") and "belongs on the site's master page" in e for e in assembler.errors), (
            assembler.errors
        )
    if body:
        assert "themeSettings" not in body["pageSpecifications"][0].get("settings", {})


def test_theme_problems():
    layout = master()
    assert api.theme_problems("spec", layout, {"themeSettings": {HEADER: "false", FOOTER: "false"}}) == []
    assert api.theme_problems("spec", layout, {}) == [
        "spec has theme settings "
        "{'lfr-theme:regular:show-header': 'none', 'lfr-theme:regular:show-footer': 'none'}, "
        "expected {'lfr-theme:regular:show-header': 'false', 'lfr-theme:regular:show-footer': 'false'}"
    ]
    kept = api.theme_problems("spec", master(themeFooter=True), {"themeSettings": {HEADER: "false", FOOTER: "false"}})
    assert len(kept) == 1
