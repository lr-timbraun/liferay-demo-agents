"""Unit tests for deploy_role.py: resolving role file rows into Liferay resources (#320)."""

import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "deploy_role", ROOT / "skills/user-permission-management/scripts/deploy_role.py"
)
roles = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(roles)

WIDGET_PORTLET = "com_liferay_client_extension_web_internal_portlet_ClientExtensionEntryPortlet_42_LXC_acme_claim_form"


def role_file(*rows):
    return {
        "erc": "ACME_ROLE",
        "type": "regular",
        "name": "Acme",
        "title": {"en-US": "Acme"},
        "permissions": list(rows),
    }


def test_widget_row_resolves_to_the_portlet_id_with_the_company_id():
    resolver = roles.Resolver(liferay=None, company_id=42)
    assert resolver.resources("widget:acme-claim-form", ["VIEW", "ADD_TO_PAGE"]) == [
        (WIDGET_PORTLET, ["VIEW", "ADD_TO_PAGE"])
    ]


def test_widget_row_is_valid():
    assert roles.validate(role_file({"resource": "widget:acme-claim-form", "actions": ["VIEW"]})) == []


def test_widget_row_needs_a_client_extension_erc():
    for resource in ("widget:", "widget:LXC:acme", "widget:Acme_Form"):
        problems = roles.validate(role_file({"resource": resource, "actions": ["VIEW"]}))
        assert problems and "client extension ERC" in problems[0], resource


def test_plain_resource_names_pass_through():
    resolver = roles.Resolver(liferay=None, company_id=42)
    assert resolver.resources("90", ["VIEW_CONTROL_PANEL"]) == [("90", ["VIEW_CONTROL_PANEL"])]
