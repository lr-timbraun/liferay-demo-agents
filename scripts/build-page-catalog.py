#!/usr/bin/env python3
"""
Maintains the page-creation skill's built-in catalog.

  python scripts/build-page-catalog.py            Re-renders BUILTIN_CATALOG.md from the two catalog data files.
  python scripts/build-page-catalog.py --fetch    First refreshes builtin-fragments.json from Liferay's source code
                                                  (needs internet access), then re-renders.
  --ref <branch|tag>                              Source ref to fetch from (default: master).

builtin-widgets.json is maintained by hand: only add widgets after placing them through the API and
seeing them render. tests/dry_run_audit.py fails while BUILTIN_CATALOG.md is out of date.
"""

import argparse
import json
import re
import sys
import urllib.request
from datetime import date

# Locate the extension's shared library (lib/lda) from wherever this script lives
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import page_catalog


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": "lda-build-page-catalog"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read().decode("utf-8")


def fetch_fragments(ref):
    """Reads every built-in fragment of the selected contributor modules from Liferay's source."""
    api = f"https://api.github.com/repos/{page_catalog.SOURCE_REPOSITORY}"
    raw = f"https://raw.githubusercontent.com/{page_catalog.SOURCE_REPOSITORY}/{ref}"
    parent, name = page_catalog.SOURCE_BASE.rsplit("/", 1)
    listing = json.loads(fetch(f"{api}/contents/{parent}?ref={ref}"))
    sha = next(entry["sha"] for entry in listing if entry["name"] == name)
    paths = [entry["path"] for entry in json.loads(fetch(f"{api}/git/trees/{sha}?recursive=1"))["tree"]]

    fragments = {}
    for module in page_catalog.SOURCE_MODULES:
        prefix = f"fragment-collection-contributor-{module}/"
        java = next(p for p in paths if p.startswith(prefix) and p.endswith("FragmentCollectionContributor.java"))
        source = fetch(f"{raw}/{page_catalog.SOURCE_BASE}/{java}")
        collection_key = re.search(r'getFragmentCollectionKey\(\)\s*\{\s*return\s+"([^"]+)"', source).group(1)

        folders = sorted({p.rsplit("/", 1)[0] for p in paths if p.startswith(prefix) and p.endswith("/fragment.json")})
        for folder in folders:

            def read(file_name, folder=folder):
                path = f"{folder}/{file_name}"
                return fetch(f"{raw}/{page_catalog.SOURCE_BASE}/{path}") if path in paths else None

            meta = json.loads(read("fragment.json"))
            html = read(meta.get("htmlPath", "index.html")) or ""
            configuration = read(meta.get("configurationPath", "configuration.json"))
            editables, background_images, drop_zones = page_catalog.parse_fragment_html(html)
            key = f"{collection_key}-{folder.rsplit('/', 1)[1]}"
            fragments[key] = {
                "editables": editables,
                "backgroundImages": background_images,
                "dropZones": drop_zones,
                "configuration": configuration,
            }
            if meta.get("type") == "input":
                # A form fragment: the field types it can be mapped to (Liferay's InfoFieldType names)
                fragments[key]["fieldTypes"] = meta.get("typeOptions", {}).get("fieldTypes", [])
            widgets = re.findall(r"<lfr-widget-([a-z0-9-]+)", html)
            if widgets:
                # A page that configures an embedded widget must send the fragment's HTML: Liferay finds the
                # widget instances in the HTML stored on the page, and keeps their settings only then.
                fragments[key].update(widgets=widgets, html=html)
            print(f"  {key}")
    return fragments


def main():
    parser = argparse.ArgumentParser(description="Maintain the page-creation built-in catalog.")
    parser.add_argument("--fetch", action="store_true", help="Refresh builtin-fragments.json from Liferay's source")
    parser.add_argument("--ref", default="master", help="Liferay source branch or tag to fetch from")
    args = parser.parse_args()

    if args.fetch:
        print(f"Fetching built-in fragments from {page_catalog.SOURCE_REPOSITORY}@{args.ref}...")
        data = {
            "source": {
                "repository": page_catalog.SOURCE_REPOSITORY,
                "ref": args.ref,
                "fetched": date.today().isoformat(),
            },
            "fragments": fetch_fragments(args.ref),
        }
        page_catalog.FRAGMENTS_PATH.write_text(
            json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
        )
        print(
            f"Wrote {len(data['fragments'])} fragments to {page_catalog.FRAGMENTS_PATH.relative_to(page_catalog.EXTENSION_ROOT).as_posix()}."
        )

    content = page_catalog.render_markdown()
    path = page_catalog.MARKDOWN_PATH
    if path.exists() and path.read_text(encoding="utf-8") == content:
        print(f"{path.relative_to(page_catalog.EXTENSION_ROOT).as_posix()} is up to date.")
        return
    path.write_text(content, encoding="utf-8", newline="\n")
    print(f"Wrote {path.relative_to(page_catalog.EXTENSION_ROOT).as_posix()}.")


if __name__ == "__main__":
    main()
