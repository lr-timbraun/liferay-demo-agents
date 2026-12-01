#!/usr/bin/env python3
"""
Creates or updates one vocabulary with its category tree, and/or the tags of a Space or site, from a
taxonomy file, then verifies the result.

  python <skill_dir>/scripts/deploy_taxonomy.py liferay/taxonomy/<slug>/taxonomy.json           Deploy and verify.
  python <skill_dir>/scripts/deploy_taxonomy.py liferay/taxonomy/<slug>/taxonomy.json --check   Validate offline.

Run it from the workspace root. The file format is documented in references/TAXONOMY_FILE_REFERENCE.md.
Everything is matched by external reference code, so running the file again updates in place.
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda.rest import Liferay, error_text, quote

TAXONOMY = "/o/headless-admin-taxonomy/v1.0"
OBJECTS = "/o/object-admin/v1.0/object-definitions"
SPACES = "/o/headless-asset-library/v1.0/asset-libraries"
SITES = "/o/headless-admin-site/v1.0/sites"
ERC = re.compile(r"^[A-Z][A-Z0-9_]*$")
LANGUAGE = re.compile(r"^[a-z]{2,3}-[A-Z]{2}$")


def text_map(value, where, problems, required=True):
    if value is None:
        if required:
            problems.append(f"{where}: is required")
        return {}
    if isinstance(value, str) and value.strip():
        return {"en-US": value}
    if not isinstance(value, dict) or not value or not all(isinstance(k, str) and LANGUAGE.match(k) for k in value):
        problems.append(f"{where}: must be a string or a map of translations such as {{\"en-US\": \"...\"}}")
        return {}
    return value


def validate(data):
    problems = []
    if not isinstance(data, dict):
        return ["file: must be a JSON object"]
    for key in data:
        if key not in {"defaultLanguage", "vocabulary", "categories", "tags"}:
            problems.append(f"file: unknown property '{key}'")
    if "vocabulary" not in data and "tags" not in data:
        problems.append("file: needs a 'vocabulary', 'tags', or both")
    default = data.get("defaultLanguage", "en-US")
    if not isinstance(default, str) or not LANGUAGE.match(default):
        problems.append("defaultLanguage: must be a language code such as 'en-US'")
    vocabulary = data.get("vocabulary")
    if vocabulary is not None:
        if not isinstance(vocabulary, dict):
            problems.append("vocabulary: must be an object")
            vocabulary = {}
        for key in vocabulary:
            if key not in {"erc", "name", "description", "location", "visibility", "multiValued", "contentTypes"}:
                problems.append(f"vocabulary: unknown property '{key}'")
        if not isinstance(vocabulary.get("erc"), str) or not ERC.match(vocabulary["erc"]) or vocabulary["erc"].startswith("L_"):
            problems.append("vocabulary.erc: must be uppercase letters, digits and '_' ('L_' is reserved)")
        names = text_map(vocabulary.get("name"), "vocabulary.name", problems)
        if names and isinstance(vocabulary.get("name"), dict) and default not in names:
            problems.append(f"vocabulary.name: needs a value in the default language '{default}'")
        text_map(vocabulary.get("description"), "vocabulary.description", problems, required=False)
        location = vocabulary.get("location", "Global")
        if location != "Global" and not (isinstance(location, str) and ERC.match(location)):
            problems.append("vocabulary.location: must be 'Global' or a site ERC")
        if vocabulary.get("visibility", "public") not in ("public", "internal"):
            problems.append("vocabulary.visibility: must be 'public' or 'internal'")
        if not isinstance(vocabulary.get("multiValued", True), bool):
            problems.append("vocabulary.multiValued: must be true or false")
        for index, entry in enumerate(vocabulary.get("contentTypes") or []):
            if not isinstance(entry, dict) or not isinstance(entry.get("type"), str) or not ERC.match(entry["type"]) or not isinstance(entry.get("required", False), bool):
                problems.append(f"vocabulary.contentTypes[{index}]: must be {{\"type\": \"<structure or object ERC>\", \"required\": false}}")
    seen = set()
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
            problems.append(f"{where}.erc: must be uppercase letters, digits and '_'")
        elif category["erc"] in seen:
            problems.append(f"{where}.erc: '{category['erc']}' is defined twice")
        if category.get("parent") is not None and category["parent"] not in seen:
            problems.append(f"{where}.parent: '{category['parent']}' must be a category listed before this one")
        text_map(category.get("name"), f"{where}.name", problems)
        text_map(category.get("description"), f"{where}.description", problems, required=False)
        seen.add(category.get("erc"))
    tags = data.get("tags")
    if tags is not None:
        if not isinstance(tags, dict) or (("space" in tags) == ("site" in tags)):
            problems.append("tags: must be {\"space\": \"<Space ERC>\" or \"site\": \"<site ERC>\", \"names\": [...]}")
        else:
            for key in tags:
                if key not in {"space", "site", "names"}:
                    problems.append(f"tags: unknown property '{key}'")
            names = tags.get("names")
            if not isinstance(names, list) or not names or not all(isinstance(n, str) and n == n.lower() and n.strip() for n in names):
                problems.append("tags.names: must be a list of lowercase tag names")
    return problems


def i18n(value, default):
    return {default: value} if isinstance(value, str) else (value or {})


def tag_erc(name):
    return "TAG_" + re.sub(r"[^A-Z0-9]+", "_", name.upper()).strip("_")


class Deployer:
    def __init__(self, liferay, data):
        self.liferay = liferay
        self.data = data
        self.default = data.get("defaultLanguage", "en-US")

    def call(self, method, path, body=None, what=""):
        status, data = self.liferay.request(method, path, body)
        if status not in (200, 201, 204):
            sys.exit(f"Error: {what} failed (HTTP {status}): {error_text(data)}")
        return data

    def deploy(self):
        if "vocabulary" in self.data:
            self.deploy_vocabulary()
        if "tags" in self.data:
            self.deploy_tags()

    def content_type(self, entry):
        """Liferay identifies a content type in a vocabulary by its label in the default language."""
        status, definition = self.liferay.get(f"{OBJECTS}/by-external-reference-code/{quote(entry['type'])}")
        if status != 200:
            sys.exit(f"Error: content type '{entry['type']}' does not exist; deploy the structure or object first.")
        if not definition.get("enableCategorization", False):
            sys.exit(f"Error: '{entry['type']}' does not allow categories (enableCategorization is off).")
        label = definition["label"].get(definition.get("defaultLanguageId", "en_US")) or next(iter(definition["label"].values()))
        return {"type": label, "subtype": "AllAssetSubtypes", "typeId": 0, "required": bool(entry.get("required"))}

    def deploy_vocabulary(self):
        v = self.data["vocabulary"]
        location = v.get("location", "Global")
        group = "L_GLOBAL" if location == "Global" else location
        if group != "L_GLOBAL" and self.liferay.get(f"{SITES}/{quote(group)}")[0] != 200:
            sys.exit(f"Error: site '{group}' does not exist; deploy it before this vocabulary.")
        names = i18n(v["name"], self.default)
        types = [self.content_type(t) for t in v.get("contentTypes") or []] or \
                [{"type": "AllAssetTypes", "subtype": "AllAssetSubtypes", "typeId": 0, "required": False}]
        body = {"externalReferenceCode": v["erc"], "name": names.get(self.default), "name_i18n": names,
                "description_i18n": i18n(v.get("description"), self.default),
                "visibilityType": v.get("visibility", "public").upper(), "multiValued": v.get("multiValued", True), "assetTypes": types}
        self.vocabulary_path = f"{TAXONOMY}/sites/{quote(group)}/taxonomy-vocabularies/by-external-reference-code/{quote(v['erc'])}"
        vocabulary = self.call("PUT", self.vocabulary_path, body, f"saving vocabulary '{v['erc']}'")
        self.vocabulary_id = vocabulary["id"]
        self.expected_types = {t["type"] for t in types}
        print(f"Vocabulary '{v['erc']}' saved in {location}.")

        ids = {}
        for category in self.data.get("categories") or []:
            names = i18n(category["name"], self.default)
            body = {"externalReferenceCode": category["erc"], "name": names.get(self.default) or next(iter(names.values())),
                    "name_i18n": names, "description_i18n": i18n(category.get("description"), self.default)}
            path = f"{TAXONOMY}/taxonomy-vocabularies/{self.vocabulary_id}/taxonomy-categories/by-external-reference-code/{quote(category['erc'])}"
            status, existing = self.liferay.get(path)
            if status == 200:
                saved = self.call("PUT", path, body, f"updating category '{category['erc']}'")
            elif category.get("parent"):
                # PUT ignores the parent when creating, so children are created under their parent.
                saved = self.call("POST", f"{TAXONOMY}/taxonomy-categories/{ids[category['parent']]}/taxonomy-categories", body,
                                  f"creating category '{category['erc']}'")
            else:
                saved = self.call("POST", f"{TAXONOMY}/taxonomy-vocabularies/{self.vocabulary_id}/taxonomy-categories", body,
                                  f"creating category '{category['erc']}'")
            ids[category["erc"]] = saved["id"]
        if ids:
            print(f"{len(ids)} categories saved.")

    def deploy_tags(self):
        tags = self.data["tags"]
        if "space" in tags:
            status, space = self.liferay.get(f"{SPACES}/{quote(tags['space'])}")
            if status != 200:
                sys.exit(f"Error: space '{tags['space']}' does not exist; deploy its site file first.")
            # The keyword endpoints take the Space's numeric id, not its ERC.
            base = f"{TAXONOMY}/asset-libraries/{space['id']}/keywords"
        else:
            if self.liferay.get(f"{SITES}/{quote(tags['site'])}")[0] != 200:
                sys.exit(f"Error: site '{tags['site']}' does not exist.")
            base = f"{TAXONOMY}/sites/{quote(tags['site'])}/keywords"
        self.tag_base = base
        for name in tags["names"]:
            erc = tag_erc(name)
            self.call("PUT", f"{base}/by-external-reference-code/{quote(erc)}", {"externalReferenceCode": erc, "name": name}, f"saving tag '{name}'")
        print(f"{len(tags['names'])} tags saved in {tags.get('space') or tags.get('site')}.")

    def verify(self):
        problems = []
        if "vocabulary" in self.data:
            status, vocabulary = self.liferay.get(self.vocabulary_path)
            if status != 200:
                return ["the vocabulary cannot be read back"]
            stored_types = {t.get("type") for t in vocabulary.get("assetTypes") or []}
            if stored_types != self.expected_types:
                problems.append(f"vocabulary content types are {sorted(stored_types)}, expected {sorted(self.expected_types)}")
            for category in self.data.get("categories") or []:
                status, stored = self.liferay.get(f"{TAXONOMY}/taxonomy-vocabularies/{self.vocabulary_id}/taxonomy-categories/by-external-reference-code/{quote(category['erc'])}")
                if status != 200:
                    problems.append(f"category '{category['erc']}' cannot be read back")
                    continue
                parent = (stored.get("parentTaxonomyCategory") or {}).get("externalReferenceCode")
                if parent != category.get("parent"):
                    problems.append(f"category '{category['erc']}' is below {parent or 'the vocabulary'}, expected {category.get('parent') or 'the vocabulary'}")
        if "tags" in self.data:
            for name in self.data["tags"]["names"]:
                if self.liferay.get(f"{self.tag_base}/by-external-reference-code/{quote(tag_erc(name))}")[0] != 200:
                    problems.append(f"tag '{name}' cannot be read back")
        return problems


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", help="the taxonomy file (liferay/taxonomy/<slug>/taxonomy.json)")
    parser.add_argument("--check", action="store_true", help="validate the file offline, without Liferay")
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
    summary = f"{len(data.get('categories') or [])} categories, {len((data.get('tags') or {}).get('names') or [])} tags"
    if args.check:
        print(f"OK: {args.file} is valid ({summary}). Liferay was not contacted.")
        return
    deployer = Deployer(Liferay(), data)
    deployer.deploy()
    problems = deployer.verify()
    if problems:
        print("Error: the taxonomy was sent but does not match the file:")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    vocabulary = data.get("vocabulary")
    if vocabulary:
        group = "L_GLOBAL" if vocabulary.get("location", "Global") == "Global" else vocabulary["location"]
        print(f"Taxonomy deployed and verified ({summary}). Category Facet reference: {group}&&{vocabulary['erc']}")
    else:
        print(f"Taxonomy deployed and verified ({summary}).")


if __name__ == "__main__":
    main()
