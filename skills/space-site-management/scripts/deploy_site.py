#!/usr/bin/env python3
"""
Creates or updates one site, its Spaces and its design libraries from a site file, then verifies the result.

  python <skill_dir>/scripts/deploy_site.py liferay/sites/<slug>/site.json           Deploy and verify.
  python <skill_dir>/scripts/deploy_site.py liferay/sites/<slug>/site.json --check   Validate the file offline.
  python <skill_dir>/scripts/deploy_site.py liferay/sites/<slug>/site.json --verify  Compare, write nothing.

Run it from the workspace root. The file format is documented in references/SITE_FILE_REFERENCE.md.
Everything is matched by external reference code, so running the same file again updates in place.

A Liferay without design libraries (the 2026.Q1 LTS) skips the file's design libraries: the fragments go into the
Global site there (create-fragment, #506). The script decides by what the instance offers, not by its release.
The same LTS has the earlier CMS API (lda.cms, #524): Spaces are created through the API and get their names,
languages and friendly URL through JSON-WS there.
"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import cms, design_libraries, instance_locale
from lda import roles as lda_roles
from lda.languages import by_language_id, language_code, language_id
from lda.rest import Liferay, error_text, quote

SITES = "/o/headless-admin-site/v1.0/sites"
SPACES = "/o/headless-asset-library/v1.0/asset-libraries"
PORTAL_INSTANCES = "/o/headless-portal-instances/v1.0/portal-instances"
ERC = re.compile(r"^[A-Z0-9][A-Z0-9_]*$")
LANGUAGE = re.compile(r"^[a-z]{2,3}-[A-Z]{2}$")
FRIENDLY_URL = re.compile(r"^/[a-z0-9][a-z0-9-]*$")
MEMBERSHIP_TYPES = ["open", "private", "restricted"]
HOSTNAME = re.compile(r"^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]*[a-z0-9]$")

# guestView: a Space that is public as a whole, including content that editors create later.
ROLES = "/o/headless-admin-user/v1.0/roles"
OBJECT_DEFINITIONS = "/o/object-admin/v1.0/object-definitions"
DEFAULT_PERMISSIONS = "/o/cms/default-permissions"
GUEST = "L_GUEST"  # ERC of Liferay's Guest role
GROUP_SCOPE = 2
DL_FILE_ENTRY = "com.liferay.document.library.kernel.model.DLFileEntry"
# Images of CMS items and the files of file types are Documents and Media files of the Space: a Guest grant on
# DLFileEntry with the Space's group scope opens all of them, whatever permissions each file got when it was made.
DOCUMENT_ACTIONS = ("VIEW", "DOWNLOAD")
FILE_TYPES = "L_CMS_FILE_TYPES"
# What the CMS's own "Edit Default Permissions" screen of a Space writes when Guest gets View in its three tabs
# (and Download File for files), checked on 2026.Q4.3. Liferay copies these onto every item created in the Space.
GUEST_DEFAULTS = {"OBJECT_ENTRY_FOLDERS": ["VIEW"], "L_CONTENTS": ["VIEW"], "L_FILES": ["VIEW", "DOWNLOAD_FILE"]}
# signedInView: Liferay gives its User role (every signed-in user) these defaults in each new Space, checked on
# 2026.Q4.3, and copies them onto every item created there: without a role or membership, any signed-in user views
# all of a Space's items. signedInView false takes User out of the defaults and off the items already in the Space,
# so only roles (role files, Space scope) and Space membership decide who sees its content; true writes them back.
USER_NAME = "User"
USER_DEFAULTS = {"OBJECT_ENTRY_FOLDERS": ["VIEW", "SUBSCRIBE"], "L_CONTENTS": ["VIEW"], "L_FILES": ["VIEW"]}


class Problems(list):
    def add(self, where, message):
        self.append(f"{where}: {message}")


def text_map(value, languages, default, where, problems, required=True):
    """A text value: a plain string (stored in the default language) or a map per language."""
    if value is None:
        if required:
            problems.add(where, "is required")
        return {}
    if isinstance(value, str):
        return {default: value}
    if not isinstance(value, dict) or not value:
        problems.add(where, "must be a string or a map of translations")
        return {}
    for language in value:
        if language not in languages:
            problems.add(where, f"language '{language}' is not one of the languages {languages}")
    if default not in value:
        problems.add(where, f"needs a value in the default language '{default}'")
    return value


def languages_of(item, where, problems):
    default = item.get("defaultLanguage")
    languages = item.get("languages")
    if not isinstance(default, str) or not LANGUAGE.match(default):
        problems.add(
            where, "[space-site-management.bcp47-languages] 'defaultLanguage' must be a language code such as 'en-US'"
        )
        default = "en-US"
    if (
        not isinstance(languages, list)
        or not languages
        or not all(isinstance(lang, str) and LANGUAGE.match(lang) for lang in languages)
    ):
        problems.add(
            where,
            "[space-site-management.bcp47-languages] 'languages' must be a list of language codes such as ['en-US', 'de-DE']",
        )
        languages = [default]
    if default not in languages:
        problems.add(where, "[space-site-management.explicit-languages] 'languages' must include the default language")
    return default, languages


def check_erc(value, where, problems):
    if not isinstance(value, str) or not ERC.match(value) or value.startswith("L_"):
        problems.add(
            where,
            "[space-site-management.erc-format] must be an ERC of uppercase letters, digits and '_' (the 'L_' prefix is reserved for Liferay)",
        )


def unknown_keys(item, allowed, where, problems):
    for key in item:
        if key not in allowed:
            problems.add(where, f"unknown property '{key}' (allowed: {sorted(allowed)})")


def validate(data):
    """Checks the file and builds the requests. Returns (site body, [space plans], problems).

    The site body carries "virtualHost" only when the file sets it; deploy() takes it out before sending."""
    problems = Problems()
    if not isinstance(data, dict):
        problems.add("file", "must be a JSON object")
        return None, [], problems
    unknown_keys(data, {"site", "spaces", "designLibraries"}, "file", problems)
    site = data.get("site")
    if not isinstance(site, dict):
        problems.add("site", "is required")
        return None, [], problems
    unknown_keys(
        site,
        {"erc", "name", "friendlyUrl", "description", "membershipType", "defaultLanguage", "languages", "virtualHost"},
        "site",
        problems,
    )
    check_erc(site.get("erc"), "site.erc", problems)
    default, languages = languages_of(site, "site", problems)
    names = text_map(site.get("name"), languages, default, "site.name", problems)
    descriptions = text_map(site.get("description"), languages, default, "site.description", problems, required=False)
    if not isinstance(site.get("friendlyUrl"), str) or not FRIENDLY_URL.match(site["friendlyUrl"]):
        problems.add(
            "site.friendlyUrl",
            "[space-site-management.friendly-url-format] must be a path like '/acme' (lowercase letters, digits, '-')",
        )
    membership = site.get("membershipType", "private")
    if membership not in MEMBERSHIP_TYPES:
        problems.add(
            "site.membershipType", f"[space-site-management.membership-type] must be one of {MEMBERSHIP_TYPES}"
        )
    site_body = {
        "externalReferenceCode": site.get("erc"),
        "name": names.get(default),
        "name_i18n": names,
        "description_i18n": descriptions,
        "friendlyUrlPath": site.get("friendlyUrl"),
        "membershipType": membership,
        # Explicit languages: a site that inherits them can report a wrong default language.
        "inheritLocales": False,
        "defaultLanguageId": language_id(default),
        "locales": [language_id(lang) for lang in languages],
    }
    if "virtualHost" in site:
        host = site["virtualHost"]
        if host != "" and (not isinstance(host, str) or not HOSTNAME.match(host)):
            problems.add(
                "site.virtualHost",
                "[space-site-management.virtual-host] must be a lowercase hostname such as 'acme.demo', or \"\" to remove it",
            )
        site_body["virtualHost"] = host

    spaces = []
    seen_urls = {site.get("friendlyUrl")}
    entries = [("Space", i, s) for i, s in enumerate(data.get("spaces", []) or [])]
    # Design libraries hold the fragments and style books the sites use; master pages and display page templates
    # stay in each site (#13)
    entries += [("DesignLibrary", i, s) for i, s in enumerate(data.get("designLibraries", []) or [])]
    for kind, index, space in entries:
        library = kind == "DesignLibrary"
        where = f"{'designLibraries' if library else 'spaces'}[{index}]"
        if not isinstance(space, dict):
            problems.add(where, "must be an object")
            continue
        allowed = {"erc", "create", "name", "description", "connectedSites"}
        if not library:
            allowed |= {"friendlyUrl", "defaultLanguage", "languages", "guestView", "signedInView"}
        unknown_keys(space, allowed, where, problems)
        check_erc(space.get("erc"), f"{where}.erc", problems)
        create = space.get("create", True)
        if not isinstance(create, bool):
            problems.add(f"{where}.create", "must be true or false")
        guest_view = space.get("guestView") if not library else None
        if guest_view is not None:
            if not isinstance(guest_view, bool):
                problems.add(f"{where}.guestView", "must be true or false")
            elif create is False:
                problems.add(
                    f"{where}.guestView",
                    "[space-site-management.guest-view-creator-only] belongs in the site file that creates the Space ('create' is false here)",
                )
        signed_in_view = space.get("signedInView") if not library else None
        if signed_in_view is not None:
            if not isinstance(signed_in_view, bool):
                problems.add(f"{where}.signedInView", "must be true or false")  # builder-only
            elif create is False:
                problems.add(
                    f"{where}.signedInView",
                    "[space-site-management.signed-in-view-creator-only] belongs in the site file that creates the Space ('create' is false here)",
                )
            elif signed_in_view is False and guest_view is True:
                problems.add(
                    f"{where}.signedInView",
                    "[space-site-management.closed-space-not-public] false closes the Space to signed-in users without "
                    "a role, but guestView true makes it public, and Liferay gives signed-in users every Guest "
                    "permission: choose one",
                )
        body = None
        if create and library:
            l_names = text_map(space.get("name"), languages, default, f"{where}.name", problems)
            l_descriptions = text_map(
                space.get("description"), languages, default, f"{where}.description", problems, required=False
            )
            body = {
                "externalReferenceCode": space.get("erc"),
                "type": "DesignLibrary",
                "name": l_names.get(default),
                "name_i18n": l_names,
                "description_i18n": l_descriptions,
                "settings": {},
            }  # without settings, updating an existing library fails in Liferay (NPE, 2026.Q4.1)
        elif create:
            s_default, s_languages = languages_of(space, where, problems)
            s_names = text_map(space.get("name"), s_languages, s_default, f"{where}.name", problems)
            s_descriptions = text_map(
                space.get("description"), s_languages, s_default, f"{where}.description", problems, required=False
            )
            url = space.get("friendlyUrl")
            if not isinstance(url, str) or not FRIENDLY_URL.match(url):
                problems.add(
                    f"{where}.friendlyUrl",
                    "[space-site-management.friendly-url-format] must be a path like '/acme-newsroom' (lowercase letters, digits, '-')",
                )
            elif url in seen_urls:
                problems.add(
                    f"{where}.friendlyUrl", f"[space-site-management.unique-friendly-urls] '{url}' is used twice"
                )
            seen_urls.add(url)
            body = {
                "externalReferenceCode": space.get("erc"),
                "type": "Space",
                "name": s_names.get(s_default),
                "name_i18n": s_names,
                "description_i18n": s_descriptions,
                "friendlyURL": url,
                "settings": {
                    "useCustomLanguages": True,
                    "defaultLanguageId": language_id(s_default),
                    "availableLanguageIds": [language_id(lang) for lang in s_languages],
                },
            }
        connected = []
        for c_index, connection in enumerate(space.get("connectedSites", [{"site": site.get("erc")}])):
            c_where = f"{where}.connectedSites[{c_index}]"
            if not isinstance(connection, dict) or not isinstance(connection.get("site"), str):
                problems.add(c_where, 'must be {"site": "<site ERC>", "searchable": true}')
                continue
            unknown_keys(connection, {"site"} if library else {"site", "searchable"}, c_where, problems)
            connected.append((connection["site"], bool(connection.get("searchable", True))))
        spaces.append(
            {
                "erc": space.get("erc"),
                "create": create,
                "body": body,
                "connected": connected,
                "guestView": guest_view,
                "signedInView": signed_in_view,
                "type": kind,
                "label": "design library" if library else "space",
            }
        )
    return site_body, spaces, problems


def upsert(liferay, collection, erc, body, label):
    status, existing = liferay.get(f"{collection}/{quote(erc)}")
    if status == 200:
        status, data = liferay.request("PUT", f"{collection}/{quote(erc)}", body)
        action = "updated"
    else:
        create_body = body
        if collection == SPACES and body.get("friendlyURL"):
            # Creating a Space whose friendly URL is not the slug of its name fails with HTTP 500 (a stale group
            # update, 2026.Q4.1, feedback U4); creating it without the URL and then setting the URL works.
            create_body = {k: v for k, v in body.items() if k != "friendlyURL"}
        status, data = liferay.request("POST", collection, create_body)
        if status in (200, 201) and create_body is not body:
            status, data = liferay.request("PUT", f"{collection}/{quote(erc)}", body)
        action = "created"
    if status not in (200, 201):
        sys.exit(f"Error: Liferay rejected {label} '{erc}' (HTTP {status}): {error_text(data)}")
    ids = (
        f"id {data.get('id')}" + (f", group {data['siteId']}" if data.get("siteId") else "")
        if isinstance(data, dict)
        else ""
    )
    print(f"{label.capitalize()} '{erc}' ({ids}) {action}.")
    return data


def upsert_space_earlier(liferay, erc, body):
    """Creates or updates a Space on the earlier CMS API of the 2026.Q1 LTS (lda.cms). The API creates it only without
    settings and friendly URL and rejects every update, so JSON-WS sets the names, descriptions and languages
    (depot.depotentry/update-depot-entry) and the friendly URL (group/update-friendly-url): no REST route works there."""
    status, data = liferay.get(f"{SPACES}/{quote(erc)}")
    action = "updated"
    if status != 200:
        status, data = liferay.request("POST", SPACES, cms.space_create_body(body))
        if status not in (200, 201):
            sys.exit(f"Error: Liferay rejected space '{erc}' (HTTP {status}): {error_text(data)}")  # builder-only
        action = "created"
    status, result = liferay.jsonws("depot.depotentry/update-depot-entry", **cms.depot_update_params(data["id"], body))
    if status != 200 or (isinstance(result, dict) and result.get("exception")):
        sys.exit(  # builder-only
            f"Error: Liferay rejected the names and languages of space '{erc}' (HTTP {status}): {error_text(result)}"
        )
    if body.get("friendlyURL"):
        status, result = liferay.jsonws(
            "group/update-friendly-url", groupId=data["siteId"], friendlyURL=body["friendlyURL"]
        )
        if status != 200 or (isinstance(result, dict) and result.get("exception")):
            sys.exit(
                f"Error: [space-site-management.unique-friendly-urls] Liferay rejected friendly URL '{body['friendlyURL']}' "
                f"of space '{erc}' (HTTP {status}): {error_text(result)}; another site or Space may use it"
            )
    print(f"Space '{erc}' (id {data.get('id')}, group {data.get('siteId')}) {action}.")
    return data


def space_friendly_url(liferay, stored, earlier):
    """The friendly URL of a Space read back: the API has it, the earlier one only the Space's group (JSON-WS)."""
    if not earlier:
        return stored.get("friendlyURL")
    status, group = liferay.jsonws("group/get-group", groupId=stored.get("siteId"))
    return group.get("friendlyURL") if status == 200 and isinstance(group, dict) else None


