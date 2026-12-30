#!/usr/bin/env python3
"""
Creates or updates taxonomy in the CMS from a taxonomy file: one vocabulary with its category tree, and/or tags,
made available to all Spaces or to the Spaces the file lists. Then verifies the result.

  python <skill_dir>/scripts/deploy_taxonomy.py liferay/taxonomy/<slug>/taxonomy.json           Deploy and verify.
  python <skill_dir>/scripts/deploy_taxonomy.py liferay/taxonomy/<slug>/taxonomy.json --check   Validate offline.
  python <skill_dir>/scripts/deploy_taxonomy.py liferay/taxonomy/<slug>/taxonomy.json --verify  Compare, write nothing.

Run it from the workspace root. The file format is documented in references/TAXONOMY_FILE_REFERENCE.md.
Everything is matched by external reference code, so running the file again updates in place.

Why the CMS group (#291): the CMS editor's category picker and "Add Categories With AI" list a Space's categories
with GET /asset-libraries/<Space group>/taxonomy-categories, which returns only vocabularies of the CMS group (key
CMS, ERC L_CMS) that are made available to the Space through assetLibraries. Vocabularies inside a Space are never
offered there. The CMS's own Categorization screen stores vocabularies and tags the same way: assetLibraries []
means all Spaces (read back as [{"id": -1}]), otherwise the listed Spaces (verified on 2026.Q4.3).

Visibility: categories created through the API carry only Owner and CMS Administrator, so editors who are Space
members (not CMS administrators) see none in the picker. The CMS screens give every new vocabulary and category its
own VIEW grants; this script does the same on the vocabulary and every category of it (also those editors added):
User VIEW always, Guest VIEW when guestView is true (the default for a public vocabulary), removed when false.
"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import names
from lda.guest import viewers, with_view, without_view
from lda.languages import language_code
from lda.rest import Liferay, error_text, quote

TAXONOMY = "/o/headless-admin-taxonomy/v1.0"
OBJECTS = "/o/object-admin/v1.0/object-definitions"
SPACES = "/o/headless-asset-library/v1.0/asset-libraries"
ERC = re.compile(r"^[A-Z][A-Z0-9_]*$")
LANGUAGE = re.compile(r"^[a-z]{2,3}-[A-Z]{2}$")
CMS = "L_CMS"  # ERC of the CMS group (group key CMS, friendly URL /cms)
ALL_SPACES = -1  # how Liferay reads back a vocabulary or tag available in all Spaces
EDITORS = "User"  # every signed-in user, editors included: Space roles do not reach items of the CMS group
GUEST = "Guest"
# Without it the taxonomy APIs return a name or description in one language only, without name_i18n.
ALL_LANGUAGES = {"X-Accept-All-Languages": "true"}


def text_map(value, where, problems, default, required=True):
    if value is None:
        if required:
            problems.append(f"{where}: is required")
        return
    if isinstance(value, str) and value.strip():
        return
    if not isinstance(value, dict) or not value or not all(isinstance(k, str) and LANGUAGE.match(k) for k in value):
        problems.append(f'{where}: must be a string or a map of translations such as {{"en-US": "..."}}')
    elif default not in value:
        problems.append(f"{where}: needs a value in the default language '{default}'")


def name_rule(value, where, problems, check):
    """Liferay's naming rule for every translation of a name (lda.names)."""
    for language, text in ({"": value} if isinstance(value, str) else value if isinstance(value, dict) else {}).items():
        problem = check(text) if isinstance(text, str) and text.strip() else None
        if problem:
            at = f"{where}[{language}]" if language else where
            problems.append(f"{at}: [liferay-content.taxonomy-names] '{text}' {problem}")


