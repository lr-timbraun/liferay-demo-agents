"""Unit tests for skills/collection-creation/scripts/deploy_collection.py (#235) and its read-only --verify (#571)."""

import importlib.util
import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "deploy_collection", ROOT / "skills/collection-creation/scripts/deploy_collection.py"
)
dc = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(dc)

CLASS_NAME = "com.liferay.object.model.ObjectDefinition#AB12"


def dynamic(**keys):
    base = {
        "erc": "ACME_NEWS",
        "title": "Latest news",
        "site": "ACME_SITE",
        "type": "dynamic",
        "structure": "ACME_NEWS_ARTICLE",
        "spaces": ["ACME_NEWSROOM"],
    }
    return {**base, **keys}


def manual(**keys):
    base = {
        "erc": "ACME_PICKED",
        "title": "Picked news",
        "site": "ACME_SITE",
        "type": "manual",
        "structure": "ACME_NEWS_ARTICLE",
        "items": [{"space": "ACME_NEWSROOM", "item": "ACME_NEWS_1"}],
    }
    return {**base, **keys}


def problems(data):
    return "\n".join(dc.validate(data))


# ---- offline validation ------------------------------------------------------------------------


@pytest.mark.parametrize(
    "name", ["collection.json", "collection-rules.json", "manual-collection.json", "news-collection.json"]
)
def test_the_fixtures_are_valid(name):
    fixture = json.loads((ROOT / "tests/fixtures/collection-creation" / name).read_text(encoding="utf-8"))
    assert dc.validate(fixture) == []


def test_a_valid_dynamic_and_manual_collection_pass():
    assert dc.validate(dynamic(filters=[{"field": "featured", "value": True}])) == []
    assert dc.validate(manual()) == []


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (dynamic(erc="acme"), "erc-format"),
        (dynamic(title=""), "title"),
        (dynamic(space="ACME_NEWSROOM"), "exactly one: the site"),
        (dynamic(object="ACME_TICKET"), "exactly one: the CMS content structure"),
        (dynamic(type="smart"), "'dynamic'"),
        (dynamic(spaces=[]), "spaces-in-scope"),
        (dynamic(items=[{"item": "X"}]), "only a manual Collection lists items"),
        (manual(filters=[]), "lists exactly its 'items'"),
        (manual(items=[]), "non-empty list"),
        (manual(items=[{"item": "ACME_NEWS_1"}]), "needs 'space'"),
        (manual(items=[{"space": "S", "item": "A"}, {"space": "S", "item": "A"}]), "listed twice"),
    ],
)
def test_invalid_files_are_refused(data, message):
    assert message in problems(data)


def test_a_collection_in_a_space_lists_that_space_and_names_no_spaces():
    data = dynamic(space="ACME_NEWSROOM")
    del data["site"], data["spaces"]
    assert dc.validate(data) == []
    assert "spaces-in-scope" in problems({**data, "spaces": ["OTHER"]})


def test_object_collections_live_in_sites():
    data = {"erc": "ACME_T", "title": "T", "space": "S", "type": "dynamic", "object": "ACME_TICKET"}
    assert "objects-in-sites" in problems(data)


@pytest.mark.parametrize(
    ("rule", "message"),
    [
        ({"field": "createDate", "operator": "contains", "value": "x"}, "operators"),
        ({"field": "createDate", "operator": "ge", "value": "15.03.2027"}, "relative date"),
        ({"field": "createDate", "operator": "between", "value": ["2027-01-01"]}, "two dates"),
        ({"field": "viewCount", "operator": "gt", "value": "ten"}, "a number"),
        ({"field": "tags", "operator": "contains", "value": "solar"}, "list of tag names"),
        # Taxonomy lives in the CMS group (#291): categories are a plain list, the old per-Space map is refused.
        ({"field": "categories", "operator": "contains", "value": {"ACME_NEWSROOM": ["CAT"]}}, "list of category ERCs"),
        ({"field": "externalReferenceCode", "operator": "eq", "value": "A", "match": "any"}, "'match' only applies"),
        ({"field": "title", "operator": "contains", "value": "x", "match": "some"}, "'any'"),
        ({"field": "title", "value": "x"}, "operators"),
    ],
)
def test_rules_on_common_fields_are_checked_offline(rule, message):
    assert message in problems(dynamic(filters=[rule]))