def instance_hosts(liferay):
    """The hostnames the instances themselves hold (the headless portal instances API reports them), or None when
    the API does not answer: JSON-WS company/get-company-by-virtual-host does not find them (verified on 2026.Q4)."""
    status, data = liferay.get(f"{PORTAL_INSTANCES}?pageSize=-1")
    if status != 200 or not isinstance(data, dict):
        return None
    return {item["virtualHost"] for item in data.get("items") or [] if item.get("virtualHost")}


def refuse_instance_host(liferay, host):
    """Stops before anything is written when the site's virtual host is a hostname an instance holds: Liferay
    would create the site and then reject the hostname (HTTP 500 with an empty body)."""
    if host and host in (instance_hosts(liferay) or set()):
        sys.exit(
            f"Error: [space-site-management.virtual-host] '{host}' is the instance's own hostname and cannot also "
            "belong to a site. Leave 'virtualHost' out and open the site at '/' with 'homeUrl' in the instance file "
            "(liferay/instance.json, INSTANCE_FILE_REFERENCE.md). Give a site a virtual host only for a second "
            "hostname that resolves to Liferay."
        )


def host_holder(liferay, host):
    """Who holds a hostname Liferay rejected, as far as Liferay tells: the instance itself, or None. Liferay has no
    remote read of a site's virtual hosts (group/get-group-display-url answers with the request's host), so another
    site that holds it can't be named."""
    return "the instance itself" if host in (instance_hosts(liferay) or set()) else None


