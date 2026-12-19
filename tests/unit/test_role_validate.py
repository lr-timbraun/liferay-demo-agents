"""Unit tests for the refusals of deploy_role.py's file check: both templates pass, each broken property is refused
with its message (#463)."""

import importlib.util
import json
import pathlib

import pytest
from spec_changes import append, changed, drop, refused, set_

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "deploy_role", ROOT / "skills/user-permission-management/scripts/deploy_role.py"
)
roles = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(roles)

TEMPLATES = ROOT / "skills/user-permission-management/templates"
REGULAR = json.loads((TEMPLATES / "role.json").read_text(encoding="utf-8"))
SITE = json.loads((TEMPLATES / "site-role.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("template", [REGULAR, SITE], ids=["role.json", "site-role.json"])
def test_the_templates_pass(template):
    assert roles.validate(changed(template, lambda data: None)) == []


def test_a_file_that_is_not_an_object_is_refused():
    assert roles.validate([REGULAR]) == ["file: must be a JSON object"]


REGULAR_CASES = {
    "unknown property": (set_(["color"], "red"), "file: unknown property 'color'"),
    "erc format": (set_(["erc"], "claims-reviewer"), "erc: [user-permission-management.role-erc]"),
    "reserved L_ prefix": (set_(["erc"], "L_CLAIMS_REVIEWER"), "erc: [user-permission-management.role-erc]"),
    "no erc": (drop("erc"), "erc: [user-permission-management.role-erc]"),
    "unknown type": (set_(["type"], "team"), "type: [user-permission-management.role-types]"),
    "no name": (set_(["name"], " "), "name: the role's unique system name is required"),
    "no title": (drop("title"), "title: must be a map of translations"),
    "title not a map": (set_(["title"], "Claims Reviewer"), "title: must be a map of translations"),
    "title language": (set_(["title"], {"english": "Claims Reviewer"}), "title: must be a map of translations"),
    "empty description": (set_(["description"], {}), "description: must be a map of translations"),
    "permission not an object": (append("permissions", "VIEW"), "permissions[3]: must be an object"),
    "unknown permission property": (
        set_(["permissions", 0, "site"], "ACME_SITE"),
        "permissions[0]: unknown property 'site'",
    ),
    "no resource": (drop("permissions", 0, "resource"), "permissions[0].resource: required"),
    "widget resource": (
        set_(["permissions", 0, "resource"], "widget:ACME_CLAIM_FORM"),
        "permissions[0].resource: [user-permission-management.widget-resource]",
    ),
    "no actions": (set_(["permissions", 0, "actions"], []), "permissions[0].actions: must be a list of action ids"),
    "action id": (set_(["permissions", 0, "actions"], ["view"]), "permissions[0].actions: must be a list"),
    "regular scope": (
        set_(["permissions", 0, "scope"], "own"),
        "permissions[0].scope: [user-permission-management.role-scope] must be 'company'",
    ),
    "regular scope ERC": (
        set_(["permissions", 1, "scope"], "space:acme-newsroom"),
        "permissions[1].scope: [user-permission-management.role-scope] must be 'company'",
    ),
}


@pytest.mark.parametrize("change, expected", REGULAR_CASES.values(), ids=REGULAR_CASES.keys())
def test_a_broken_regular_role_is_refused(change, expected):
    problems = roles.validate(changed(REGULAR, change))
    assert refused(problems, expected), problems


@pytest.mark.parametrize("scope", ["company", "site:ACME_SITE"])
def test_a_site_role_only_takes_own(scope):
    problems = roles.validate(changed(SITE, set_(["permissions", 0, "scope"], scope)))
    assert refused(
        problems, "permissions[0].scope: [user-permission-management.role-scope] site roles only take 'own'"
    ), problems


def test_scopes_default_by_role_type():
    assert roles.validate(changed(REGULAR, drop("permissions", 0, "scope"))) == []
    assert roles.validate(changed(SITE, drop("permissions", 0, "scope"))) == []
    assert roles.validate(changed(REGULAR, drop("description"))) == []
    assert roles.validate(changed(REGULAR, set_(["permissions", 0, "resource"], "widget:acme-claim-form"))) == []
