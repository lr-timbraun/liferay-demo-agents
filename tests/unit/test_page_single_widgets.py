"""Unit tests for widgets that are not instanceable in page_assembly_api.py (#307): Liferay renders them under
their bare name, so the script sends them without an instance id, once per page."""

import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "page_assembly_api", ROOT / "skills/page-creation/scripts/page_assembly_api.py"
)
api = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(api)

LOGIN = "com_liferay_login_web_portlet_LoginPortlet"
SEARCH_BAR = "com_liferay_portal_search_web_search_bar_portlet_SearchBarPortlet"


def build(elements):
    layout = {"site": "S", "page": "p", "name": "P", "friendlyUrl": "/demo", "masterPage": "m", "elements": elements}
    assembler = api.Assembler(layout, None)
    return assembler, assembler.build() or {}


def widget_instances(node):
    found = []
    if isinstance(node, dict):
        if "widgetInstance" in node:
            found.append(node["widgetInstance"])
        for value in node.values():
            found += widget_instances(value)
    elif isinstance(node, list):
        for value in node:
            found += widget_instances(value)
    return found


def test_a_widget_that_is_not_instanceable_has_no_instance_id():
    assembler, built = build([{"id": "login", "widget": LOGIN, "decoration": "barebone"}])
    assert assembler.errors == []
    found = widget_instances(built)  # one per page specification
    assert found and all("widgetInstanceId" not in w for w in found)
    assert all(w["widgetConfig"] == {"portletSetupPortletDecoratorId": "barebone"} for w in found)


def test_an_instanceable_widget_keeps_its_instance_id():
    _, built = build([{"id": "search", "widget": SEARCH_BAR, "decoration": "barebone"}])
    found = widget_instances(built)
    assert found and all(w["widgetInstanceId"] for w in found)


def test_the_same_widget_that_is_not_instanceable_twice_is_refused():
    assembler, _ = build(
        [
            {"id": "a", "widget": LOGIN},
            {"id": "box", "type": "Container", "elements": [{"id": "b", "widget": LOGIN}]},
        ]
    )
    assert any("Liferay shows it once per page" in e for e in assembler.errors)
