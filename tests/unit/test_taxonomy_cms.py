"""Unit tests for taxonomy in the CMS group (#291): deploy_taxonomy.py, the category check of deploy_content.py and
the category filters of Collection Displays and Collections, and the read-only --verify mode (#178).

The CMS editor offers a Space only vocabularies of the CMS group (ERC L_CMS) that are made available to the Space
through assetLibraries: [] for all Spaces (read back as [{"id": -1}]), or the listed Spaces. Editors who are Space
members see a category only with a VIEW grant on it (User), guests with Guest VIEW (verified on 2026.Q4.3).
"""

import importlib.util
import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


taxonomy = load("deploy_taxonomy", "skills/liferay-content/scripts/deploy_taxonomy.py")
content = load("deploy_content", "skills/liferay-content/scripts/deploy_content.py")
pages = load("page_assembly_api", "skills/page-creation/scripts/page_assembly_api.py")

T = "/o/headless-admin-taxonomy/v1.0"


def data(visibility="public", **extra):
    return {
        "vocabulary": {"erc": "ACME_TOPIC", "name": "Topic", "visibility": visibility},
        "categories": [{"erc": "ACME_TOPIC_SOLAR", "name": "Solar"}],
        **extra,
    }


# ---- the file ------------------------------------------------------------------------------------


def test_an_owning_space_is_refused_with_the_rule():
    problems = taxonomy.validate(data(space="ACME_NEWSROOM"))
    assert any(p.startswith("space: [liferay-content.taxonomy-in-cms]") for p in problems)


@pytest.mark.parametrize("spaces", [[], "ACME_NEWSROOM", ["acme"], ["ACME_A", "ACME_A"], [1]])
def test_spaces_must_be_a_list_of_distinct_space_ercs(spaces):
    assert any(p.startswith("spaces:") for p in taxonomy.validate(data(spaces=spaces)))


def test_without_spaces_or_with_some_the_file_is_valid():
    assert taxonomy.validate(data()) == []
    assert taxonomy.validate(data(spaces=["ACME_NEWSROOM", "ACME_PRESS"])) == []
    assert taxonomy.validate({"tags": ["solar"]}) == []


def test_public_vocabulary_means_guest_view():
    assert taxonomy.guest_view(data("public")) is True
    assert taxonomy.guest_view({"vocabulary": {"erc": "A", "name": "A"}}) is True
    assert taxonomy.guest_view(data("internal")) is None
    assert taxonomy.guest_view(data("public", guestView=False)) is False
    assert taxonomy.guest_view({"tags": ["a"]}) is None


def test_guest_view_must_be_boolean_and_not_on_internal_vocabulary():
    assert any("guestView" in p for p in taxonomy.validate(data(guestView="yes")))
    assert any("internal" in p for p in taxonomy.validate(data("internal", guestView=True)))
    assert taxonomy.validate(data("internal", guestView=False)) == []


# ---- request bodies ------------------------------------------------------------------------------


def test_asset_libraries_are_empty_for_all_spaces_and_name_the_listed_ones():
    assert taxonomy.libraries(None) == []
    assert taxonomy.libraries(["ACME_A", "ACME_B"]) == [
        {"externalReferenceCode": "ACME_A"},
        {"externalReferenceCode": "ACME_B"},
    ]


def test_stored_spaces_reads_all_spaces_and_listed_ones_back():
    assert taxonomy.stored_spaces({"assetLibraries": [{"id": -1}]}) is None
    assert taxonomy.stored_spaces({"assetLibraries": [{"id": 5, "externalReferenceCode": "ACME_A"}]}) == {"ACME_A"}


def test_the_vocabulary_body_carries_the_spaces():
    deployer = taxonomy.Deployer(None, data(spaces=["ACME_A"]))
    body = deployer.vocabulary_body([{"type": "AllAssetTypes"}])
    assert body["assetLibraries"] == [{"externalReferenceCode": "ACME_A"}]
    assert body["visibilityType"] == "PUBLIC" and body["externalReferenceCode"] == "ACME_TOPIC"
    assert taxonomy.Deployer(None, data()).vocabulary_body([])["assetLibraries"] == []