def test_relative_dates_and_ranges_pass():
    rules = [
        {"field": "createDate", "operator": "ge", "value": "past-month"},
        {"field": "displayDate", "operator": "between", "value": ["2027-01-01", "2027-03-31"]},
        {"field": "viewCount", "operator": "between", "value": [10, 100]},
    ]
    assert dc.validate(dynamic(filters=rules)) == []


def test_one_rule_per_field_operator_and_match():
    rule = {"field": "tags", "operator": "contains", "value": ["a"], "match": "any"}
    assert "one-rule-per-operator" in problems(dynamic(filters=[rule, dict(rule, value=["b"])]))
    assert dc.validate(dynamic(filters=[rule, dict(rule, match="all")])) == []


def test_sort_has_one_or_two_levels_and_sortable_fields():
    assert dc.validate(dynamic(sort=[{"field": "title", "direction": "asc"}])) == []
    assert "two-sort-levels" in problems(dynamic(sort=[{"field": "title", "direction": "asc"}] * 3))
    assert "sortable-fields" in problems(dynamic(sort=[{"field": "tags", "direction": "asc"}]))
    assert "'asc' or 'desc'" in problems(dynamic(sort=[{"field": "title", "direction": "up"}]))


# ---- resolving and sending (fake Liferay) ------------------------------------------------------


def field(name, business, indexed=True, keyword=False, **extra):
    return {"name": name, "businessType": business, "indexed": indexed, "indexedAsKeyword": keyword, **extra}


STRUCTURE = {
    "id": 7,
    "externalReferenceCode": "ACME_NEWS_ARTICLE",
    "className": CLASS_NAME,
    "scope": "depot",
    "restContextPath": "/o/c/acmenewsarticles",
    "objectFields": [
        field("headline", "Text"),
        field("code", "Text", keyword=True),
        field("body", "RichText"),
        field("publishedOn", "Date", indexed=False),
        field("eventDate", "Date"),
        field("featured", "Boolean"),
        field("region", "Picklist", listTypeDefinitionExternalReferenceCode="ACME_REGION"),
        field("photo", "Attachment"),
        field("createDate", "DateTime", system=True),
    ],
}


class FakeLiferay:
    def __init__(self, definition=STRUCTURE, collections=None, items=None):
        self.definition = definition
        self.collections = collections or []
        self.items = items or {}  # collection id -> [entry ids]
        self.calls = []

    def get(self, path):
        if path.startswith("/o/headless-admin-site/v1.0/sites/"):
            return 200, {"id": 100}
        if "/connected-sites" in path:
            return 200, {"items": [{"externalReferenceCode": "ACME_SITE"}]}
        if path.startswith("/o/headless-asset-library/v1.0/asset-libraries/"):
            return 200, {"siteId": 200 + len(path)}
        if path.startswith("/o/object-admin/v1.0/object-definitions/by-external-reference-code/"):
            return 200, self.definition
        if "list-type-definitions" in path:
            return 200, {"listTypeEntries": [{"key": "north", "name": "North"}, {"key": "south", "name": "South"}]}
        if "/sites/L_CMS/taxonomy-categories/by-external-reference-code/" in path:
            return 200, {"id": 55, "name": "Solar"}
        if "/content-set-elements" in path:
            collection = int(path.split("/content-sets/")[1].split("/")[0])
            return 200, {"items": [{"id": i} for i in self.items.get(collection, [])], "lastPage": 1}
        if "/by-external-reference-code/" in path:
            erc = path.rsplit("/", 1)[1]
            return 200, {"id": int(erc.rsplit("_", 1)[1])}
        return 404, None

    def jsonws(self, method, **params):
        self.calls.append((method, params))
        if method == "/classname/fetch-class-name":
            return 200, {"classNameId": "900"}
        if method == "/assetentry/get-entry":
            return 200, {"entryId": str(1000 + int(params["classPK"]))}
        if method.endswith("/get-asset-list-entries"):
            return 200, self.collections
        if method.endswith("/fetch-asset-list-entry-by-external-reference-code"):
            found = [c for c in self.collections if c["externalReferenceCode"] == params["externalReferenceCode"]]
            return 200, found[0] if found else {}
        return 200, {}


def resolved(data, **fake):
    deployer = dc.Deployer(FakeLiferay(**fake), data)
    deployer.resolve()
    return deployer


