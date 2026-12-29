#!/usr/bin/env python3
"""
Creates or updates one Style Book in a design library, then verifies it.

  python <skill_dir>/scripts/deploy_style_book.py liferay/stylebooks/<key>            Deploy and verify.
  python <skill_dir>/scripts/deploy_style_book.py liferay/stylebooks/<key> --check    Validate offline, without Liferay.
  python <skill_dir>/scripts/deploy_style_book.py liferay/stylebooks/<key> --verify   Compare, write nothing.

Run it from the workspace root. style-book.json names the design library ("designLibrary"); the site file creates
the library and connects it to the sites that use the Style Book. The folder name is the Style Book's key and
external reference code, so running it again updates the Style Book in place. Pages pick it by key
("styleBook" in a layout file); a changed Style Book reaches every page that uses it, so pages are never redeployed
for it.

A Liferay without design libraries (the 2026.Q1 LTS, #511) gets the Style Book in each site that the workspace's site
files connect its design library to: the Global site does not work there (a page saves a Global Style Book but
renders the theme defaults). The script decides by what the instance offers, not by its release, and
style-book.json stays as it is, so the same files deploy into the design library on a release that has them.
"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import design_libraries
from lda.rest import Liferay, error_text, quote

LIBRARIES = "/o/headless-asset-library/v1.0/asset-libraries"
SITES = "/o/headless-admin-site/v1.0/sites"
STYLE_BOOKS = "/o/headless-admin-site/v1.0/design-libraries/{library}/style-books"
TOKENS_PATH = Path(__file__).resolve().parents[1] / "data" / "classic-tokens.json"
KEY = re.compile(r"^[a-z0-9][a-z0-9-]*$")
ERC = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
COLOR = re.compile(
    r"^(#[0-9A-Fa-f]{3}([0-9A-Fa-f]{3})?([0-9A-Fa-f]{2})?|var\(--[a-z0-9-]+\)|rgba?\([^)]*\)|transparent)$"
)
LENGTH = re.compile(r"^(0|-?\d*\.?\d+(px|rem|em|%|vw|vh|ch)|var\(--[a-z0-9-]+\)|auto|calc\(.+\))$")
BOOK_KEYS = {"name", "themeId", "frontendTokensValuesPath", "designLibrary"}


def load(path):
    """Reads and checks a Style Book folder. Returns (book, problems)."""
    folder, problems = Path(path), []
    where = folder.as_posix()
    try:
        meta = json.loads((folder / "style-book.json").read_text(encoding="utf-8"))
    except OSError:
        return None, [f"{where}: style-book.json is missing"]
    except ValueError as error:
        return None, [f"{where}: style-book.json is not valid JSON ({error})"]
    definition = json.loads(TOKENS_PATH.read_text(encoding="utf-8"))
    unknown = sorted(set(meta) - BOOK_KEYS)
    if unknown:
        problems.append(f"{where}: unknown style-book.json keys {unknown}")
    if not KEY.match(folder.name):
        problems.append(
            f"{where}: [style-book-creation.key] the folder name is the Style Book key: lowercase letters, digits and '-'"
        )
    if not meta.get("name"):
        problems.append(f"{where}: style-book.json needs a 'name'")
    theme = meta.get("themeId", definition["themeId"])
    if theme != definition["themeId"]:
        problems.append(
            f"{where}: [style-book-creation.classic-tokens] themeId must be '{definition['themeId']}' (the Classic theme; its tokens are checked here)"
        )
    library = meta.get("designLibrary")
    if not isinstance(library, str) or not ERC.match(library):
        problems.append(
            f"{where}: [style-book-creation.design-library] style-book.json needs 'designLibrary': the ERC of the design library from the site file"
        )
    tokens_file = folder / meta.get("frontendTokensValuesPath", "frontend-tokens-values.json")
    try:
        values = json.loads(tokens_file.read_text(encoding="utf-8"))
    except OSError:
        values = {}
        problems.append(f"{where}: {tokens_file.name} is missing")
    except ValueError as error:
        values = {}
        problems.append(f"{where}: {tokens_file.name} is not valid JSON ({error})")
    known = definition["tokens"]
    for name, entry in values.items():
        token = known.get(name)
        if token is None:
            problems.append(
                f"{where}: [style-book-creation.classic-tokens] unknown token '{name}' (see references/TOKEN_MAPPING_GUIDE.md)"
            )
            continue
        if not isinstance(entry, dict) or not isinstance(entry.get("value"), str) or not entry["value"].strip():
            problems.append(
                f'{where}: token \'{name}\' needs {{"cssVariableMapping": "{token["cssVariable"]}", "value": "..."}}'
            )
            continue
        if entry.get("cssVariableMapping") != token["cssVariable"]:
            problems.append(
                f"{where}: token '{name}' maps to the CSS variable '{token['cssVariable']}', not {entry.get('cssVariableMapping')!r}"
            )
        value = entry["value"].strip()
        if token["editor"] == "ColorPicker" and not COLOR.match(value):
            problems.append(
                f"{where}: token '{name}' is a color: use a hex value such as #0B5FFF or var(--other-token), not {value!r}"
            )
        if token["editor"] == "Length" and not LENGTH.match(value):
            problems.append(f"{where}: token '{name}' is a length: use a CSS length such as 1rem, not {value!r}")
    book = {
        "key": folder.name,
        "name": meta.get("name", ""),
        "themeId": theme,
        "library": library,
        "tokens": {
            name: {"cssVariableMapping": e.get("cssVariableMapping"), "value": e.get("value")}
            for name, e in values.items()
            if isinstance(e, dict)
        },
    }
    return book, problems


def stored_tokens(text):
    """Liferay stores tokens as {"<themeId>:<name>": {"tokenDefinitionId", "cssVariableMapping", "value"}}."""
    try:
        data = json.loads(text or "{}")
    except ValueError:
        return {}
    return {
        name.split(":", 1)[-1]: {"cssVariableMapping": v.get("cssVariableMapping"), "value": v.get("value")}
        for name, v in data.items()
    }


def differences(book, stored, item, fields):
    """What differs between the files and a stored Style Book, one line per difference (empty: they match).

    The deploy run's read-back and --verify both use it. `fields` maps a stored field to the file's value; ids,
    dates, the preview image and Liferay's tokenDefinitionId are not compared, since Liferay fills them in itself.
    Tokens the file leaves out must not be stored either: a deploy replaces all token values, so such a token was set
    in Liferay after the deploy."""
    problems = []
    for field, expected in fields:
        if stored.get(field) != expected:
            problems.append(f"{item}: {field} is {stored.get(field)!r}, expected {expected!r}")  # builder-only
    found = stored_tokens(stored.get("frontendTokensValues"))
    for name in sorted(set(book["tokens"]) | set(found)):
        expected, held = book["tokens"].get(name), found.get(name)
        if held == expected:
            continue
        if held is None:
            problems.append(f"{item}: token '{name}' is not set, expected {expected['value']!r}")  # builder-only
        elif expected is None:
            problems.append(  # builder-only
                f"{item}: token '{name}' is {held['value']!r}, expected not set (the file keeps the Classic default)"
            )
        elif held["cssVariableMapping"] != expected["cssVariableMapping"]:
            problems.append(f"{item}: token '{name}' is {held!r}, expected {expected!r}")  # builder-only
        else:
            problems.append(
                f"{item}: token '{name}' is {held['value']!r}, expected {expected['value']!r}"
            )  # builder-only
    return problems


# ---- a Liferay without design libraries (#511): one copy in each connected site, over JSON-WS ---------------------


def site_group(liferay, site_erc):
    status, site = liferay.get(f"{SITES}/{quote(site_erc)}")
    if status != 200:
        sys.exit(f"Error: site '{site_erc}' does not exist; deploy its site file first")  # builder-only
    return site["id"]


def fetch_site_entry(liferay, book, group_id):
    """The site's Style Book entry with the file's ERC, or None. A read: the fetch service changes nothing."""
    status, data = liferay.jsonws(
        "stylebook.stylebookentry/fetch-style-book-entry-by-external-reference-code",
        externalReferenceCode=book["key"],
        groupId=group_id,
    )
    return data if status == 200 and isinstance(data, dict) and data.get("styleBookEntryId") else None


def site_differences(book, stored, site_erc):
    """The read-back of one site's copy: what differs from the files, or that it is missing."""
    item = f"Style Book '{book['key']}' in site '{site_erc}'"
    if not stored:
        return [f"{item} does not exist"]
    fields = (("name", book["name"]), ("styleBookEntryKey", book["key"]), ("themeId", book["themeId"]))
    return differences(book, stored, item, fields)


