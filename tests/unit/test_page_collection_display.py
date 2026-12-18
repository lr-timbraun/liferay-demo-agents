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
    assembler, body = build({"object": "ACME_NEWS_ARTICLE"})
    assert assembler.errors == []
    assert reference(body)["collectionReference"]["collectionType"] == "CollectionProvider"


def test_other_collection_values_are_refused():
    for value in ({"collection": "A", "object": "B"}, {"space": "S"}, "ACME"):
        assembler, _ = build(value)
        assert "'collection' must be" in "\n".join(assembler.errors)
