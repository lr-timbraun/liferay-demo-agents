"""Unit tests for the liferay-content deploy script: URL titles per item (#118) and `required` on existing fields
(#26)."""

import copy
import importlib.util
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
SKILL = ROOT / "skills/liferay-content"
sys.path.insert(0, str(ROOT / "lib"))

spec = importlib.util.spec_from_file_location("deploy_content", SKILL / "scripts/deploy_content.py")
deploy_content = importlib.util.module_from_spec(spec)
spec.loader.exec_module(deploy_content)

TEMPLATE = json.loads((SKILL / "templates/content.json").read_text(encoding="utf-8"))


def problems_for(data):
    return "\n".join(deploy_content.validate(data, SKILL / "templates"))


def with_item(**item):
    data = copy.deepcopy(TEMPLATE)
    data["items"][0].update(item)
    return data


# ---- URL titles ------------------------------------------------------------------------------------------------


def test_template_is_valid():
    assert problems_for(TEMPLATE) == ""


def test_url_title_as_plain_string_is_valid():
    assert problems_for(with_item(urlTitle="solar-plant-augsburg")) == ""


def test_url_title_must_be_lowercase_words():
    for bad in ("Solar-Plant", "solar plant", "solar--plant", "-solar", "solar/plant", ""):
        assert "urlTitle" in problems_for(with_item(urlTitle=bad)), bad


def test_url_title_needs_the_default_language():
    assert "default language" in problems_for(with_item(urlTitle={"de-DE": "solarkraftwerk"}))


def test_url_title_must_be_unique_per_language():
    data = copy.deepcopy(TEMPLATE)
    second = copy.deepcopy(data["items"][0])
    second["erc"] = "ACME_NEWS_SECOND"
    second["urlTitle"] = {"en-US": "other-title", "de-DE": "solarkraftwerk-augsburg"}
    data["items"].append(second)
    problems = problems_for(data)
    assert "'solarkraftwerk-augsburg' [de-DE] is already the URL title of item 'ACME_NEWS_PLANT_OPENING'" in problems
    assert "other-title" not in problems


# ---- required on existing fields ---------------------------------------------------------------------------------


def stored(name, business_type="Text", required=False, field_id=1, **extra):
    return {name: {"id": field_id, "name": name, "businessType": business_type, "required": required, **extra}}


def plan(field, held, approved=True):
    return deploy_content.plan_field_updates("ACME_X", [field], held, approved)


def test_required_field_can_become_optional():
    problems, updates = plan({"name": "headline", "type": "text"}, stored("headline", required=True, field_id=7))
    assert problems == []
    assert updates == {7: ("headline", {"required": False})}


def test_optional_field_cannot_become_required_once_published():
    problems, updates = plan({"name": "headline", "type": "text", "required": True}, stored("headline"))
    assert updates == {}
    assert len(problems) == 1 and "cannot make a field of a published structure required" in problems[0]


def test_optional_field_can_become_required_before_publishing():
    problems, updates = plan(
        {"name": "headline", "type": "text", "required": True}, stored("headline", field_id=3), approved=False
    )
    assert problems == []
    assert updates == {3: ("headline", {"required": True})}


def test_unchanged_field_needs_no_update():
    assert plan({"name": "headline", "type": "text", "required": True}, stored("headline", required=True)) == ([], {})


def test_new_field_is_not_planned_here():
    assert plan({"name": "summary", "type": "longText", "required": True}, {}) == ([], {})


def test_type_change_is_refused():
    problems, _ = plan({"name": "headline", "type": "integer"}, stored("headline"))
    assert "a field's type cannot change" in problems[0]


def test_boolean_field_gets_indexed_with_required_change():
    problems, updates = plan(
        {"name": "featured", "type": "boolean"}, stored("featured", "Boolean", required=True, field_id=5)
    )
    assert problems == []
    assert updates == {5: ("featured", {"required": False, "indexed": True})}


# ---- structure settings ------------------------------------------------------------------------------------------


def settings(**values):
    return [{"name": k, "value": v} for k, v in values.items()]


def test_structure_that_takes_url_titles_needs_no_change():
    definition = {
        "enableFriendlyURLCustomization": True,
        "objectDefinitionSettings": settings(visible="true", domain="space", acceptAllGroups="true"),
    }
    assert deploy_content.definition_changes(definition) == {}


def test_enabling_url_titles_sends_every_stored_setting():
    # Liferay deletes every setting a PATCH leaves out, so the stored ones go along with the flag.
    definition = {
        "enableFriendlyURLCustomization": False,
        "objectDefinitionSettings": settings(visible="true", domain="space", acceptAllGroups="true"),
    }
    changes = deploy_content.definition_changes(definition)
    assert changes["enableFriendlyURLCustomization"] is True
    assert {s["name"]: s["value"] for s in changes["objectDefinitionSettings"]} == {
        "visible": "true",
        "domain": "space",
        "acceptAllGroups": "true",
    }


def test_lost_space_settings_are_restored():
    changes = deploy_content.definition_changes(
        {"enableFriendlyURLCustomization": True, "objectDefinitionSettings": []}
    )
    assert {s["name"]: s["value"] for s in changes["objectDefinitionSettings"]} == {
        "domain": "space",
        "acceptAllGroups": "true",
    }