def test_rules_are_sent_in_liferays_2026q4_format():
    data = dynamic(
        filters=[
            {"field": "featured", "value": True},
            {"field": "eventDate", "operator": "ge", "value": "past-week"},
            {"field": "headline", "operator": "contains", "value": "solar plant", "match": "all"},
            {"field": "code", "operator": "eq", "value": "A-1"},
            {"field": "region", "operator": "contains", "value": ["north"]},
            {"field": "tags", "operator": "not-contains", "value": ["internal"]},
            {"field": "categories", "operator": "contains", "value": ["ACME_SOLAR"]},
            {"field": "title", "operator": "contains", "value": "plant"},
        ],
        sort=[{"field": "eventDate", "direction": "desc"}, {"field": "title", "direction": "asc"}],
    )
    deployer = resolved(data)
    settings = dict(line.split("=", 1) for line in deployer.type_settings().splitlines())
    # anyAssetType holds the class name id: Liferay derives the Collection's item type from it
    assert settings["anyAssetType"] == settings["classNameIds"] == "900"
    erc = {"objectDefinitionExternalReferenceCode": "ACME_NEWS_ARTICLE"}
    assert json.loads(settings["filters"]) == [
        {**erc, "propertyName": "featured", "value": "true"},
        {**erc, "propertyName": "eventDate", "operatorName": "ge", "value": "past-week"},
        {**erc, "propertyName": "headline", "operatorName": "contains", "quantifier": "all", "value": "solar plant"},
        {**erc, "propertyName": "code", "operatorName": "eq", "value": "A-1"},
        {
            **erc,
            "propertyName": "region",
            "operatorName": "contains",
            "quantifier": "any",
            "value": [{"label": "North", "value": "north"}],
        },
        {
            "propertyName": "assetTags",
            "operatorName": "not-contains",
            "quantifier": "any",
            "value": [{"label": "internal", "value": "internal"}],
        },
        {
            "propertyName": "assetCategories",
            "operatorName": "contains",
            "quantifier": "any",
            "value": [{"label": "Solar", "value": "55"}],
        },
        {"propertyName": "title", "operatorName": "contains", "quantifier": "any", "value": "plant"},
    ]
    assert json.loads(settings["orderByColumn1"]) == {**erc, "propertyName": "eventDate"}
    assert settings["orderByType1"] == "DESC"
    assert settings["orderByColumn2"] == "title" and settings["orderByType2"] == "ASC"


@pytest.mark.parametrize(
    ("rules", "sort", "message"),
    [
        ([{"field": "publishedOn", "operator": "ge", "value": "2027-01-01"}], None, "searchable-fields"),
        (None, [{"field": "publishedOn", "direction": "desc"}], '"searchable": true'),
        ([{"field": "photo", "operator": "eq", "value": "x"}], None, "filterable-fields"),
        (None, [{"field": "body", "direction": "asc"}], "Liferay cannot sort by it"),
        ([{"field": "code", "operator": "contains", "value": "x"}], None, "['eq', 'not-eq']"),
        ([{"field": "region", "operator": "contains", "value": ["east"]}], None, "not keys of the field's picklist"),
        ([{"field": "nope", "operator": "eq", "value": "x"}], None, "neither a field"),
    ],
)
def test_fields_are_checked_against_the_live_definition(capsys, rules, sort, message):
    data = dynamic(**({"filters": rules} if rules else {}), **({"sort": sort} if sort else {}))
    with pytest.raises(SystemExit):
        resolved(data)
    assert message in capsys.readouterr().out


def test_a_title_another_collection_has_is_refused(capsys):
    taken = [{"externalReferenceCode": "OTHER", "title": "Latest news"}]
    with pytest.raises(SystemExit):
        resolved(dynamic(), collections=taken)
    assert "unique-title" in capsys.readouterr().out


def test_company_scoped_objects_are_refused():
    company = dict(STRUCTURE, scope="company")
    data = {"erc": "ACME_T", "title": "T", "site": "ACME_SITE", "type": "dynamic", "object": "ACME_TICKET"}
    with pytest.raises(SystemExit, match="objects-in-sites"):
        resolved(data, definition=company)


def test_a_collection_in_a_space_lists_only_that_space():
    data = dynamic(space="ACME_NEWSROOM")
    del data["site"], data["spaces"]
    deployer = resolved(data)
    assert deployer.group_ids == [deployer.group_id]