def validate(data):
    problems = []
    if not isinstance(data, dict):
        return ["file: must be a JSON object"]
    for key in data:
        if key == "space":
            problems.append(
                "space: [liferay-content.taxonomy-in-cms] taxonomy lives in the CMS, not in a Space: list the Spaces "
                "that may use it in 'spaces', or leave 'spaces' out for all Spaces"
            )
        elif key not in {"spaces", "defaultLanguage", "vocabulary", "categories", "tags", "guestView"}:
            problems.append(f"file: unknown property '{key}'")
    spaces = data.get("spaces")
    if spaces is not None and (
        not isinstance(spaces, list)
        or not spaces
        or not all(isinstance(s, str) and ERC.match(s) for s in spaces)
        or len(set(spaces)) != len(spaces)
    ):
        problems.append("spaces: must be a list of distinct Space ERCs; leave it out for all Spaces")  # builder-only
    if "vocabulary" not in data and "tags" not in data:
        problems.append("file: needs a 'vocabulary', 'tags', or both")
    if "guestView" in data and not isinstance(data["guestView"], bool):
        problems.append("guestView: must be true or false")
    elif data.get("guestView") is True and (data.get("vocabulary") or {}).get("visibility") == "internal":
        problems.append(
            "guestView: [liferay-content.internal-vocabulary-editors-only] an internal vocabulary is for editors only; make it public or leave guestView out"
        )
    default = data.get("defaultLanguage", "en-US")
    if not isinstance(default, str) or not LANGUAGE.match(default):
        problems.append("defaultLanguage: must be a language code such as 'en-US'")
    vocabulary = data.get("vocabulary")
    if vocabulary is not None:
        if not isinstance(vocabulary, dict):
            problems.append("vocabulary: must be an object")
            vocabulary = {}
        for key in vocabulary:
            if key not in {"erc", "name", "description", "visibility", "multiValued", "contentTypes"}:
                problems.append(f"vocabulary: unknown property '{key}'")
        if (
            not isinstance(vocabulary.get("erc"), str)
            or not ERC.match(vocabulary["erc"])
            or vocabulary["erc"].startswith("L_")
        ):
            problems.append(
                "vocabulary.erc: [liferay-content.taxonomy-erc-format] must be uppercase letters, digits and '_' ('L_' is reserved)"
            )
        text_map(vocabulary.get("name"), "vocabulary.name", problems, default)
        name_rule(vocabulary.get("name"), "vocabulary.name", problems, names.vocabulary_name_problem)
        text_map(vocabulary.get("description"), "vocabulary.description", problems, default, required=False)
        if vocabulary.get("visibility", "public") not in ("public", "internal"):
            problems.append("vocabulary.visibility: must be 'public' or 'internal'")
        if not isinstance(vocabulary.get("multiValued", True), bool):
            problems.append("vocabulary.multiValued: must be true or false")
        for index, entry in enumerate(vocabulary.get("contentTypes") or []):
            if (
                not isinstance(entry, dict)
                or not isinstance(entry.get("type"), str)
                or not ERC.match(entry["type"])
                or not isinstance(entry.get("required", False), bool)
            ):
                problems.append(
                    f'vocabulary.contentTypes[{index}]: must be {{"type": "<structure or object ERC>", "required": false}}'
                )
    seen = set()
    sibling_names = {}
    for index, category in enumerate(data.get("categories") or []):
        where = f"categories[{index}]"
        if vocabulary is None:
            problems.append(f"{where}: categories need a vocabulary")
            break
        if not isinstance(category, dict):
            problems.append(f"{where}: must be an object")
            continue
        for key in category:
            if key not in {"erc", "parent", "name", "description"}:
                problems.append(f"{where}: unknown property '{key}'")
        if not isinstance(category.get("erc"), str) or not ERC.match(category["erc"]):
            problems.append(
                f"{where}.erc: [liferay-content.taxonomy-erc-format] must be uppercase letters, digits and '_'"
            )
        elif category["erc"] in seen:
            problems.append(f"{where}.erc: '{category['erc']}' is defined twice")
        if category.get("parent") is not None and category["parent"] not in seen:
            problems.append(
                f"{where}.parent: [liferay-content.categories-parents-first] '{category['parent']}' must be a category listed before this one"
            )
        text_map(category.get("name"), f"{where}.name", problems, default)
        name_rule(category.get("name"), f"{where}.name", problems, names.category_name_problem)
        # AssetCategoryLocalServiceImpl.validate: a name is unique among the categories of one parent (HTTP 409).
        for language, text in i18n(category.get("name"), default).items():
            if isinstance(text, str) and text.strip():
                key = (category.get("parent"), language, text[: names.CATEGORY_NAME_MAX_LENGTH])
                if key in sibling_names:
                    problems.append(
                        f"{where}.name: [liferay-content.taxonomy-names] '{text}' is already the name of category "
                        f"'{sibling_names[key]}' under the same parent; Liferay refuses two categories of one parent "
                        "with the same name"
                    )
                else:
                    sibling_names[key] = category.get("erc")
        text_map(category.get("description"), f"{where}.description", problems, default, required=False)
        seen.add(category.get("erc"))
    tags = data.get("tags")
    if tags is not None and (
        not isinstance(tags, list)
        or not tags
        or not all(isinstance(n, str) and n.strip() and n == n.lower() for n in tags)
    ):
        problems.append("tags: [liferay-content.tags-lowercase] must be a list of lowercase tag names")
    for index, tag in enumerate(tags if isinstance(tags, list) else []):
        problem = names.tag_problem(tag) if isinstance(tag, str) and tag.strip() else None
        if problem:
            problems.append(f"tags[{index}]: [liferay-content.tag-names] '{tag}' {problem}")
    return problems


