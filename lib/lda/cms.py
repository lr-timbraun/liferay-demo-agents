"""Whether Liferay offers the earlier CMS API of the 2026.Q1 LTS, and how Spaces are written there (#524).

The 2026.Q1 LTS has the CMS with Spaces only behind release flags (lib/lda/requirements.py), and with an earlier
Asset Library API: its AssetLibrary schema has no friendlyURL, a Space can be created only without settings, and
every update through the API fails (PUT without settings: HTTP 500, any settings or a PATCH: HTTP 404; checked on
2026.Q1.15). The scripts there create the Space through the API and set its names, languages and friendly URL
through JSON-WS, the only route that works. Like lda.design_libraries, the scripts decide by what the instance
offers, never by its release name, so a later release with the current API uses it.
"""

import json
import re
from pathlib import Path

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


# ---- Lists of CMS content: per Space, never per site (#503) ------------------------------------------------------

CMS_LIST_RULE = "[api-usage.cms-lists-per-space]"
REST_NAME_RULE = "[api-usage.cms-rest-name]"
GUIDE = 'api-usage API_USAGE_GUIDE.md, "CMS Items in Widgets"'
# /c/<plural>/scopes/<scope>, with or without /o in front; the scope runs up to the next / ? quote or backtick
_SCOPED_CALL = re.compile(r"/c/([a-z0-9]+)/scopes/([^/?'\"`\s]+)")
# Scopes that are the page's site: its group id in JavaScript or FreeMarker
_SITE_SCOPE = re.compile(r"scopeGroupId|ScopeGroupId|siteGroupId|SiteGroupId", re.IGNORECASE)


def rest_name(erc):
    """The REST collection name Liferay gives a structure LDA creates: ACME_NEWS_ARTICLE -> acmenewsarticles
    (/o/c/acmenewsarticles). deploy_content names a structure AcmeNewsArticle; Liferay lower-cases it and makes it
    plural (news -> newses, category -> categories)."""
    name = "".join(part.capitalize() for part in erc.split("_")).lower()
    if name.endswith("s"):
        return name + "es"
    if name.endswith("y"):
        return name[:-1] + "ies"
    return name + "s"


def workspace_cms_names(root="."):
    """The REST collection names of the workspace's CMS structures (liferay/content/*/content.json)."""
    names = set()
    for path in sorted(Path(root, "liferay", "content").glob("*/content.json")):
        try:
            erc = json.loads(path.read_text(encoding="utf-8"))["structure"]["erc"]
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if isinstance(erc, str) and erc:
            names.add(rest_name(erc))
    return names


def workspace_site_ercs(root="."):
    """The ERCs of the workspace's sites (liferay/sites/**/*.json)."""
    ercs = set()
    folder = Path(root, "liferay", "sites")
    for path in sorted(folder.rglob("*.json")) if folder.is_dir() else []:
        try:
            site = json.loads(path.read_text(encoding="utf-8")).get("site")
        except (OSError, ValueError, AttributeError):
            continue
        if isinstance(site, dict) and isinstance(site.get("erc"), str):
            ercs.add(site["erc"])
    return ercs


def workspace_space_ercs(root="."):
    """The ERCs of the Spaces the workspace's site files create (liferay/sites/**/*.json, "spaces")."""
    ercs = set()
    folder = Path(root, "liferay", "sites")
    for path in sorted(folder.rglob("*.json")) if folder.is_dir() else []:
        try:
            spaces = json.loads(path.read_text(encoding="utf-8")).get("spaces")
        except (OSError, ValueError, AttributeError):
            continue
        for space in spaces if isinstance(spaces, list) else []:
            if isinstance(space, dict) and isinstance(space.get("erc"), str):
                ercs.add(space["erc"])
    return ercs


def rest_name_warnings(sources, cms_names, space_ercs):
    """Warnings for calls with one of the workspace's Spaces as scope (or a variable, in a file that quotes a Space
    ERC) whose REST name is none of the workspace's CMS structures: a name guessed from the structure's display name
    ('/c/newsarticles' for ACME_NEWS_ARTICLE) answers 404, and the widget shows only its error state.
    sources: {path: text}."""
    warnings = []
    if not cms_names:
        return warnings
    for path, text in sources.items():
        # a Space ERC the code quotes, e.g. const SPACE_ERC = 'ACME_NEWSROOM', for a scope held in a variable
        quoted = any(re.search(rf"['\"`]{re.escape(erc)}['\"`]", text) for erc in space_ercs)
        for match in _SCOPED_CALL.finditer(text):
            plural, scope = match.groups()
            space = scope in space_ercs or (quoted and scope.startswith("${"))
            if space and plural not in cms_names:
                line = text.count("\n", 0, match.start()) + 1
                known = ", ".join(f"/c/{name}" for name in sorted(cms_names))
                warnings.append(
                    f"{path}:{line}: {REST_NAME_RULE} '/c/{plural}' is not the REST name of a CMS structure in the "
                    f"workspace, so the call answers 404. The REST name is the structure's ERC without underscores, in "
                    f"lower case and plural (ACME_NEWS_ARTICLE -> acmenewsarticles); the workspace's structures: "
                    f"{known} ({GUIDE})"
                )
    return warnings


def site_scope_warnings(sources, cms_names, site_ercs):
    """Warnings for calls that list a CMS structure's items with a site as scope. sources: {path: text}. Only what
    is certain is reported: a call to one of the workspace's CMS structures whose scope is a site ERC of the
    workspace or the page's site group id. A Space ERC in a variable passes unchecked."""
    warnings = []
    for path, text in sources.items():
        for match in _SCOPED_CALL.finditer(text):
            plural, scope = match.groups()
            if plural not in cms_names:
                continue
            if scope in site_ercs or _SITE_SCOPE.search(scope):
                line = text.count("\n", 0, match.start()) + 1
                warnings.append(
                    f"{path}:{line}: {CMS_LIST_RULE} lists the CMS structure '/c/{plural}' with a site as scope "
                    f"('{scope}'): guests and most personas then get an empty list while an admin sees every item. "
                    f"List per Space: /o/c/{plural}/scopes/<Space ERC>/approved, one call per Space ({GUIDE})"
                )
    return warnings


# ---- The CMS app on the earlier API ------------------------------------------------------------------------------

CMS_SITE = "/o/headless-admin-user/v1.0/sites/by-friendly-url-path/cms"


def cms_app_missing(get):
    """True when the CMS site exists but has no pages, so the CMS app answers 404. Seen on the 2026.Q1 LTS when its
    CMS flag was turned on after Liferay's first start: Liferay sets the app up at first start, and restarts did not
    (#524). Spaces and content still deploy and pages show them. False when it cannot tell."""
    status, site = get(CMS_SITE)
    if status != 200 or not isinstance(site, dict) or not site.get("id"):
        return False
    status, pages = get(f"/o/headless-delivery/v1.0/sites/{site['id']}/site-pages?pageSize=1")
    return status == 200 and isinstance(pages, dict) and pages.get("totalCount", 1) == 0
