"""Whether Liferay offers the earlier CMS API of the 2026.Q1 LTS, and how Spaces are written there (#524).

The 2026.Q1 LTS has the CMS with Spaces only behind release flags (lib/lda/requirements.py), and with an earlier
Asset Library API: its AssetLibrary schema has no friendlyURL, a Space can be created only without settings, and
every update through the API fails (PUT without settings: HTTP 500, any settings or a PATCH: HTTP 404; checked on
2026.Q1.15). The scripts there create the Space through the API and set its names, languages and friendly URL
through JSON-WS, the only route that works. Like lda.design_libraries, the scripts decide by what the instance
offers, never by its release name, so a later release with the current API uses it.
"""

import json

from lda.languages import language_id

ASSET_LIBRARY_API = "/o/headless-asset-library/v1.0/openapi.json"
# What the scripts print where they take the earlier route
EARLIER_NOTE = "this Liferay has the earlier CMS API of the 2026.Q1 LTS"


def earlier_api(get):
    """True when the Asset Library API is the earlier one: its AssetLibrary schema has no friendlyURL.

    `get(path)` returns (status, data). An unreadable API counts as the current one, so the scripts keep their usual
    path and report the real error there."""
    status, data = get(ASSET_LIBRARY_API)
    if status != 200 or not isinstance(data, dict):
        return False
    try:
        properties = data["components"]["schemas"]["AssetLibrary"]["properties"]
    except (KeyError, TypeError):
        return False
    return isinstance(properties, dict) and "type" in properties and "friendlyURL" not in properties


def space_create_body(body):
    """The body that creates a Space on the earlier API: settings and friendlyURL make it fail (HTTP 404, 400)."""
    return {k: v for k, v in body.items() if k not in ("settings", "friendlyURL")}


def depot_update_params(space_id, body):
    """The JSON-WS depot.depotentry/update-depot-entry parameters that give a Space the names, descriptions and
    languages of its API body. The type settings replace the Space's own, so they carry all three language keys."""
    settings = body.get("settings") or {}
    languages = settings.get("availableLanguageIds") or []
    type_settings = {
        "inheritLocales": "false" if settings.get("useCustomLanguages", True) else "true",
        "languageId": settings.get("defaultLanguageId") or (languages[0] if languages else "en_US"),
        "locales": ",".join(languages),
    }
    return {
        "depotEntryId": space_id,
        "nameMap": json.dumps(to_locale_map(body.get("name_i18n"))),
        "descriptionMap": json.dumps(to_locale_map(body.get("description_i18n"))),
        "depotAppCustomizationMap": json.dumps({}),
        "typeSettingsUnicodeProperties": json.dumps(type_settings),
    }


def to_locale_map(texts):
    """{"en-US": "..."} as JSON-WS wants it: {"en_US": "..."}."""
    return {language_id(key): value for key, value in (texts or {}).items() if value not in (None, "")}
