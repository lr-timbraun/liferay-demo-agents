#!/usr/bin/env python3
"""
Creates or updates one site navigation menu from a navigation menu file, then verifies it.

  python <skill_dir>/scripts/deploy_navigation_menu.py liferay/navigation/<slug>/navigation-menu.json           Deploy and verify.
  python <skill_dir>/scripts/deploy_navigation_menu.py liferay/navigation/<slug>/navigation-menu.json --check   Validate offline.
  python <skill_dir>/scripts/deploy_navigation_menu.py liferay/navigation/<slug>/navigation-menu.json --verify  Compare, write nothing.

Run it from the workspace root. The file format is documented in references/NAVIGATION_MENU_FILE_REFERENCE.md.
The menu is matched by external reference code; its item tree is replaced by the file's on every run.
"""

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda.languages import by_language_id, language_code, language_id
from lda.rest import Liferay, error_text, quote

SITE_API = "/o/headless-admin-site/v1.0/sites"
OBJECTS = "/o/object-admin/v1.0/object-definitions"
PRODUCTS = "/o/headless-commerce-admin-catalog/v1.0/products"
PRODUCT_CLASS = "com.liferay.commerce.product.model.CPDefinition"
TAXONOMY = "/o/headless-admin-taxonomy/v1.0"
ALL_LANGUAGES = {"X-Accept-All-Languages": "true"}  # without it, headless APIs return only one language's name


def friendly_url_title(name):
    """A name as Liferay makes it a friendly URL: lower case, accents dropped, other characters a single hyphen."""
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


ERC = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
LANGUAGE = re.compile(r"^[a-z]{2,3}-[A-Z]{2}$")
ROLES = {"primary": "Primary", "secondary": "Secondary", "social": "Social", "none": None}
ITEM_KEYS = {
    "page": {"type", "erc", "page", "label", "children"},
    "url": {"type", "erc", "url", "label", "newTab", "children"},
    "submenu": {"type", "erc", "label", "children"},
    "content": {"type", "erc", "structure", "object", "item", "space", "site", "label", "children"},
    "product": {"type", "erc", "product", "label", "children"},
    "productCategory": {"type", "erc", "category", "label", "children"},
}
# Category and vocabulary items of Space (or CMS group) taxonomy save, but their links answer 404: Liferay looks the
# category page up in the site or the company, never in a Space (verified on 2026.Q4.3). Product categories live in
# the Global site (catalog-management's categories.json, #392), where the channel's category page opens them.
NO_TAXONOMY_ITEMS = {"category", "vocabulary"}


def slug(value):
    return re.sub(r"[^A-Z0-9]+", "_", str(value).upper()).strip("_")


def label_ok(value):
    if isinstance(value, str):
        return bool(value.strip())
    return isinstance(value, dict) and bool(value) and all(isinstance(k, str) and LANGUAGE.match(k) for k in value)


