"""Unit tests for the liferay-content deploy script: URL titles per item (#118), `required` on existing fields
(#26), the CMS "New" menu (#271), file types (#164) and the read-only --verify mode (#178)."""

import base64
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


# ---- read-only --verify (#178) -------------------------------------------------------------------------------------

HERO = b"\xff\xd8 hero image"
CLASS = "com.liferay.object.model.ObjectDefinition#A1B2"
REST = "/o/c/acmenews"
GUEST_ROLE = "/o/headless-admin-user/v1.0/roles/by-external-reference-code/L_GUEST"
LIST_POLICY = "com.liferay.object.rest.internal.resource.v1_0.ObjectEntryResourceImpl#getScopeScopeKeyApprovedPage"


def news(tmp_path, **extra):
    """A content file with one field of each kind the comparison treats in its own way, and its image."""
    (tmp_path / "hero.jpg").write_bytes(HERO)
    data = {
        "space": "ACME_SPACE",
        "languages": ["en-US", "de-DE"],
        "structure": {
            "erc": "ACME_NEWS",
            "name": {"en-US": "News", "de-DE": "Nachrichten"},
            "urlSeparator": "news",
            "titleField": "title",
            "fields": [
                {"name": "title", "label": "Title", "type": "text", "required": True, "translated": True},
                {"name": "summary", "label": "Summary", "type": "longText"},
                {"name": "body", "label": "Body", "type": "richText"},
                {"name": "featured", "label": "Featured", "type": "boolean"},
                {"name": "rating", "label": "Rating", "type": "decimal"},
                {"name": "eventOn", "label": "Event date", "type": "date"},
                {"name": "startsAt", "label": "Starts at", "type": "dateTime"},
                {"name": "hero", "label": "Hero", "type": "image"},
            ],
        },
        "items": [
            {
                "erc": "ACME_NEWS_PLANT",
                "urlTitle": "plant-opens",
                "values": {
                    "title": {"en-US": "Plant opens", "de-DE": "Werk eroeffnet"},
                    "summary": "Line one\nLine two",
                    "body": "<p>Solar <strong>power</strong> now</p>",
                    "featured": True,
                    "rating": 4,
                    "eventOn": "2027-03-15",
                    "startsAt": "2027-03-15T09:00:00Z",
                    "hero": "hero.jpg",
                },
                "categories": ["ACME_TOPIC_SOLAR"],
                "tags": ["energy"],
            }
        ],
        **extra,
    }
    assert deploy_content.validate(data, tmp_path) == []
    return data


def stored_definition():
    """The structure as the object admin API answers it, with what Liferay fills in itself."""
    fields = [("title", "Text", True), ("summary", "LongText", False), ("body", "RichText", False)]
    fields += [("featured", "Boolean", False), ("rating", "Decimal", False), ("eventOn", "Date", False)]
    fields += [("startsAt", "DateTime", False), ("hero", "Attachment", False)]
    labels = {"summary": "Summary", "body": "Body", "featured": "Featured", "rating": "Rating"}
    labels |= {"title": "Title", "eventOn": "Event date", "startsAt": "Starts at", "hero": "Hero"}
    return {
        "id": 1,
        "externalReferenceCode": "ACME_NEWS",
        "className": CLASS,
        "restContextPath": REST,
        "scope": "depot",
        "friendlyURLSeparator": "news",
        "objectFolderExternalReferenceCode": "L_CMS_CONTENT_STRUCTURES",
        "status": {"code": 0, "label": "approved"},
        "label": {"en_US": "News", "de_DE": "Nachrichten"},
        "pluralLabel": {"en_US": "News", "de_DE": "Nachrichten"},
        "enableObjectEntryDraft": True,
        "enableObjectEntryVersioning": True,
        "enableFriendlyURLCustomization": True,
        "titleObjectFieldName": "title",
        "dateCreated": "2026-12-01T10:00:00Z",
        "objectDefinitionSettings": [
            {"name": "visible", "value": "true"},
            {"name": "domain", "value": "space"},
            {"name": "acceptAllGroups", "value": "true"},
        ],
        "objectFields": [
            {"id": 100 + i, "name": name, "businessType": kind, "required": required, "label": {"en_US": labels[name]}}
            | ({"indexed": True} if kind == "Boolean" else {})
            for i, (name, kind, required) in enumerate(fields)
        ]
        + [{"id": 1, "name": "id", "businessType": "LongInteger", "system": True, "label": {"en_US": "ID"}}],
    }


