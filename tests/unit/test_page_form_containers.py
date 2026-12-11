"""Unit tests for form containers and form fragments in page_assembly_api.py (#245)."""

import importlib.util
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "page_assembly_api", ROOT / "skills/page-creation/scripts/page_assembly_api.py"
)
api = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(api)

CLASS_NAME = "com.liferay.object.model.ObjectDefinition#AB12"


def field(name, business, required=False, system=False, settings=None):
    return {
        "name": name,
        "businessType": business,
        "required": required,
        "system": system,
        "objectFieldSettings": settings or [],
    }


REQUEST = {
    "id": 42,
    "name": "Request",
    "externalReferenceCode": "ACME_REQUEST",
    "className": CLASS_NAME,
    "objectFields": [
        field("id", "LongInteger", system=True),
        field("title", "Text", required=True),
        field("details", "LongText"),
        field("dueDate", "Date"),
        field("total", "Aggregation"),
        field("photo", "Attachment", settings=[{"name": "fileSource", "value": "userComputerToDocumentsAndMedia"}]),
        field("scan", "Attachment", settings=[{"name": "fileSource", "value": "documentsAndMedia"}]),
    ],
}

TITLE = {"id": "title", "fragment": "INPUTS-text-input", "field": "title"}
SUBMIT = {"id": "send", "fragment": "INPUTS-submit-button"}


def form(*elements, **keys):
    return {"id": "form", "type": "FormContainer", "object": "ACME_REQUEST", "elements": list(elements), **keys}


def build(*elements, definition=REQUEST):
    layout = {
        "site": "ACME_SITE",
        "page": "acme-request",
        "masterPage": "acme-master",
        "name": "Request",
        "friendlyUrl": "/request",
        "elements": list(elements),
    }
    assembler = api.Assembler(layout, None)
    assembler.object = lambda where, erc: definition
    body = assembler.build()
    return assembler, body


def elements(body):
    return body["pageSpecifications"][0]["pageExperiences"][0]["pageElements"]


def problems(assembler):
    return "\n".join(assembler.errors)


def test_a_form_creates_entries_of_the_object_with_mapped_inputs_and_a_submit_button():
    assembler, body = build(form(dict(TITLE, label="What do you need?", helpText="One line", required=True), SUBMIT))
    assert assembler.errors == []
    container = elements(body)[0]
    config = container["pageElementDefinition"]["formContainerConfig"]
    assert container["pageElementDefinition"]["type"] == "FormContainer"
    assert config["formContainerReference"] == {
        "type": "FormContainerClassSubtypeReference",
        "className": CLASS_NAME,
    }
    # Liferay 2026.Q4.2 fails with HTTP 500 without numberOfSteps, also for a simple form
    assert config["formContainerType"] == "Simple" and config["numberOfSteps"] == 1
    assert config["successFormContainerSubmissionResult"] == {
        "type": "StayInPage",
        "successNotificationMessage": {"showNotification": True},
    }
    title, send = (child["pageElementDefinition"] for child in container["pageElements"])
    # Only the prefixed key binds the input to the field on submit
    assert title["type"] == "FormFragment" and title["fieldKey"] == "ObjectField_title"
    assert title["fragmentInstance"]["fragmentReference"]["defaultFragmentKey"] == "INPUTS-text-input"
    assert title["label_i18n"] == {"en-US": "What do you need?"}
    assert title["helpText_i18n"] == {"en-US": "One line"} and title["showHelpText"] is True
    assert title["markAsRequired"] is True
    assert send["type"] == "BasicFragment"


def test_form_fragments_can_sit_in_layout_elements_inside_the_form():
    grid = {
        "id": "row",
        "type": "Grid",
        "modules": [
            {"elements": [TITLE]},
            {"elements": [{"id": "due", "fragment": "INPUTS-date-input", "field": "dueDate"}]},
        ],
    }
    assembler, _ = build(form(grid, SUBMIT))
    assert assembler.errors == []


def test_a_form_fragment_outside_a_form_container_is_refused():
    assembler, _ = build(TITLE)
    assert "only works inside a FormContainer" in problems(assembler)


def test_a_form_without_submit_button_is_refused():
    assembler, _ = build(form(TITLE))
    assert "needs a submit button" in problems(assembler)


def test_an_input_without_field_or_with_an_unknown_field_is_refused():
    assembler, _ = build(form({"id": "x", "fragment": "INPUTS-text-input"}, TITLE, SUBMIT))
    assert "needs 'field'" in problems(assembler)
    assembler, _ = build(form(dict(TITLE, id="t2", field="titel"), TITLE, SUBMIT))
    assert "has no field 'titel'" in problems(assembler)
    assert "'details'" in problems(assembler)  # lists the fields a form can fill


def test_an_input_must_accept_the_type_of_its_field():
    assembler, _ = build(form({"id": "d", "fragment": "INPUTS-date-input", "field": "details"}, TITLE, SUBMIT))
    assert "cannot fill the LongText field 'details'" in problems(assembler)
    assert "INPUTS-textarea" in problems(assembler)


def test_fields_liferay_sets_cannot_be_filled():
    for name in ("id", "total"):
        assembler, _ = build(form({"id": "x", "fragment": "INPUTS-numeric-input", "field": name}, TITLE, SUBMIT))
        assert "a form cannot fill it" in problems(assembler)