# ---- visibility ----------------------------------------------------------------------------------

OWNER = {"roleName": "Owner", "actionIds": ["DELETE", "PERMISSIONS", "UPDATE", "VIEW"]}


def held(update):
    return {p["roleName"]: set(p["actionIds"]) for p in update}


def test_editors_always_and_guests_for_a_public_vocabulary_get_view():
    update = taxonomy.view_update({"items": [OWNER]}, True)
    assert held(update)["User"] == {"VIEW"} and held(update)["Guest"] == {"VIEW"}
    assert held(update)["Owner"] == set(OWNER["actionIds"])  # the PUT replaces the list: others are sent back
    assert "Guest" not in held(taxonomy.view_update({"items": [OWNER]}, None))


def test_guest_view_false_removes_guest_but_keeps_editors():
    permissions = {"items": [OWNER, {"roleName": "Guest", "actionIds": ["VIEW"]}]}
    update = held(taxonomy.view_update(permissions, False))
    assert update["User"] == {"VIEW"} and update["Guest"] == set()


def test_nothing_is_sent_when_the_grants_are_in_place():
    permissions = {"items": [OWNER, {"roleName": "User", "actionIds": ["VIEW"]}]}
    assert taxonomy.view_update(permissions, None) is None
    assert taxonomy.view_update(permissions, False) is None
    both = {"items": permissions["items"] + [{"roleName": "Guest", "actionIds": ["VIEW"]}]}
    assert taxonomy.view_update(both, True) is None


def test_view_problems_name_missing_and_left_over_grants():
    only_owner = {"items": [OWNER]}
    assert "editors (User) cannot view it" in taxonomy.view_problems("v", only_owner, None)[0]
    guest = {"items": [{"roleName": "User", "actionIds": ["VIEW"]}, {"roleName": "Guest", "actionIds": ["VIEW"]}]}
    assert taxonomy.view_problems("v", guest, True) == []
    assert "Guest can still view it" in taxonomy.view_problems("v", guest, False)[0]


# ---- deploy and verify against a fake Liferay ----------------------------------------------------


