#!/usr/bin/env python3
"""
Creates or updates the product categories of a commerce catalog from a product categories file: one vocabulary
with its category tree in the Global site. Then verifies the result.

  python <skill_dir>/scripts/deploy_product_categories.py liferay/commerce/<slug>/categories.json           Deploy and verify.
  python <skill_dir>/scripts/deploy_product_categories.py liferay/commerce/<slug>/categories.json --check   Validate offline.
  python <skill_dir>/scripts/deploy_product_categories.py liferay/commerce/<slug>/categories.json --verify  Compare, write nothing.

Run it from the workspace root, before the catalog that uses the categories (its categoryVocabulary). The file
format is documented in references/PRODUCT_CATEGORIES_FILE_REFERENCE.md. Everything is matched by external
reference code, so running the file again updates in place.

Why Global: a storefront category page (/web/<site>/g/<category>) opens only for categories of the Global site.
Commerce looks the category's friendly URL up in the company group (AssetCategoryAssetDisplayPageFriendlyURLResolver);
categories of a Space or of the CMS group answer 404 there (verified on 2026.Q4.3, #392). All other taxonomy lives
in the CMS group (liferay-content).

Visibility: Global categories are not visible to guests and buyers by default, and their category page answers 404
for them. guestView (default true) gives Guest and User VIEW on this vocabulary and its categories only, not on
the rest of Global.
"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda.guest import viewers, with_view, without_view
from lda.rest import Liferay, error_text, quote

TAXONOMY = "/o/headless-admin-taxonomy/v1.0"
SITES = "/o/headless-admin-user/v1.0/sites"
ERC = re.compile(r"^[A-Z][A-Z0-9_]*$")
LANGUAGE = re.compile(r"^[a-z]{2,3}-[A-Z]{2}$")
VIEW_ROLES = ("Guest", "User")


def text_map(value, where, problems, default, required=True):
    if value is None:
        if required:
            problems.append(f"{where}: is required")  # builder-only
        return
    if isinstance(value, str) and value.strip():
        return
    if not isinstance(value, dict) or not value or not all(isinstance(k, str) and LANGUAGE.match(k) for k in value):
        problems.append(
            f'{where}: must be a string or a map of translations such as {{"en-US": "..."}}'
        )  # builder-only
    elif default not in value:
        problems.append(f"{where}: needs a value in the default language '{default}'")  # builder-only


def validate(data):
    problems = []
    if not isinstance(data, dict):
        return ["file: must be a JSON object"]
    for key in data:
        if key not in {"defaultLanguage", "vocabulary", "categories", "guestView"}:
            problems.append(f"file: unknown property '{key}'")  # builder-only
    default = data.get("defaultLanguage", "en-US")
    if not isinstance(default, str) or not LANGUAGE.match(default):
        problems.append("defaultLanguage: must be a language code such as 'en-US'")  # builder-only
    if "guestView" in data and not isinstance(data["guestView"], bool):
        problems.append("guestView: must be true or false")  # builder-only
    vocabulary = data.get("vocabulary")
    if not isinstance(vocabulary, dict):
        problems.append("vocabulary: is required (an object with erc and name)")  # builder-only
        vocabulary = {}
    for key in vocabulary:
        if key not in {"erc", "name", "description"}:
            problems.append(f"vocabulary: unknown property '{key}'")  # builder-only
    if (
        not isinstance(vocabulary.get("erc"), str)
        or not ERC.match(vocabulary["erc"])
        or vocabulary["erc"].startswith("L_")
    ):
        problems.append(
            "vocabulary.erc: [catalog-management.product-category-erc] must be uppercase letters, digits and '_' ('L_' is reserved)"
        )
    text_map(vocabulary.get("name"), "vocabulary.name", problems, default)
    text_map(vocabulary.get("description"), "vocabulary.description", problems, default, required=False)
    categories = data.get("categories")
    if not isinstance(categories, list) or not categories:
        problems.append("categories: must be a non-empty list")  # builder-only
        categories = []
    seen = set()
    for index, category in enumerate(categories):
        where = f"categories[{index}]"
        if not isinstance(category, dict):
            problems.append(f"{where}: must be an object")  # builder-only
            continue
        for key in category:
            if key not in {"erc", "parent", "name", "description"}:
                problems.append(f"{where}: unknown property '{key}'")  # builder-only
        if not isinstance(category.get("erc"), str) or not ERC.match(category["erc"]):
            problems.append(
                f"{where}.erc: [catalog-management.product-category-erc] must be uppercase letters, digits and '_'"
            )
        elif category["erc"] in seen:
            problems.append(f"{where}.erc: '{category['erc']}' is defined twice")  # builder-only
        if category.get("parent") is not None and category["parent"] not in seen:
            problems.append(
                f"{where}.parent: [catalog-management.product-category-parents-first] '{category['parent']}' must be a category listed before this one"
            )
        text_map(category.get("name"), f"{where}.name", problems, default)
        text_map(category.get("description"), f"{where}.description", problems, default, required=False)
        seen.add(category.get("erc"))
    return problems


def i18n(value, default):
    return {default: value} if isinstance(value, str) else (value or {})


def global_site(liferay):
    """The Global site (the company group): its id and external reference code."""
    status, site = liferay.get(f"{SITES}/by-friendly-url-path/global")
    if status != 200 or not isinstance(site, dict):
        sys.exit(f"Error: the Global site cannot be read (HTTP {status}): {error_text(site)}")  # builder-only
    return site


class Deployer:
    def __init__(self, liferay, data):
        self.liferay = liferay
        self.data = data
        self.default = data.get("defaultLanguage", "en-US")
        self.guest_view = data.get("guestView", True)

    def call(self, method, path, body=None, what=""):
        status, data = self.liferay.request(method, path, body)
        if status not in (200, 201, 204):
            sys.exit(f"Error: {what} failed (HTTP {status}): {error_text(data)}")  # builder-only
        return data

    def deploy(self):
        site = global_site(self.liferay)
        self.site_id = site["id"]
        v = self.data["vocabulary"]
        names = i18n(v["name"], self.default)
        body = {
            "externalReferenceCode": v["erc"],
            "name": names.get(self.default),
            "name_i18n": names,
            "description_i18n": i18n(v.get("description"), self.default),
            "visibilityType": "PUBLIC",
            "multiValued": True,
            "assetTypes": [{"type": "AllAssetTypes", "subtype": "AllAssetSubtypes", "typeId": 0, "required": False}],
        }
        self.vocabulary_path = (
            f"{TAXONOMY}/sites/{self.site_id}/taxonomy-vocabularies/by-external-reference-code/{quote(v['erc'])}"
        )
        vocabulary = self.call("PUT", self.vocabulary_path, body, f"saving vocabulary '{v['erc']}'")
        self.vocabulary_id = vocabulary["id"]
        print(f"Vocabulary '{v['erc']}' (id {self.vocabulary_id}) saved in the Global site.")

        ids = {}
        for category in self.data["categories"]:
            names = i18n(category["name"], self.default)
            body = {
                "externalReferenceCode": category["erc"],
                "name": names.get(self.default) or next(iter(names.values())),
                "name_i18n": names,
                "description_i18n": i18n(category.get("description"), self.default),
            }
            path = self.category_path(category["erc"])
            if self.liferay.get(path)[0] == 200:
                saved = self.call("PUT", path, body, f"updating category '{category['erc']}'")
            elif category.get("parent"):
                # PUT ignores the parent when creating, so children are created under their parent.
                saved = self.call(
                    "POST",
                    f"{TAXONOMY}/taxonomy-categories/{ids[category['parent']]}/taxonomy-categories",
                    body,
                    f"creating category '{category['erc']}'",
                )
            else:
                saved = self.call(
                    "POST",
                    f"{TAXONOMY}/taxonomy-vocabularies/{self.vocabulary_id}/taxonomy-categories",
                    body,
                    f"creating category '{category['erc']}'",
                )
            ids[category["erc"]] = saved["id"]
        self.category_ids = ids
        print(f"{len(ids)} categories saved: " + ", ".join(f"{erc} ({cid})" for erc, cid in ids.items()))

        changed = 0
        for path in self.own_paths():
            permissions = self.call("GET", f"{path}/permissions", what=f"reading the permissions of {path}")
            update = with_view(permissions, VIEW_ROLES) if self.guest_view else without_view(permissions, VIEW_ROLES)
            if update is not None:
                self.call("PUT", f"{path}/permissions", update, f"saving the permissions of {path}")
                changed += 1
        roles = " and ".join(VIEW_ROLES)
        if changed:
            state = "granted on" if self.guest_view else "removed from"
            print(f"{roles} VIEW {state} {changed} of the vocabulary and its categories.")
        else:
            print(f"{roles} VIEW unchanged.")

    def category_path(self, erc):
        return f"{TAXONOMY}/taxonomy-vocabularies/{self.vocabulary_id}/taxonomy-categories/by-external-reference-code/{quote(erc)}"

    def own_paths(self):
        return [f"{TAXONOMY}/taxonomy-vocabularies/{self.vocabulary_id}"] + [
            f"{TAXONOMY}/taxonomy-categories/{cid}" for cid in self.category_ids.values()
        ]

    def name_differences(self, item, stored, expected):
        """The stored name against the file's: name_i18n when Liferay sends it, else the name in one language, which
        must then be one of the file's translations."""
        names = i18n(expected, self.default)
        held = stored.get("name_i18n")
        if isinstance(held, dict) and held:
            return [
                f"{item}: name ({key}) is {held.get(key)!r}, expected {value!r}"
                for key, value in names.items()
                if held.get(key) != value
            ]
        if stored.get("name") in names.values():
            return []
        return [f"{item}: name is {stored.get('name')!r}, expected {names.get(self.default)!r}"]

    def verify(self):
        """The deploy run's read-back and --verify: reads the vocabulary and its categories by ERC, compares names,
        parents and Guest and User VIEW, and writes nothing. Ids and dates are not compared."""
        v = self.data["vocabulary"]
        if not hasattr(self, "vocabulary_path"):
            # --verify: no deploy ran, so the paths and ids are read instead
            self.site_id = global_site(self.liferay)["id"]
            self.vocabulary_path = (
                f"{TAXONOMY}/sites/{self.site_id}/taxonomy-vocabularies/by-external-reference-code/{quote(v['erc'])}"
            )
        status, vocabulary = self.liferay.get(self.vocabulary_path)
        if status != 200 or not isinstance(vocabulary, dict):
            return [f"vocabulary '{v['erc']}' does not exist in the Global site"]  # builder-only
        self.vocabulary_id = vocabulary["id"]
        problems = self.name_differences(f"vocabulary '{v['erc']}'", vocabulary, v["name"])
        ids = {}
        for category in self.data["categories"]:
            status, stored = self.liferay.get(self.category_path(category["erc"]))
            if status != 200:
                problems.append(f"category '{category['erc']}' cannot be read back")  # builder-only
                continue
            ids[category["erc"]] = stored["id"]
            problems += self.name_differences(f"category '{category['erc']}'", stored, category["name"])
            parent = (stored.get("parentTaxonomyCategory") or {}).get("externalReferenceCode")
            if parent != category.get("parent"):
                problems.append(  # builder-only
                    f"category '{category['erc']}' is below {parent or 'the vocabulary'}, expected {category.get('parent') or 'the vocabulary'}"
                )
        self.category_ids = ids
        for path in self.own_paths():
            held = viewers(self.liferay.get(f"{path}/permissions")[1]) & set(VIEW_ROLES)
            if self.guest_view and held != set(VIEW_ROLES):
                problems.append(f"{path}: {', '.join(sorted(set(VIEW_ROLES) - held))} cannot view it")  # builder-only
            if not self.guest_view and held:
                problems.append(f"{path}: {', '.join(sorted(held))} can still view it")  # builder-only
        return problems


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", help="the product categories file (liferay/commerce/<slug>/categories.json)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="validate the file offline, without Liferay")
    mode.add_argument("--verify", action="store_true", help="compare Liferay with the file and write nothing")
    args = parser.parse_args()
    try:
        data = json.loads(Path(args.file).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        sys.exit(f"Error: cannot read {args.file}: {error}")  # builder-only
    problems = validate(data)
    if problems:
        print(f"Error: {args.file} has {len(problems)} problem(s):")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    if args.check:
        print(f"OK: {args.file} is valid ({len(data['categories'])} categories). Liferay was not contacted.")
        return
    deployer = Deployer(Liferay(), data)
    if not args.verify:
        deployer.deploy()
    problems = deployer.verify()
    erc = data["vocabulary"]["erc"]
    if problems:
        heading = "differ from the file" if args.verify else "were sent but do not match the file"
        print(f"Error: the product categories of vocabulary '{erc}' {heading} in {len(problems)} point(s):")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    if args.verify:
        print(
            f"Product categories of vocabulary '{erc}' match {args.file} ({len(data['categories'])} categories). "
            "Nothing was changed."
        )
        return
    print(
        f"Product categories deployed and verified ({len(data['categories'])} categories in vocabulary "
        f"'{data['vocabulary']['erc']}' of the Global site). Catalog files name the vocabulary as categoryVocabulary."
    )


if __name__ == "__main__":
    main()
