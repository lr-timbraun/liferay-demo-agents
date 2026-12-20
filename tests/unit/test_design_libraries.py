"""Unit tests for Liferay releases without design libraries (#506): the 2026.Q1 LTS has no DesignLibrary asset
library type, so the site script skips the file's design libraries, fragments go into the Global site, pages find
them there and the preflight does not count the missing Fragment Management API.

Each fake answers like 2026.Q1.15 (no design libraries) or like 2026.Q4 (design libraries) does.
"""

import importlib.util
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))

from lda import design_libraries, inspection  # noqa: E402


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


fragments_api = module("deploy_fragments", "skills/create-fragment/scripts/deploy_fragments.py")
site_api = module("deploy_site", "skills/space-site-management/scripts/deploy_site.py")
page_api = module("page_assembly_api", "skills/page-creation/scripts/page_assembly_api.py")

GLOBAL_ID = 20129


def openapi(types):
    return {"components": {"schemas": {"AssetLibrary": {"properties": {"type": {"enum": types}}}}}}


LTS_TYPES = ["AssetLibrary", "Project", "Space"]
Q4_TYPES = ["AssetLibrary", "DesignLibrary", "Project", "Space"]


def getter(answers):
    def get(path):
        return answers.get(path, (404, None))

    return get


# lda.design_libraries


def test_available_reads_the_asset_library_types():
    assert design_libraries.available(getter({design_libraries.ASSET_LIBRARY_API: (200, openapi(Q4_TYPES))}))
    assert not design_libraries.available(getter({design_libraries.ASSET_LIBRARY_API: (200, openapi(LTS_TYPES))}))


def test_an_unreadable_api_keeps_the_design_library_path():
    # The usual path then reports the real error instead of a silent switch to the Global site
    assert design_libraries.available(getter({}))
    assert design_libraries.available(getter({design_libraries.ASSET_LIBRARY_API: (200, {"paths": {}})}))


def test_global_site_by_its_fixed_erc():
    get = getter({design_libraries.GLOBAL_SITE: (200, {"id": GLOBAL_ID, "externalReferenceCode": "L_GLOBAL"})})
    assert design_libraries.global_site(get) == {"id": GLOBAL_ID, "erc": "L_GLOBAL"}
    assert design_libraries.global_site(getter({})) is None


# create-fragment


class FakeFragments:
    """The fragment services and the REST reads deploy_fragments.py makes, on a Liferay with or without design
    libraries."""

    def __init__(self, types):
        self.types = types
        self.collections, self.entries, self.gets = {}, {}, []

    def get(self, path):
        self.gets.append(path)
        if path == design_libraries.ASSET_LIBRARY_API:
            return 200, openapi(self.types)
        if path == design_libraries.GLOBAL_SITE:
            return 200, {"id": GLOBAL_ID, "externalReferenceCode": "L_GLOBAL"}
        if "headless-admin-fragment" in path:
            return 404, "<html>"
        if path.endswith("/connected-sites?pageSize=500"):
            return 200, {"items": [{"id": 1}]}
        if "headless-asset-library" in path:
            return 200, {"type": "DesignLibrary"}
        return 200, {"id": 100}

    def jsonws(self, method, **params):
        if method == "fragment.fragmentcollection/get-fragment-collections":
            return 200, [c for c in self.collections.values() if c["groupId"] == params["groupId"]]
        if method == "fragment.fragmententry/get-fragment-entries":
            return 200, [
                e for e in self.entries.values() if e["fragmentCollectionId"] == params["fragmentCollectionId"]
            ]
        if method == "fragment.fragmentcollection/add-fragment-collection":
            collection = {
                "fragmentCollectionId": 1,
                "fragmentCollectionKey": params["fragmentCollectionKey"],
                "externalReferenceCode": params["externalReferenceCode"],
                "groupId": params["groupId"],
                "name": params["name"],
                "description": params["description"],
            }
            self.collections[params["fragmentCollectionKey"]] = collection
            return 200, collection
        if method == "fragment.fragmententry/add-fragment-entry":
            entry = {k: params[k] for k in ("name", "html", "css", "js", "configuration", "fragmentCollectionId")}
            entry.update(fragmentEntryId=10, fragmentEntryKey=params["fragmentEntryKey"], type=params["type"], status=0)
            self.entries[params["fragmentEntryKey"]] = entry
            return 200, entry
        raise AssertionError(method)


def write_set(tmp_path):
    folder = tmp_path / "acme" / "acme-hero"
    folder.mkdir(parents=True)
    (folder / "fragment.json").write_text(json.dumps({"name": "Acme Hero"}), encoding="utf-8")
    (folder / "index.html").write_text('<div class="acme-hero">Hero</div>', encoding="utf-8")
    (tmp_path / "acme" / "collection.json").write_text(
        json.dumps({"name": "Acme", "designLibrary": "ACME_DESIGN"}), encoding="utf-8"
    )
    fragment_set, fragments, problems = fragments_api.load(tmp_path / "acme")
    assert not problems
    return fragment_set, fragments