def file_languages(site_body, spaces):
    """Every language the site and the Spaces it creates use, as language IDs."""
    found = list(site_body.get("locales") or [])
    for space in spaces:
        settings = (space.get("body") or {}).get("settings") or {} if space.get("create") else {}
        found += settings.get("availableLanguageIds") or []
    return list(dict.fromkeys(language_id(lang) for lang in found))


def refuse_unoffered_languages(state, site_body, spaces):
    """Stops before anything is written when the site or a Space uses a language the instance does not offer: a
    site created before the instance offers a language never shows it (its pages answer 404 in that language), while
    the Site API still lists it; a Space refuses it (LocaleException, HTTP 500). Verified on 2026.Q1.16 LTS."""
    if not state:
        return
    lacking = [language_code(lang) for lang in file_languages(site_body, spaces) if lang not in state[1]]
    if lacking:
        sys.exit(
            f"Error: [space-site-management.instance-languages] the instance does not offer {', '.join(lacking)}; "
            "add them to 'languages' in the instance file (liferay/instance.json, INSTANCE_FILE_REFERENCE.md) and "
            "deploy it before this site."
        )


def with_instance_name(state, body):
    """The site body with a name in the instance's default language too, when the file has none: Liferay derives
    the site key from that name and refuses to create the site without it ("Site key is invalid", HTTP 400, verified
    on 2026.Q1.16 LTS). The extra name is the site's default-language name; it does not become a site language.
    Setting the instance's default language to the demo's (defaultLanguage in the instance file) avoids this."""
    names = dict(body.get("name_i18n") or {})
    if not state or not names:
        return body
    default = state[0]
    if default in by_language_id(names):
        return body
    names[language_code(default)] = body.get("name") or next(iter(names.values()))
    print(
        f"Note: the site has no name in the instance's default language {language_code(default)}; its "
        f"{language_code(body['defaultLanguageId'])} name is sent for it, so Liferay can derive the site key. Set "
        "defaultLanguage in the instance file to the demo's default language to avoid this."
    )
    return {**body, "name_i18n": names}


