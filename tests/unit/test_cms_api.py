"""The earlier CMS API of the 2026.Q1 LTS (#524): how the scripts detect it and write Spaces there."""

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))

from lda import cms  # noqa: E402


def openapi(properties):
    return {"components": {"schemas": {"AssetLibrary": {"properties": properties}}}}


def getter(status, data):
    return lambda path: (status, data)


def test_lts_schema_without_friendly_url_is_the_earlier_api():
    assert cms.earlier_api(getter(200, openapi({"type": {}, "name": {}, "settings": {}})))


def test_schema_with_friendly_url_is_the_current_api():
    assert not cms.earlier_api(getter(200, openapi({"type": {}, "friendlyURL": {}, "settings": {}})))


def test_unreadable_api_counts_as_the_current_one():
    assert not cms.earlier_api(getter(404, None))
    assert not cms.earlier_api(getter(200, {"components": {}}))


BODY = {
    "externalReferenceCode": "ACME_NEWSROOM",
    "type": "Space",
    "name": "Newsroom",
    "name_i18n": {"en-US": "Newsroom", "de-DE": "Nachrichten"},
    "description_i18n": {"en-US": "News.", "de-DE": ""},
    "friendlyURL": "/acme-newsroom",
    "settings": {"useCustomLanguages": True, "defaultLanguageId": "en_US", "availableLanguageIds": ["en_US", "de_DE"]},
}


def test_create_body_leaves_out_what_the_earlier_api_refuses():
    body = cms.space_create_body(BODY)
    assert "settings" not in body and "friendlyURL" not in body
    assert body["name_i18n"] == BODY["name_i18n"]


def test_depot_update_carries_names_and_all_language_keys():
    params = cms.depot_update_params(37999, BODY)
    assert params["depotEntryId"] == 37999
    assert json.loads(params["nameMap"]) == {"en_US": "Newsroom", "de_DE": "Nachrichten"}
    assert json.loads(params["descriptionMap"]) == {"en_US": "News."}
    assert json.loads(params["typeSettingsUnicodeProperties"]) == {
        "inheritLocales": "false",
        "languageId": "en_US",
        "locales": "en_US,de_DE",
    }


# ---- #503: CMS lists per Space ---------------------------------------------------------------------------------


def test_rest_name_follows_liferays_plural():
    assert cms.rest_name("ACME_NEWS_ARTICLE") == "acmenewsarticles"
    assert cms.rest_name("DS507_NEWS") == "ds507newses"
    assert cms.rest_name("ACME_CATEGORY") == "acmecategories"


def workspace(tmp_path):
    (tmp_path / "liferay" / "content" / "ACME_NEWS").mkdir(parents=True)
    (tmp_path / "liferay" / "content" / "ACME_NEWS" / "content.json").write_text(
        json.dumps({"space": "ACME_NEWSROOM", "structure": {"erc": "ACME_NEWS"}}), encoding="utf-8"
    )
    (tmp_path / "liferay" / "sites").mkdir(parents=True)
    (tmp_path / "liferay" / "sites" / "acme.json").write_text(
        json.dumps({"site": {"erc": "ACME_SITE"}, "spaces": [{"erc": "ACME_NEWSROOM"}]}), encoding="utf-8"
    )
    return cms.workspace_cms_names(tmp_path), cms.workspace_site_ercs(tmp_path)


def test_cms_list_with_a_site_scope_warns(tmp_path):
    names, sites = workspace(tmp_path)
    sources = {
        "src/a.js": "fetch(`/o/c/acmenewses/scopes/ACME_SITE/approved`)",
        "src/b.js": "fetch(`/o/c/acmenewses/scopes/${Liferay.ThemeDisplay.getScopeGroupId()}/approved`)",
        "hero/index.html": '[#assign news = restClient.get("/c/acmenewses/scopes/${scopeGroupId}/approved")]',
    }
    warnings = cms.site_scope_warnings(sources, names, sites)
    assert len(warnings) == 3
    assert all("[api-usage.cms-lists-per-space]" in w for w in warnings)


def test_cms_list_per_space_and_site_objects_pass(tmp_path):
    names, sites = workspace(tmp_path)
    sources = {
        "src/a.js": "fetch(`/o/c/acmenewses/scopes/ACME_NEWSROOM/approved`)\nfetch(`/o/c/acmenewses/scopes/${spaceErc}/approved`)",
        # a site-scoped object is listed per site
        "src/b.js": "fetch(`/o/c/acmeorders/scopes/${Liferay.ThemeDisplay.getScopeGroupId()}`)",
    }
    assert cms.site_scope_warnings(sources, names, sites) == []


def test_guessed_rest_name_with_a_space_scope_warns(tmp_path):
    names, _ = workspace(tmp_path)
    spaces = cms.workspace_space_ercs(tmp_path)
    assert spaces == {"ACME_NEWSROOM"}
    sources = {"src/App.jsx": "x\nfetch(`/o/c/news/scopes/ACME_NEWSROOM/approved?pageSize=6`)"}
    [warning] = cms.rest_name_warnings(sources, names, spaces)
    assert warning.startswith("src/App.jsx:2: [api-usage.cms-rest-name] '/c/news'")
    assert "/c/acmenewses" in warning
    held = {"src/App.jsx": "const SPACE_ERC = 'ACME_NEWSROOM';\nfetch(`/o/c/news/scopes/${SPACE_ERC}/approved`)"}
    assert len(cms.rest_name_warnings(held, names, spaces)) == 1
    right = {"src/App.jsx": "fetch(`/o/c/acmenewses/scopes/ACME_NEWSROOM/approved`)"}
    assert cms.rest_name_warnings(right, names, spaces) == []
    # an object or a scope that is no Space of the workspace is not checked
    other = {"src/App.jsx": "fetch(`/o/c/acmeorders/scopes/ACME_SITE`)"}
    assert cms.rest_name_warnings(other, names, spaces) == []


def test_cms_app_without_pages_is_reported():
    answers = {
        cms.CMS_SITE: (200, {"id": 37369}),
        "/o/headless-delivery/v1.0/sites/37369/site-pages?pageSize=1": (200, {"totalCount": 0, "items": []}),
    }
    assert cms.cms_app_missing(lambda path: answers[path])
    answers["/o/headless-delivery/v1.0/sites/37369/site-pages?pageSize=1"] = (200, {"totalCount": 14})
    assert not cms.cms_app_missing(lambda path: answers[path])
    assert not cms.cms_app_missing(lambda path: (404, None))