def test_fragments_go_into_the_global_site_without_design_libraries(tmp_path, capsys):
    liferay = FakeFragments(LTS_TYPES)
    deployer, problems = fragments_api.deploy(liferay, *write_set(tmp_path), poll=0.02)
    assert problems == []
    assert liferay.collections["acme"]["groupId"] == GLOBAL_ID
    assert deployer.target == "the Global site"
    # The design library and the Fragment Management API are never asked for
    assert not any("asset-libraries/ACME_DESIGN" in p or "headless-admin-fragment" in p for p in liferay.gets)
    assert "no design libraries" in capsys.readouterr().out


def test_fragments_go_into_the_design_library_where_it_exists(tmp_path):
    liferay = FakeFragments(Q4_TYPES)
    deployer, problems = fragments_api.deploy(liferay, *write_set(tmp_path), poll=0.02)
    assert problems == []
    assert liferay.collections["acme"]["groupId"] == 100
    assert deployer.target == "design library 'ACME_DESIGN'"
    assert any("headless-admin-fragment" in p for p in liferay.gets)


# space-site-management


class FakeSiteLiferay:
    def __init__(self, types):
        self.types = types

    def get(self, path):
        assert path == design_libraries.ASSET_LIBRARY_API, path
        return 200, openapi(self.types)


SPACES = [
    {"erc": "ACME_NEWS", "type": "Space"},
    {"erc": "ACME_DESIGN", "type": "DesignLibrary"},
]


def test_site_file_design_libraries_are_skipped_without_design_libraries(capsys):
    assert site_api.without_libraries(FakeSiteLiferay(LTS_TYPES), SPACES) == [SPACES[0]]
    assert "skipped design library ACME_DESIGN" in capsys.readouterr().out


def test_site_file_design_libraries_are_kept_where_they_exist():
    assert site_api.without_libraries(FakeSiteLiferay(Q4_TYPES), SPACES) == SPACES


def test_a_site_file_without_design_libraries_does_not_ask_liferay():
    class NoCalls:
        def get(self, path):
            raise AssertionError(path)

    assert site_api.without_libraries(NoCalls(), SPACES[:1]) == SPACES[:1]


# page-creation


def page_client(types):
    """A page-creation client whose requests are answered like Liferay without (or with) design libraries."""
    client = object.__new__(page_api.Liferay)
    client._cache = {}

    def request(method, path, body=None):
        assert method == "GET", path
        if path == design_libraries.ASSET_LIBRARY_API:
            return 200, openapi(types)
        if path == design_libraries.GLOBAL_SITE:
            return 200, {"id": GLOBAL_ID, "externalReferenceCode": "L_GLOBAL"}
        if path.startswith(page_api.SPACES + "?"):
            return 200, {"items": [{"type": "DesignLibrary", "externalReferenceCode": "ACME_DESIGN"}]}
        if path.endswith("/connected-sites?pageSize=500"):
            return 200, {"items": [{"externalReferenceCode": "ACME_SITE"}]}
        if path.endswith("/sites/ACME_DESIGN"):
            return 200, {"id": 100}
        raise AssertionError(path)

    client.request = request
    return client


def test_pages_find_fragments_in_the_global_site_without_design_libraries():
    assert page_client(LTS_TYPES).design_libraries("ACME_SITE") == [(GLOBAL_ID, "L_GLOBAL")]


def test_pages_find_fragments_in_connected_design_libraries_where_they_exist():
    assert page_client(Q4_TYPES).design_libraries("ACME_SITE") == [(100, "ACME_DESIGN")]


# inspection


class FakeInspectClient:
    def get(self, path):
        if path == design_libraries.ASSET_LIBRARY_API:
            return 200, openapi(LTS_TYPES)
        if path == design_libraries.GLOBAL_SITE:
            return 200, {"id": GLOBAL_ID, "externalReferenceCode": "L_GLOBAL"}
        raise AssertionError(path)


def call(method, **params):
    if method == "fragment.fragmentcollection/get-fragment-collections":
        assert params == {"groupId": GLOBAL_ID}
        return [{"fragmentCollectionKey": "acme", "name": "Acme", "fragmentCollectionId": 1}]
    return [{"fragmentEntryKey": "acme-hero"}, {"fragmentEntryKey": "acme-footer"}]


def test_inspect_library_lists_the_global_site_without_design_libraries():
    lines = inspection.library(FakeInspectClient(), "ACME_DESIGN", call)
    assert "has no design libraries" in lines[0] and "Global site" in lines[0]
    assert lines[1] == "  fragment set acme 'Acme': acme-hero, acme-footer"
    assert inspection.fragment(FakeInspectClient(), "ACME_DESIGN", "acme-hero", call)[0].startswith(
        "fragment acme-hero: deployed in the Global site"
    )
    assert inspection.fragment(FakeInspectClient(), "ACME_DESIGN", "acme-nav", call)[0] == (
        "fragment acme-nav: not found in the Global site"
    )
