"""Whether Liferay has design libraries, and where design items go when it has none (#506).

Design libraries hold a demo's fragments and style books; master pages and display page templates stay in the
site (#13). Liferay releases
without them (the 2026.Q1 LTS: its asset library types are AssetLibrary, Project and Space) get the fragments in
the Global site instead, which every site can use. The scripts decide by what the instance offers, never by its
release name, so a later release with design libraries uses them.
"""

import json
from pathlib import Path

ASSET_LIBRARY_API = "/o/headless-asset-library/v1.0/openapi.json"
# Liferay's fixed external reference code of the Global site (the company group). The headless-admin-user site
# answer leaves the ERC out (2026.Q1.15), so the site is read by this ERC from the Page Management API's sites.
GLOBAL_ERC = "L_GLOBAL"
GLOBAL_SITE = f"/o/headless-admin-site/v1.0/sites/{GLOBAL_ERC}"
DESIGN_LIBRARY = "DesignLibrary"
# What the scripts print where they use the Global site instead
FALLBACK_NOTE = "this Liferay has no design libraries, so fragments go into the Global site, which every site can use"


def available(get):
    """True when Liferay can create design libraries: the asset library type list names DesignLibrary.

    `get(path)` returns (status, data). An unreadable API counts as available, so the scripts keep their usual path
    and report the real error there instead of switching to the Global site."""
    status, data = get(ASSET_LIBRARY_API)
    if status != 200 or not isinstance(data, dict):
        return True
    try:
        types = data["components"]["schemas"]["AssetLibrary"]["properties"]["type"]["enum"]
    except (KeyError, TypeError):
        return True
    return DESIGN_LIBRARY in types


def global_site(get):
    """The Global site as {"id", "erc"}, or None when it can't be read. `get(path)` returns (status, data)."""
    status, data = get(GLOBAL_SITE)
    if status != 200 or not isinstance(data, dict) or not data.get("id"):
        return None
    return {"id": data["id"], "erc": data.get("externalReferenceCode") or GLOBAL_ERC}


# The workspace's site files, which name the sites a design library is connected to
SITE_FILES = Path("liferay/sites")


def library_sites(library, root=SITE_FILES):
    """The sites the workspace's site files connect a design library to (connectedSites, default the file's site).

    Without design libraries, Style Books go into these sites (#511): the site files are the only record of which
    sites use a library there, since Liferay never created it."""
    sites = []
    for path in sorted(Path(root).rglob("*.json")) if Path(root).is_dir() else []:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict) or not isinstance(data.get("site"), dict):
            continue
        for entry in data.get("designLibraries") or []:
            if isinstance(entry, dict) and entry.get("erc") == library:
                for connection in entry.get("connectedSites") or [{"site": data["site"].get("erc")}]:
                    site = connection.get("site") if isinstance(connection, dict) else None
                    if site and site not in sites:
                        sites.append(site)
    return sites
