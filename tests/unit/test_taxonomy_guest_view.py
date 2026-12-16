"""Unit tests for guest visibility of a Space's taxonomy in deploy_taxonomy.py (#43, #292).

Liferay gives a vocabulary and its categories in a Space no Guest view, so a Category Facet shows guests nothing.
Since #292 the script grants Guest VIEW as a rule with the Space's group scope and removes per-item grants.
"""

import importlib.util
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
SPEC = importlib.util.spec_from_file_location(
    "deploy_taxonomy", ROOT / "skills/liferay-content/scripts/deploy_taxonomy.py"
)
taxonomy = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(taxonomy)

from test_guest_rule import FakeLiferay  # noqa: E402

VOCABULARY = "com.liferay.asset.kernel.model.AssetVocabulary"
CATEGORY = "com.liferay.asset.kernel.model.AssetCategory"


def data(visibility="public", **extra):
    return {
        "space": "ACME_NEWSROOM",
        "vocabulary": {"erc": "ACME_TOPIC", "name": "Topic", "visibility": visibility},
        "categories": [{"erc": "ACME_TOPIC_SOLAR", "name": "Solar"}],
        **extra,
    }


def deployer(liferay, file):
    d = taxonomy.Deployer(liferay, file)
    d.space_group = 77
    return d


def test_public_vocabulary_means_guest_view():
    assert taxonomy.guest_view(data("public")) is True
    assert taxonomy.guest_view({"space": "X", "vocabulary": {"erc": "A", "name": "A"}}) is True
    assert taxonomy.guest_view(data("internal")) is None
    assert taxonomy.guest_view(data("public", guestView=False)) is False
    assert taxonomy.guest_view({"space": "X", "tags": ["a"]}) is None


def test_guest_view_must_be_boolean_and_not_on_internal_vocabulary():
    assert any("guestView" in p for p in taxonomy.validate(data(guestView="yes")))
    assert any("internal" in p for p in taxonomy.validate(data("internal", guestView=True)))
    assert taxonomy.validate(data("internal", guestView=False)) == []


def test_public_vocabulary_grants_the_space_rule():
    liferay = FakeLiferay()
    deployer(liferay, data()).deploy_guest_rule()
    assert liferay.rule(VOCABULARY, 77) == {"VIEW"}
    assert liferay.rule(CATEGORY, 77) == {"VIEW"}


def test_internal_vocabulary_leaves_the_rule_alone():
    liferay = FakeLiferay(rules={(VOCABULARY, "77"): {"VIEW"}})
    deployer(liferay, data("internal")).deploy_guest_rule()
    assert liferay.rule(VOCABULARY, 77) == {"VIEW"}
    assert liferay.removed == []


def test_guest_view_false_removes_the_rule_unless_the_space_is_public():
    rules = {(VOCABULARY, "77"): {"VIEW"}, (CATEGORY, "77"): {"VIEW"}}
    liferay = FakeLiferay(rules=dict(rules))
    deployer(liferay, data(guestView=False)).deploy_guest_rule()
    assert liferay.rule(VOCABULARY, 77) == set() and liferay.rule(CATEGORY, 77) == set()

    liferay = FakeLiferay(rules=dict(rules), public_spaces={"ACME_NEWSROOM"})
    deployer(liferay, data(guestView=False)).deploy_guest_rule()
    assert liferay.rule(VOCABULARY, 77) == {"VIEW"} and liferay.removed == []