def validate(data):
    p = []
    if not isinstance(data, dict):
        return ["file: must be a JSON object"]
    for key in data:
        if key not in {"site", "erc", "name", "role", "addNewPages", "items"}:
            p.append(f"file: unknown property '{key}'")
    for key in ("site", "erc"):
        if not isinstance(data.get(key), str) or not ERC.match(data[key]):
            p.append(f"{key}: an external reference code is required")
    if not isinstance(data.get("name"), str) or not data["name"].strip():
        p.append("name: the menu name is required (a plain string)")
    if data.get("role", "none") not in ROLES:
        p.append(f"role: must be one of {list(ROLES)}")
    ercs = set()

    def walk(items, where, depth):
        if not isinstance(items, list):
            p.append(f"{where}: must be a list of items")
            return
        for index, item in enumerate(items):
            w = f"{where}[{index}]"
            if isinstance(item, dict) and item.get("type") in NO_TAXONOMY_ITEMS:
                p.append(
                    f"{w}: [space-site-management.menu-no-vocabulary-items] categories and vocabularies of Space taxonomy cannot be menu items: "
                    "their links lead nowhere; link a page that lists the category's content instead, or use a 'productCategory' item for a "
                    "commerce product category"
                )
                continue
            if not isinstance(item, dict) or item.get("type") not in ITEM_KEYS:
                p.append(f"{w}: needs a 'type' of {list(ITEM_KEYS)}")
                continue
            kind = item["type"]
            for key in item:
                if key not in ITEM_KEYS[kind]:
                    p.append(f"{w}: unknown property '{key}' for a {kind} item (allowed: {sorted(ITEM_KEYS[kind])})")
            if "erc" in item and not (isinstance(item["erc"], str) and ERC.match(item["erc"])):
                p.append(f"{w}.erc: letters, digits, '_' and '-'")
            if kind not in ("page", "product", "productCategory") and not label_ok(item.get("label")):
                p.append(f'{w}.label: required (a string or a map such as {{"en-US": "..."}})')
            if "label" in item and not label_ok(item["label"]):
                p.append(f"{w}.label: must be a string or a map of translations")
            if kind == "page" and not isinstance(item.get("page"), str):
                p.append(f"{w}.page: the page ERC is required")
            if kind == "product" and not isinstance(item.get("product"), str):
                p.append(f"{w}.product: the product ERC is required")  # builder-only
            if kind == "productCategory" and not isinstance(item.get("category"), str):
                p.append(f"{w}.category: the product category ERC is required")  # builder-only
            # Targets inside Liferay are 'page' or 'content' items (references survive renamed pages and new hosts)
            if kind == "url" and not (
                isinstance(item.get("url"), str) and re.match(r"^(https?://|mailto:|tel:)", item["url"])
            ):
                p.append(
                    f"{w}.url: [space-site-management.menu-url-external] an external URL (https://..., mailto: or tel:); link pages and content inside Liferay with a 'page' or 'content' item"
                )
            if kind == "content":
                cms = (
                    all(isinstance(item.get(k), str) for k in ("structure", "item", "space"))
                    and "object" not in item
                    and "site" not in item
                )
                entry = (
                    isinstance(item.get("object"), str)
                    and isinstance(item.get("item"), str)
                    and "structure" not in item
                    and "space" not in item
                )
                if not (cms or entry):
                    p.append(
                        f"{w}: [space-site-management.menu-content-item] a content item needs 'structure', 'item' and 'space' (CMS content) or 'object' and 'item' "
                        "(an object entry; add 'site' for a site-scoped object)"
                    )
            erc = item_erc(data.get("erc", ""), item)
            if erc in ercs:
                p.append(f"{w}: two items resolve to the ERC '{erc}'; give one an explicit 'erc'")
            ercs.add(erc)
            if item.get("children"):
                walk(item["children"], f"{w}.children", depth + 1)

    walk(data.get("items", []), "items", 0)
    return p


def item_erc(menu_erc, item):
    if item.get("erc"):
        return item["erc"]
    name = (
        item.get("page")
        or item.get("product")
        or item.get("category")
        or item.get("item")
        or item.get("url")
        or (
            item["label"]
            if isinstance(item.get("label"), str)
            else next(iter((item.get("label") or {"x": "item"}).values()))
        )
    )
    return f"{menu_erc}_{slug(name)}"[:75]


def item_types(items):
    found = {}
    for item in items or []:
        found[item.get("externalReferenceCode")] = item.get("type")
        found.update(item_types(item.get("navigationMenuItems")))
    return found


def retyped(stored, sent):
    """The ERCs of items that are stored with another type than the file now gives them."""
    old = item_types(stored)
    return {erc for erc, kind in item_types(sent).items() if erc in old and old[erc] != kind}


def without(items, ercs):
    return [
        dict(item, navigationMenuItems=without(item.get("navigationMenuItems"), ercs))
        if item.get("navigationMenuItems")
        else item
        for item in items
        if item.get("externalReferenceCode") not in ercs
    ]


def i18n(value, languages):
    """A label as a translation map for every site language (#545): a string is the same text in each, and a map
    gives a language it lacks its default text. Liferay shows "URL" for a URL item without a name in a language."""
    if isinstance(value, str):
        return {language: value for language in languages}
    return {**names(value, languages, ""), **by_language_id(value)}


def names(translations, languages, fallback):
    """A name in each site language (languages[0] is the site's default): the given translations, and for a language
    they lack, the default language's text (or the first one)."""
    found = by_language_id(translations)
    default = found.get(languages[0]) or next(iter(found.values()), fallback)
    return {language: found.get(language) or default for language in languages}


# The settings that say where an item leads; Liferay fills in the others (ids, titles of pages) itself
TARGET_KEYS = ("externalReferenceCode", "scopeExternalReferenceCode", "url", "useNewTab")


def same(found, expected):
    """Equal, with a true/false that Liferay may return as a string read as the boolean it is."""
    if isinstance(expected, bool) and isinstance(found, str):
        return found.lower() == str(expected).lower()
    return found == expected