def stored_item():
    """The item as the object entry API answers it: other forms of the same values, and Liferay's own fields."""
    return {
        "id": 42,
        "externalReferenceCode": "ACME_NEWS_PLANT",
        "dateCreated": "2026-12-01T10:00:00Z",
        "creator": {"id": 20123},
        "status": {"code": 0, "label": "approved"},
        "title": "Plant opens",
        "title_i18n": {"en_US": "Plant opens", "de_DE": "Werk eroeffnet"},
        "summary": "Line one\r\nLine two",
        "body": '<p>Solar <strong class="x">power</strong>&nbsp;now</p>',
        "featured": True,
        "rating": 4.0,
        "eventOn": "2027-03-15",
        "startsAt": "2027-03-15T09:00:00.000Z",
        "hero": {"id": 900, "name": "hero (1).jpg", "link": {"href": "/documents/900"}},
        "friendlyUrlPath": "plant-opens",
        "friendlyUrlPath_i18n": {"en_US": "plant-opens"},
        "taxonomyCategoryBriefs": [
            {"taxonomyCategoryExternalReferenceCode": "ACME_TOPIC_SOLAR", "taxonomyCategoryId": 51}
        ],
        "keywords": ["energy"],
    }


class ReadOnlyContentLiferay:
    """Answers the reads deploy_content.py makes and fails the test on any write: a REST call other than GET, or a
    JSON-WS service other than the read of the Service Access Policies."""

    def __init__(self, definition=None, item=None, image=HERO, guest_rule=(), policy=True, guest=False):
        self.definition, self.item, self.image = definition, item, image
        self.guest_rule, self.policy, self.guest = set(guest_rule), policy, guest
        self.reads = []

    def get(self, path, headers=None):
        self.reads.append(path)
        if path == f"{deploy_content.OBJECTS}/by-external-reference-code/ACME_NEWS" and self.definition:
            return 200, self.definition
        if path == f"{deploy_content.SPACES}/ACME_SPACE":
            return 200, {"siteId": 77, "externalReferenceCode": "ACME_SPACE"}
        if path == f"{REST}/scopes/ACME_SPACE/by-external-reference-code/ACME_NEWS_PLANT" and self.item:
            return 200, self.item
        if path == "/o/headless-delivery/v1.0/documents/900?nestedFields=contentValue" and not self.guest:
            return 200, {"id": 900, "contentValue": base64.b64encode(self.image).decode()}
        if path == f"{REST}/42/permissions" and not self.guest:
            return 200, {"items": [{"roleName": "Owner", "actionIds": ["VIEW", "UPDATE"]}]}
        if path == GUEST_ROLE and not self.guest:
            permissions = [{"resourceName": "x", "scope": 1, "primaryKey": "10", "actionIds": ["VIEW"]}]
            if self.guest_rule:
                permissions.append(
                    {"resourceName": CLASS, "scope": 2, "primaryKey": "77", "actionIds": sorted(self.guest_rule)}
                )
            return 200, {"id": 5, "name": "Guest", "roleType": "regular", "rolePermissions": permissions}
        if self.guest and path.startswith(f"{REST}/scopes/ACME_SPACE/approved?"):
            return 200, {"items": [{"id": 42}], "lastPage": 1}
        if self.guest and path == f"{REST}/42":
            return 200, self.item
        return 404, {}

    def request(self, method, path, body=None, **extra):
        if method != "GET":
            raise AssertionError(f"--verify wrote to Liferay: {method} {path}")
        return self.get(path)

    def jsonws(self, method, **params):
        if method != "sap.sapentry/get-company-sap-entries":
            raise AssertionError(f"--verify wrote to Liferay: {method}")
        entry = {"name": "LDA_GUEST_CMS_LISTS", "enabled": True, "defaultSAPEntry": True}
        return 200, [dict(entry, allowedServiceSignatures=LIST_POLICY)] if self.policy else []

    def as_guest(self):
        return ReadOnlyContentLiferay(self.definition, self.item, guest=True)


def verified(tmp_path, liferay, **extra):
    deployer = deploy_content.Deployer(liferay, news(tmp_path, **extra), tmp_path)
    return deployer.read_for_verify() or deployer.verify()


def test_verify_an_unchanged_structure_and_its_items_writes_nothing(tmp_path):
    liferay = ReadOnlyContentLiferay(stored_definition(), stored_item())
    assert verified(tmp_path, liferay) == []
    assert f"{REST}/scopes/ACME_SPACE/by-external-reference-code/ACME_NEWS_PLANT" in liferay.reads


