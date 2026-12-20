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
