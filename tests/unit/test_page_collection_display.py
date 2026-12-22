"""Unit tests for Collection Displays that show a Collection by its ERC in page_assembly_api.py (#235)."""

import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "page_assembly_api", ROOT / "skills/page-creation/scripts/page_assembly_api.py"
)
api = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(api)

ITEM = [{"id": "title", "fragment": "BASIC_COMPONENT-paragraph", "editables": {"element-text": {"field": "headline"}}}]


def build(collection, **keys):
    layout = {
        "site": "ACME_SITE",
        "page": "acme-news",
        "masterPage": "acme-master",
        "name": "News",
        "friendlyUrl": "/news",
        "elements": [{"id": "list", "type": "CollectionDisplay", "collection": collection, "item": ITEM, **keys}],
    }
    assembler = api.Assembler(layout, None)
    body = assembler.build()
    return assembler, body


def reference(body):
    element = body["pageSpecifications"][0]["pageExperiences"][0]["pageElements"][0]
    return element["pageElementDefinition"]["collectionSettings"]


def test_a_collection_of_the_site_is_referenced_by_erc():
    assembler, body = build({"collection": "ACME_FEATURED_NEWS"})
    assert assembler.errors == []
    assert reference(body) == {
        "collectionReference": {"collectionType": "Collection", "externalReferenceCode": "ACME_FEATURED_NEWS"},
        "collectionConfig": {},
    }


def test_a_collection_stored_in_a_space_is_referenced_with_the_space_as_scope():
    assembler, body = build({"collection": "ACME_AUTUMN", "space": "ACME_NEWSROOM"})
    assert assembler.errors == []
    assert reference(body)["collectionReference"]["scope"] == {
        "type": "AssetLibrary",
        "externalReferenceCode": "ACME_NEWSROOM",
    }


def test_a_provider_filter_is_refused_next_to_a_collection():
    assembler, _ = build({"collection": "ACME_FEATURED_NEWS"}, filter={"tags": ["solar"]})
    assert "collection-filters-in-collection" in "\n".join(assembler.errors)


def test_an_object_still_uses_the_collection_provider():
    assembler, body = build({"object": "ACME_PARTNER"})
    assert assembler.errors == []
    assert reference(body)["collectionReference"]["collectionType"] == "CollectionProvider"


def test_other_collection_values_are_refused():
    for value in ({"collection": "A", "object": "B"}, {"space": "S"}, "ACME"):
        assembler, _ = build(value)
        assert "'collection' must be" in "\n".join(assembler.errors)


class Definitions:
    """A Liferay client that knows only object definitions."""

    def __init__(self, **definitions):
        self.definitions = definitions

    def object_definition(self, erc):
        return self.definitions.get(erc)


def display_over(definition):
    assembler = api.Assembler(
        {"site": "S", "page": "p", "name": "P", "friendlyUrl": "/news", "masterPage": "m", "elements": []}, None
    )
    assembler.liferay = Definitions(ACME_THING=definition)
    item = {"id": "list", "type": "CollectionDisplay", "collection": {"object": "ACME_THING"}, "item": ITEM}
    return assembler, assembler.collection_display(item, "list", None, "list")


def test_a_cms_structure_is_refused_and_shown_through_a_collection():
    # Liferay shows a structure's items over the provider only to administrators (#495).
    structure = {"className": "com.liferay.object.model.ObjectDefinition#Y6L4", "name": "N", "scope": "depot"}
    assembler, (definition, children) = display_over(structure)
    assert definition is None and children == []
    assert any("[page-creation.cms-lists-via-collection]" in e for e in assembler.errors)


def test_a_custom_object_keeps_the_collection_provider():
    # Not a refusal for objects: a site-scoped object lists from one group, and guests see what they may view.
    obj = {"className": "com.liferay.object.model.ObjectDefinition#Y2V5", "name": "P", "scope": "site"}
    assembler, (definition, _) = display_over(obj)
    assert assembler.errors == []
    reference = definition["collectionSettings"]["collectionReference"]
    assert reference == {"collectionType": "CollectionProvider", "className": obj["className"]}


def element_definition(body):
    return body["pageSpecifications"][0]["pageExperiences"][0]["pageElements"][0]["pageElementDefinition"]


def test_the_empty_message_is_keyed_by_locale():
    # Liferay looks the message up by Java locale (en_US); with en-US keys the page shows "No Results Found" (#496).
    assembler, body = build(
        {"collection": "ACME_FEATURED_NEWS"}, emptyMessage={"en-US": "No news yet", "de-DE": "Noch keine News"}
    )
    assert assembler.errors == []
    assert element_definition(body)["emptyCollectionConfig"] == {
        "displayMessage": True,
        "message_i18n": {"en_US": "No news yet", "de_DE": "Noch keine News"},
    }
    assert list(assembler.empty_messages.values())[0][1]["message_i18n"] == {
        "en_US": "No news yet",
        "de_DE": "Noch keine News",
    }


def stored_page(config):
    definition = {"type": "CollectionDisplay"}
    if config is not None:
        definition["emptyCollectionConfig"] = config
    return [
        {
            "externalReferenceCode": "c",
            "pageElements": [{"externalReferenceCode": "list", "pageElementDefinition": definition}],
        }
    ]


SENT = {"list": ("list", {"displayMessage": True, "message_i18n": {"en_US": "None yet"}})}


def test_a_kept_empty_message_passes_the_read_back():
    assert api.empty_message_problems("spec", stored_page(SENT["list"][1]), SENT) == []


def test_a_dropped_or_changed_empty_message_fails_the_read_back():
    for stored in (None, {"displayMessage": True, "message_i18n": {"en-US": "None yet"}}, {"displayMessage": False}):
        problems = api.empty_message_problems("spec", stored_page(stored), SENT)
        assert problems and "lost its emptyMessage" in problems[0]