def set_virtual_host(liferay, site, host):
    """Gives the site's public pages their own hostname ("" removes it). The Site API has no field for it, so this
    uses the JSON-WS method layoutset/update-virtual-hosts, which replaces the site's public hostnames."""
    hostnames = {host: ""} if host else {}
    status, data = liferay.jsonws(
        "layoutset/update-virtual-hosts",
        groupId=site["id"],
        privateLayout="false",
        virtualHostnames=json.dumps(hostnames),
    )
    if status != 200:
        holder = host_holder(liferay, host) if host else None
        sys.exit(
            f"Error: [space-site-management.virtual-host] Liferay rejected virtual host '{host}' (HTTP {status}): {error_text(data)}; "
            + (
                f"{holder} holds it"
                if holder
                else "a hostname can belong to only one site or instance, so another site probably holds it"
            )
        )
    print(
        f"Site '{site['externalReferenceCode']}' "
        + (f"virtual host set to '{host}'." if host else "virtual host removed.")
    )


def merge_role_defaults(defaults, role_name, wanted, on):
    """The Space's default permissions (the parsed JSON of a CMSDefaultPermission) with one role given the actions
    in wanted (section -> actions; on true) or taken out of every section (false). Every other role's entries stay
    exactly as they are; actions of the role that someone added in the CMS stay too. Returns a new dict; the input is
    not changed."""
    merged = {section: dict(roles or {}) for section, roles in (defaults or {}).items()}
    if on:
        for section, actions in wanted.items():
            roles = merged.setdefault(section, {})
            current = list(roles.get(role_name) or [])
            roles[role_name] = current + [a for a in actions if a not in current]
    else:
        for roles in merged.values():
            roles.pop(role_name, None)
    return merged


def role_defaults_match(defaults, role_name, wanted, on):
    """Whether the Space's defaults hold what merge_role_defaults(..., on) writes."""
    if on:
        return all(
            set(actions) <= set(((defaults or {}).get(section) or {}).get(role_name) or [])
            for section, actions in wanted.items()
        )
    return not any(role_name in (roles or {}) for roles in (defaults or {}).values())


def merge_guest_defaults(defaults, role_name, guest_view):
    """The Space's default permissions with the Guest role added as the CMS screen does (guest_view true) or taken
    out (false)."""
    return merge_role_defaults(defaults, role_name, GUEST_DEFAULTS, guest_view)


def space_is_public(defaults, role_name):
    """A Space counts as public exactly when its default permissions give Guest VIEW on contents. Content files read
    the same rule (liferay-content) before they take away their own structure grant, so only this script sets it."""
    return "VIEW" in ((defaults or {}).get("L_CONTENTS") or {}).get(role_name, [])


def guest_defaults_match(defaults, role_name, guest_view):
    """Whether the Space's defaults hold what guest_view asks for."""
    return role_defaults_match(defaults, role_name, GUEST_DEFAULTS, guest_view)


def item_permissions_with_user(permissions, signed_in_view):
    """An item's permissions (its /permissions items: roleName, actionIds) changed for signedInView: true gives the
    User role VIEW, false takes the User role off. Returns the full list to PUT (Liferay replaces the item's
    permissions with it), or None when nothing changes."""
    current = [{"roleName": p["roleName"], "actionIds": list(p.get("actionIds") or [])} for p in permissions or []]
    user = next((p for p in current if p["roleName"] == USER_NAME), None)
    if signed_in_view:
        if user and "VIEW" in user["actionIds"]:
            return None
        if user:
            user["actionIds"].append("VIEW")
        else:
            current.append({"roleName": USER_NAME, "actionIds": ["VIEW"]})
        return current
    if user is None:
        return None
    return [p for p in current if p["roleName"] != USER_NAME]