def site_copy(liferay, book, site_erc):
    """Creates or updates the Style Book in one site and reads it back. The Style Book REST endpoints answer
    UnsupportedOperationException on a Liferay without design libraries (2026.Q1.15), so this uses the style book
    services over JSON-WS. Returns (stored entry, problems)."""
    group_id = site_group(liferay, site_erc)
    # Liferay keys the stored values by theme and token, as the Style Book editor saves them
    tokens = json.dumps({f"{book['themeId']}:{name}": value for name, value in book["tokens"].items()})

    def call(method, **params):
        status, data = liferay.jsonws(method, **params)
        if status != 200 or (isinstance(data, dict) and ("exception" in data or "error" in data)):
            message = (data.get("exception") or data.get("error")) if isinstance(data, dict) else data
            sys.exit(
                f"Error: Liferay rejected {method} for site '{site_erc}' (HTTP {status}): {error_text(message)}"
            )  # builder-only
        return data

    entry = fetch_site_entry(liferay, book, group_id)
    if entry:
        call(
            "stylebook.stylebookentry/update-style-book-entry",
            styleBookEntryId=entry["styleBookEntryId"],
            defaultStylebookEntry=str(bool(entry.get("defaultStyleBookEntry"))).lower(),
            frontendTokensValues=tokens,
            name=book["name"],
            styleBookEntryKey=book["key"],
            previewFileEntryId=entry.get("previewFileEntryId") or 0,
        )
    else:
        call(
            "stylebook.stylebookentry/add-style-book-entry",
            externalReferenceCode=book["key"],
            groupId=group_id,
            frontendTokensValues=tokens,
            name=book["name"],
            styleBookEntryKey=book["key"],
            themeId=book["themeId"],
            serviceContext="{}",
        )
    stored = fetch_site_entry(liferay, book, group_id)
    return stored, site_differences(book, stored, site_erc)


