#!/usr/bin/env python3
"""
Creates or updates one Liferay Collection (a saved list of CMS content items or object entries that Collection
Displays on pages show) from a collection file, then verifies it.

  python <skill_dir>/scripts/deploy_collection.py liferay/collections/<slug>/collection.json           Deploy and verify.
  python <skill_dir>/scripts/deploy_collection.py liferay/collections/<slug>/collection.json --check   Validate offline.
  python <skill_dir>/scripts/deploy_collection.py liferay/collections/<slug>/collection.json --verify  Compare, write nothing.

Run it from the workspace root. The file format is documented in references/COLLECTION_FILE_REFERENCE.md.
The Collection is matched by external reference code in its site or Space, so running the file again updates it
in place. After saving, the script reads back the items the Collection lists, in its order, and fails when they
do not match the file ('items' of a manual Collection, 'expect' of a dynamic one). --verify runs the same read-back
on its own and writes nothing: it reports each difference and exits 1, or 0 when the Collection matches the file.

Liferay has no REST API that creates or changes Collections (headless-delivery only reads them, verified on
2026.Q4.3), so the script uses the JSON-WS service assetlist.assetlistentry for that, and REST for everything else.
"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import liferay_version
from lda.rest import Liferay, error_text, quote

OBJECTS = "/o/object-admin/v1.0/object-definitions"
SITES = "/o/headless-admin-site/v1.0/sites"
SPACES = "/o/headless-asset-library/v1.0/asset-libraries"
TAXONOMY = "/o/headless-admin-taxonomy/v1.0"
CONTENT_SETS = "/o/headless-delivery/v1.0/content-sets"
SERVICE = "/assetlist.assetlistentry"
ERC = re.compile(r"^[A-Z][A-Z0-9_]*$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
DATE_TIME = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$")
TYPES = {"dynamic": 0, "manual": 1}

# The 2026.Q4 filter model (AssetListFiltersUtil in com.liferay.asset.list.service, CollectionFilterBuilder in
# com.liferay.asset.list.web). Common fields exist for every item type; the names are Liferay's property names.
COMMON_FIELDS = {
    "title": "text",
    "userName": "text",
    "createDate": "date",
    "modified": "date",
    "displayDate": "date",
    "publishDate": "date",
    "expirationDate": "date",
    "reviewDate": "date",
    "priority": "numeric",
    "viewCount": "numeric",
    "externalReferenceCode": "keyword",
}
# The item's tags, categories and keywords: our name -> (Liferay's property name, property type)
TAXONOMY_FIELDS = {
    "tags": ("assetTags", "asset-tags"),
    "categories": ("assetCategories", "asset-categories"),
    "keywords": ("keywords", "text"),
}
# Before 2026.Q4 (2026.Q3, the 2026.Q1 LTS), a Collection reads its rules in the older model (#567): tags,
# categories and keywords only, as queryContains<n>, queryAndOperator<n>, queryName<n> and queryValues<n> lines
# (com.liferay.asset.list.web's filter builder). Field, common-field and date rules have no equivalent there: those
# releases ignore the 2026.Q4 filters= line without an error, so the Collection would list unfiltered items. Nothing
# in their APIs tells the models apart, so the script decides by the workspace's Liferay release.
FILTER_MODEL_FROM = (2026, 4)
OLDER_MODEL_FIELDS = {"tags", "categories", "keywords"}

NOT_SORTABLE = {"externalReferenceCode", "tags", "categories", "keywords"}
# An object field (CMS structures are object definitions too) by business type -> property type. Other types
# (attachments, relationships, aggregations, formulas, encrypted, auto increment, ...) cannot filter or sort.
FIELD_TYPES = {
    "Boolean": "boolean",
    "Date": "date",
    "DateTime": "date-time",
    "Integer": "integer",
    "LongInteger": "integer",
    "Decimal": "decimal",
    "PrecisionDecimal": "decimal",
    "Text": "text",
    "LongText": "text",
    "RichText": "text",
    "Picklist": "picklist",
    "MultiselectPicklist": "picklist",
}
UNSORTABLE_TYPES = {"LongText", "RichText", "MultiselectPicklist"}
COMPARISONS = ["eq", "not-eq", "gt", "ge", "lt", "le", "between"]
OPERATORS = {
    "boolean": [],
    "date": COMPARISONS,
    "date-time": COMPARISONS,
    "integer": COMPARISONS,
    "decimal": COMPARISONS,
    "numeric": COMPARISONS,
    "keyword": ["eq", "not-eq"],
    "text": ["contains", "not-contains"],
    "picklist": ["contains", "not-contains"],
    "asset-tags": ["contains", "not-contains"],
    "asset-categories": ["contains", "not-contains"],
}
QUANTIFIED = {"text", "picklist", "asset-tags", "asset-categories"}
RELATIVE_DATES = ["now", "past-day", "past-24-hours", "past-week", "past-month", "past-year", "next-month", "last-year"]


def known_type(field):
    """The property type of a common or taxonomy field, None for a field of the item type (resolved online)."""
    if field in TAXONOMY_FIELDS:
        return TAXONOMY_FIELDS[field][1]
    return COMMON_FIELDS.get(field)


def validate(data):
    """Problems in a collection file that need no Liferay (an empty list when it is valid)."""
    if not isinstance(data, dict):
        return ["file: must be a JSON object"]
    p = []
    allowed = {"erc", "title", "site", "space", "type", "structure", "object", "spaces", "filters", "sort", "items"}
    allowed.add("expect")
    for key in data:
        if key not in allowed:
            p.append(f"file: unknown property '{key}' (allowed: {sorted(allowed)})")  # builder-only
    if not isinstance(data.get("erc"), str) or not ERC.match(data["erc"]):
        p.append(
            "erc: [collection-creation.erc-format] must be uppercase letters, digits and '_', starting with a letter"
        )
    if not isinstance(data.get("title"), str) or not data["title"].strip():
        p.append(
            "title: the Collection's name is required (a plain string; Liferay stores no translations for it)"
        )  # builder-only
    if ("site" in data) == ("space" in data):
        p.append("site/space: name exactly one: the site the Collection lives in, or the Space")  # builder-only
    if ("structure" in data) == ("object" in data):
        p.append(
            "structure/object: name exactly one: the CMS content structure or the object whose items it lists"
        )  # builder-only
    for key in ("site", "space", "structure", "object"):
        if key in data and (not isinstance(data[key], str) or not data[key]):
            p.append(f"{key}: must be an external reference code")  # builder-only
    kind = data.get("type")
    if kind not in TYPES:
        p.append("type: 'dynamic' (items chosen by filters) or 'manual' (items listed one by one)")  # builder-only
    if "space" in data and "object" in data:
        p.append(
            "space: [collection-creation.objects-in-sites] a Collection of object entries lives in the site whose entries it lists"
        )
    spaces = data.get("spaces")
    if kind == "dynamic":
        for key in ("items",):
            if key in data:
                p.append(
                    f"{key}: only a manual Collection lists items; a dynamic one chooses them with 'filters'"
                )  # builder-only
        if "structure" in data and "site" in data:
            if not isinstance(spaces, list) or not spaces or not all(isinstance(s, str) and s for s in spaces):
                p.append(
                    "spaces: [collection-creation.spaces-in-scope] a dynamic Collection of CMS content in a site lists the items of these Spaces: "
                    "a non-empty list of Space ERCs (each connected to the site)"
                )
        elif spaces is not None:
            p.append(
                "spaces: [collection-creation.spaces-in-scope] only a Collection of CMS content that lives in a site names Spaces; "
                "a Collection in a Space lists that Space's items, one of object entries its site's entries"
            )
        p += filter_problems(data.get("filters"))
        p += sort_problems(data.get("sort"))
        expect = data.get("expect")
        if expect is not None and not (
            (isinstance(expect, list) and all(isinstance(e, str) and e for e in expect))
            or (isinstance(expect, dict) and set(expect) == {"count"} and isinstance(expect["count"], int))
        ):
            p.append(
                'expect: a list of item ERCs in the expected order, or {"count": <number of items>}'
            )  # builder-only
    elif kind == "manual":
        for key in ("filters", "sort", "spaces", "expect"):
            if key in data:
                p.append(f"{key}: a manual Collection lists exactly its 'items', in their order")  # builder-only
        items = data.get("items")
        if not isinstance(items, list) or not items:
            p.append("items: a manual Collection needs a non-empty list of items")  # builder-only
        else:
            seen = set()
            for i, item in enumerate(items):
                w = f"items[{i}]"
                if not isinstance(item, dict) or not isinstance(item.get("item"), str) or not item["item"]:
                    p.append(f"{w}: needs 'item' (the item's or entry's ERC)")  # builder-only
                    continue
                unknown = set(item) - {"item", "space"}
                if unknown:
                    p.append(f"{w}: unknown properties {sorted(unknown)} (allowed: item, space)")  # builder-only
                if "object" in data and "space" in item:
                    p.append(f"{w}: object entries have no Space; remove 'space'")  # builder-only
                if "structure" in data and "site" in data and not isinstance(item.get("space"), str):
                    p.append(f"{w}: a CMS item needs 'space': the Space that stores it")  # builder-only
                key = (item.get("space"), item["item"])
                if key in seen:
                    p.append(f"{w}: '{item['item']}' is listed twice")  # builder-only
                seen.add(key)
    return p


def filter_problems(filters):
    if filters is None:
        return []
    if not isinstance(filters, list):
        return ["filters: a list of rules; an item must match every rule"]
    p, pairs = [], set()
    for i, rule in enumerate(filters):
        w = f"filters[{i}]"
        if not isinstance(rule, dict) or not isinstance(rule.get("field"), str) or not rule["field"]:
            p.append(  # builder-only
                f"{w}: needs 'field': a field of the structure or object, or one of {sorted([*COMMON_FIELDS, *TAXONOMY_FIELDS])}"
            )
            continue
        unknown = set(rule) - {"field", "operator", "value", "match"}
        if unknown:
            p.append(
                f"{w}: unknown properties {sorted(unknown)} (allowed: field, operator, value, match)"
            )  # builder-only
        if "value" not in rule:
            p.append(f"{w}: needs 'value'")  # builder-only
        if rule.get("match", "any") not in ("any", "all"):
            p.append(f"{w}: 'match' is 'any' (one of the terms or values) or 'all'")  # builder-only
        kind = known_type(rule["field"])
        if kind is not None:
            p += [f"{w}: {problem}" for problem in rule_problems(rule, kind)]
        # Liferay keeps one rule per field, operator and quantifier: the UI marks a second one "Already Used"
        pair = (rule["field"], rule.get("operator"), rule.get("match", "any"))
        if pair in pairs:
            p.append(
                f"{w}: [collection-creation.one-rule-per-operator] '{rule['field']}' already has a rule with this operator and match; "
                "put every value into that rule"
            )
        pairs.add(pair)
    return p


def rule_problems(rule, kind):
    """Problems of one rule for a field of the given property type."""
    p = []
    operator, value = rule.get("operator"), rule.get("value")
    operators = OPERATORS[kind]
    if kind == "boolean":
        if "operator" in rule:
            p.append("a boolean field takes no 'operator', only 'value': true or false")  # builder-only
        if not isinstance(value, bool):
            p.append("'value' must be true or false")  # builder-only
        return p
    if operator not in operators:
        p.append(f"[collection-creation.operators] '{rule['field']}' takes the operators {operators}, got {operator!r}")
        return p
    if "match" in rule and kind not in QUANTIFIED:
        p.append(
            f"'match' only applies to text, picklist, tag and category rules, not to '{rule['field']}'"
        )  # builder-only
    if kind in ("date", "date-time"):
        pattern = DATE if kind == "date" else DATE_TIME
        example = "2027-03-15" if kind == "date" else "2027-03-15 09:00"
        if operator == "between":
            if not (
                isinstance(value, list)
                and len(value) == 2
                and all(isinstance(v, str) and pattern.match(v) for v in value)
            ):
                p.append(f'\'between\' takes two dates: ["{example}", "{example}"]')  # builder-only
        elif not (isinstance(value, str) and (pattern.match(value) or value in RELATIVE_DATES)):
            p.append(f"'value' must be a date like {example!r} or a relative date {RELATIVE_DATES}")  # builder-only
    elif kind in ("integer", "decimal", "numeric"):
        numbers = value if operator == "between" else [value]
        if (operator == "between" and not (isinstance(value, list) and len(value) == 2)) or not all(
            isinstance(v, (int, float)) and not isinstance(v, bool)
            for v in (numbers if isinstance(numbers, list) else [numbers])
        ):
            p.append("'value' must be a number ('between' takes [from, to])")  # builder-only
    elif kind == "asset-tags":
        if not isinstance(value, list) or not value or not all(isinstance(v, str) and v for v in value):
            p.append("'value' must be a list of tag names")  # builder-only
    elif kind == "asset-categories":
        # Taxonomy lives in the CMS group, not in Spaces (#291), so categories are no longer grouped by Space.
        if not isinstance(value, list) or not value or not all(isinstance(c, str) and c for c in value):
            p.append("'value' must be a list of category ERCs: [\"<category ERC>\", ...]")  # builder-only
    elif kind == "picklist":
        if not isinstance(value, list) or not value or not all(isinstance(v, str) and v for v in value):
            p.append("'value' must be a list of picklist keys")  # builder-only
    elif not isinstance(value, str) or not value.strip():
        p.append("'value' must be text: one or more terms, a quoted phrase counts as one term")  # builder-only
    return p


def sort_problems(sort):
    if sort is None:
        return []
    if not isinstance(sort, list) or not 1 <= len(sort) <= 2:
        return [
            'sort: [collection-creation.two-sort-levels] one or two levels: [{"field": ..., "direction": "asc" or "desc"}]'
        ]
    p = []
    for i, level in enumerate(sort):
        w = f"sort[{i}]"
        if (
            not isinstance(level, dict)
            or not isinstance(level.get("field"), str)
            or set(level) - {"field", "direction"}
        ):
            p.append(f"{w}: needs 'field' and 'direction'")  # builder-only
            continue
        if level.get("direction") not in ("asc", "desc"):
            p.append(f"{w}: 'direction' is 'asc' or 'desc'")  # builder-only
        if level["field"] in NOT_SORTABLE:
            p.append(f"{w}: [collection-creation.sortable-fields] '{level['field']}' cannot sort a Collection")
    return p


def jsonws_problem(data):
    if isinstance(data, dict):
        return data.get("message") or data.get("exception") or error_text(data)
    return str(data)[:300]


class Deployer:
    def __init__(self, liferay, data, release=None):
        self.liferay = liferay
        self.data = data
        self.erc = data["erc"]
        self.problems = []
        # The workspace's Liferay release; unknown counts as the 2026.Q4 model, the scripts' usual path
        self.older_model = release is not None and release.quarterly < FILTER_MODEL_FROM
        self.release = release

    def call(self, method, what, **params):
        status, data = self.liferay.jsonws(f"{SERVICE}/{method}", **params)
        if status != 200 or (isinstance(data, dict) and "exception" in data):
            sys.exit(f"Error: {what} failed (HTTP {status}): {jsonws_problem(data)}")  # builder-only
        return data

    # ---- resolving the file against Liferay ---------------------------------------------------------

    def resolve(self):
        """Looks up everything the file names; collects every problem before anything is written."""
        d = self.data
        if "site" in d:
            status, site = self.liferay.get(f"{SITES}/{quote(d['site'])}")
            if status != 200:
                sys.exit(f"Error: site '{d['site']}' does not exist; deploy its site file first.")  # builder-only
            self.group_id, self.where = site["id"], f"site '{d['site']}'"
        else:
            space = self.space(d["space"])
            if space is None:
                sys.exit(f"Error: Space '{d['space']}' does not exist; deploy its site file first.")  # builder-only
            self.group_id, self.where = space["siteId"], f"Space '{d['space']}'"

        erc = d.get("structure") or d.get("object")
        status, definition = self.liferay.get(f"{OBJECTS}/by-external-reference-code/{quote(erc)}")
        if status != 200:
            sys.exit(f"Error: '{erc}' does not exist; deploy the content structure or object first.")  # builder-only
        self.definition = definition
        scope = definition.get("scope")
        if "structure" in d and scope != "depot":
            sys.exit(f"Error: '{erc}' is an object, not a CMS content structure; name it in 'object'.")  # builder-only
        if "object" in d and scope == "depot":
            sys.exit(f"Error: '{erc}' is a CMS content structure; name it in 'structure'.")  # builder-only
        if "object" in d and scope != "site":
            sys.exit(
                f"Error: [collection-creation.objects-in-sites] '{erc}' is a company-scoped object. Liferay lists only site-scoped objects "
                "in Collections (it does not offer company-scoped object types as an item type, and a Collection of their entries stays empty). "
                "Show company-scoped entries with a Collection Display over the object (page-creation) or a data set."
            )
        status, name = self.liferay.jsonws("/classname/fetch-class-name", value=definition["className"])
        if status != 200 or not isinstance(name, dict) or not name.get("classNameId"):
            sys.exit(f"Error: Liferay has no class name id for '{erc}' ({definition['className']}).")  # builder-only
        self.class_name_id = name["classNameId"]
        self.fields = {f["name"]: f for f in definition.get("objectFields") or [] if not f.get("system")}

        if d["type"] == "dynamic":
            self.group_ids = self.scope_group_ids()
            self.filters = [self.filter_rule(f"filters[{i}]", rule) for i, rule in enumerate(d.get("filters") or [])]
            self.sort = [self.sort_column(f"sort[{i}]", level) for i, level in enumerate(d.get("sort") or [])]
        else:
            self.item_ids = [self.asset_entry_id(f"items[{i}]", item) for i, item in enumerate(d["items"])]
        self.check_title()
        if self.problems:
            print(f"Error: nothing was changed; {len(self.problems)} problem(s):")
            for problem in self.problems:
                print(f"  - {problem}")
            sys.exit(1)

    def check_title(self):
        """Liferay refuses a second Collection with the same title in a site or Space (DuplicateAssetListEntryTitleException,
        reported by JSON-WS as a bare HTTP 500; seen on 2026.Q4.3), so another Collection's title is caught here."""
        status, entries = self.liferay.jsonws(
            f"{SERVICE}/get-asset-list-entries", groupId=self.group_id, start=-1, end=-1, **{"-orderByComparator": ""}
        )
        for entry in entries if status == 200 and isinstance(entries, list) else []:
            if entry.get("title") == self.data["title"] and entry.get("externalReferenceCode") != self.erc:
                self.problems.append(
                    f"title: [collection-creation.unique-title] Collection '{entry.get('externalReferenceCode')}' in {self.where} is already "
                    f"called '{self.data['title']}'; Liferay needs a different title for each Collection of a site or Space"
                )

    def space(self, erc):
        status, space = self.liferay.get(f"{SPACES}/{quote(erc)}")
        return space if status == 200 else None

    def scope_group_ids(self):
        """The groups a dynamic Collection lists items from. Verified on 2026.Q4.3: a Collection in a Space lists only
        that Space's items, whatever else its groupIds name; one in a site lists the items of the Spaces named here."""
        d = self.data
        if "space" in d or "object" in d:
            return [self.group_id]
        ids = []
        for erc in d["spaces"]:
            space = self.space(erc)
            if space is None:
                self.problems.append(f"spaces: Space '{erc}' does not exist")  # builder-only
                continue
            status, connected = self.liferay.get(f"{SPACES}/{quote(erc)}/connected-sites?pageSize=500")
            sites = (
                {c.get("externalReferenceCode") for c in (connected or {}).get("items", [])} if status == 200 else set()
            )
            if d["site"] not in sites:
                self.problems.append(
                    f"spaces: [collection-creation.spaces-in-scope] Space '{erc}' is not connected to site '{d['site']}'; connect it in the site file, "
                    "or pages of the site do not show its items"
                )
            ids.append(space["siteId"])
        return ids

    def field(self, where, name, purpose):
        """(property type, object field or None) of a field a rule or sort level names; a field of the structure or
        object wins over a common field of the same name."""
        field = self.fields.get(name)
        if field is None:
            kind = known_type(name)
            if kind is None:
                self.problems.append(  # builder-only
                    f"{where}: '{name}' is neither a field of '{self.definition['externalReferenceCode']}' "
                    f"({sorted(self.fields)}) nor a common field ({sorted([*COMMON_FIELDS, *TAXONOMY_FIELDS])})"
                )
            return kind, None
        kind = FIELD_TYPES.get(field["businessType"])
        if kind is None:
            self.problems.append(
                f"{where}: [collection-creation.filterable-fields] '{name}' is a {field['businessType']} field; Liferay cannot {purpose} a Collection by it"
            )
            return None, None
        if kind == "text" and field.get("indexedAsKeyword"):
            kind = "keyword"
        if not field.get("indexed"):
            fix = (
                f"set \"searchable\": true on field '{name}' in the content file of '{self.data['structure']}' and deploy it again"
                if "structure" in self.data
                else f"set \"indexed\": true on field '{name}' in the definition file of '{self.data['object']}' and deploy it again"
            )
            self.problems.append(
                f"{where}: [collection-creation.searchable-fields] field '{name}' is not searchable, so it cannot {purpose} the Collection "
                f"(Liferay finds nothing); {fix}"
            )
        return kind, field

    def filter_rule(self, where, rule):
        name = rule["field"]
        kind, field = self.field(where, name, "filter")
        if kind is None:
            return None
        for problem in rule_problems(rule, kind):
            self.problems.append(f"{where}: {problem}")
        if self.older_model:
            return self.older_rule(where, rule, kind, field)
        result = {"propertyName": TAXONOMY_FIELDS[name][0] if field is None and name in TAXONOMY_FIELDS else name}
        if field is not None:
            result = {"objectDefinitionExternalReferenceCode": self.definition["externalReferenceCode"], **result}
        if kind != "boolean":
            result["operatorName"] = rule.get("operator")
        if kind in QUANTIFIED:
            result["quantifier"] = rule.get("match", "any")
        result["value"] = self.filter_value(where, kind, field, rule.get("value"))
        return result

    def older_rule(self, where, rule, kind, field):
        """A rule in the model before 2026.Q4: tags, categories and keywords only (#567)."""
        name = rule["field"]
        if field is not None or name not in OLDER_MODEL_FIELDS:
            self.problems.append(
                f"{where}: [collection-creation.filters-by-version] Liferay {self.release.label} filters Collections only "
                f"by tags, categories and keywords; '{name}' rules need 2026.Q4 or later. Leave the rule out, or filter "
                "by a tag or category the items carry"
            )
            return None
        values = self.filter_value(where, kind, field, rule.get("value"))
        if kind in ("asset-tags", "asset-categories"):
            values = [v["value"] for v in values]
        else:
            values = [values] if isinstance(values, str) else values
        return {
            "queryName": TAXONOMY_FIELDS[name][0],
            "queryContains": rule.get("operator") != "not-contains",
            "queryAndOperator": rule.get("match", "any") == "all",
            "queryValues": values,
        }

    def filter_value(self, where, kind, field, value):
        """A rule's value as Liferay's filter builder saves it."""
        if kind == "boolean":
            return str(bool(value)).lower()
        if kind == "asset-tags":
            return [{"label": tag, "value": tag} for tag in value or []]
        if kind == "asset-categories":
            found = []
            for erc in value or []:
                status, category = self.liferay.get(
                    f"{TAXONOMY}/sites/L_CMS/taxonomy-categories/by-external-reference-code/{quote(erc)}"
                )
                if status != 200:
                    self.problems.append(f"{where}: category '{erc}' does not exist in the CMS")  # builder-only
                    continue
                found.append({"label": category.get("name", erc), "value": str(category["id"])})
            return found
        if kind == "picklist":
            keys = self.picklist_keys(field)
            missing = [v for v in value or [] if keys is not None and v not in keys]
            if missing:
                self.problems.append(
                    f"{where}: {missing} are not keys of the field's picklist ({sorted(keys)})"
                )  # builder-only
            return [{"label": (keys or {}).get(v, v), "value": v} for v in value or []]
        if isinstance(value, list):
            return [str(v) for v in value]
        return str(value)

    def picklist_keys(self, field):
        """{key: name} of the picklist behind a picklist field, None when it cannot be read."""
        picklist = field.get("listTypeDefinitionExternalReferenceCode")
        path = (
            f"/o/headless-admin-list-type/v1.0/list-type-definitions/by-external-reference-code/{quote(picklist)}"
            if picklist
            else f"/o/headless-admin-list-type/v1.0/list-type-definitions/{field.get('listTypeDefinitionId')}"
        )
        status, data = self.liferay.get(path)
        if status != 200:
            return None
        return {e["key"]: e.get("name", e["key"]) for e in data.get("listTypeEntries") or []}

    def sort_column(self, where, level):
        name = level["field"]
        kind, field = self.field(where, name, "sort")
        if kind is None:
            return None
        if field is not None and field["businessType"] in UNSORTABLE_TYPES:
            self.problems.append(
                f"{where}: [collection-creation.sortable-fields] '{name}' is a {field['businessType']} field; Liferay cannot sort by it"
            )
        if field is None and name in NOT_SORTABLE:
            self.problems.append(f"{where}: [collection-creation.sortable-fields] '{name}' cannot sort a Collection")
        column = (
            json.dumps(
                {
                    "objectDefinitionExternalReferenceCode": self.definition["externalReferenceCode"],
                    "propertyName": name,
                }
            )
            if field is not None
            else name
        )
        return column, level["direction"].upper()

    def asset_entry_id(self, where, item):
        """The asset entry of a manual Collection's item, which Liferay selects by id."""
        rest = self.definition["restContextPath"]
        if "structure" in self.data:
            space = item.get("space") or self.data.get("space")
            path = f"{rest}/scopes/{quote(space)}/by-external-reference-code/{quote(item['item'])}"
            where_text = f" in Space '{space}'"
        else:
            path = f"{rest}/scopes/{quote(self.data['site'])}/by-external-reference-code/{quote(item['item'])}"
            where_text = f" in site '{self.data['site']}'"
        status, entry = self.liferay.get(path)
        if status != 200:
            self.problems.append(  # builder-only
                f"{where}: '{self.definition['externalReferenceCode']}' has no item '{item['item']}'{where_text}"
            )
            return None
        status, asset = self.liferay.jsonws(
            "/assetentry/get-entry", className=self.definition["className"], classPK=entry["id"]
        )
        if status != 200 or not isinstance(asset, dict) or not asset.get("entryId"):
            self.problems.append(f"{where}: item '{item['item']}' has no asset entry (HTTP {status})")  # builder-only
            return None
        return asset["entryId"]

    # ---- writing ---------------------------------------------------------------------------------

    def type_settings(self):
        """The rules of a dynamic Collection. anyAssetType holds the item type's class name id: Liferay derives the
        Collection's item type from it, and a Collection whose anyAssetType is 'false' has the generic type
        AssetEntry, which Collection Displays cannot map fields of (verified on 2026.Q4.3)."""
        lines = [
            f"anyAssetType={self.class_name_id}",
            f"classNameIds={self.class_name_id}",
            "groupIds=" + ",".join(str(g) for g in self.group_ids),
        ]
        if self.filters and self.older_model:
            for n, rule in enumerate(self.filters):
                lines += [
                    f"queryAndOperator{n}={str(rule['queryAndOperator']).lower()}",
                    f"queryContains{n}={str(rule['queryContains']).lower()}",
                    f"queryName{n}={rule['queryName']}",
                    f"queryValues{n}=" + ",".join(rule["queryValues"]),
                ]
        elif self.filters:
            lines.append("filters=" + json.dumps(self.filters, separators=(",", ":")))
        for level, (column, direction) in enumerate(self.sort, 1):
            lines += [f"orderByColumn{level}={column}", f"orderByType{level}={direction}"]
        return "\n".join(lines)

    def find(self):
        status, data = self.liferay.jsonws(
            f"{SERVICE}/fetch-asset-list-entry-by-external-reference-code",
            externalReferenceCode=self.erc,
            groupId=self.group_id,
        )
        return data if status == 200 and isinstance(data, dict) and data.get("assetListEntryId") else None

    def deploy(self):
        d = self.data
        stored = self.find()
        if stored and int(stored["type"]) != TYPES[d["type"]]:
            # A Collection's type is fixed. Pages reference it by ERC, so a new one under the same ERC keeps them working.
            self.call(
                "delete-asset-list-entry",
                f"removing the {d['type']} Collection's old version",
                assetListEntryId=stored["assetListEntryId"],
            )
            print(
                f"Collection '{self.erc}' was {'manual' if d['type'] == 'dynamic' else 'dynamic'}; removed to create it as {d['type']}."
            )
            stored = None
        if d["type"] == "dynamic":
            settings = self.type_settings()
            if stored is None:
                stored = self.call(
                    "add-dynamic-asset-list-entry",
                    f"creating Collection '{self.erc}'",
                    externalReferenceCode=self.erc,
                    groupId=self.group_id,
                    title=d["title"],
                    typeSettings=settings,
                    serviceContext="{}",
                )
                print(f"Collection '{self.erc}' (id {stored['assetListEntryId']}) created in {self.where}.")
            else:
                self.call(
                    "update-asset-list-entry-type-settings",
                    f"updating the rules of Collection '{self.erc}'",
                    assetListEntryId=stored["assetListEntryId"],
                    segmentsEntryId=0,
                    typeSettings=settings,
                )
                print(f"Collection '{self.erc}' rules saved.")
        else:
            if stored is None:
                stored = self.call(
                    "add-manual-asset-list-entry",
                    f"creating Collection '{self.erc}'",
                    externalReferenceCode=self.erc,
                    groupId=self.group_id,
                    title=d["title"],
                    assetEntryIds=",".join(self.item_ids),
                    serviceContext="{}",
                )
                print(
                    f"Collection '{self.erc}' (id {stored['assetListEntryId']}) created in {self.where} with {len(self.item_ids)} item(s)."
                )
            else:
                self.replace_items(stored)
        if stored.get("title") != d["title"]:
            self.call(
                "update-asset-list-entry",
                f"renaming Collection '{self.erc}'",
                assetListEntryId=stored["assetListEntryId"],
                title=d["title"],
            )
            print(f"Collection '{self.erc}' renamed to '{d['title']}'.")
        self.id = stored["assetListEntryId"]

    def replace_items(self, stored):
        """Makes a manual Collection hold exactly the file's items, in order. Liferay deletes a selection by its
        position, so when the list differs every selection is removed and the file's are added in order."""
        current = [str(e["id"]) for e in self.read_items(stored["assetListEntryId"])]
        wanted_pks = self.item_pks
        if current == wanted_pks:
            print(f"Collection '{self.erc}' items unchanged.")
            return
        for _ in current:
            self.call(
                "delete-asset-entry-selection",
                f"removing an item of Collection '{self.erc}'",
                assetListEntryId=stored["assetListEntryId"],
                segmentsEntryId=0,
                position=0,
            )
        self.call(
            "add-asset-entry-selections",
            f"adding the items of Collection '{self.erc}'",
            assetListEntryId=stored["assetListEntryId"],
            assetEntryIds=",".join(self.item_ids),
            segmentsEntryId=0,
            serviceContext="{}",
        )
        print(f"Collection '{self.erc}' items replaced ({len(current)} -> {len(self.item_ids)}).")

    # ---- reading back ----------------------------------------------------------------------------

    def read_items(self, collection_id):
        """The items the Collection lists, in its order, as the admin sees them. headless-delivery fails with HTTP
        400 ('argument "content" is null') when it converts a CMS item's content, so only id and title are read
        (verified on 2026.Q4.3)."""
        items, page = [], 1
        while True:
            status, data = self.liferay.get(
                f"{CONTENT_SETS}/{collection_id}/content-set-elements?fields=id,title&pageSize=200&page={page}"
            )
            if status != 200:
                sys.exit(
                    f"Error: cannot read the items of Collection '{self.erc}' (HTTP {status}): {error_text(data)}"
                )  # builder-only
            items += data.get("items") or []
            if page >= (data.get("lastPage") or 1):
                return items
            page += 1

    def item_erc(self, entry_id):
        status, entry = self.liferay.get(
            f"{self.definition['restContextPath']}/{entry_id}?fields=externalReferenceCode"
        )
        return entry.get("externalReferenceCode") if status == 200 else f"#{entry_id}"

    @property
    def item_pks(self):
        """The ids of a manual Collection's items (content set elements report the item's id, not the asset entry's)."""
        if not hasattr(self, "_item_pks"):
            pks = []
            for item in self.data["items"]:
                space = item.get("space") or self.data.get("space") or self.data.get("site")
                status, entry = self.liferay.get(
                    f"{self.definition['restContextPath']}/scopes/{quote(space)}/by-external-reference-code/{quote(item['item'])}"
                )
                pks.append(str(entry["id"]) if status == 200 else "?")
            self._item_pks = pks
        return self._item_pks

    def verify(self):
        """Reads the Collection back and lists how it differs from the file (an empty list when it matches). The deploy
        run and --verify both call it, and it only reads. Liferay has no API that reads a Collection's rules (its
        filters, sort and scope live in AssetListEntrySegmentsEntryRel, which neither JSON-WS nor REST serves,
        checked on 2026.Q1.7), so a dynamic Collection's rules are checked by the items they select: 'expect'."""
        d, problems = self.data, []
        stored = self.find()
        if stored is None:
            return [f"Collection '{self.erc}': not found in {self.where}"]
        name = f"Collection '{self.erc}'"
        found_type = "manual" if int(stored["type"]) else "dynamic"
        if found_type != d["type"]:
            problems.append(f"{name} type: found {found_type}, expected {d['type']}")  # builder-only
        if stored.get("assetEntryType") != self.definition["className"]:
            problems.append(  # builder-only
                f"{name} item type: found {stored.get('assetEntryType')}, expected "
                f"'{self.definition['externalReferenceCode']}' ({self.definition['className']})"
            )
        if stored.get("title") != d["title"]:
            problems.append(f"{name} title: found '{stored.get('title')}', expected '{d['title']}'")  # builder-only
        items = self.read_items(stored["assetListEntryId"])
        ercs = [self.item_erc(e["id"]) for e in items]
        print(f"{name} lists {len(ercs)} item(s): {', '.join(ercs) if ercs else '(none)'}.")
        if d["type"] == "manual":
            wanted = [i["item"] for i in d["items"]]
            if ercs != wanted:
                problems.append(f"{name} items: found {ercs}, expected {wanted}")  # builder-only
        else:
            expect = d.get("expect")
            if isinstance(expect, list) and ercs != expect:
                problems.append(f"{name} items ('expect'): found {ercs}, expected {expect}")  # builder-only
            elif isinstance(expect, dict) and len(ercs) != expect["count"]:
                problems.append(  # builder-only
                    f"{name} number of items ('expect'): found {len(ercs)}, expected {expect['count']}"
                )
            elif expect is None:
                print(
                    "Note: the file has no 'expect', so the Collection's filters, sort and Spaces are not checked "
                    "(Liferay has no API that reads them back); add 'expect' to check the items they select."
                )
            if not ercs and not problems:
                print(
                    "Warning: the Collection lists no items: check its filters, the Spaces and that the items are approved."
                )
        return problems


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", help="the collection file (liferay/collections/<slug>/collection.json)")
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
        print(f"OK: {args.file} is valid (Collection '{data['erc']}'). Liferay was not contacted.")
        return
    release, _ = liferay_version.workspace_version()
    deployer = Deployer(Liferay(), data, release)
    deployer.resolve()
    if not args.verify:
        deployer.deploy()
    problems = deployer.verify()
    if problems:
        heading = "differs from the file" if args.verify else "was saved but does not match the file"
        print(f"Error: Collection '{data['erc']}' {heading} in {len(problems)} point(s):")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    if args.verify:
        print(f"Collection '{data['erc']}' and the items it lists match {args.file}. Nothing was changed.")
        return
    where = {"collection": data["erc"]} | ({"space": data["space"]} if "space" in data else {})
    print(
        f"Collection '{data['erc']}' deployed and verified. Show it on a page with a CollectionDisplay whose "
        f"'collection' is {json.dumps(where)}."
    )


if __name__ == "__main__":
    main()