def user_views(permissions):
    """Whether an item's permissions give the User role VIEW."""
    return any(p.get("roleName") == USER_NAME and "VIEW" in (p.get("actionIds") or []) for p in permissions or [])


def structure_actions(definition):
    """Guest actions on a CMS structure: VIEW, and for a file type with its file field also DOWNLOAD_FILE (without
    it Liferay leaves the file's link empty for guests). Liferay's External Video is a file type without a file and
    has no DOWNLOAD_FILE action."""
    has_file = any(f.get("name") == "file" for f in definition.get("objectFields") or [])
    if definition.get("objectFolderExternalReferenceCode") == FILE_TYPES and has_file:
        return ("VIEW", "DOWNLOAD_FILE")
    return ("VIEW",)


def guest_grants(group_id, definitions, guest_view):
    """The Guest grants (resource name, scope, primary key, action) with the Space's group scope that guest_view
    asks for. True: documents and every CMS structure. False: the document grant and the grants on Liferay's own
    structures (L_CMS_...), which only this script sets, all to be removed; the grants on custom structures belong
    to the content files, which keep or remove them."""
    key = str(group_id)
    grants = {(DL_FILE_ENTRY, GROUP_SCOPE, key, action) for action in DOCUMENT_ACTIONS}
    for definition in definitions:
        if guest_view or str(definition.get("externalReferenceCode", "")).startswith("L_"):
            grants |= {(definition["className"], GROUP_SCOPE, key, a) for a in structure_actions(definition)}
    return grants


def stored_grants(role, group_id):
    """The role's permissions with the Space's group scope."""
    return {
        (p["resourceName"], int(p["scope"]), str(p["primaryKey"]), action)
        for p in role.get("rolePermissions") or []
        if int(p["scope"]) == GROUP_SCOPE and str(p["primaryKey"]) == str(group_id)
        for action in p.get("actionIds") or []
    }


def company_id_of(liferay):
    """The instance's company id, which JSON-WS resource permission calls need."""
    status, company = liferay.jsonws(
        "company/get-company-by-virtual-host", virtualHost=liferay.host.split("://", 1)[1].split("/")[0].split(":")[0]
    )
    if status == 200 and isinstance(company, dict) and company.get("companyId"):
        return company["companyId"]
    status, companies = liferay.jsonws("company/get-companies")
    if status != 200 or not companies:
        sys.exit("Error: cannot determine the instance's company id.")
    return companies[0]["companyId"]


def cms_structures(liferay):
    """Every CMS structure (object definition with scope depot), Liferay's own L_CMS_* ones included."""
    definitions, page = [], 1
    while True:
        status, data = liferay.get(
            f"{OBJECT_DEFINITIONS}?pageSize=200&page={page}"
            "&fields=externalReferenceCode,className,scope,restContextPath,objectFolderExternalReferenceCode,"
            "objectFields.name"
        )
        if status != 200:
            sys.exit(f"Error: cannot list the object definitions (HTTP {status}): {error_text(data)}")
        definitions += [d for d in data.get("items") or [] if d.get("scope") == "depot" and d.get("className")]
        if page >= (data.get("lastPage") or 1):
            return definitions
        page += 1


def space_defaults(liferay, erc):
    """The Space's CMS default permissions entry (the one of the Space itself, not of a folder in it)."""
    query = quote(f"className eq 'com.liferay.depot.model.DepotEntry' and classExternalReferenceCode eq '{erc}'")
    status, data = liferay.get(f"{DEFAULT_PERMISSIONS}?pageSize=20&filter={query}")
    entries = [
        e
        for e in (data or {}).get("items") or []
        if status == 200 and e.get("classExternalReferenceCode") == erc and not e.get("objectEntryFolderId")
    ]
    if not entries:
        sys.exit(f"Error: space '{erc}' has no CMS default permissions in Liferay (HTTP {status}).")
    entry = entries[0]
    try:
        return entry, json.loads(entry.get("defaultPermissions") or "{}")
    except ValueError:
        sys.exit(f"Error: the default permissions of space '{erc}' are not valid JSON.")


def resource_label(resource, definitions):
    """A resource name as people know it: a structure's ERC, or Documents."""
    if resource == DL_FILE_ENTRY:
        return "documents"
    return next(
        (f"structure {d['externalReferenceCode']}" for d in definitions if d["className"] == resource), resource
    )


def set_guest_view(liferay, erc, guest_view, company_id, guest, definitions):
    """Makes a Space public as a whole (guest_view true) or takes that away (false). Prints what it changed."""
    status, space = liferay.get(f"{SPACES}/{quote(erc)}")
    group_id = space.get("siteId") if status == 200 else None
    if not group_id:
        sys.exit(f"Error: space '{erc}' cannot be read back for guestView (HTTP {status}).")
    wanted = guest_grants(group_id, definitions, guest_view)
    stored = stored_grants(guest, group_id)
    # JSON-WS: the role API can only send a role's whole permission list, and Guest is a system role with hundreds
    # of permissions that other files own; resourcepermission adds or removes exactly one grant (as deploy_role.py).
    method = "add" if guest_view else "remove"
    for resource, scope, key, action in sorted(wanted - stored if guest_view else wanted & stored):
        status, result = liferay.jsonws(
            f"resourcepermission/{method}-resource-permission",
            groupId=0,
            companyId=company_id,
            name=resource,
            scope=scope,
            primKey=key,
            roleId=guest["id"],
            actionId=action,
        )
        if status != 200:
            sys.exit(
                f"Error: could not {method} Guest {action} on {resource_label(resource, definitions)} in space '{erc}' (HTTP {status}): "
                f"{error_text(result)}"
            )
        print(
            f"Space '{erc}': Guest {action} on {resource_label(resource, definitions)} "
            f"{'granted' if guest_view else 'removed'}."
        )
    entry, defaults = space_defaults(liferay, erc)
    merged = merge_guest_defaults(defaults, guest["name"], guest_view)
    if merged != defaults:
        status, result = liferay.request(
            "PATCH", f"{DEFAULT_PERMISSIONS}/{entry['id']}", {"defaultPermissions": json.dumps(merged)}
        )
        if status != 200:
            sys.exit(  # builder-only
                f"Error: Liferay rejected the default permissions of space '{erc}' (HTTP {status}): {error_text(result)}"
            )
        print(f"Space '{erc}': Guest {'added to' if guest_view else 'removed from'} the default permissions.")
    return group_id


