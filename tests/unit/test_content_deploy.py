"""Unit tests for the liferay-content deploy script: URL titles per item (#118), `required` on existing fields
(#26), the CMS "New" menu (#271) and file types (#164)."""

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
    first = data["items"][0]  # the example's first item, whatever it is called (#627)
    language, taken = list(first["urlTitle"].items())[-1]
    second = copy.deepcopy(first)
    second["erc"] = "ACME_NEWS_SECOND"
    second["urlTitle"] = {code: "other-title" for code in first["urlTitle"]} | {language: taken}
    data["items"].append(second)
    problems = problems_for(data)
    assert f"'{taken}' [{language}] is already the URL title of item '{first['erc']}'" in problems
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
        "enableObjectEntryDraft": True,
        "enableObjectEntryVersioning": True,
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
    assert changes["enableObjectEntryDraft"] is True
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


def test_structure_missing_from_the_new_menu_gets_drafts():
    # #271: the CMS offers a structure in its "New" menu only with drafts enabled.
    changes = deploy_content.definition_changes(
        {
            "enableFriendlyURLCustomization": True,
            "objectDefinitionSettings": settings(domain="space", acceptAllGroups="true"),
        }
    )
    assert changes["enableObjectEntryDraft"] is True


def test_structure_without_versions_gets_versioning():
    # #296: the CMS structure builder turns versioning on, so editors see an item's version history.
    definition = {
        "enableFriendlyURLCustomization": True,
        "enableObjectEntryDraft": True,
        "enableObjectEntryVersioning": False,
        "objectDefinitionSettings": settings(visible="true", domain="space", acceptAllGroups="true"),
    }
    changes = deploy_content.definition_changes(definition)
    assert changes["enableObjectEntryVersioning"] is True
    assert {s["name"]: s["value"] for s in changes["objectDefinitionSettings"]} == {
        "visible": "true",
        "domain": "space",
        "acceptAllGroups": "true",
    }


# ---- file types ----------------------------------------------------------------------------------------------------


def file_type(tmp_path, **structure):
    (tmp_path / "catalog.pdf").write_bytes(b"%PDF-1.4 test")
    data = {
        "space": "ACME_NEWSROOM",
        "structure": {
            "erc": "ACME_BROCHURE",
            "kind": "file",
            "name": "Brochure",
            "urlSeparator": "brochures",
            "titleField": "title",
            "fields": [{"name": "title", "label": "Title", "type": "text", "required": True}],
            **structure,
        },
        "items": [{"erc": "ACME_BROCHURE_SPRING", "file": "catalog.pdf", "values": {"title": "Spring Catalog"}}],
    }
    return data


def test_file_type_is_valid(tmp_path):
    assert deploy_content.validate(file_type(tmp_path, fileExtensions=["pdf"]), tmp_path) == []


def test_file_type_item_needs_its_file(tmp_path):
    data = file_type(tmp_path)
    del data["items"][0]["file"]
    assert "each item of a file type needs its file" in "\n".join(deploy_content.validate(data, tmp_path))
    data["items"][0]["file"] = "missing.pdf"
    assert "file missing.pdf not found" in "\n".join(deploy_content.validate(data, tmp_path))


def test_file_type_refuses_other_extensions(tmp_path):
    problems = "\n".join(deploy_content.validate(file_type(tmp_path, fileExtensions=["docx"]), tmp_path))
    assert "catalog.pdf is not one of the structure's fileExtensions ['docx']" in problems


def test_only_file_types_take_files(tmp_path):
    data = file_type(tmp_path, kind="content")
    problems = "\n".join(deploy_content.validate(data, tmp_path))
    assert "only items of a structure of kind 'file' take a file" in problems
    data = file_type(tmp_path, kind="content", fileExtensions=["pdf"])
    assert "only a structure of kind 'file' takes fileExtensions" in "\n".join(deploy_content.validate(data, tmp_path))


