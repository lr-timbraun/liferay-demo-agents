"""Unit tests for the top-level refusals of deploy_navigation_menu.py's file check: the template passes, each broken
property is refused with its message (#463). The item checks are in test_navigation_menu_products.py and others."""

import importlib.util
import json
import pathlib

import pytest
from spec_changes import changed, drop, refused, set_

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "deploy_navigation_menu", ROOT / "skills/space-site-management/scripts/deploy_navigation_menu.py"
)
menus = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(menus)

TEMPLATE = json.loads(
    (ROOT / "skills/space-site-management/templates/navigation-menu.json").read_text(encoding="utf-8")
)


def test_the_template_passes():
    assert menus.validate(changed(TEMPLATE, lambda data: None)) == []


def test_a_file_that_is_not_an_object_is_refused():
    assert menus.validate([TEMPLATE]) == ["file: must be a JSON object"]


CASES = {
    "unknown property": (set_(["menu"], "main"), "file: unknown property 'menu'"),
    "no site": (drop("site"), "site: an external reference code is required"),
    "site format": (set_(["site"], "acme site"), "site: an external reference code is required"),
    "no erc": (drop("erc"), "erc: an external reference code is required"),
    "erc not a string": (set_(["erc"], 42), "erc: an external reference code is required"),
    "no name": (drop("name"), "name: the menu name is required"),
    "blank name": (set_(["name"], "  "), "name: the menu name is required"),
    "unknown role": (set_(["role"], "footer"), "role: must be one of"),
}


@pytest.mark.parametrize("change, expected", CASES.values(), ids=CASES.keys())
def test_a_broken_property_is_refused(change, expected):
    problems = menus.validate(changed(TEMPLATE, change))
    assert refused(problems, expected), problems


def test_the_role_may_be_left_out():
    assert menus.validate(changed(TEMPLATE, drop("role"))) == []