class FakeLiferay:
    """Stores vocabulary, categories and tags of the CMS group and answers the Space lookup like 2026.Q4.3."""

    def __init__(self, spaces=("ACME_A", "ACME_B", "ACME_C")):
        self.spaces = {erc: 100 + i for i, erc in enumerate(spaces)}
        self.vocabulary = None
        self.categories = {}
        self.tags = {}
        self.permissions = {}
        self.sent = []

    def get(self, path, headers=None):
        return self.request("GET", path)

    def request(self, method, path, body=None):
        self.sent.append((method, path, body))
        if path.startswith("/o/headless-asset-library/v1.0/asset-libraries/"):
            erc = path.rsplit("/", 1)[1]
            return (200, {"siteId": self.spaces[erc]}) if erc in self.spaces else (404, {})
        if path.startswith("/o/headless-asset-library/v1.0/asset-libraries?"):
            items = [{"externalReferenceCode": e, "siteId": g, "type": "Space"} for e, g in self.spaces.items()]
            return 200, {"items": items + [{"externalReferenceCode": "D", "siteId": 9, "type": "DesignLibrary"}]}
        if "/sites/L_CMS/taxonomy-vocabularies/by-external-reference-code/" in path:
            if method == "PUT":
                self.vocabulary = {**body, "id": 7}
            stored = dict(self.vocabulary)
            stored["assetLibraries"] = stored["assetLibraries"] or [{"id": -1}]
            return 200, stored
        if "/taxonomy-vocabularies/7/taxonomy-categories/by-external-reference-code/" in path:
            erc = path.rsplit("/", 1)[1]
            if method == "PUT":
                self.categories[erc] = {**body, "id": self.categories[erc]["id"]}
            return (200, self.categories[erc]) if erc in self.categories else (404, {})
        if path == f"{T}/taxonomy-vocabularies/7/taxonomy-categories" and method == "POST":
            self.categories[body["externalReferenceCode"]] = {**body, "id": 50 + len(self.categories)}
            return 200, self.categories[body["externalReferenceCode"]]
        if path.startswith(f"{T}/taxonomy-vocabularies/7/taxonomy-categories?flatten=true"):
            return 200, {"items": list(self.categories.values()), "lastPage": 1}
        if path.endswith("/permissions"):
            if method == "PUT":
                self.permissions[path] = {"items": body}
            return 200, self.permissions.get(path, {"items": [OWNER]})
        if "/asset-libraries/" in path and "/taxonomy-categories?filter=" in path:
            group = int(path.split("/asset-libraries/")[1].split("/")[0])
            space = next(e for e, g in self.spaces.items() if g == group)
            listed = [lib["externalReferenceCode"] for lib in self.vocabulary["assetLibraries"]]
            offered = not listed or space in listed
            return 200, {"items": list(self.categories.values()) if offered else [], "lastPage": 1}
        if "/sites/L_CMS/keywords/by-external-reference-code/" in path:
            erc = path.rsplit("/", 1)[1]
            if method == "PUT":
                self.tags[erc] = dict(body)
            stored = dict(self.tags[erc])
            stored["assetLibraries"] = stored["assetLibraries"] or [{"id": -1}]
            return 200, stored
        raise AssertionError(f"unexpected {method} {path}")


def deployed(file, liferay=None):
    liferay = liferay or FakeLiferay()
    deployer = taxonomy.Deployer(liferay, file)
    deployer.deploy()
    return liferay, deployer


def test_everything_is_saved_in_the_cms_group_for_the_listed_spaces():
    liferay, deployer = deployed(data(spaces=["ACME_A", "ACME_B"], tags=["solar"]))
    puts = [(p, b) for m, p, b in liferay.sent if m == "PUT" and not p.endswith("/permissions")]
    assert puts[0][0] == f"{T}/sites/L_CMS/taxonomy-vocabularies/by-external-reference-code/ACME_TOPIC"
    assert puts[0][1]["assetLibraries"] == [{"externalReferenceCode": "ACME_A"}, {"externalReferenceCode": "ACME_B"}]
    tag_path, tag = puts[-1]
    assert tag_path == f"{T}/sites/L_CMS/keywords/by-external-reference-code/TAG_SOLAR"
    assert tag["assetLibraries"] == puts[0][1]["assetLibraries"] and tag["name"] == "solar"
    assert deployer.verify() == []


def test_editors_and_guests_can_view_the_vocabulary_and_its_categories():
    liferay, deployer = deployed(data())
    for path in (f"{T}/taxonomy-vocabularies/7/permissions", f"{T}/taxonomy-categories/50/permissions"):
        assert taxonomy.viewers(liferay.permissions[path]) >= {"User", "Guest"}
    assert deployer.verify() == []


def test_a_rerun_sends_no_permissions():
    liferay, _ = deployed(data())
    liferay.sent.clear()
    deployed(data(), liferay)
    assert not [p for m, p, _ in liferay.sent if m == "PUT" and p.endswith("/permissions")]


def test_verify_finds_a_vocabulary_offered_in_an_unlisted_space():
    liferay, deployer = deployed(data(spaces=["ACME_A"]))
    liferay.vocabulary["assetLibraries"] = []  # as if Liferay had stored "all Spaces"
    problems = "\n".join(deployer.verify())
    assert "available to all Spaces, expected spaces ACME_A" in problems
    assert "offers ['ACME_TOPIC_SOLAR'] in space 'ACME_B', which is not listed" in problems


