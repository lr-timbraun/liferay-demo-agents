#!/usr/bin/env python3
"""
Creates or updates one Style Book in a design library, then verifies it.

  python <skill_dir>/scripts/deploy_style_book.py liferay/stylebooks/<key>            Deploy and verify.
  python <skill_dir>/scripts/deploy_style_book.py liferay/stylebooks/<key> --check    Validate offline, without Liferay.

Run it from the workspace root. style-book.json names the design library ("designLibrary"); the site file creates
the library and connects it to the sites that use the Style Book. The folder name is the Style Book's key and
external reference code, so running it again updates the Style Book in place. Pages pick it by key
("styleBook" in a layout file); a changed Style Book reaches every page that uses it, so pages are never redeployed
for it.
"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda.rest import Liferay, error_text, quote

LIBRARIES = "/o/headless-asset-library/v1.0/asset-libraries"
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


def deploy(liferay, book):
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
    path = f"{STYLE_BOOKS.format(library=quote(erc))}/{quote(book['key'])}"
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

    problems = []
    status, stored = liferay.get(path)
    if status != 200:
        return warnings, [f"Style Book '{book['key']}' cannot be read back from design library '{erc}'"]
    for field in ("name", "key", "themeId"):
        if stored.get(field) != book[field]:
            problems.append(f"{field} is {stored.get(field)!r}, expected {book[field]!r}")
    if stored_tokens(stored.get("frontendTokensValues")) != book["tokens"]:
        problems.append("Liferay stored different token values")
    book["id"] = stored.get("id")
    return warnings, problems


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("path", help="the Style Book folder (liferay/stylebooks/<key>)")
    parser.add_argument("--check", action="store_true", help="validate the files offline, without Liferay")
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
    warnings, problems = deploy(Liferay(), book)
    for warning in warnings:
        print(f"Warning: {warning}")
    if problems:
        print("Error: the Style Book was sent but does not match the files:")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    print(
        f"Style Book '{book['key']}' (id {book.get('id')}) deployed and verified in design library '{book['library']}' ({len(book['tokens'])} tokens). "
        f'Pages use it with "styleBook": "{book["key"]}" in their layout file; pages already using it show the change, do not redeploy them.'
    )


if __name__ == "__main__":
    main()