def connected_sites(book):
    """The sites the Style Book goes into on a Liferay without design libraries, from the workspace's site files."""
    sites = design_libraries.library_sites(book["library"])
    if not sites:
        sys.exit(  # builder-only
            f"Error: this Liferay has no design libraries, so the Style Book goes into the sites that design library "
            f"'{book['library']}' is connected to, but no site file in {design_libraries.SITE_FILES.as_posix()}/ connects it to a site"
        )
    print(
        f"Note: this Liferay has no design libraries, so the Style Book goes into each site that design library "
        f"'{book['library']}' is connected to: {', '.join(sites)}."
    )
    book["target"] = f"site(s) {', '.join(sites)}"
    return sites


def deploy_to_sites(liferay, book):
    """Deploys the Style Book into each site its design library is connected to (no design libraries, #511)."""
    problems = []
    for site_erc in connected_sites(book):
        stored, site_problems = site_copy(liferay, book, site_erc)
        problems += site_problems
        if stored:
            book["id"] = stored.get("styleBookEntryId")
    return [], problems


def verify_sites(liferay, book):
    """Reads each site's copy and compares it with the files; writes nothing."""
    problems = []
    for site_erc in connected_sites(book):
        stored = fetch_site_entry(liferay, book, site_group(liferay, site_erc))
        problems += site_differences(book, stored, site_erc)
        if stored:
            book["id"] = stored.get("styleBookEntryId")
    return [], problems