def test_the_space_lookup_filters_by_the_stored_type_ids():
    # Liferay stores a structure's class name id as typeId, not the definition id; the editor filters by it.
    liferay, deployer = deployed(data())
    liferay.vocabulary["assetTypes"] = [{"type": "News", "typeId": 40155}]
    deployer.expected_types = {"News"}
    liferay.sent.clear()
    assert deployer.verify() == []
    lookups = [p for _, p, _ in liferay.sent if "/taxonomy-categories?filter=" in p]
    assert lookups and all("%2740155%27" in p for p in lookups)


def test_a_missing_space_stops_before_anything_is_saved():
    with pytest.raises(SystemExit, match="space 'ACME_X' does not exist"):
        deployed(data(spaces=["ACME_X"]))


# ---- content items and Collection Displays -------------------------------------------------------


class ContentLiferay:
    def __init__(self, libraries):
        self.libraries = libraries

    def get(self, path):
        if path.startswith(f"{T}/sites/L_CMS/taxonomy-categories/by-external-reference-code/"):
            return 200, {"id": 51, "taxonomyVocabularyId": 7}
        if path.startswith(f"{T}/taxonomy-vocabularies/7?"):
            return 200, {"assetLibraries": self.libraries}
        return 404, {}


@pytest.mark.parametrize(
    ("libraries", "available"),
    [
        ([{"id": -1}], True),
        ([{"externalReferenceCode": "ACME_A"}], True),
        ([{"externalReferenceCode": "ACME_B"}], False),
    ],
)
def test_an_item_may_use_categories_of_vocabularies_available_to_its_space(libraries, available):
    deployer = content.Deployer.__new__(content.Deployer)
    deployer.liferay = ContentLiferay(libraries)
    deployer.data = {"space": "ACME_A"}
    deployer.category_ids, deployer.category_vocabularies, deployer.vocabulary_spaces = {}, {}, {}
    assert deployer.find_category("ACME_TOPIC_SOLAR") == 51
    assert deployer.available_here("ACME_TOPIC_SOLAR") is available


def test_a_collection_display_refuses_category_filters():
    # Liferay ignores a provider filter on CMS-group categories (2026.Q4.3): a Collection must filter them.
    layout = {"site": "S", "page": "p", "masterPage": "m", "name": "N", "friendlyUrl": "/p", "elements": []}
    for categories in (["ACME_TOPIC_SOLAR"], {"ACME_A": ["ACME_TOPIC_SOLAR"]}):
        a = pages.Assembler(layout, None)
        assert a.collection_filter("list", {"categories": categories}, {}) == {}
        assert "[page-creation.collection-display-limits]" in "\n".join(a.errors)
        assert "Collection with a 'categories' rule" in "\n".join(a.errors)


# ---- read-only --verify (#178) -------------------------------------------------------------------------------------

VIEWERS = {"items": [{"roleName": "User", "actionIds": ["VIEW"]}, {"roleName": "Guest", "actionIds": ["VIEW"]}]}


def taxonomy_file(**extra):
    return {
        "spaces": ["ACME_A"],
        "defaultLanguage": "en-US",
        "vocabulary": {"erc": "ACME_TOPIC", "name": {"en-US": "Topic", "de-DE": "Thema"}, "description": "Topics"},
        "categories": [
            {"erc": "ACME_TOPIC_ENERGY", "name": "Energy"},
            {"erc": "ACME_TOPIC_SOLAR", "parent": "ACME_TOPIC_ENERGY", "name": {"en-US": "Solar", "de-DE": "Solar"}},
        ],
        "tags": ["solar"],
        **extra,
    }


