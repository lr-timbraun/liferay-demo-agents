"""Unit tests for the object widget element in page_assembly_api.py (#308)."""

import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "page_assembly_api", ROOT / "skills/page-creation/scripts/page_assembly_api.py"
)
api = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(api)


class Definitions:
    """A Liferay client that knows only object definitions."""

    def __init__(self, **definitions):
        self.definitions = definitions

    def object_definition(self, erc):
        return self.definitions.get(erc)


def assembler(liferay):
    layout = {"site": "S", "page": "p", "name": "P", "friendlyUrl": "/demo", "masterPage": "m", "elements": []}
    built = api.Assembler(layout, None)
    built.liferay = liferay
    return built


def test_the_widget_name_ends_with_the_class_name_code():
    a = assembler(
        Definitions(ACME_PARTNER={"className": "com.liferay.object.model.ObjectDefinition#Y2V5", "portlet": True})
    )
    assert a.object_widget("here", "ACME_PARTNER") == (
        "com_liferay_object_web_internal_object_definitions_portlet_ObjectDefinitionsPortlet_Y2V5"
    )
    assert a.errors == []
    assert any("only for specs that ask for it explicitly" in w for w in a.warnings)


def test_an_object_without_its_widget_is_refused():
    a = assembler(
        Definitions(ACME_PARTNER={"className": "com.liferay.object.model.ObjectDefinition#Y2V5", "portlet": False})
    )
    assert a.object_widget("here", "ACME_PARTNER") is None
    assert any("[page-creation.object-widget-enabled]" in e for e in a.errors)


def test_a_missing_object_is_refused():
    a = assembler(Definitions())
    assert a.object_widget("here", "ACME_NONE") is None
    assert any("does not exist" in e for e in a.errors)


def test_check_mode_builds_the_element_with_a_notice():
    layout = {
        "site": "S",
        "page": "p",
        "name": "P",
        "friendlyUrl": "/demo",
        "masterPage": "m",
        "elements": [{"id": "w", "objectWidget": "ACME_PARTNER", "decoration": "barebone"}],
    }
    a = api.Assembler(layout, None)
    a.build()
    assert a.errors == []
    assert any("object widget is only for specs" in w for w in a.warnings)