def test_verify_names_each_changed_point_with_found_and_expected(tmp_path):
    definition = stored_definition()
    definition["label"]["de_DE"] = "Meldungen"
    definition["objectFields"][1]["label"] = {"en_US": "Teaser"}
    item = stored_item()
    item["title_i18n"]["de_DE"] = "Neues Werk"
    item["body"] = "<p>Wind power now</p>"
    item["rating"] = 3.5
    item["startsAt"] = "2027-03-15T10:00:00Z"
    item["keywords"] = ["energy", "added later"]
    item["taxonomyCategoryBriefs"] = []
    problems = verified(tmp_path, ReadOnlyContentLiferay(definition, item, image=b"another image"))
    assert problems == [
        "structure 'ACME_NEWS': label [de_DE] is 'Meldungen', expected 'Nachrichten'",
        "structure 'ACME_NEWS': field 'summary': label [en_US] is 'Teaser', expected 'Summary'",
        "item 'ACME_NEWS_PLANT': title [de_DE] is 'Neues Werk', expected 'Werk eroeffnet'",
        "item 'ACME_NEWS_PLANT': body is '<p>Wind power now</p>', expected '<p>Solar <strong>power</strong> now</p>'",
        "item 'ACME_NEWS_PLANT': rating is 3.5, expected 4",
        "item 'ACME_NEWS_PLANT': startsAt is '2027-03-15T10:00:00Z', expected '2027-03-15T09:00:00Z'",
        "item 'ACME_NEWS_PLANT': hero holds another image than hero.jpg",
        "item 'ACME_NEWS_PLANT': categories are [], expected ['ACME_TOPIC_SOLAR']",
        "item 'ACME_NEWS_PLANT': tags are ['added later', 'energy'], expected ['energy']",
    ]


def test_verify_reports_a_missing_structure_or_item(tmp_path):
    assert verified(tmp_path, ReadOnlyContentLiferay()) == ["structure 'ACME_NEWS' does not exist"]
    problems = verified(tmp_path, ReadOnlyContentLiferay(stored_definition()))
    assert problems == ["item 'ACME_NEWS_PLANT' does not exist in space 'ACME_SPACE'"]


def test_verify_checks_guest_visibility_with_reads_only(tmp_path):
    """guestView true: the Guest role and the Service Access Policy (a JSON-WS read) are read, a guest reads the items."""
    liferay = ReadOnlyContentLiferay(stored_definition(), stored_item(), guest_rule={"VIEW"})
    assert verified(tmp_path, liferay, guestView=True) == []
    liferay = ReadOnlyContentLiferay(stored_definition(), stored_item(), policy=False)
    assert verified(tmp_path, liferay, guestView=True) == [
        "Guest lacks ['VIEW'] on the items of 'ACME_NEWS' in the Space",
        "Service Access Policy 'LDA_GUEST_CMS_LISTS' does not exist",
    ]


def test_verify_command_prints_the_match_or_the_differences(tmp_path, monkeypatch, capsys):
    path = tmp_path / "content.json"
    path.write_text(json.dumps(news(tmp_path)), encoding="utf-8")
    item = stored_item()
    monkeypatch.setattr(deploy_content, "Liferay", lambda: ReadOnlyContentLiferay(stored_definition(), item))
    monkeypatch.setattr(sys, "argv", ["deploy_content.py", str(path), "--verify"])
    deploy_content.main()
    assert f"match {path}. Nothing was changed." in capsys.readouterr().out
    item["title_i18n"]["en_US"] = "Renamed"
    try:
        deploy_content.main()
    except SystemExit as stop:
        assert stop.code == 1
    else:
        raise AssertionError("--verify passed a renamed item")
    out = capsys.readouterr().out
    assert "Error: structure 'ACME_NEWS' with its items differs from the file in 1 point(s):" in out
    assert "  - item 'ACME_NEWS_PLANT': title [en_US] is 'Renamed', expected 'Plant opens'" in out


def test_deploy_brings_changed_labels_in_line():
    """The deploy sends what --verify compares: field labels and the structure's names, keeping other translations."""
    held = stored("headline", label={"en_US": "Headline", "fr_FR": "Titre"}, field_id=4)
    _, updates = plan({"name": "headline", "type": "text", "label": "Title"}, held)
    assert updates == {4: ("headline", {"label": {"en_US": "Title", "fr_FR": "Titre"}})}
    assert plan({"name": "headline", "type": "text", "label": "Headline"}, held) == ([], {})
    definition = stored_definition()
    labels = {"label": {"en_US": "News"}, "pluralLabel": {"en_US": "News items"}}
    changes = deploy_content.definition_changes(definition, labels=labels)
    assert changes["pluralLabel"] == {"en_US": "News items", "de_DE": "Nachrichten"} and "label" not in changes
    assert len(changes["objectDefinitionSettings"]) == 3