def i18n(value, default):
    return {default: value} if isinstance(value, str) else (value or {})


def tag_erc(name):
    return "TAG_" + re.sub(r"[^A-Z0-9]+", "_", name.upper()).strip("_")


def guest_view(data):
    """What the file says about guest visibility of the vocabulary: guestView when given, else true for a public
    vocabulary (visitors see its categories, e.g. in facets) and None (leave Guest as it is) otherwise."""
    if "guestView" in data:
        return data["guestView"]
    vocabulary = data.get("vocabulary")
    if vocabulary is not None and vocabulary.get("visibility", "public") == "public":
        return True
    return None


def libraries(spaces):
    """The vocabulary's or tag's assetLibraries: the listed Spaces, or [] for all Spaces (also those created later),
    as the CMS's Categorization screen sends it."""
    return [{"externalReferenceCode": space} for space in spaces or []]


def stored_spaces(item):
    """The Spaces a vocabulary or tag is available to, as read back: None for all Spaces, else a set of Space ERCs."""
    entries = item.get("assetLibraries") or []
    if any(entry.get("id") == ALL_SPACES for entry in entries):
        return None
    return {entry.get("externalReferenceCode") for entry in entries}


def view_update(permissions, guest_view):
    """The permission list for a PUT that gives editors (User) VIEW and Guest VIEW as guestView says (true adds,
    false removes, None leaves it), or None when nothing changes."""
    add = [EDITORS] + ([GUEST] if guest_view is True else [])
    update = with_view(permissions, add)
    if guest_view is False:
        update = without_view({"items": update} if update is not None else permissions, [GUEST]) or update
    return update


def translation_differences(item, what, stored, plain, wanted, default):
    """One line per translation of a name or description that differs from the file. stored is Liferay's
    translation map (keys en-US or en_US); plain is the value in the default language, compared alone when Liferay
    sends no map. Translations the file does not give are not compared."""
    held = {language_code(k): v for k, v in stored.items()} if isinstance(stored, dict) and stored else None
    problems = []
    for language, text in wanted.items():
        if held is None and language != default:
            continue
        found = plain if held is None else held.get(language)
        if (found or "") != text:
            problems.append(f"{item}: {what} [{language}] is {found!r}, expected {text!r}")  # builder-only
    return problems


def view_problems(path, permissions, guest_view):
    held = viewers(permissions)
    problems = []
    if EDITORS not in held:
        problems.append(f"{path}: editors (User) cannot view it")  # builder-only
    if guest_view is True and GUEST not in held:
        problems.append(f"{path}: Guest cannot view it")  # builder-only
    if guest_view is False and GUEST in held:
        problems.append(f"{path}: Guest can still view it")  # builder-only
    return problems


