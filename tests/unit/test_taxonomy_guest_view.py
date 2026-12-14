"""Unit tests for Guest view on public Space vocabularies in deploy_taxonomy.py (#43).

Liferay gives a vocabulary and its categories in a Space no Guest view, so a Category Facet shows guests nothing.
"""

import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "deploy_taxonomy", ROOT / "skills/liferay-content/scripts/deploy_taxonomy.py"
)
taxonomy = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(taxonomy)

ADMIN_ONLY = {
    "items": [
        {"roleName": "Owner", "actionIds": ["DELETE", "PERMISSIONS", "UPDATE", "VIEW"]},
        {"roleName": "CMS Administrator", "actionIds": ["DELETE", "PERMISSIONS", "UPDATE", "VIEW"]},
    ]
}


class FakeLiferay:
    """Answers the calls deploy_vocabulary makes, as a Space on Liferay 2026.Q4 does."""

    def __init__(self):
        self.permissions = {}
        self.puts = []
        self.next_id = 100

    def get(self, path):
        if path.endswith("/permissions"):
            return 200, self.permissions.setdefault(path, {"items": [dict(p) for p in ADMIN_ONLY["items"]]})
        return 404, {}

    def request(self, method, path, body=None):
        self.puts.append((method, path))
        if path.endswith("/permissions"):
            self.permissions[path] = {"items": body}
            return 204, None
        self.next_id += 1
        return 200, {"id": self.next_id}


def deployer(visibility):
    data = {
        "space": "ACME_NEWSROOM",
        "vocabulary": {"erc": "ACME_TOPIC", "name": "Topic", "visibility": visibility},
        "categories": [{"erc": "ACME_TOPIC_SOLAR", "name": "Solar"}, {"erc": "ACME_TOPIC_WIND", "name": "Wind"}],
    }
    d = taxonomy.Deployer(FakeLiferay(), data)
    d.base = "/o/headless-admin-taxonomy/v1.0/asset-libraries/1"
    return d


def test_merge_adds_guest_view_and_keeps_other_roles():
    merged = {p["roleName"]: p["actionIds"] for p in taxonomy.with_guest_view(ADMIN_ONLY)}
    assert merged["Guest"] == ["VIEW"]
    assert merged["Owner"] == ["DELETE", "PERMISSIONS", "UPDATE", "VIEW"]
    assert merged["CMS Administrator"] == ["DELETE", "PERMISSIONS", "UPDATE", "VIEW"]


def test_merge_keeps_other_guest_actions_and_skips_when_already_granted():
    merged = taxonomy.with_guest_view({"items": [{"roleName": "Guest", "actionIds": ["ADD_CATEGORY"]}]})
    assert merged == [{"roleName": "Guest", "actionIds": ["ADD_CATEGORY", "VIEW"]}]
    assert taxonomy.with_guest_view({"items": [{"roleName": "Guest", "actionIds": ["VIEW"]}]}) is None


def test_public_vocabulary_and_categories_become_visible_to_guests():
    d = deployer("public")
    d.deploy_vocabulary()
    granted = [path for path, perms in d.liferay.permissions.items() if taxonomy.guest_can_view(perms)]
    assert len(granted) == 3  # the vocabulary and both categories
    assert any("/taxonomy-vocabularies/" in path for path in granted)
    assert sum("/taxonomy-categories/" in path for path in granted) == 2


def test_internal_vocabulary_is_left_alone():
    d = deployer("internal")
    d.deploy_vocabulary()
    assert not any(path.endswith("/permissions") for _, path in d.liferay.puts)