def test_every_required_field_needs_an_input():
    assembler, _ = build(form({"id": "d", "fragment": "INPUTS-textarea", "field": "details"}, SUBMIT))
    assert "requires ['title']" in problems(assembler)


def test_a_field_gets_one_input():
    assembler, _ = build(form(TITLE, dict(TITLE, id="again"), SUBMIT))
    assert "already has an input" in problems(assembler)


def test_forms_cannot_be_nested_and_need_a_custom_object():
    assembler, _ = build(form(form(TITLE, SUBMIT, id="inner"), TITLE, SUBMIT))
    assert "cannot contain another FormContainer" in problems(assembler)
    user = dict(REQUEST, className="com.liferay.portal.kernel.model.User")
    assembler, _ = build(form(TITLE, SUBMIT), definition=user)
    assert "is not a custom object" in problems(assembler)


def test_form_keys_only_apply_to_form_fragments():
    assembler, _ = build({"id": "h", "fragment": "BASIC_COMPONENT-heading", "field": "title"})
    assert "only apply to form fragments" in problems(assembler)


def test_the_captcha_fills_no_field():
    captcha = {"id": "captcha", "fragment": "INPUTS-captcha"}
    assembler, body = build(form(TITLE, captcha, SUBMIT))
    assert assembler.errors == []
    definition = elements(body)[0]["pageElements"][1]["pageElementDefinition"]
    assert definition["type"] == "FormFragment" and "fieldKey" not in definition
    assembler, _ = build(form(TITLE, dict(captcha, field="details"), SUBMIT))
    assert "it fills no field" in problems(assembler)


def test_an_attachment_from_documents_and_media_warns_that_visitors_cannot_upload():
    upload = {"id": "u", "fragment": "INPUTS-file-upload", "field": "photo"}
    assembler, _ = build(form(TITLE, upload, SUBMIT))
    assert assembler.errors == [] and assembler.warnings == []
    assembler, _ = build(form(TITLE, dict(upload, field="scan"), SUBMIT))
    assert assembler.errors == []
    assert "userComputerToDocumentsAndMedia" in "\n".join(assembler.warnings)


def success(value):
    assembler, body = build(form(TITLE, SUBMIT, success=value))
    if assembler.errors:
        return assembler, None
    return assembler, elements(body)[0]["pageElementDefinition"]["formContainerConfig"][
        "successFormContainerSubmissionResult"
    ]


def test_success_results():
    _, result = success({"message": "Thanks"})
    assert result == {
        "type": "StayInPage",
        "successNotificationMessage": {"showNotification": True, "message": {"value_i18n": {"en-US": "Thanks"}}},
    }
    _, result = success({"page": "acme-thanks", "message": "Thanks"})
    assert result["type"] == "SitePage"
    # Liferay refuses a 'type' in this reference
    assert result["itemExternalReference"] == {
        "className": api.LAYOUT_CLASS,
        "externalReferenceCode": "acme-thanks",
        "scope": {"externalReferenceCode": "ACME_SITE", "type": "Site"},
    }
    _, result = success({"url": "https://www.example.com/thanks"})
    assert result == {"type": "Url", "url": {"value_i18n": {"en-US": "https://www.example.com/thanks"}}}
    _, result = success({"embeddedMessage": "Received"})
    assert result == {"type": "EmbeddedMessage", "message": {"value_i18n": {"en-US": "Received"}}}


def test_invalid_success_results_are_refused():
    assembler, _ = success({"page": "acme-thanks", "url": "https://www.example.com"})
    assert "choose one of" in problems(assembler)
    assembler, _ = success({"url": "/web/acme/thanks"})
    assert "points into this Liferay" in problems(assembler)
    assembler, _ = success({"embeddedMessage": "Received", "message": "Thanks"})
    assert "'message' only goes with 'page'" in problems(assembler)
    assembler, _ = success("thanks")
    assert "'success' must be an object" in problems(assembler)


def test_custom_input_fragments_are_form_fragments(tmp_path, monkeypatch):
    folder = tmp_path / "liferay/fragments/acme/acme-rating"
    folder.mkdir(parents=True)
    (folder / "fragment.json").write_text(
        json.dumps(
            {
                "name": "Rating",
                "type": "input",
                "fieldTypes": ["text"],
                "htmlPath": "index.html",
                "configurationPath": "configuration.json",
            }
        ),
        encoding="utf-8",
    )
    (folder / "index.html").write_text('<input name="${input.name}">', encoding="utf-8")
    (folder / "configuration.json").write_text('{"fieldSets": []}', encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert api.workspace_fragments()["acme-rating"]["fieldTypes"] == ["text"]
    assembler, body = build(form({"id": "rating", "fragment": "acme-rating", "field": "title"}, SUBMIT))
    assert assembler.errors == []
    assert elements(body)[0]["pageElements"][0]["pageElementDefinition"]["fieldKey"] == "ObjectField_title"
    assembler, _ = build({"id": "rating", "fragment": "acme-rating", "field": "title"})
    assert "only works inside a FormContainer" in problems(assembler)