def differ(problems, item, field, found, expected):
    """Adds one difference: the item, its field, the value Liferay holds and the value the file asks for."""
    problems.append(f"{item}: {field} is {found!r}, expected {expected!r}")  # builder-only


def item_differences(stored_items, sent_items, item, problems):
    """Compares a stored item list with the one the file sends: the items in order, then each item's type, name,
    target and submenu. A target setting the response leaves out is not compared (a product's is), and neither is
    the name of an item the file gives none (Liferay shows the page's or product's own)."""
    stored_items, sent_items = stored_items or [], sent_items or []
    found = [i.get("externalReferenceCode") for i in stored_items]
    expected = [i.get("externalReferenceCode") for i in sent_items]
    if found != expected:
        differ(problems, item, "items", found, expected)
    stored_by_erc = {i.get("externalReferenceCode"): i for i in stored_items}
    for sent in sent_items:
        erc = sent["externalReferenceCode"]
        stored = stored_by_erc.get(erc)
        if stored is None:
            continue
        where = f"item '{erc}'"
        if stored.get("type") != sent["type"]:
            differ(problems, where, "type", stored.get("type"), sent["type"])
            continue
        if sent.get("useCustomName"):
            names = by_language_id(stored.get("name_i18n")) if stored.get("useCustomName") else {}
            for language, text in sent["name_i18n"].items():
                if names.get(language) != text:
                    differ(problems, where, f"name ({language_code(language)})", names.get(language), text)
        held = stored.get("navigationMenuItemSettings") or {}
        for key, value in (sent.get("navigationMenuItemSettings") or {}).items():
            if key not in TARGET_KEYS or (key not in held and sent["type"] != PRODUCT_CLASS):
                continue
            if not same(held.get(key), value):
                differ(problems, where, key, held.get(key), value)
        item_differences(stored.get("navigationMenuItems"), sent.get("navigationMenuItems"), where, problems)
    return problems


def differences(stored, sent, role):
    """What differs between a stored menu and the body the file sends, one line per difference (empty: they match).
    The deploy run's read-back and --verify both use it. Ids and what Liferay fills in itself are not compared."""
    item = f"navigation menu '{sent['externalReferenceCode']}'"
    problems = []
    if stored.get("name") != sent["name"]:
        differ(problems, item, "name", stored.get("name"), sent["name"])
    if "auto" in stored and not same(stored["auto"], sent["auto"]):
        differ(problems, item, "addNewPages", stored["auto"], sent["auto"])
    if role and stored.get("navigationType") != role:
        differ(problems, item, "role", stored.get("navigationType"), role)
    return item_differences(stored.get("navigationMenuItems"), sent["navigationMenuItems"], item, problems)