def stored_taxonomy():
    """Vocabulary, categories and tag as the taxonomy API answers them, with the fields Liferay fills in itself."""
    vocabulary = {
        "id": 7,
        "externalReferenceCode": "ACME_TOPIC",
        "name": "Topic",
        "name_i18n": {"en-US": "Topic", "de-DE": "Thema"},
        "description": "Topics",
        "description_i18n": {"en-US": "Topics"},
        "visibilityType": "PUBLIC",
        "multiValued": True,
        "assetTypes": [{"type": "AllAssetTypes", "subtype": "AllAssetSubtypes", "typeId": 0, "required": False}],
        "assetLibraries": [{"externalReferenceCode": "ACME_A", "id": 100}],
        "dateCreated": "2026-12-01T10:00:00Z",
        "numberOfTaxonomyCategories": 1,
    }
    categories = {
        "ACME_TOPIC_ENERGY": {"id": 50, "name": "Energy", "name_i18n": {"en-US": "Energy"}},
        "ACME_TOPIC_SOLAR": {
            "id": 51,
            "name": "Solar",
            "name_i18n": {"en-US": "Solar", "de-DE": "Solar"},
            "parentTaxonomyCategory": {"id": 50, "externalReferenceCode": "ACME_TOPIC_ENERGY"},
        },
    }
    for erc, category in categories.items():
        category.update(externalReferenceCode=erc, taxonomyVocabularyId=7, dateCreated="2026-12-01T10:00:00Z")
    tag = {
        "id": 70,
        "name": "solar",
        "externalReferenceCode": "TAG_SOLAR",
        "assetLibraries": [{"externalReferenceCode": "ACME_A"}],
    }
    return vocabulary, categories, tag


class ReadOnlyTaxonomyLiferay:
    """Answers the reads deploy_taxonomy.py makes and fails the test on any write."""

    def __init__(self, vocabulary=None, categories=None, tag=None):
        self.vocabulary, self.categories, self.tag = vocabulary, categories or {}, tag
        self.spaces = {"ACME_A": 100, "ACME_B": 101}
        self.headers = {}

    def get(self, path, headers=None):
        self.headers[path] = headers
        return self.request("GET", path)

    def request(self, method, path, body=None):
        if method != "GET":
            raise AssertionError(f"--verify wrote to Liferay: {method} {path}")
        if path.startswith("/o/headless-asset-library/v1.0/asset-libraries/"):
            erc = path.rsplit("/", 1)[1]
            return (200, {"siteId": self.spaces[erc]}) if erc in self.spaces else (404, {})
        if path.startswith("/o/headless-asset-library/v1.0/asset-libraries?"):
            return 200, {
                "items": [{"externalReferenceCode": e, "siteId": g, "type": "Space"} for e, g in self.spaces.items()]
            }
        if path == f"{T}/sites/L_CMS/taxonomy-vocabularies/by-external-reference-code/ACME_TOPIC":
            return (200, self.vocabulary) if self.vocabulary else (404, {})
        if path.startswith(f"{T}/taxonomy-vocabularies/7/taxonomy-categories?flatten=true"):
            return 200, {"items": list(self.categories.values()), "lastPage": 1}
        if "/taxonomy-vocabularies/7/taxonomy-categories/by-external-reference-code/" in path:
            erc = path.rsplit("/", 1)[1]
            return (200, self.categories[erc]) if erc in self.categories else (404, {})
        if path.endswith("/permissions"):
            return 200, VIEWERS
        if "/asset-libraries/100/taxonomy-categories?filter=" in path:
            return 200, {"items": list(self.categories.values()), "lastPage": 1}
        if "/asset-libraries/101/taxonomy-categories?filter=" in path:
            return 200, {"items": [], "lastPage": 1}
        if path == f"{T}/sites/L_CMS/keywords/by-external-reference-code/TAG_SOLAR":
            return (200, self.tag) if self.tag else (404, {})
        raise AssertionError(f"unexpected {method} {path}")

    def jsonws(self, method, **params):
        raise AssertionError(f"--verify called JSON-WS: {method}")