def check_guest_view(liferay, erc, guest_view, group_id, guest, definitions):
    """Reads the Space's Guest grants and default permissions back; returns the problems."""
    problems = []
    wanted = guest_grants(group_id, definitions, guest_view)
    stored = stored_grants(guest, group_id)
    for resource, _, _, action in sorted(wanted - stored if guest_view else wanted & stored):
        problems.append(
            f"space '{erc}': Guest {action} on {resource_label(resource, definitions)} is {'missing' if guest_view else 'still granted'}"
        )
    _, defaults = space_defaults(liferay, erc)
    if not guest_defaults_match(defaults, guest["name"], guest_view):
        problems.append(f"space '{erc}': the default permissions {'lack' if guest_view else 'still list'} Guest")
    if space_is_public(defaults, guest["name"]) != guest_view:
        problems.append(f"space '{erc}' is {'not ' if guest_view else ''}public by its default permissions")
    return problems


def space_items(liferay, erc, definitions):
    """(path of the item, label) for every item of every CMS structure in the Space, drafts included."""
    items = []
    for definition in definitions:
        rest = definition.get("restContextPath")
        if not rest:
            continue
        page = 1
        while True:
            status, data = liferay.get(
                f"{rest}/scopes/{quote(erc)}?pageSize=200&page={page}&fields=id,externalReferenceCode"
            )
            if status != 200:
                sys.exit(  # builder-only
                    f"Error: cannot list the items of {definition.get('externalReferenceCode')} in space '{erc}' "
                    f"(HTTP {status}): {error_text(data)}"
                )
            items += [
                (
                    f"{rest}/{item['id']}",
                    f"{definition.get('externalReferenceCode')} {item.get('externalReferenceCode')}",
                )
                for item in data.get("items") or []
            ]
            if page >= (data.get("lastPage") or 1):
                break
            page += 1
    return items


def item_permissions(liferay, path, erc):
    status, data = liferay.get(f"{path}/permissions")
    if status != 200:
        sys.exit(f"Error: cannot read the permissions of item {path} in space '{erc}' (HTTP {status}).")  # builder-only
    return data.get("items") or []


def set_signed_in_view(liferay, erc, signed_in_view, definitions):
    """Opens a Space to every signed-in user (true, Liferay's default) or closes it to those without a role or
    membership (false): the User role in the Space's default permissions and on each item already in it. Prints what
    it changed."""
    entry, defaults = space_defaults(liferay, erc)
    merged = merge_role_defaults(defaults, USER_NAME, USER_DEFAULTS, signed_in_view)
    if merged != defaults:
        status, result = liferay.request(
            "PATCH", f"{DEFAULT_PERMISSIONS}/{entry['id']}", {"defaultPermissions": json.dumps(merged)}
        )
        if status != 200:
            sys.exit(
                f"Error: Liferay rejected the default permissions of space '{erc}' (HTTP {status}): {error_text(result)}"
            )
        print(f"Space '{erc}': User {'added to' if signed_in_view else 'removed from'} the default permissions.")
    # Liferay copied the old defaults onto the items made before: each carries its own User grant.
    changed = 0
    for path, label in space_items(liferay, erc, definitions):
        update = item_permissions_with_user(item_permissions(liferay, path, erc), signed_in_view)
        if update is None:
            continue
        status, result = liferay.request("PUT", f"{path}/permissions", update)
        if status != 200:
            sys.exit(  # builder-only
                f"Error: could not {'give' if signed_in_view else 'take'} User VIEW {'to' if signed_in_view else 'from'} "
                f"item {label} in space '{erc}' (HTTP {status}): {error_text(result)}"
            )
        changed += 1
    if changed:
        print(f"Space '{erc}': User VIEW {'given to' if signed_in_view else 'taken from'} {changed} existing item(s).")


def check_signed_in_view(liferay, erc, signed_in_view, definitions):
    """Reads the Space's User defaults and the User grant of each of its items back; returns the problems."""
    problems = []
    _, defaults = space_defaults(liferay, erc)
    if not role_defaults_match(defaults, USER_NAME, USER_DEFAULTS, signed_in_view):
        problems.append(
            f"space '{erc}': the default permissions {'lack' if signed_in_view else 'still list'} User"
        )  # builder-only
    wrong = [
        label
        for path, label in space_items(liferay, erc, definitions)
        if user_views(item_permissions(liferay, path, erc)) != signed_in_view
    ]
    if wrong:
        problems.append(  # builder-only
            f"space '{erc}': {len(wrong)} item(s) {'lack' if signed_in_view else 'still give'} User VIEW "
            f"({', '.join(wrong[:5])}{', ...' if len(wrong) > 5 else ''})"
        )
    return problems


def without_libraries(liferay, spaces):
    """The Spaces of the file, without its design libraries when this Liferay has none (#506)."""
    libraries = [space["erc"] for space in spaces if space["type"] == "DesignLibrary"]
    if not libraries or design_libraries.available(liferay.get):
        return spaces
    print(f"Note: {design_libraries.FALLBACK_NOTE}; skipped design library {', '.join(libraries)}.")
    return [space for space in spaces if space["type"] != "DesignLibrary"]