class Deployer:
    def __init__(self, liferay, data):
        self.liferay = liferay
        self.data = data
        self.default = data.get("defaultLanguage", "en-US")
        self.spaces = data.get("spaces")
        self.guest_view = guest_view(data)
        self.type_ids = []
        self.category_ids = {}

    def call(self, method, path, body=None, what=""):
        status, data = self.liferay.request(method, path, body)
        if status not in (200, 201, 204):
            sys.exit(f"Error: {what} failed (HTTP {status}): {error_text(data)}")
        return data

    def all_pages(self, path):
        """Every item of a list endpoint (path without page parameters)."""
        items, page = [], 1
        joiner = "&" if "?" in path else "?"
        while True:
            data = self.call("GET", f"{path}{joiner}page={page}&pageSize=500", what=f"reading {path}")
            items += data.get("items") or []
            if page >= (data.get("lastPage") or 1):
                return items
            page += 1

    def deploy(self):
        for space in self.spaces or []:
            if self.liferay.get(f"{SPACES}/{quote(space)}")[0] != 200:
                sys.exit(f"Error: space '{space}' does not exist; deploy its site file before this taxonomy.")
        where = f"spaces {', '.join(self.spaces)}" if self.spaces else "all Spaces"
        if "vocabulary" in self.data:
            self.deploy_vocabulary(where)
        if "tags" in self.data:
            for name in self.data["tags"]:
                erc = tag_erc(name)
                # A tag with this name that an item created earlier is adopted (it gets the ERC), not duplicated.
                self.call(
                    "PUT",
                    self.tag_path(erc),
                    {"externalReferenceCode": erc, "name": name, "assetLibraries": libraries(self.spaces)},
                    f"saving tag '{name}'",
                )
            print(f"{len(self.data['tags'])} tags saved in the CMS for {where}.")

    def tag_path(self, erc):
        return f"{TAXONOMY}/sites/{CMS}/keywords/by-external-reference-code/{quote(erc)}"

    def content_type(self, entry):
        """Liferay identifies a content type in a vocabulary by its label in the default language."""
        status, definition = self.liferay.get(f"{OBJECTS}/by-external-reference-code/{quote(entry['type'])}")
        if status != 200:
            sys.exit(
                f"Error: [liferay-content.content-types-exist] content type '{entry['type']}' does not exist; deploy the structure or object first."
            )
        if not definition.get("enableCategorization", False):
            sys.exit(f"Error: '{entry['type']}' does not allow categories (enableCategorization is off).")
        label = definition["label"].get(definition.get("defaultLanguageId", "en_US")) or next(
            iter(definition["label"].values())
        )
        return {"type": label, "subtype": "AllAssetSubtypes", "typeId": 0, "required": bool(entry.get("required"))}

    def vocabulary_body(self, types):
        v = self.data["vocabulary"]
        translations = i18n(v["name"], self.default)
        return {
            "externalReferenceCode": v["erc"],
            "name": translations.get(self.default),
            "name_i18n": translations,
            "description_i18n": i18n(v.get("description"), self.default),
            "visibilityType": v.get("visibility", "public").upper(),
            "multiValued": v.get("multiValued", True),
            "assetTypes": types,
            "assetLibraries": libraries(self.spaces),
        }

    def vocabulary_types(self):
        """The vocabulary's content types as Liferay takes them (reads the structures or objects, changes nothing);
        also sets the vocabulary's path and the types verify() expects."""
        v = self.data["vocabulary"]
        types = [self.content_type(t) for t in v.get("contentTypes") or []] or [
            {"type": "AllAssetTypes", "subtype": "AllAssetSubtypes", "typeId": 0, "required": False}
        ]
        self.vocabulary_path = (
            f"{TAXONOMY}/sites/{CMS}/taxonomy-vocabularies/by-external-reference-code/{quote(v['erc'])}"
        )
        self.expected_types = {t["type"] for t in types}
        return types

    def deploy_vocabulary(self, where):
        v = self.data["vocabulary"]
        types = self.vocabulary_types()
        vocabulary = self.call(
            "PUT", self.vocabulary_path, self.vocabulary_body(types), f"saving vocabulary '{v['erc']}'"
        )
        self.vocabulary_id = vocabulary["id"]
        print(f"Vocabulary '{v['erc']}' (id {self.vocabulary_id}) saved in the CMS for {where}.")

        ids = {}
        for category in self.data.get("categories") or []:
            translations = i18n(category["name"], self.default)
            body = {
                "externalReferenceCode": category["erc"],
                "name": translations.get(self.default) or next(iter(translations.values())),
                "name_i18n": translations,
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
        if ids:
            print(f"{len(ids)} categories saved: " + ", ".join(f"{erc} ({cid})" for erc, cid in ids.items()))
        self.category_ids = ids

        changed = 0
        for path in self.own_paths():
            permissions = self.call("GET", f"{path}/permissions", what=f"reading the permissions of {path}")
            update = view_update(permissions, self.guest_view)
            if update is not None:
                self.call("PUT", f"{path}/permissions", update, f"saving the permissions of {path}")
                changed += 1
        guests = {True: "editors and guests", False: "editors, not guests", None: "editors"}[self.guest_view]
        print(
            f"Visibility for {guests} set on {changed} of the vocabulary and its categories."
            if changed
            else f"Visibility for {guests} unchanged."
        )

    def category_path(self, erc):
        return f"{TAXONOMY}/taxonomy-vocabularies/{self.vocabulary_id}/taxonomy-categories/by-external-reference-code/{quote(erc)}"

    def own_paths(self):
        """The vocabulary and every category of it, also those editors added in the CMS."""
        categories = self.all_pages(
            f"{TAXONOMY}/taxonomy-vocabularies/{self.vocabulary_id}/taxonomy-categories?flatten=true"
        )
        return [f"{TAXONOMY}/taxonomy-vocabularies/{self.vocabulary_id}"] + [
            f"{TAXONOMY}/taxonomy-categories/{c['id']}" for c in categories
        ]

    def space_groups(self):
        """ERC -> group id of every Space of the instance."""
        return {
            s["externalReferenceCode"]: s["siteId"]
            for s in self.all_pages(SPACES)
            if s.get("type") == "Space" and s.get("siteId")
        }

    def offered(self, group):
        """ERCs of the categories the CMS editor offers in a Space (the same lookup its category picker makes)."""
        types = ", ".join(f"'{t}'" for t in ["0"] + self.type_ids)
        path = f"{TAXONOMY}/asset-libraries/{group}/taxonomy-categories?filter=" + quote(f"assetTypes in ({types})")
        return {c.get("externalReferenceCode") for c in self.all_pages(path)}

    def read_for_verify(self):
        """--verify: what the comparison needs, read without changing anything. Returns the Spaces of the file that do
        not exist (the deploy stops on them)."""
        problems = [
            f"space '{space}' does not exist"  # builder-only
            for space in self.spaces or []
            if self.liferay.get(f"{SPACES}/{quote(space)}")[0] != 200
        ]
        if "vocabulary" in self.data:
            self.vocabulary_types()
        return problems

    def verify(self):
        """The read-back of a deploy run and --verify: what differs from the file. Writes nothing. Ids, dates,
        category counts and keys Liferay derives itself are not compared."""
        problems = []
        wanted = set(self.spaces) if self.spaces else None
        if "vocabulary" in self.data:
            problems += self.vocabulary_differences(wanted)
        for name in self.data.get("tags") or []:
            status, tag = self.liferay.get(self.tag_path(tag_erc(name)))
            item = f"tag '{name}'"
            if status != 200 or not isinstance(tag, dict):
                problems.append(f"{item} does not exist in the CMS")  # builder-only
                continue
            if tag.get("name") != name:
                problems.append(f"{item}: name is {tag.get('name')!r}, expected {name!r}")  # builder-only
            if stored_spaces(tag) != wanted:
                problems.append(  # builder-only
                    f"{item} is available to {describe(stored_spaces(tag))}, expected {describe(wanted)}"
                )
        return problems

    def vocabulary_differences(self, wanted):
        v = self.data["vocabulary"]
        item = f"vocabulary '{v['erc']}'"
        status, vocabulary = self.liferay.get(self.vocabulary_path, headers=ALL_LANGUAGES)
        if status != 200 or not isinstance(vocabulary, dict):
            return [f"{item} does not exist in the CMS"]  # builder-only
        self.vocabulary_id = vocabulary["id"]
        problems = translation_differences(
            item,
            "name",
            vocabulary.get("name_i18n"),
            vocabulary.get("name"),
            i18n(v["name"], self.default),
            self.default,
        )
        problems += translation_differences(
            item,
            "description",
            vocabulary.get("description_i18n"),
            vocabulary.get("description"),
            i18n(v.get("description"), self.default),
            self.default,
        )
        visibility = v.get("visibility", "public").upper()
        if vocabulary.get("visibilityType") != visibility:
            problems.append(  # builder-only
                f"{item}: visibility is {vocabulary.get('visibilityType')!r}, expected {visibility!r}"
            )
        if vocabulary.get("multiValued") != v.get("multiValued", True):
            problems.append(  # builder-only
                f"{item}: multiValued is {vocabulary.get('multiValued')!r}, expected {v.get('multiValued', True)!r}"
            )
        stored_types = {t.get("type") for t in vocabulary.get("assetTypes") or []}
        # The editor's category lookup filters by these ids (assetTypes in ('0', '<typeId>')): Liferay stores
        # the class name id of the structure, not the definition id (verified on 2026.Q4.3).
        self.type_ids = [str(t["typeId"]) for t in vocabulary.get("assetTypes") or [] if t.get("typeId")]
        if stored_types != self.expected_types:
            problems.append(  # builder-only
                f"{item}: content types are {sorted(stored_types, key=str)}, expected {sorted(self.expected_types)}"
            )
        if stored_spaces(vocabulary) != wanted:
            problems.append(  # builder-only
                f"{item} is available to {describe(stored_spaces(vocabulary))}, expected {describe(wanted)}"
            )
        for path in self.own_paths():
            problems += view_problems(path, self.liferay.get(f"{path}/permissions")[1], self.guest_view)
        own = set()
        for category in self.data.get("categories") or []:
            where = f"category '{category['erc']}'"
            status, stored = self.liferay.get(self.category_path(category["erc"]), headers=ALL_LANGUAGES)
            if status != 200 or not isinstance(stored, dict):
                problems.append(f"{where} does not exist in {item}")  # builder-only
                continue
            own.add(category["erc"])
            problems += translation_differences(
                where,
                "name",
                stored.get("name_i18n"),
                stored.get("name"),
                i18n(category["name"], self.default),
                self.default,
            )
            problems += translation_differences(
                where,
                "description",
                stored.get("description_i18n"),
                stored.get("description"),
                i18n(category.get("description"), self.default),
                self.default,
            )
            parent = (stored.get("parentTaxonomyCategory") or {}).get("externalReferenceCode")
            if parent != category.get("parent"):
                problems.append(  # builder-only
                    f"{where}: parent is {parent or 'the vocabulary'}, expected {category.get('parent') or 'the vocabulary'}"
                )
        if own:
            for space, group in sorted(self.space_groups().items()):
                found = self.offered(group) & own
                if (wanted is None or space in wanted) and found != own:
                    problems.append(
                        f"the CMS editor does not offer {sorted(own - found)} in space '{space}'"
                    )  # builder-only
                elif wanted is not None and space not in wanted and found:
                    problems.append(  # builder-only
                        f"the CMS editor offers {sorted(found)} in space '{space}', which is not listed"
                    )
        return problems


def describe(spaces):
    return "all Spaces" if spaces is None else ("spaces " + ", ".join(sorted(spaces)) if spaces else "no Space")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", help="the taxonomy file (liferay/taxonomy/<slug>/taxonomy.json)")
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
    summary = f"{len(data.get('categories') or [])} categories, {len(data.get('tags') or [])} tags"
    if args.check:
        print(f"OK: {args.file} is valid ({summary}). Liferay was not contacted.")
        return
    deployer = Deployer(Liferay(), data)
    if args.verify:
        problems = deployer.read_for_verify() or deployer.verify()
    else:
        deployer.deploy()
        problems = deployer.verify()
    what = " and ".join(
        ([f"vocabulary '{data['vocabulary']['erc']}'"] if data.get("vocabulary") else [])
        + ([f"{len(data['tags'])} tag(s)"] if data.get("tags") else [])
    )
    if problems:
        heading = "differs from the file" if args.verify else "was sent but does not match the file"
        print(f"Error: the taxonomy ({what}) {heading} in {len(problems)} point(s):")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    if args.verify:
        print(f"Taxonomy ({what}; {summary}) matches {args.file}. Nothing was changed.")
        return
    facet = f" Category Facet reference: {CMS}&&{data['vocabulary']['erc']}" if data.get("vocabulary") else ""
    print(f"Taxonomy deployed and verified ({summary}).{facet}")


if __name__ == "__main__":
    main()
