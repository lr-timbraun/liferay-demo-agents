"""Unit tests for catalog-management's deploy_product_categories.py (#392): product categories in a vocabulary of
the Global site, with Guest and User VIEW on that vocabulary and its categories only."""

import copy
import importlib.util
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
SKILL = ROOT / "skills" / "catalog-management"
SPEC = importlib.util.spec_from_file_location(
    "deploy_product_categories", SKILL / "scripts" / "deploy_product_categories.py"
)
script = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(script)

TEMPLATE = json.loads((SKILL / "templates" / "categories.json").read_text(encoding="utf-8"))


def test_template_is_valid():
    assert script.validate(TEMPLATE) == []


def test_a_parent_must_come_first():
    data = copy.deepcopy(TEMPLATE)
    data["categories"].reverse()
    assert any("[catalog-management.product-category-parents-first]" in p for p in script.validate(data))


def test_category_ercs_are_uppercase():
    data = copy.deepcopy(TEMPLATE)
    data["categories"][0]["erc"] = "valves"
    assert any("[catalog-management.product-category-erc]" in p for p in script.validate(data))


def test_space_taxonomy_keys_are_refused():
    data = copy.deepcopy(TEMPLATE)
    data["space"] = "ACME_SPACE"
    assert "file: unknown property 'space'" in script.validate(data)


def test_view_is_added_for_guest_and_user_and_other_roles_are_kept():
    permissions = {"items": [{"roleName": "Owner", "actionIds": ["DELETE", "UPDATE", "VIEW"]}]}
    update = script.with_view(permissions, script.VIEW_ROLES)
    assert update == [
        {"roleName": "Owner", "actionIds": ["DELETE", "UPDATE", "VIEW"]},
        {"roleName": "Guest", "actionIds": ["VIEW"]},
        {"roleName": "User", "actionIds": ["VIEW"]},
    ]


def test_nothing_is_sent_when_guest_and_user_already_view():
    permissions = {"items": [{"roleName": "Guest", "actionIds": ["VIEW"]}, {"roleName": "User", "actionIds": ["VIEW"]}]}
    assert script.with_view(permissions, script.VIEW_ROLES) is None


def test_guest_view_false_removes_only_view():
    permissions = {
        "items": [{"roleName": "User", "actionIds": ["UPDATE", "VIEW"]}, {"roleName": "Guest", "actionIds": []}]
    }
    assert script.without_view(permissions, script.VIEW_ROLES) == [
        {"roleName": "User", "actionIds": ["UPDATE"]},
        {"roleName": "Guest", "actionIds": []},
    ]