# ---- the design library ---------------------------------------------------------------------------------------------


def library_target(liferay, book):
    """Checks the design library (reads only). Returns (the Style Book's REST path, warnings)."""
    book["target"] = f"design library '{book['library']}'"
    erc = book["library"]
    status, library = liferay.get(f"{LIBRARIES}/{quote(erc)}")
    if status != 200:
        sys.exit(
            f"Error: [style-book-creation.design-library] design library '{erc}' does not exist; deploy the site file that creates it first"
        )
    if library.get("type") != "DesignLibrary":
        sys.exit(
            f"Error: [style-book-creation.design-library] '{erc}' is an asset library of type {library.get('type')}, not a design library"
        )
    warnings = []
    status, sites = liferay.get(f"{LIBRARIES}/{quote(erc)}/connected-sites?pageSize=500")
    if status == 200 and not sites.get("items"):
        warnings.append(f"design library '{erc}' is connected to no site, so no page can use this Style Book yet")
    return f"{STYLE_BOOKS.format(library=quote(erc))}/{quote(book['key'])}", warnings


def library_differences(liferay, book, path):
    """The read-back from the design library: what differs from the files, or that the Style Book is missing."""
    item = f"Style Book '{book['key']}'"
    status, stored = liferay.get(path)
    if status != 200 or not isinstance(stored, dict):
        return [f"{item} does not exist in design library '{book['library']}'"]
    book["id"] = stored.get("id")
    return differences(book, stored, item, [(field, book[field]) for field in ("name", "key", "themeId")])


def deploy(liferay, book):
    if not design_libraries.available(liferay.get):
        return deploy_to_sites(liferay, book)
    path, warnings = library_target(liferay, book)
    body = {
        "externalReferenceCode": book["key"],
        "key": book["key"],
        "name": book["name"],
        "themeId": book["themeId"],
        "frontendTokensValues": json.dumps(book["tokens"]),
    }
    status, data = liferay.request("PUT", path, body)
    if status not in (200, 201):
        sys.exit(f"Error: Liferay rejected Style Book '{book['key']}' (HTTP {status}): {error_text(data)}")
    return warnings, library_differences(liferay, book, path)


def verify(liferay, book):
    """--verify: the deploy run's checks and read-back without its writes. Returns (warnings, differences)."""
    if not design_libraries.available(liferay.get):
        return verify_sites(liferay, book)
    path, warnings = library_target(liferay, book)
    return warnings, library_differences(liferay, book, path)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("path", help="the Style Book folder (liferay/stylebooks/<key>)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="validate the files offline, without Liferay")
    mode.add_argument("--verify", action="store_true", help="compare Liferay with the files and write nothing")
    args = parser.parse_args()
    book, problems = load(args.path)
    if problems:
        print(f"Error: {args.path} has {len(problems)} problem(s):")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    if args.check:
        print(f"OK: Style Book '{book['key']}' is valid ({len(book['tokens'])} tokens). Liferay was not contacted.")
        return
    warnings, problems = (verify if args.verify else deploy)(Liferay(), book)
    for warning in warnings:
        print(f"Warning: {warning}")
    if problems:
        heading = "differs from the files" if args.verify else "was sent but does not match the files"
        print(f"Error: Style Book '{book['key']}' {heading} in {len(problems)} point(s):")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    if args.verify:
        print(
            f"Style Book '{book['key']}' in {book['target']} ({len(book['tokens'])} tokens) matches {args.path}. "
            "Nothing was changed."
        )
        return
    print(
        f"Style Book '{book['key']}' (id {book.get('id')}) deployed and verified in {book['target']} ({len(book['tokens'])} tokens). "
        f'Pages use it with "styleBook": "{book["key"]}" in their layout file; pages already using it show the change, do not redeploy them.'
    )


if __name__ == "__main__":
    main()