def test_unknown_kind_and_reserved_field(tmp_path):
    data = file_type(tmp_path, kind="document")
    data["structure"]["fields"].append({"name": "file", "label": "File", "type": "image"})
    problems = "\n".join(deploy_content.validate(data, tmp_path))
    assert "must be 'content' (items are texts) or 'file'" in problems
    assert "'file' is reserved" in problems


def test_file_field_is_the_one_the_cms_recognizes(tmp_path):
    deployer = deploy_content.Deployer(None, file_type(tmp_path, fileExtensions=["pdf", "docx"]), tmp_path)
    body = deployer.file_field_body()
    assert (body["name"], body["businessType"], body["required"], body["system"]) == ("file", "Attachment", True, True)
    held = {s["name"]: s["value"] for s in body["objectFieldSettings"]}
    assert held["acceptedFileExtensions"] == "pdf, docx"
    assert held["fileSource"] == "userComputerToCMSBasicDocument"


def test_every_item_of_a_file_type_is_checked_as_one(tmp_path):
    # The field type check of the first item's values must not change how the second item is read.
    data = file_type(tmp_path)
    data["items"].append({"erc": "ACME_BROCHURE_FALL", "file": "catalog.pdf", "values": {"title": "Fall Catalog"}})
    assert deploy_content.validate(data, tmp_path) == []


def test_file_type_template_is_valid():
    data = json.loads((SKILL / "templates/file-type.json").read_text(encoding="utf-8"))
    assert deploy_content.validate(data, SKILL / "templates") == []


def test_guests_of_a_file_type_may_download(tmp_path):
    # Without DOWNLOAD_FILE, guests see a file type's item but get an empty download link (2026.Q4.3).
    assert deploy_content.Deployer(None, file_type(tmp_path), tmp_path).guest_actions() == {"VIEW", "DOWNLOAD_FILE"}
    assert deploy_content.Deployer(None, TEMPLATE, SKILL / "templates").guest_actions() == {"VIEW"}


# ---- searchable fields: indexed only when a Collection filters or sorts by them (#235) ----------


def with_field(**extra):
    data = copy.deepcopy(TEMPLATE)
    data["structure"]["fields"].append({"name": "eventOn", "label": "Event", "type": "date", **extra})
    return data


def test_a_searchable_field_is_indexed_and_others_only_by_type():
    assert deploy_content.indexed({"type": "date", "searchable": True})
    assert not deploy_content.indexed({"type": "date"})
    assert deploy_content.indexed({"type": "boolean"}) and deploy_content.indexed({"type": "text"})


def test_searchable_is_refused_for_fields_a_collection_cannot_use():
    assert "searchable-fields" not in problems_for(with_field(searchable=True))
    image = copy.deepcopy(TEMPLATE)
    image["structure"]["fields"].append({"name": "logo", "label": "Logo", "type": "image", "searchable": True})
    assert "searchable-fields" in problems_for(image)


def test_an_existing_field_becomes_indexed_when_the_file_makes_it_searchable():
    stored = {"eventOn": {"id": 9, "businessType": "Date", "required": False, "indexed": False}}
    field = {"name": "eventOn", "type": "date", "searchable": True}
    problems, updates = deploy_content.plan_field_updates("ACME_NEWS_ARTICLE", [field], stored, True)
    assert problems == [] and updates == {9: ("eventOn", {"indexed": True})}
    _, updates = deploy_content.plan_field_updates("ACME_NEWS_ARTICLE", [dict(field, searchable=False)], stored, True)
    assert updates == {}


def test_earlier_cms_api_structure_needs_no_domain():
    # #524: the 2026.Q1 LTS refuses the domain setting, so a structure there is complete with acceptAllGroups only.
    definition = {
        "enableFriendlyURLCustomization": True,
        "enableObjectEntryDraft": True,
        "enableObjectEntryVersioning": True,
        "objectDefinitionSettings": settings(acceptAllGroups="true"),
    }
    assert deploy_content.definition_changes(definition, deploy_content.EARLIER_SPACE_SETTINGS) == {}
    assert deploy_content.definition_changes(definition) != {}