def test_manual_items_are_replaced_in_order_only_when_they_differ():
    stored = {"assetListEntryId": 5, "externalReferenceCode": "ACME_PICKED", "title": "Picked news", "type": 1}
    data = manual(items=[{"space": "S", "item": "ACME_NEWS_2"}, {"space": "S", "item": "ACME_NEWS_1"}])
    deployer = resolved(data, collections=[stored], items={5: [1, 2]})
    deployer.liferay.calls.clear()
    deployer.replace_items(stored)
    methods = [m.rsplit("/", 1)[1] for m, _ in deployer.liferay.calls]
    # Liferay deletes selections by position: every one goes, then the file's are added in order
    assert methods == ["delete-asset-entry-selection", "delete-asset-entry-selection", "add-asset-entry-selections"]
    assert deployer.liferay.calls[-1][1]["assetEntryIds"] == "1002,1001"

    deployer = resolved(data, collections=[stored], items={5: [2, 1]})
    deployer.liferay.calls.clear()
    deployer.replace_items(stored)
    assert deployer.liferay.calls == []


# ---- the filter model before 2026.Q4 (#567) ------------------------------------------------------------------------

LTS = dc.liferay_version.parse("2026.q1.16-lts")
Q3 = dc.liferay_version.parse("2026.q3.11")
Q4 = dc.liferay_version.parse("2026.q4.3")


def resolved_on(release, data):
    deployer = dc.Deployer(FakeLiferay(), data, release)
    deployer.resolve()
    return deployer


@pytest.mark.parametrize("release", [LTS, Q3])
def test_older_releases_get_tags_categories_and_keywords_as_query_lines(release):
    data = dynamic(
        filters=[
            {"field": "tags", "operator": "contains", "value": ["solar", "augsburg"], "match": "all"},
            {"field": "tags", "operator": "not-contains", "value": ["internal"]},
            {"field": "categories", "operator": "contains", "value": ["ACME_SOLAR"]},
            {"field": "keywords", "operator": "contains", "value": "plant"},
        ],
        sort=[{"field": "title", "direction": "asc"}],
    )
    settings = dict(line.split("=", 1) for line in resolved_on(release, data).type_settings().splitlines())
    assert "filters" not in settings  # those releases ignore it, without an error
    assert {k: v for k, v in settings.items() if k.startswith("query")} == {
        "queryAndOperator0": "true",
        "queryContains0": "true",
        "queryName0": "assetTags",
        "queryValues0": "solar,augsburg",
        "queryAndOperator1": "false",
        "queryContains1": "false",
        "queryName1": "assetTags",
        "queryValues1": "internal",
        "queryAndOperator2": "false",
        "queryContains2": "true",
        "queryName2": "assetCategories",
        "queryValues2": "55",
        "queryAndOperator3": "false",
        "queryContains3": "true",
        "queryName3": "keywords",
        "queryValues3": "plant",
    }
    assert settings["orderByColumn1"] == "title"


@pytest.mark.parametrize(
    "rule",
    [
        {"field": "featured", "value": True},
        {"field": "eventDate", "operator": "ge", "value": "past-week"},
        {"field": "title", "operator": "contains", "value": "plant"},
    ],
)
def test_older_releases_refuse_field_and_date_rules(capsys, rule):
    with pytest.raises(SystemExit):
        resolved_on(LTS, dynamic(filters=[rule]))
    out = capsys.readouterr().out
    assert "[collection-creation.filters-by-version]" in out and "2026.Q1.16 LTS" in out


@pytest.mark.parametrize("release", [Q4, None])
def test_2026q4_and_an_unknown_release_keep_the_filters_line(release):
    data = dynamic(filters=[{"field": "featured", "value": True}])
    settings = dict(line.split("=", 1) for line in resolved_on(release, data).type_settings().splitlines())
    assert json.loads(settings["filters"])[0]["propertyName"] == "featured"
    assert not any(k.startswith("query") for k in settings)


# ---- read-only --verify (#571) -------------------------------------------------------------------------------------

# The JSON-WS methods --verify may call: each is a POST, as every JSON-WS call is, but each only reads
READS = {
    "/classname/fetch-class-name",
    "/assetentry/get-entry",
    "/assetlist.assetlistentry/get-asset-list-entries",
    "/assetlist.assetlistentry/fetch-asset-list-entry-by-external-reference-code",
}


