#!/usr/bin/env python3
"""
Result check of the agent suite: a Style Book exists in a site, with its name, theme and token values.

  python tests/agents/check_style_book_in_site.py --site ACME_SITE --key agt-harbor --name "AGT Harbor"
      --theme classic_WAR_classictheme --includes "#1b2a4a" --includes borderRadius

Run it from the workspace root. A Liferay without design libraries (the 2026.Q1 LTS) keeps Style Books in the sites
and has no REST API that reads them there (#580), so this reads the entry the way deploy_style_book.py does: over
JSON-WS, by its key as external reference code. Exits 1 and names each difference when the Style Book does not match.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "lib"))
from lda.rest import Liferay, quote

SITES = "/o/headless-admin-site/v1.0/sites"
FETCH = "stylebook.stylebookentry/fetch-style-book-entry-by-external-reference-code"


def problems_of(entry, name, theme, includes):
    """The differences between a stored Style Book entry and what the check expects."""
    if not entry:
        return ["the Style Book does not exist"]
    problems = []
    for field, expected in (("name", name), ("themeId", theme)):
        if expected is not None and entry.get(field) != expected:
            problems.append(f"{field} is {entry.get(field)!r}, expected {expected!r}")
    tokens = str(entry.get("frontendTokensValues") or "")
    problems += [f"the token values do not include {text!r}" for text in includes if text not in tokens]
    return problems


def read_entry(liferay, site, key):
    """The Style Book entry with this key in the site, or None. Exits when the site does not exist."""
    status, data = liferay.get(f"{SITES}/{quote(site)}")
    if status != 200:
        sys.exit(f"FAIL: site '{site}' cannot be read (HTTP {status})")
    status, entry = liferay.jsonws(FETCH, externalReferenceCode=key, groupId=data["id"])
    return entry if status == 200 and isinstance(entry, dict) and entry.get("styleBookEntryId") else None


def main():
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument("--site", required=True, help="site external reference code")
    parser.add_argument("--key", required=True, help="Style Book key (its external reference code)")
    parser.add_argument("--name")
    parser.add_argument("--theme")
    parser.add_argument("--includes", action="append", default=[], help="text the token values must contain")
    args = parser.parse_args()
    problems = problems_of(read_entry(Liferay(), args.site, args.key), args.name, args.theme, args.includes)
    if problems:
        print(f"FAIL: Style Book '{args.key}' in site '{args.site}': " + "; ".join(problems))
        sys.exit(1)
    print(f"OK: Style Book '{args.key}' in site '{args.site}' matches")


if __name__ == "__main__":
    main()