def prepare(liferay, spaces):
    """What both modes decide first by what the instance offers (reads only): the Spaces this Liferay can hold, and
    whether it has the earlier CMS API. Returns (spaces, earlier)."""
    spaces = without_libraries(liferay, spaces)
    earlier = any(space["create"] and space["type"] == "Space" for space in spaces) and cms.earlier_api(liferay.get)
    return spaces, earlier


def access_spaces(spaces):
    """The Spaces whose guestView and signedInView the file sets."""
    return (
        [space for space in spaces if space.get("guestView") is not None],
        [space for space in spaces if space.get("signedInView") is not None],
    )


def differ(problems, item, field, found, expected):
    """Adds one difference: the item, its field, the value Liferay holds and the value the file asks for."""
    problems.append(f"{item}: {field} is {found!r}, expected {expected!r}")  # builder-only


def text_differences(problems, item, field, stored, wanted):
    """Compares the translations the file gives with a stored _i18n map (Liferay keys it by language tag). A map the
    response leaves out is not compared; languages the file does not give are not either."""
    if not wanted or not isinstance(stored, dict):
        return
    found = by_language_id(stored)
    for language, text in by_language_id(wanted).items():
        if found.get(language) != text:
            differ(problems, item, f"{field} ({language_code(language)})", found.get(language), text)


def site_differences(liferay, site_body):
    """The site read back and compared with the file: one line per difference, or that it is missing."""
    erc = site_body["externalReferenceCode"]
    item = f"site '{erc}'"
    status, site = liferay.get(f"{SITES}/{quote(erc)}")
    if status != 200 or not isinstance(site, dict):
        return [f"{item} does not exist"]  # builder-only
    problems = []
    text_differences(problems, item, "name", site.get("name_i18n"), site_body["name_i18n"])
    text_differences(problems, item, "description", site.get("description_i18n"), site_body["description_i18n"])
    if site.get("friendlyUrlPath") != site_body["friendlyUrlPath"]:
        differ(problems, item, "friendly URL", site.get("friendlyUrlPath"), site_body["friendlyUrlPath"])
    if "membershipType" in site and str(site["membershipType"]).lower() != site_body["membershipType"]:
        differ(problems, item, "membership type", site["membershipType"], site_body["membershipType"])
    stored = sorted(language_code(lang) for lang in site.get("locales") or [])
    wanted = sorted(language_code(lang) for lang in site_body["locales"])
    if stored != wanted:
        differ(problems, item, "languages", stored, wanted)
    if language_id(site.get("defaultLanguageId") or "") != site_body["defaultLanguageId"]:
        differ(
            problems,
            item,
            "default language",
            language_code(site.get("defaultLanguageId") or ""),
            language_code(site_body["defaultLanguageId"]),
        )
    host = site_body.get("virtualHost")
    if host is not None:
        # No API returns the hostname; the site's display URL drops /web/<friendly URL> while it has one. A read:
        # JSON-WS group/get-group-display-url changes nothing.
        status, url = liferay.jsonws(
            "group/get-group-display-url", groupId=site["id"], privateLayout="false", secureConnection="false"
        )
        has_host = (
            status == 200
            and isinstance(url, str)
            and not url.rstrip("/").endswith(f"/web{site_body['friendlyUrlPath']}")
        )
        if has_host != bool(host):
            differ(
                problems,
                item,
                "virtual host",
                f"{'a' if has_host else 'no'} virtual host (display URL {url})",
                host or "no virtual host",
            )
    return problems


def space_differences(liferay, space, earlier):
    """One Space or design library read back and compared with the file. Returns (its group id or None, problems)."""
    erc, label = space["erc"], space["label"]
    item = f"{label} '{erc}'"
    status, stored = liferay.get(f"{SPACES}/{quote(erc)}")
    if status != 200 or not isinstance(stored, dict):
        return None, [f"{item} does not exist"]  # builder-only
    problems = []
    if stored.get("type") != space["type"]:
        differ(problems, item, "type", stored.get("type"), space["type"])
    body = space["body"] if space["create"] else None
    if body:
        text_differences(problems, item, "name", stored.get("name_i18n"), body["name_i18n"])
        text_differences(problems, item, "description", stored.get("description_i18n"), body["description_i18n"])
    if body and space["type"] == "Space":
        url = space_friendly_url(liferay, stored, earlier)
        if url != body["friendlyURL"]:
            differ(problems, item, "friendly URL", url, body["friendlyURL"])
        wanted = body["settings"]
        settings = stored.get("settings") or {}
        found = sorted(language_code(lang) for lang in settings.get("availableLanguageIds") or [])
        expected = sorted(language_code(lang) for lang in wanted["availableLanguageIds"])
        if found != expected:
            differ(problems, item, "languages", found, expected)
        if language_id(settings.get("defaultLanguageId") or "") != wanted["defaultLanguageId"]:
            differ(
                problems,
                item,
                "default language",
                language_code(settings.get("defaultLanguageId") or ""),
                language_code(wanted["defaultLanguageId"]),
            )
    status, sites = liferay.get(f"{SPACES}/{quote(erc)}/connected-sites?pageSize=200")
    connected = {s.get("externalReferenceCode"): s for s in ((sites or {}).get("items") or [] if status == 200 else [])}
    for site_erc, searchable in space["connected"]:
        if site_erc not in connected:
            problems.append(f"{item} is not connected to site '{site_erc}'")  # builder-only
        elif (
            isinstance(connected[site_erc].get("searchable"), bool) and connected[site_erc]["searchable"] != searchable
        ):
            differ(problems, item, f"searchable in site '{site_erc}'", connected[site_erc]["searchable"], searchable)
    return stored.get("siteId"), problems


