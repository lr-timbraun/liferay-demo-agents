"""Unit tests for navigationMenuSelector configuration fields of custom fragments in page_assembly_api.py (#10)."""

import importlib.util
import json
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "page_assembly_api", ROOT / "skills/page-creation/scripts/page_assembly_api.py"
)
api = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(api)

CONFIGURATION = {
    "fieldSets": [{"fields": [{"name": "navigationMenu", "label": "Menu", "type": "navigationMenuSelector"}]}]
}


@pytest.fixture(autouse=True)
def workspace(tmp_path, monkeypatch):
    folder = tmp_path / "liferay" / "fragments" / "acme-components" / "acme-header"
    folder.mkdir(parents=True)
    (folder / "fragment.json").write_text(json.dumps({"name": "Acme Header"}), encoding="utf-8")
    (folder / "configuration.json").write_text(json.dumps(CONFIGURATION), encoding="utf-8")
    (folder / "index.html").write_text('<header class="acme-header"></header>', encoding="utf-8")
    monkeypatch.chdir(tmp_path)


def assemble(value):
    layout = {
        "type": "MasterPage",
        "site": "L_GUEST",
        "page": "acme-master",
        "name": "Acme Master",
        "elements": [
            {"id": "header", "fragment": "acme-header", "config": {"navigationMenu": value}},
            {"id": "content", "type": "DropZone"},
        ],
    }
    assembler = api.Assembler(layout, None)
    return assembler, json.dumps(assembler.build() or {})


def test_menu_by_erc_is_sent_as_navigation_menu_value():
    assembler, body = assemble({"menu": "ACME_MAIN_NAVIGATION"})
    assert assembler.errors == []
    expected = {
        "type": "NavigationMenu",
        "value": {
            "navigationMenuType": "SiteMenu",
            "navigationMenuItemExternalReference": {"externalReferenceCode": "ACME_MAIN_NAVIGATION"},
        },
    }
    assert json.dumps({"navigationMenu": expected}).strip("{}") in body


@pytest.mark.parametrize("value", ["ACME_MAIN_NAVIGATION", {"menu": ""}, {"menu": "X", "depth": 1}, {"erc": "X"}])
def test_other_values_are_refused(value):
    assembler, _ = assemble(value)
    assert any("navigationMenu" in error and '"menu"' in error for error in assembler.errors), assembler.errors
