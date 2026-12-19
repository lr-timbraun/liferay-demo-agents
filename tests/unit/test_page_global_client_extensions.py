"""Unit tests for attaching global CSS and JS client extensions to the site's master page in page_assembly_api.py (#143)."""

import importlib.util
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "page_assembly_api", ROOT / "skills/page-creation/scripts/page_assembly_api.py"
)
api = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(api)

DESCRIPTORS = {
    "acme-global-css": "acme-global-css:\n    name: ACME Global CSS\n    type: globalCSS\n    url: global.*.css\n",
    "acme-global-js": (
        "acme-global-js:\n    name: ACME Global JS\n    scriptElementAttributes:\n"
        "        data-senna-track: permanent\n    scriptLocation: bottom\n    type: globalJS\n    url: global.*.js\n"
    ),
    "acme-element": "acme-element:\n    htmlElementName: acme-element\n    name: ACME\n    type: customElement\n",
}


@pytest.fixture(autouse=True)
def workspace(tmp_path, monkeypatch):
    for name, text in DESCRIPTORS.items():
        folder = tmp_path / "liferay" / "client-extensions" / name
        folder.mkdir(parents=True)
        (folder / "client-extension.yaml").write_text(text, encoding="utf-8")
    monkeypatch.chdir(tmp_path)


def assemble(**keys):
    layout = {
        "type": "MasterPage",
        "site": "L_GUEST",
        "page": "acme-master",
        "name": "Acme Master",
        "elements": [{"id": "content", "type": "DropZone"}],
        **keys,
    }
    assembler = api.Assembler(layout, None)
    body = assembler.build()
    settings = body["pageSpecifications"][0].get("settings", {}) if body else {}
    return assembler, settings


def test_bindings_are_sent_in_both_specifications():
    assembler, settings = assemble(globalCSS=["acme-global-css"], globalJS=["acme-global-js"])
    assert assembler.errors == []
    assert settings["globalCSSClientExtensions"] == [{"externalReferenceCode": "LXC:acme-global-css"}]
    # the descriptor's scriptLocation is the default; Liferay skips a script binding without one
    assert settings["globalJSClientExtensions"] == [
        {
            "externalReferenceCode": "LXC:acme-global-js",
            "clientExtensionConfig": {"loadType": "default", "scriptLocation": "bottom"},
        }
    ]
    body = api.Assembler(assembler.layout, None).build()
    assert body["pageSpecifications"][1]["settings"] == settings


def test_script_binding_options():
    assembler, settings = assemble(globalJS=[{"id": "acme-global-js", "scriptLocation": "head", "loadType": "defer"}])
    assert assembler.errors == []
    assert settings["globalJSClientExtensions"][0]["clientExtensionConfig"] == {
        "loadType": "defer",
        "scriptLocation": "head",
    }


def test_no_keys_send_no_bindings():
    assembler, settings = assemble()
    assert assembler.errors == []
    assert "globalCSSClientExtensions" not in settings and "globalJSClientExtensions" not in settings


@pytest.mark.parametrize(
    ("keys", "expected"),
    [
        ({"globalCSS": ["acme-global-js"]}, "globalCSS[0]: 'acme-global-js' is not a globalCSS"),
        ({"globalCSS": ["missing"]}, "globalCSS[0]: 'missing' is not a globalCSS"),
        ({"globalCSS": "acme-global-css"}, "globalCSS: must be a list"),
        ({"globalJS": ["acme-element"]}, "globalJS[0]: 'acme-element' is not a globalJS"),
        ({"globalJS": [{"id": "acme-global-js", "scriptLocation": "footer"}]}, "scriptLocation 'footer'"),
        ({"globalJS": [{"id": "acme-global-js", "loadType": "lazy"}]}, "loadType 'lazy'"),
        ({"globalJS": [{"id": "acme-global-js", "location": "head"}]}, "unknown properties ['location']"),
    ],
)
def test_invalid_bindings(keys, expected):
    assembler, _ = assemble(**keys)
    assert any(expected in e for e in assembler.errors), assembler.errors


@pytest.mark.parametrize("page_type", ["ContentPage", "DisplayPageTemplate"])
def test_only_master_pages_take_bindings(page_type):
    layout = {
        "type": page_type,
        "site": "L_GUEST",
        "page": "acme-page",
        "name": "Acme Page",
        "displays": "C_ACME",
        "elements": [],
        "globalCSS": ["acme-global-css"],
        "globalJS": ["acme-global-js"],
    }
    assembler = api.Assembler(layout, None)
    assembler.build()
    for key in ("globalCSS", "globalJS"):
        assert any(e.startswith(f"{key}: ") and "belongs on the site's master page" in e for e in assembler.errors), (
            assembler.errors
        )
    assert assembler.global_bindings == {}


@pytest.mark.parametrize("page_type", ["ContentPage", "DisplayPageTemplate"])
def test_pages_need_a_master_page(page_type):
    layout = {"type": page_type, "site": "L_GUEST", "page": "acme-page", "name": "Acme", "displays": "C_ACME"}
    assembler = api.Assembler({**layout, "elements": []}, None)
    assembler.build()
    assert any(e.startswith("masterPage: ") and "is required" in e for e in assembler.errors), assembler.errors


def test_custom_element_widget_still_resolves():
    assert api.Assembler({}, None).client_extension_type("acme-element") == "customElement"


def test_binding_problems():
    sent = {
        "globalCSSClientExtensions": [{"externalReferenceCode": "acme-global-css"}],
        "globalJSClientExtensions": [
            {
                "externalReferenceCode": "acme-global-js",
                "clientExtensionConfig": {"loadType": "default", "scriptLocation": "bottom"},
            }
        ],
    }
    assert api.binding_problems("spec", sent, sent) == []
    lost = api.binding_problems("spec", sent, {"globalJSClientExtensions": sent["globalJSClientExtensions"]})
    assert lost == ["spec has global CSS [], expected ['acme-global-css']"]
    moved = {
        **sent,
        "globalJSClientExtensions": [
            {"externalReferenceCode": "acme-global-js", "clientExtensionConfig": {"scriptLocation": "head"}}
        ],
    }
    assert "global JS 'acme-global-js' stored" in api.binding_problems("spec", sent, moved)[0]