def differences(liferay, site_body, spaces, earlier, definitions):
    """What differs between Liferay and the site file, one line per difference (empty: they match). The deploy run's
    read-back and --verify both use it, and it only reads. Ids, group ids, dates and other values Liferay fills in
    itself are not compared, and neither are a map's languages the file does not give."""
    problems = site_differences(liferay, site_body)
    groups = {}
    for space in spaces:
        group_id, space_problems = space_differences(liferay, space, earlier)
        problems += space_problems
        if group_id:
            groups[space["erc"]] = group_id
    guest_spaces, user_spaces = access_spaces(spaces)
    # A missing Space is reported above; its permissions cannot be read
    guest_spaces = [space for space in guest_spaces if space["erc"] in groups]
    user_spaces = [space for space in user_spaces if space["erc"] in groups]
    if guest_spaces:
        status, guest = liferay.get(f"{ROLES}/by-external-reference-code/{GUEST}")
        if status != 200:
            problems.append("the Guest role cannot be read back")
        else:
            guest = lda_roles.normalize(liferay, guest)
            for space in guest_spaces:
                erc = space["erc"]
                problems += check_guest_view(liferay, erc, space["guestView"], groups[erc], guest, definitions)
    for space in user_spaces:
        problems += check_signed_in_view(liferay, space["erc"], space["signedInView"], definitions)
    return problems


def deploy(liferay, site_body, spaces):
    spaces, earlier = prepare(liferay, spaces)
    if earlier:
        print(f"Note: {cms.EARLIER_NOTE}; Spaces get their names, languages and friendly URLs through JSON-WS.")
    host = site_body.get("virtualHost")
    refuse_instance_host(liferay, host)
    state = instance_locale.read(liferay)
    refuse_unoffered_languages(state, site_body, spaces)
    body = with_instance_name(state, {key: value for key, value in site_body.items() if key != "virtualHost"})
    saved = upsert(liferay, SITES, body["externalReferenceCode"], body, "site")
    if host is not None:
        set_virtual_host(liferay, saved, host)
    for space in spaces:
        erc = space["erc"]
        label = space["label"]
        if space["create"] and earlier and space["type"] == "Space":
            upsert_space_earlier(liferay, erc, space["body"])
        elif space["create"]:
            upsert(liferay, SPACES, erc, space["body"], label)
        elif liferay.get(f"{SPACES}/{quote(erc)}")[0] != 200:
            sys.exit(
                f"Error: [space-site-management.space-created-once] {label} '{erc}' does not exist; it must be deployed before this site connects to it."
            )
        for site_erc, searchable in space["connected"]:
            if liferay.get(f"{SITES}/{quote(site_erc)}")[0] != 200:
                sys.exit(f"Error: site '{site_erc}' does not exist; deploy it before connecting {label} '{erc}' to it.")
            status, data = liferay.request(
                "PUT", f"{SPACES}/{quote(erc)}/connected-sites/{quote(site_erc)}", {"searchable": searchable}
            )
            if status not in (200, 201, 204):
                sys.exit(
                    f"Error: connecting {label} '{erc}' to site '{site_erc}' failed (HTTP {status}): {error_text(data)}"
                )
            print(f"{label.capitalize()} '{erc}' connected to site '{site_erc}'.")
    guest_spaces, user_spaces = access_spaces(spaces)
    definitions = cms_structures(liferay) if guest_spaces or user_spaces else []
    if guest_spaces:
        company_id = company_id_of(liferay)
        status, guest = liferay.get(f"{ROLES}/by-external-reference-code/{GUEST}")
        guest = lda_roles.normalize(liferay, guest) if status == 200 else guest
        if status != 200:
            sys.exit(f"Error: the Guest role cannot be read (HTTP {status}).")
        for space in guest_spaces:
            set_guest_view(liferay, space["erc"], space["guestView"], company_id, guest, definitions)
    for space in user_spaces:
        set_signed_in_view(liferay, space["erc"], space["signedInView"], definitions)
    # Verify: read everything back.
    return differences(liferay, site_body, spaces, earlier, definitions)


def verify(liferay, site_body, spaces):
    """--verify: the deploy run's read-back without its writes. Returns the differences."""
    refuse_instance_host(liferay, site_body.get("virtualHost"))
    refuse_unoffered_languages(instance_locale.read(liferay), site_body, spaces)
    spaces, earlier = prepare(liferay, spaces)
    guest_spaces, user_spaces = access_spaces(spaces)
    definitions = cms_structures(liferay) if guest_spaces or user_spaces else []
    return differences(liferay, site_body, spaces, earlier, definitions)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", help="the site file (liferay/sites/<slug>/site.json)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="validate the file offline, without Liferay")
    mode.add_argument("--verify", action="store_true", help="compare Liferay with the file and write nothing")
    args = parser.parse_args()
    try:
        data = json.loads(Path(args.file).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        sys.exit(f"Error: cannot read {args.file}: {error}")
    site_body, spaces, problems = validate(data)
    if problems:
        print(f"Error: {args.file} has {len(problems)} problem(s):")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    erc = site_body["externalReferenceCode"]
    counts = (
        f"{sum(e['type'] == 'Space' for e in spaces)} Space(s), "
        f"{sum(e['type'] == 'DesignLibrary' for e in spaces)} design library(ies)"
    )
    if args.check:
        print(f"OK: {args.file} is valid (site '{erc}', {counts}). Liferay was not contacted.")
        return
    problems = (verify if args.verify else deploy)(Liferay(), site_body, spaces)
    if problems:
        heading = "differs from the file" if args.verify else "was sent but does not match the file"
        print(f"Error: site '{erc}' {heading} in {len(problems)} point(s):")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    if args.verify:
        print(f"Site '{erc}' with {counts} matches {args.file}. Nothing was changed.")
        return
    print(f"Site '{erc}' deployed and verified: /web{site_body['friendlyUrlPath']}")


if __name__ == "__main__":
    main()
