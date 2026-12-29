"""Unit tests for Style Books on a Liferay without design libraries (#511): the 2026.Q1 LTS has no DesignLibrary type
and its Style Book REST endpoints are unimplemented, and a Global Style Book renders the theme defaults, so the
Style Book goes into each site the site files connect its design library to, written over JSON-WS.

Also the read-only --verify mode (#183), with a fake that fails the test on any write.

The fakes answer like 2026.Q1.15 (no design libraries) or like 2026.Q4 (design libraries).
"""

import importlib.util
import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))

from lda import design_libraries, inspection  # noqa: E402


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


style_api = module("deploy_style_book", "skills/style-book-creation/scripts/deploy_style_book.py")
page_api = module("page_assembly_api", "skills/page-creation/scripts/page_assembly_api.py")

THEME = "classic_WAR_classictheme"
LTS_TYPES = ["AssetLibrary", "Project", "Space"]
Q4_TYPES = ["AssetLibrary", "DesignLibrary", "Project", "Space"]
SITE_IDS = {"ACME_SITE": 101, "ACME_PARTNERS": 102}


def openapi(types):
    return {"components": {"schemas": {"AssetLibrary": {"properties": {"type": {"enum": types}}}}}}


def site_file(root, name, data):
    path = root / "liferay" / "sites" / name / "site.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    """A workspace whose site file connects ACME_DESIGN to two sites."""
    site_file(
        tmp_path,
        "acme",
        {
            "site": {"erc": "ACME_SITE"},
            "designLibraries": [
                {"erc": "ACME_DESIGN", "connectedSites": [{"site": "ACME_SITE"}, {"site": "ACME_PARTNERS"}]}
            ],
        },
    )
    monkeypatch.chdir(tmp_path)
    return tmp_path


# lda.design_libraries.library_sites


def test_library_sites_reads_connected_sites(workspace):
    assert design_libraries.library_sites("ACME_DESIGN") == ["ACME_SITE", "ACME_PARTNERS"]
    assert design_libraries.library_sites("OTHER_DESIGN") == []


def test_library_sites_defaults_to_the_files_own_site(tmp_path):
    site_file(tmp_path, "acme", {"site": {"erc": "ACME_SITE"}, "designLibraries": [{"erc": "ACME_DESIGN"}]})
    (tmp_path / "liferay" / "sites" / "broken.json").write_text("{", encoding="utf-8")
    (tmp_path / "liferay" / "sites" / "menu.json").write_text('{"menu": {}}', encoding="utf-8")
    assert design_libraries.library_sites("ACME_DESIGN", tmp_path / "liferay" / "sites") == ["ACME_SITE"]


def test_library_sites_without_site_files(tmp_path):
    assert design_libraries.library_sites("ACME_DESIGN", tmp_path / "missing") == []


# style-book-creation


class FakeStyleLiferay:
    """The REST reads and style book services deploy_style_book.py uses."""

    def __init__(self, types):
        self.types = types
        self.entries = {}  # (group id, ERC) -> entry
        self.calls, self.requests = [], []

    def get(self, path):
        if path == design_libraries.ASSET_LIBRARY_API:
            return 200, openapi(self.types)
        site = path.rsplit("/", 1)[-1]
        if "/headless-admin-site/v1.0/sites/" in path and site in SITE_IDS:
            return 200, {"id": SITE_IDS[site]}
        if "/asset-libraries/ACME_DESIGN/connected-sites" in path:
            return 200, {"items": [{"externalReferenceCode": "ACME_SITE"}]}
        if path.endswith("/asset-libraries/ACME_DESIGN"):
            return 200, {"type": "DesignLibrary"}
        if "/design-libraries/ACME_DESIGN/style-books/" in path:
            return 200, self.rest_book
        return 404, None

    def request(self, method, path, body):
        self.requests.append((method, path))
        self.rest_book = dict(body, frontendTokensValues=body["frontendTokensValues"], id=7)
        return 200, self.rest_book

    def jsonws(self, method, **params):
        self.calls.append(method)
        if method.endswith("fetch-style-book-entry-by-external-reference-code"):
            return 200, self.entries.get((params["groupId"], params["externalReferenceCode"]))
        if method.endswith("add-style-book-entry"):
            entry = {
                "styleBookEntryId": len(self.entries) + 1,
                "externalReferenceCode": params["externalReferenceCode"],
                "styleBookEntryKey": params["styleBookEntryKey"],
                "name": params["name"],
                "themeId": params["themeId"],
                "frontendTokensValues": params["frontendTokensValues"],
            }
            self.entries[(params["groupId"], params["externalReferenceCode"])] = entry
            return 200, entry
        if method.endswith("update-style-book-entry"):
            entry = next(e for e in self.entries.values() if e["styleBookEntryId"] == params["styleBookEntryId"])
            entry.update(name=params["name"], frontendTokensValues=params["frontendTokensValues"])
            return 200, entry
        raise AssertionError(method)


def book(color="#123456"):
    return {
        "key": "acme-style",
        "name": "Acme Brand",
        "themeId": THEME,
        "library": "ACME_DESIGN",
        "tokens": {"brandColor1": {"cssVariableMapping": "brand-color-1", "value": color}},
    }


def test_style_book_goes_into_each_connected_site_without_design_libraries(workspace, capsys):
    liferay = FakeStyleLiferay(LTS_TYPES)
    first = book()
    warnings, problems = style_api.deploy(liferay, first)
    assert (warnings, problems) == ([], [])
    assert sorted(group for group, _ in liferay.entries) == [101, 102]
    stored = liferay.entries[(101, "acme-style")]
    # Stored as the Style Book editor saves it: keyed by theme and token
    assert json.loads(stored["frontendTokensValues"]) == {
        f"{THEME}:brandColor1": {"cssVariableMapping": "brand-color-1", "value": "#123456"}
    }
    assert first["target"] == "site(s) ACME_SITE, ACME_PARTNERS"
    assert liferay.requests == []  # no Style Book REST call
    assert "no design libraries" in capsys.readouterr().out


def test_a_second_run_updates_the_style_book_in_place(workspace):
    liferay = FakeStyleLiferay(LTS_TYPES)
    style_api.deploy(liferay, book())
    warnings, problems = style_api.deploy(liferay, book("#abcdef"))
    assert problems == []
    assert len(liferay.entries) == 2
    assert "#abcdef" in liferay.entries[(102, "acme-style")]["frontendTokensValues"]
    assert liferay.calls.count("stylebook.stylebookentry/update-style-book-entry") == 2


def test_no_site_file_connects_the_library(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as stop:
        style_api.deploy(FakeStyleLiferay(LTS_TYPES), book())
    assert "no site file" in str(stop.value)


def test_style_book_goes_into_the_design_library_where_it_exists(workspace):
    liferay = FakeStyleLiferay(Q4_TYPES)
    first = book()
    warnings, problems = style_api.deploy(liferay, first)
    assert problems == []
    assert liferay.requests == [("PUT", f"{style_api.STYLE_BOOKS.format(library='ACME_DESIGN')}/acme-style")]
    assert liferay.calls == []
    assert first["target"] == "design library 'ACME_DESIGN'"


# style-book-creation: read-only --verify (#183)


class ReadOnlyStyleLiferay:
    """Answers the reads deploy_style_book.py makes and fails the test on any write: a REST call other than GET, or a
    JSON-WS service other than the fetch by ERC."""

    def __init__(self, types, rest_book=None, entries=None):
        self.types, self.rest_book, self.entries = types, rest_book, entries or {}
        self.reads = []

    def get(self, path):
        self.reads.append(path)
        if path == design_libraries.ASSET_LIBRARY_API:
            return 200, openapi(self.types)
        site = path.rsplit("/", 1)[-1]
        if "/headless-admin-site/v1.0/sites/" in path and site in SITE_IDS:
            return 200, {"id": SITE_IDS[site]}
        if "/asset-libraries/ACME_DESIGN/connected-sites" in path:
            return 200, {"items": [{"externalReferenceCode": "ACME_SITE"}]}
        if path.endswith("/asset-libraries/ACME_DESIGN"):
            return 200, {"type": "DesignLibrary"}
        if "/design-libraries/ACME_DESIGN/style-books/acme-style" in path and self.rest_book:
            return 200, self.rest_book
        return 404, {}

    def request(self, method, path, body=None, **extra):
        if method != "GET":
            raise AssertionError(f"--verify wrote to Liferay: {method} {path}")
        return self.get(path)

    def jsonws(self, method, **params):
        if not method.endswith("fetch-style-book-entry-by-external-reference-code"):
            raise AssertionError(f"--verify wrote to Liferay: {method}")
        return 200, self.entries.get((params["groupId"], params["externalReferenceCode"]))


def stored_rest_book(color="#123456", name="Acme Brand"):
    """The Style Book as the REST API answers it, with the fields Liferay fills in itself."""
    tokens = {"brandColor1": {"cssVariableMapping": "brand-color-1", "value": color, "tokenDefinitionId": "x"}}
    return {
        "id": 7,
        "externalReferenceCode": "acme-style",
        "key": "acme-style",
        "name": name,
        "themeId": THEME,
        "dateModified": "2026-12-29T10:00:00Z",
        "frontendTokensValues": json.dumps(tokens),
    }


def stored_site_entry(color="#123456"):
    tokens = {f"{THEME}:brandColor1": {"cssVariableMapping": "brand-color-1", "value": color}}
    return {
        "styleBookEntryId": 11,
        "styleBookEntryKey": "acme-style",
        "name": "Acme Brand",
        "themeId": THEME,
        "previewFileEntryId": 0,
        "frontendTokensValues": json.dumps(tokens),
    }


def test_verify_an_unchanged_style_book_writes_nothing(workspace):
    liferay = ReadOnlyStyleLiferay(Q4_TYPES, rest_book=stored_rest_book())
    assert style_api.verify(liferay, book()) == ([], [])


def test_verify_names_each_changed_field_with_found_and_expected(workspace):
    stored = stored_rest_book(color="#ff0000", name="Renamed")
    tokens = json.loads(stored["frontendTokensValues"])
    tokens["spacer3"] = {"cssVariableMapping": "spacer-3", "value": "2rem"}
    stored["frontendTokensValues"] = json.dumps(tokens)
    warnings, problems = style_api.verify(ReadOnlyStyleLiferay(Q4_TYPES, rest_book=stored), book())
    assert problems == [
        "Style Book 'acme-style': name is 'Renamed', expected 'Acme Brand'",
        "Style Book 'acme-style': token 'brandColor1' is '#ff0000', expected '#123456'",
        "Style Book 'acme-style': token 'spacer3' is '2rem', expected not set (the file keeps the Classic default)",
    ]


def test_verify_reports_a_token_liferay_lost(workspace):
    stored = stored_rest_book()
    stored["frontendTokensValues"] = "{}"
    _, problems = style_api.verify(ReadOnlyStyleLiferay(Q4_TYPES, rest_book=stored), book())
    assert problems == ["Style Book 'acme-style': token 'brandColor1' is not set, expected '#123456'"]


def test_verify_reports_a_missing_style_book(workspace):
    _, problems = style_api.verify(ReadOnlyStyleLiferay(Q4_TYPES), book())
    assert problems == ["Style Book 'acme-style' does not exist in design library 'ACME_DESIGN'"]


def test_verify_reads_each_connected_site_without_design_libraries(workspace):
    liferay = ReadOnlyStyleLiferay(LTS_TYPES, entries={(101, "acme-style"): stored_site_entry("#abcdef")})
    _, problems = style_api.verify(liferay, book())
    assert problems == [
        "Style Book 'acme-style' in site 'ACME_SITE': token 'brandColor1' is '#abcdef', expected '#123456'",
        "Style Book 'acme-style' in site 'ACME_PARTNERS' does not exist",
    ]


def test_deploy_and_verify_share_the_comparison(workspace):
    """A deploy reads back through the same comparison, so it reports what --verify would."""
    liferay = FakeStyleLiferay(Q4_TYPES)
    liferay.request = lambda method, path, body: (200, stored_rest_book(color="#000000"))
    liferay.rest_book = stored_rest_book(color="#000000")
    _, problems = style_api.deploy(liferay, book())
    assert problems == ["Style Book 'acme-style': token 'brandColor1' is '#000000', expected '#123456'"]


def style_folder(root, color="#123456"):
    folder = root / "liferay" / "stylebooks" / "acme-style"
    folder.mkdir(parents=True)
    meta = {"name": "Acme Brand", "themeId": THEME, "designLibrary": "ACME_DESIGN"}
    (folder / "style-book.json").write_text(json.dumps(meta), encoding="utf-8")
    tokens = {"brandColor1": {"cssVariableMapping": "brand-color-1", "value": color}}
    (folder / "frontend-tokens-values.json").write_text(json.dumps(tokens), encoding="utf-8")
    return folder


@pytest.mark.parametrize(("color", "code"), [("#123456", None), ("#654321", 1)])
def test_verify_command_line(workspace, monkeypatch, capsys, color, code):
    folder = style_folder(workspace, color)
    liferay = ReadOnlyStyleLiferay(Q4_TYPES, rest_book=stored_rest_book())
    monkeypatch.setattr(style_api, "Liferay", lambda: liferay)
    monkeypatch.setattr(sys, "argv", ["deploy_style_book.py", str(folder), "--verify"])
    if code is None:
        style_api.main()
        assert "Nothing was changed." in capsys.readouterr().out
        return
    with pytest.raises(SystemExit) as stop:
        style_api.main()
    assert stop.value.code == code
    out = capsys.readouterr().out
    assert "Error: Style Book 'acme-style' differs from the files in 1 point(s):" in out
    assert "  - Style Book 'acme-style': token 'brandColor1' is '#123456', expected '#654321'" in out


def test_verify_and_check_exclude_each_other(workspace, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["deploy_style_book.py", "x", "--verify", "--check"])
    with pytest.raises(SystemExit) as stop:
        style_api.main()
    assert stop.value.code == 2


# page-creation


def page_client(types):
    client = object.__new__(page_api.Liferay)
    client._cache = {}
    client.calls = []

    def request(method, path, body=None):
        if path == design_libraries.ASSET_LIBRARY_API:
            return 200, openapi(types)
        if path.endswith("/sites/ACME_SITE"):
            return 200, {"id": 101}
        raise AssertionError(path)

    def jsonws(path, **form):
        client.calls.append((path, form))
        return [{"styleBookEntryKey": "acme-style", "externalReferenceCode": "acme-style"}]

    client.request, client.jsonws = request, jsonws
    return client


def test_pages_find_the_style_book_in_their_own_site_without_design_libraries():
    client = page_client(LTS_TYPES)
    assert client.style_books("ACME_SITE") == {"acme-style": ("acme-style", "ACME_SITE")}
    path, form = client.calls[0]
    assert path == "/stylebook.stylebookentry/get-style-book-entries"
    assert form["groupId"] == 101 and form["-orderByComparator"] == ""


# inspection


class FakeInspectClient:
    def get(self, path):
        if path == design_libraries.ASSET_LIBRARY_API:
            return 200, openapi(LTS_TYPES)
        site = path.rsplit("/", 1)[-1]
        if site in SITE_IDS:
            return 200, {"id": SITE_IDS[site]}
        raise AssertionError(path)


def test_inspect_reads_the_style_book_in_each_site(workspace):
    def call(method, **params):
        if params["groupId"] == 101:
            tokens = {f"{THEME}:brandColor1": {"cssVariableMapping": "brand-color-1", "value": "#123456"}}
            return {"name": "Acme Brand", "frontendTokensValues": json.dumps(tokens)}
        return None

    lines = inspection.style_book(FakeInspectClient(), "ACME_DESIGN", "acme-style", call, workspace)
    assert lines == [
        "Style Book acme-style in site ACME_SITE (no design libraries on this Liferay): 'Acme Brand', 1 token values",
        "Style Book acme-style in site ACME_PARTNERS: not found",
    ]
