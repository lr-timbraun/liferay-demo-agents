"""Unit tests for the fragment checks in deploy_fragments.py that keep Liferay from rejecting or breaking a fragment
(#30): widget aliases, restClient paths, drop zone ids, editable and configuration types, Liferay errors without a
reason."""

import importlib.util
import json
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "deploy_fragments", ROOT / "skills/create-fragment/scripts/deploy_fragments.py"
)
api = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(api)


def problems_for(tmp_path, html, fields=None):
    folder = tmp_path / "acme-set" / "acme-card"
    folder.mkdir(parents=True)
    (folder.parent / "collection.json").write_text(
        json.dumps({"name": "Acme", "designLibrary": "ACME_DESIGN"}), encoding="utf-8"
    )
    (folder / "fragment.json").write_text(json.dumps({"name": "Acme Card"}), encoding="utf-8")
    (folder / "index.html").write_text(html, encoding="utf-8")
    if fields is not None:
        (folder / "configuration.json").write_text(json.dumps({"fieldSets": [{"fields": fields}]}), encoding="utf-8")
    problems = []
    api.load_fragment(folder, problems)
    return problems


@pytest.mark.parametrize(
    "html",
    [
        "<div><lfr-widget-nav></lfr-widget-nav><lfr-widget-search-bar></lfr-widget-search-bar></div>",
        '<div>[@liferay_portlet["runtime"] portletName="com_liferay_login_web_portlet_LoginPortlet" /]</div>',
        '[#assign tickets = restClient.get("/c/tickets?pageSize=5")]<p>${tickets.totalCount}</p>',
        '<div><lfr-drop-zone data-lfr-drop-zone-id="body"></lfr-drop-zone></div>',
        '<h2 data-lfr-editable-id="t" data-lfr-editable-type="text">T</h2>'
        '<div data-lfr-editable-id="r" data-lfr-editable-type="rich-text">R</div>'
        '<a href="#" data-lfr-editable-id="l" data-lfr-editable-type="link">L</a>'
        '<time data-lfr-editable-id="d" data-lfr-editable-type="date-time">D</time>',
    ],
)
def test_accepted(tmp_path, html):
    assert problems_for(tmp_path, html) == []


@pytest.mark.parametrize(
    ("html", "expected"),
    [
        ("<lfr-widget-language></lfr-widget-language>", "uses <lfr-widget-language>, which Liferay does not know"),
        ("<lfr-widget-login></lfr-widget-login>", 'embed other widgets with [@liferay_portlet["runtime"]'),
        ('[#assign t = restClient.get("/o/c/tickets")]', "restClient paths start after /o"),
        ("[#assign t = restClient.get('/o/headless-delivery/v1.0/sites')]", "restClient paths start after /o"),
        ('<lfr-drop-zone id="body"></lfr-drop-zone>', 'needs data-lfr-drop-zone-id="<id>"'),
        ("<lfr-drop-zone></lfr-drop-zone>", 'needs data-lfr-drop-zone-id="<id>"'),
        (
            '<button data-lfr-editable-id="go" data-lfr-editable-type="action">Go</button>',
            "editable type(s) ['action'] cannot be filled by a layout file",
        ),
    ],
)
def test_refused(tmp_path, html, expected):
    problems = problems_for(tmp_path, html)
    assert len(problems) == 1 and expected in problems[0], problems


@pytest.mark.parametrize(
    ("field_type", "expected"),
    [
        ("itemSelector", "which no layout file can set; map the item's fields"),
        ("collectionSelector", "which no layout file can set; place a Collection Display"),
        ("videoSelector", "External Video"),
        ("image", "use one of ['checkbox', 'colorPalette'"),
    ],
)
def test_configuration_types(tmp_path, field_type, expected):
    problems = problems_for(tmp_path, "<p>x</p>", [{"name": "field", "label": "Field", "type": field_type}])
    assert len(problems) == 1 and expected in problems[0], problems


def test_settable_configuration_types(tmp_path):
    fields = [{"name": f"f{i}", "label": t, "type": t} for i, t in enumerate(sorted(api.FIELD_TYPES))]
    assert problems_for(tmp_path, "<p>x</p>", fields) == []


class FakeLiferay:
    def __init__(self, status, data):
        self.status, self.data = status, data

    def jsonws(self, method, **params):
        return self.status, self.data


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (None, "Liferay gave no reason; the Liferay container's log"),
        ({"exception": "There is no widget available for alias language"}, "no widget available for alias language"),
        ({"error": {"message": "Bad", "type": "x"}}, '"message": "Bad"'),
    ],
)
def test_rejection_messages(data, expected):
    deployer = api.Deployer(FakeLiferay(500, data), {}, [])
    with pytest.raises(SystemExit) as raised:
        deployer.call("fragment.fragmententry/add-fragment-entry")
    assert expected in str(raised.value)


def test_template_passes_the_checks():
    fragment_set, fragments, problems = api.load(ROOT / "skills/create-fragment/templates/acme-components")
    assert problems == []
    assert [f["key"] for f in fragments] == ["acme-card"]
    assert fragment_set["library"] == "ACME_DESIGN"


def test_a_named_file_must_exist(tmp_path):
    folder = tmp_path / "acme-set" / "acme-card"
    folder.mkdir(parents=True)
    (folder.parent / "collection.json").write_text(
        json.dumps({"name": "Acme", "designLibrary": "ACME_DESIGN"}), encoding="utf-8"
    )
    meta = {"name": "Acme Card", "htmlPath": "index.html", "jsPath": "index.js"}
    (folder / "fragment.json").write_text(json.dumps(meta), encoding="utf-8")
    (folder / "index.html").write_text("<p>x</p>", encoding="utf-8")
    problems = []
    api.load_fragment(folder, problems)
    assert problems == [f"{folder.as_posix()}: index.js is missing (fragment.json jsPath)"]