class Deployer:
    def __init__(self, liferay, data):
        self.liferay = liferay
        self.data = data
        self.cache = {}
        self.warnings = []

    def require(self, path, what, headers=None):
        if path not in self.cache:
            status, body = self.liferay.get(path, headers=headers) if headers else self.liferay.get(path)
            if status != 200:
                sys.exit(
                    f"Error: [space-site-management.menu-targets-exist] {what} does not exist; deploy it before this menu."
                )
            self.cache[path] = body
        return self.cache[path]

    def build(self, item):
        kind = item["type"]
        entry = {"externalReferenceCode": item_erc(self.data["erc"], item)}
        if item.get("label"):
            entry["name_i18n"] = i18n(item["label"], self.languages())
            entry["useCustomName"] = True
        if kind == "page":
            self.require(
                f"{SITE_API}/{quote(self.data['site'])}/site-pages/{quote(item['page'])}", f"page '{item['page']}'"
            )
            entry.update(
                type="layout", navigationMenuItemSettings={"externalReferenceCode": item["page"], "privatePage": False}
            )
        elif kind == "url":
            entry.update(
                type="url", navigationMenuItemSettings={"url": item["url"], "useNewTab": bool(item.get("newTab"))}
            )
        elif kind == "submenu":
            entry["type"] = "node"
        elif kind == "content":
            source = item.get("structure") or item["object"]
            definition = self.require(
                f"{OBJECTS}/by-external-reference-code/{quote(source)}", f"content structure or object '{source}'"
            )
            rest = definition["restContextPath"]
            scope = item.get("space") or item.get("site")
            if scope:
                self.require(
                    f"{rest}/scopes/{quote(scope)}/by-external-reference-code/{quote(item['item'])}",
                    f"item '{item['item']}' in '{scope}'",
                )
            elif definition.get("scope") != "company":
                sys.exit(
                    f"Error: '{source}' is {definition.get('scope')}-scoped; name the site (or Space) that holds '{item['item']}'."
                )
            else:
                self.require(
                    f"{rest}/by-external-reference-code/{quote(item['item'])}", f"entry '{item['item']}' of '{source}'"
                )
            label = definition["label"].get(definition.get("defaultLanguageId", "en_US")) or next(
                iter(definition["label"].values())
            )
            title = item["label"] if isinstance(item.get("label"), str) else item["item"]
            settings = {
                "className": definition["className"],
                "externalReferenceCode": item["item"],
                "title": title,
                "type": label,
            }
            if scope:
                settings["scopeExternalReferenceCode"] = scope
            entry.update(type=definition["className"], navigationMenuItemSettings=settings)
        elif kind == "product":
            product = self.require(
                f"{PRODUCTS}/by-externalReferenceCode/{quote(item['product'])}", f"product '{item['product']}'"
            )
            translations = by_language_id(product.get("name"))
            title = (
                item["label"]
                if isinstance(item.get("label"), str)
                else translations.get(self.default_language()) or next(iter(translations.values()), item["product"])
            )
            if not item.get("label"):
                # Liferay shows a product item's title, one name for every language (2026.Q4.3): the item gets the
                # product's name in each site language instead (#545).
                entry["name_i18n"] = names(translations, self.languages(), item["product"])
                entry["useCustomName"] = True
            # The product ERC is resolved company-wide: no scope.
            entry.update(
                type=PRODUCT_CLASS,
                navigationMenuItemSettings={
                    "className": PRODUCT_CLASS,
                    "externalReferenceCode": item["product"],
                    "title": title,
                    "type": "Product",
                },
            )
            self.products = True
        elif kind == "productCategory":
            site = self.global_site()
            category = self.require(
                f"{TAXONOMY}/sites/{site['id']}/taxonomy-categories/by-external-reference-code/{quote(item['category'])}",
                f"product category '{item['category']}' (catalog-management's categories.json, in the Global site)",
                headers=ALL_LANGUAGES,
            )
            # Liferay's own category item links the category's display page template (/v/<vocabulary>/<category>),
            # which answers 404 for a product category (2026.Q4.3). The storefront opens it at the commerce
            # category URL, /g/<category> (Liferay's default separator), on the channel's category page; the item
            # links that path in this site.
            if not item.get("label"):
                # A URL item has no name of its own: without one in a language, Liferay shows "URL" there (#545)
                entry["name_i18n"] = names(
                    category.get("name_i18n") or {self.default_language(): category.get("name")},
                    self.languages(),
                    item["category"],
                )
                entry["useCustomName"] = True
            entry.update(
                type="url",
                navigationMenuItemSettings={
                    "url": f"/web{self.site_path()}/g/{self.category_url_title(category, item['category'])}",
                    "useNewTab": False,
                },
            )
        if item.get("children"):
            entry["navigationMenuItems"] = [self.build(child) for child in item["children"]]
        return entry

    def category_url_title(self, category, erc):
        """The category's URL title in its storefront URL /g/<title>.

        2026.Q3 and later return it as friendlyUrlPath. The 2026.Q1 LTS does not (#578): there it is the category's
        name in the default language, normalized as Liferay normalizes friendly URLs; the category page must
        answer at it.
        """
        if category.get("friendlyUrlPath"):
            return category["friendlyUrlPath"]
        title = friendly_url_title(category.get("name") or "")
        path = f"/web{self.site_path()}/g/{title}"
        if not title or self.liferay.get(path)[0] != 200:
            sys.exit(  # builder-only
                f"Error: product category '{erc}': this Liferay does not return its URL, and its page does not "
                f"answer at {path}; link it with a url item to the address the storefront shows for it."
            )
        return title

    def global_site(self):
        return self.require("/o/headless-admin-user/v1.0/sites/by-friendly-url-path/global", "the Global site")

    def site(self):
        return self.require(f"{SITE_API}/{quote(self.data['site'])}", f"site '{self.data['site']}'")

    def default_language(self):
        return language_id(self.site().get("defaultLanguageId") or "en_US")

    def languages(self):
        """The site's languages as language IDs, its default language first."""
        found = [self.default_language()]
        for code in self.site().get("locales") or []:
            if language_id(code) not in found:
                found.append(language_id(code))
        return found

    def site_path(self):
        return self.require(f"{SITE_API}/{quote(self.data['site'])}", f"site '{self.data['site']}'")["friendlyUrlPath"]

    def check_product_display_page(self):
        """Liferay links a product item only when the site has a default display page template for products."""
        status, data = self.liferay.get(f"{SITE_API}/{quote(self.data['site'])}/display-page-templates?pageSize=500")
        templates = (data or {}).get("items", []) if status == 200 else []
        if not any(
            (t.get("contentTypeReference") or {}).get("className") == PRODUCT_CLASS and t.get("markedAsDefault")
            for t in templates
        ):
            self.warnings.append(
                f"[space-site-management.menu-product-display-page] site '{self.data['site']}' has no default display page template for "
                "products: Liferay shows product items without a link and hides them from menus until one exists"
            )

    def body(self):
        """The menu as the deploy sends it, every target looked up in Liferay (reads only)."""
        d = self.data
        self.require(f"{SITE_API}/{quote(d['site'])}", f"site '{d['site']}'")
        self.products = False
        body = {
            "externalReferenceCode": d["erc"],
            "name": d["name"],
            "auto": bool(d.get("addNewPages")),
            "navigationMenuItems": [self.build(item) for item in d.get("items") or []],
        }
        role = ROLES[d.get("role", "none")]
        if role:
            body["navigationType"] = role
        self.path = f"{SITE_API}/{quote(d['site'])}/navigation-menus/{quote(d['erc'])}"
        return body

    def expect(self):
        """--verify: builds what the deploy would send and runs its read-only checks, without sending it."""
        self.sent = self.body()
        if self.products:
            self.check_product_display_page()

    def deploy(self):
        d = self.data
        body = self.body()
        # Liferay updates a stored item by its ERC but keeps its type (2026.Q4.3): an item whose type changed is
        # removed by a first PUT without it, so that the second PUT creates it anew.
        status, stored = self.liferay.get(self.path)
        changed = retyped(stored.get("navigationMenuItems"), body["navigationMenuItems"]) if status == 200 else set()
        if changed:
            first = dict(body, navigationMenuItems=without(body["navigationMenuItems"], changed))
            status, saved = self.liferay.request("PUT", self.path, first)
            if status not in (200, 201):
                sys.exit(
                    f"Error: Liferay rejected navigation menu '{d['erc']}' (HTTP {status}): {error_text(saved)}"
                )  # builder-only
            print(f"{len(changed)} items of navigation menu '{d['erc']}' change their type and are created anew.")
        status, saved = self.liferay.request("PUT", self.path, body)
        if status not in (200, 201):
            sys.exit(f"Error: Liferay rejected navigation menu '{d['erc']}' (HTTP {status}): {error_text(saved)}")
        self.sent = body
        print(f"Navigation menu '{d['erc']}' (id {saved.get('id')}) saved on site '{d['site']}'.")
        if self.products:
            self.check_product_display_page()

    def verify(self):
        status, stored = self.liferay.get(self.path)
        if status != 200 or not isinstance(stored, dict):
            menu, site = self.data["erc"], self.data["site"]
            return [f"navigation menu '{menu}' does not exist on site '{site}'"]  # builder-only
        return differences(stored, self.sent, ROLES[self.data.get("role", "none")])


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", help="the navigation menu file (liferay/navigation/<slug>/navigation-menu.json)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="validate the file offline, without Liferay")
    mode.add_argument("--verify", action="store_true", help="compare Liferay with the file and write nothing")
    args = parser.parse_args()
    try:
        data = json.loads(Path(args.file).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        sys.exit(f"Error: cannot read {args.file}: {error}")
    problems = validate(data)
    if problems:
        print(f"Error: {args.file} has {len(problems)} problem(s):")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    if args.check:
        print(f"OK: {args.file} is valid (menu '{data['erc']}'). Liferay was not contacted.")
        return
    deployer = Deployer(Liferay(), data)
    if args.verify:
        deployer.expect()
    else:
        deployer.deploy()
    problems = deployer.verify()
    for warning in deployer.warnings:
        print(f"Warning: {warning}")
    if problems:
        heading = "differs from the file" if args.verify else "was sent but does not match the file"
        print(f"Error: navigation menu '{data['erc']}' {heading} in {len(problems)} point(s):")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    if args.verify:
        print(f"Navigation menu '{data['erc']}' on site '{data['site']}' matches {args.file}. Nothing was changed.")
        return
    print(
        f'Navigation menu \'{data["erc"]}\' deployed and verified. Show it on a page with {{"menu": "{data["erc"]}"}} in a layout file.'
    )


if __name__ == "__main__":
    main()
