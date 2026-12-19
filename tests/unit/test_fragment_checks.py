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


def test_new_fragment_and_set_from_the_template(tmp_path):
    folder = tmp_path / "liferay" / "fragments" / "acme-components" / "acme-hero"
    assert api.create(folder, "Acme Hero", "ACME_DESIGN") == []
    fragment_set, fragments, problems = api.load(folder)
    assert problems == []
    assert fragment_set["library"] == "ACME_DESIGN" and fragment_set["name"] == "Acme Components"
    assert [f["key"] for f in fragments] == ["acme-hero"]
    assert json.loads((folder / "fragment.json").read_text(encoding="utf-8"))["name"] == "Acme Hero"
    html = (folder / "index.html").read_text(encoding="utf-8")
    assert '<div class="acme-hero">' in html and ">Acme Hero</h2>" in html
    assert ".acme-hero .acme-hero__title" in (folder / "index.css").read_text(encoding="utf-8")
    assert json.loads((folder / "configuration.json").read_text(encoding="utf-8")) == {"fieldSets": []}
    assert "fragment-key" not in html + (folder / "index.css").read_text(encoding="utf-8")


def test_new_fragment_in_an_existing_set_keeps_collection_json(tmp_path):
    first = tmp_path / "acme-components" / "acme-hero"
    assert api.create(first, "Acme Hero", "ACME_DESIGN", "Acme Parts") == []
    before = (first.parent / "collection.json").read_text(encoding="utf-8")
    assert api.create(first.parent / "acme-card", "Acme Card") == []
    assert (first.parent / "collection.json").read_text(encoding="utf-8") == before
    assert json.loads(before)["name"] == "Acme Parts"


@pytest.mark.parametrize(
    ("relative", "name", "library", "expected"),
    [
        ("acme-components/acme-hero", "Acme Hero", None, "is a new fragment set: --library"),
        ("acme-components/Acme_Hero", "Acme Hero", "ACME_DESIGN", "the folder name is the fragment key"),
        ("acme-components/acme-hero", " ", "ACME_DESIGN", "--name is required"),
        ("fragments/acme-hero", "Acme Hero", "ACME_DESIGN", "give the path as liferay/fragments/<set>/<fragment>"),
    ],
)
def test_new_fragment_refusals(tmp_path, relative, name, library, expected):
    problems = api.create(tmp_path / relative, name, library)
    assert any(expected in p for p in problems), problems
    assert not (tmp_path / relative).exists()


def test_new_fragment_refuses_an_existing_folder(tmp_path):
    folder = tmp_path / "acme-components" / "acme-hero"
    assert api.create(folder, "Acme Hero", "ACME_DESIGN") == []
    assert any("already exists" in p for p in api.create(folder, "Acme Hero", "ACME_DESIGN"))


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


# A base64 logo of about 3 KB, as an agent embedded it in an image editable's default (#311)
LOGO = "data:image/png;base64," + "iVBORw0KGgo" * 300
ICON = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'%3E%3Cpath d='M2 8h12'/%3E%3C/svg%3E"


def write_files(tmp_path, html, css="", configuration=None):
    folder = tmp_path / "acme-set" / "acme-card"
    folder.mkdir(parents=True)
    (folder.parent / "collection.json").write_text(
        json.dumps({"name": "Acme", "designLibrary": "ACME_DESIGN"}), encoding="utf-8"
    )
    (folder / "fragment.json").write_text(json.dumps({"name": "Acme Card"}), encoding="utf-8")
    (folder / "index.html").write_text(html, encoding="utf-8")
    if css:
        (folder / "index.css").write_text(css, encoding="utf-8")
    if configuration:
        (folder / "configuration.json").write_text(json.dumps(configuration), encoding="utf-8")
    problems = []
    api.load_fragment(folder, problems)
    return problems


@pytest.mark.parametrize(
    ("html", "css", "configuration", "file_name"),
    [
        (f'<img src="{LOGO}" data-lfr-editable-id="logo" data-lfr-editable-type="image">', "", None, "index.html"),
        (f"<img src='{LOGO}'>", "", None, "index.html"),
        ("<div class='x'></div>", f".x {{ background: url({LOGO}) no-repeat; }}", None, "index.css"),
        ("<div class='x'></div>", f'.x {{ background-image: url("{LOGO}"); }}', None, "index.css"),
        (
            "<div>${configuration.logo}</div>",
            "",
            {"fieldSets": [{"fields": [{"name": "logo", "type": "text", "defaultValue": LOGO}]}]},
            "configuration.json",
        ),
    ],
)
def test_embedded_image_refused(tmp_path, html, css, configuration, file_name):
    problems = write_files(tmp_path, html, css, configuration)
    assert len(problems) == 1
    assert problems[0].startswith(
        f"{(tmp_path / 'acme-set' / 'acme-card').as_posix()}: [create-fragment.images-set-by-page] {file_name} embeds 1 image"
    )
    assert "FRAGMENT_RECIPES.md" in problems[0]


@pytest.mark.parametrize(
    ("html", "css"),
    [
        # Inline icons and the guides' placeholders, SVG data URIs that quote with the other quote
        (f'<a href="#" data-lfr-editable-id="cta" data-lfr-editable-type="link">Go</a><img src="{ICON}" alt="">', ""),
        ('<img src="data:image/svg+xml,%3Csvg xmlns=\'http://www.w3.org/2000/svg\'/%3E" alt="">', ""),
        ("<a class='x' href='#'>Go</a>", f'.x::after {{ content: ""; background: url("{ICON}"); }}'),
        # Inline <svg> markup is no data URI
        ('<a href="#"><svg viewBox="0 0 16 16"><path d="' + "M2 8h12 " * 200 + '"/></svg></a>', ""),
    ],
)
def test_small_icons_accepted(tmp_path, html, css):
    assert write_files(tmp_path, html, css) == []


@pytest.mark.parametrize(("length", "refused"), [(api.MAX_DATA_IMAGE, False), (api.MAX_DATA_IMAGE + 1, True)])
def test_embedded_image_limit(length, refused):
    uri = "data:image/png;base64,"
    uri += "A" * (length - len(uri))
    assert bool(api.embedded_images(f'<img src="{uri}">')) is refused