def taxonomy_verified(liferay, file=None):
    deployer = taxonomy.Deployer(liferay, file or taxonomy_file())
    return deployer.read_for_verify() or deployer.verify()


def test_verify_an_unchanged_taxonomy_writes_nothing():
    liferay = ReadOnlyTaxonomyLiferay(*stored_taxonomy())
    assert taxonomy_verified(liferay) == []
    # names are read in every language
    vocabulary_path = f"{T}/sites/L_CMS/taxonomy-vocabularies/by-external-reference-code/ACME_TOPIC"
    assert liferay.headers[vocabulary_path] == taxonomy.ALL_LANGUAGES


def test_verify_names_each_changed_point_of_the_taxonomy():
    vocabulary, categories, tag = stored_taxonomy()
    vocabulary["name_i18n"]["de-DE"] = "Themen"
    vocabulary["multiValued"] = False
    categories["ACME_TOPIC_ENERGY"]["name_i18n"] = {"en-US": "Power"}
    del categories["ACME_TOPIC_SOLAR"]["parentTaxonomyCategory"]
    tag["assetLibraries"] = [{"id": -1}]
    assert taxonomy_verified(ReadOnlyTaxonomyLiferay(vocabulary, categories, tag)) == [
        "vocabulary 'ACME_TOPIC': name [de-DE] is 'Themen', expected 'Thema'",
        "vocabulary 'ACME_TOPIC': multiValued is False, expected True",
        "category 'ACME_TOPIC_ENERGY': name [en-US] is 'Power', expected 'Energy'",
        "category 'ACME_TOPIC_SOLAR': parent is the vocabulary, expected ACME_TOPIC_ENERGY",
        "tag 'solar' is available to all Spaces, expected spaces ACME_A",
    ]


def test_verify_reports_what_does_not_exist():
    _, categories, _ = stored_taxonomy()
    vocabulary, _, _ = stored_taxonomy()
    del categories["ACME_TOPIC_SOLAR"]
    problems = taxonomy_verified(ReadOnlyTaxonomyLiferay(vocabulary, categories), taxonomy_file(spaces=["ACME_A"]))
    assert problems == [
        "category 'ACME_TOPIC_SOLAR' does not exist in vocabulary 'ACME_TOPIC'",
        "tag 'solar' does not exist in the CMS",
    ]
    assert taxonomy_verified(ReadOnlyTaxonomyLiferay(), taxonomy_file(spaces=["ACME_X"])) == [
        "space 'ACME_X' does not exist"
    ]
    assert taxonomy_verified(ReadOnlyTaxonomyLiferay()) == [
        "vocabulary 'ACME_TOPIC' does not exist in the CMS",
        "tag 'solar' does not exist in the CMS",
    ]


def test_verify_command_prints_the_match_or_the_differences(tmp_path, monkeypatch, capsys):
    path = tmp_path / "taxonomy.json"
    path.write_text(json.dumps(taxonomy_file()), encoding="utf-8")
    vocabulary, categories, tag = stored_taxonomy()
    monkeypatch.setattr(taxonomy, "Liferay", lambda: ReadOnlyTaxonomyLiferay(vocabulary, categories, tag))
    monkeypatch.setattr(sys, "argv", ["deploy_taxonomy.py", str(path), "--verify"])
    taxonomy.main()
    assert f"matches {path}. Nothing was changed." in capsys.readouterr().out
    categories["ACME_TOPIC_ENERGY"]["name_i18n"] = {"en-US": "Renamed"}
    with pytest.raises(SystemExit) as stop:
        taxonomy.main()
    assert stop.value.code == 1
    out = capsys.readouterr().out
    assert "Error: the taxonomy (vocabulary 'ACME_TOPIC' and 1 tag(s)) differs from the file in 1 point(s):" in out
    assert "  - category 'ACME_TOPIC_ENERGY': name [en-US] is 'Renamed', expected 'Energy'" in out