class ReadOnly(FakeLiferay):
    """The fake Liferay above, failing the test on any write: a REST call other than GET or a JSON-WS method that is
    not one of the reads above."""

    def get(self, path):
        if path.endswith("?fields=externalReferenceCode"):
            return 200, {"externalReferenceCode": f"ACME_NEWS_{path.split('?')[0].rsplit('/', 1)[1]}"}
        return super().get(path)

    def request(self, method, path, **_):
        if method != "GET":
            raise AssertionError(f"--verify wrote to Liferay: {method} {path}")
        return self.get(path)

    def jsonws(self, method, **params):
        if method not in READS:
            raise AssertionError(f"--verify wrote to Liferay: JSON-WS {method}")
        return super().jsonws(method, **params)


STORED_MANUAL = {
    "assetListEntryId": 5,
    "externalReferenceCode": "ACME_PICKED",
    "title": "Picked news",
    "type": 1,
    "assetEntryType": CLASS_NAME,
}
STORED_DYNAMIC = dict(STORED_MANUAL, assetListEntryId=6, externalReferenceCode="ACME_NEWS", title="Latest news", type=0)
PICKED = manual(items=[{"space": "S", "item": "ACME_NEWS_2"}, {"space": "S", "item": "ACME_NEWS_1"}])


def verify(monkeypatch, tmp_path, data, **fake):
    """Runs the script with --verify against a read-only fake Liferay; returns the exit code."""
    path = tmp_path / "collection.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    liferay = ReadOnly(**fake)
    monkeypatch.setattr(dc, "Liferay", lambda: liferay)
    monkeypatch.setattr(dc.liferay_version, "workspace_version", lambda: (Q4, "test"))
    monkeypatch.setattr(sys, "argv", ["deploy_collection.py", str(path), "--verify"])
    try:
        dc.main()
    except SystemExit as stop:
        return stop.code
    return 0


def test_verify_an_unchanged_manual_collection_matches_without_writing(monkeypatch, tmp_path, capsys):
    assert verify(monkeypatch, tmp_path, PICKED, collections=[STORED_MANUAL], items={5: [2, 1]}) == 0
    out = capsys.readouterr().out
    assert "Collection 'ACME_PICKED' and the items it lists match " in out and "Nothing was changed." in out


def test_verify_an_unchanged_dynamic_collection_matches_without_writing(monkeypatch, tmp_path, capsys):
    data = dynamic(expect=["ACME_NEWS_3", "ACME_NEWS_4"])
    assert verify(monkeypatch, tmp_path, data, collections=[STORED_DYNAMIC], items={6: [3, 4]}) == 0
    assert "Nothing was changed." in capsys.readouterr().out


def test_verify_names_reordered_items_with_found_and_expected(monkeypatch, tmp_path, capsys):
    assert verify(monkeypatch, tmp_path, PICKED, collections=[STORED_MANUAL], items={5: [1, 2]}) == 1
    out = capsys.readouterr().out
    assert "Error: Collection 'ACME_PICKED' differs from the file in 1 point(s):" in out
    assert "  - Collection 'ACME_PICKED' items: found ['ACME_NEWS_1', 'ACME_NEWS_2'], expected " in out


def test_verify_names_a_changed_title_and_type(monkeypatch, tmp_path, capsys):
    changed = dict(STORED_MANUAL, title="Picks", type=0)
    assert verify(monkeypatch, tmp_path, PICKED, collections=[changed], items={5: [2, 1]}) == 1
    out = capsys.readouterr().out
    assert "in 2 point(s):" in out
    assert "  - Collection 'ACME_PICKED' type: found dynamic, expected manual" in out
    assert "  - Collection 'ACME_PICKED' title: found 'Picks', expected 'Picked news'" in out


def test_verify_names_items_a_dynamic_collection_no_longer_selects(monkeypatch, tmp_path, capsys):
    data = dynamic(expect={"count": 3})
    assert verify(monkeypatch, tmp_path, data, collections=[STORED_DYNAMIC], items={6: [3, 4]}) == 1
    assert "number of items ('expect'): found 2, expected 3" in capsys.readouterr().out


def test_verify_reports_a_missing_collection(monkeypatch, tmp_path, capsys):
    assert verify(monkeypatch, tmp_path, PICKED) == 1
    out = capsys.readouterr().out
    assert "differs from the file in 1 point(s):" in out
    assert "  - Collection 'ACME_PICKED': not found in site 'ACME_SITE'" in out
