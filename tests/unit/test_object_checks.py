"""Unit tests for the liferay-objects skill (#247): the definition and entries checks (#27), the comparison that
lets a second run skip unchanged entries (#120), and the read-only --verify modes (#180)."""

import copy
import importlib.util
import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "skills/liferay-objects/scripts"
sys.path.insert(0, str(ROOT / "lib"))

from lda import objects  # noqa: E402


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


definition_script = load("create_object_definition", "create-object-definition.py")
entries_script = load("deploy_entries", "deploy_entries.py")
demo_day = load("demo_day", "demo_day.py")

TEMPLATE = json.loads((ROOT / "skills/liferay-objects/templates/definition.json").read_text(encoding="utf-8"))
ENTRIES = json.loads((ROOT / "skills/liferay-objects/templates/entries.json").read_text(encoding="utf-8"))

# A minimal object the tests below extend; the templates themselves are checked separately.
BASE = {
    "externalReferenceCode": "ACME_TICKET",
    "name": "AcmeTicket",
    "label": {"en_US": "Acme Ticket"},
    "pluralLabel": {"en_US": "Acme Tickets"},
    "scope": "company",
    "panelCategoryKey": "control_panel.object",
    "titleObjectFieldName": "title",
    "objectFields": [
        {"name": "title", "label": {"en_US": "Title"}, "businessType": "Text", "required": True, "indexed": True,
         "indexedAsKeyword": False}
    ],
}  # fmt: skip
BASE_ENTRIES = {
    "object": "ACME_TICKET",
    "entries": [{"erc": "ACME_TICKET_001", "values": {"title": "Conveyor belt in hall 3 stops at full load"}}],
}


def field(name, business_type, **extra):
    return {"name": name, "label": {"en_US": name}, "businessType": business_type, **extra}


def definition_with(*fields, **extra):
    data = copy.deepcopy(BASE)
    data["objectFields"] += list(fields)
    data.update(extra)
    return data


def problems_for(*fields, **extra):
    return "\n".join(objects.validate_definition(definition_with(*fields, **extra)))


# ---- definition checks ---------------------------------------------------------------------------------------


def test_template_is_valid():
    assert objects.validate_definition(TEMPLATE) == []


def test_template_entries_are_valid(tmp_path):
    assert objects.validate_entries(ENTRIES, TEMPLATE, tmp_path) == []


def test_fixture_and_its_entries_are_valid(tmp_path):
    fixtures = ROOT / "tests/fixtures/liferay-objects"
    definition = json.loads((fixtures / "definition.json").read_text(encoding="utf-8"))
    entries = json.loads((fixtures / "entries.json").read_text(encoding="utf-8"))
    assert objects.validate_definition(definition) == []
    assert objects.validate_entries(entries, definition, tmp_path) == []


@pytest.mark.parametrize("name", ["status", "creator", "keywords", "uuid", "externalReferenceCode", "userName"])
def test_reserved_field_names_are_refused(name):
    assert "reserved" in problems_for(field(name, "Text"))


@pytest.mark.parametrize("name", ["Title", "my_field", "due-date", "1st"])
def test_field_names_must_be_camel_case(name):
    assert "lowercase letter" in problems_for(field(name, "Text"))


def test_dbtype_is_refused_because_liferay_ignores_it():
    assert "leave it out" in problems_for(field("amount", "Decimal", DBType="BigDecimal"))


def test_datetime_needs_time_storage():
    assert "timeStorage" in problems_for(field("closedAt", "DateTime"))
    ok = field("closedAt", "DateTime", objectFieldSettings=[{"name": "timeStorage", "value": "convertToUTC"}])
    assert problems_for(ok) == ""


def test_required_autoincrement_and_boolean_are_refused():
    auto = field("caseNo", "AutoIncrement", required=True, objectFieldSettings=[{"name": "initialValue", "value": "1"}])
    assert "cannot be required" in problems_for(auto)
    assert "refuses every entry with false" in problems_for(field("urgent", "Boolean", required=True))


def test_phone_number_needs_country_source():
    assert "countrySource" in problems_for(field("phone", "PhoneNumber"))
    fixed = [{"name": "countrySource", "value": "fixed"}]
    assert "'country'" in problems_for(field("phone", "PhoneNumber", objectFieldSettings=fixed))


def test_attachment_settings_are_checked():
    old = field(
        "receipt",
        "Attachment",
        objectFieldSettings=[
            {"name": "fileSource", "value": "userComputer"},
            {"name": "showFilesInDocumentsAndMedia", "value": "false"},
        ],
    )
    text = problems_for(old)
    assert "fileSource must be one of" in text
    assert "showFilesInLibrary" in text
    assert "acceptedFileExtensions" in text and "maximumFileSize" in text


@pytest.mark.parametrize("business_type", ["Encrypted", "Formula", "Relationship", "Textt"])
def test_business_types_lda_does_not_build_are_refused(business_type):
    assert "businessType" in problems_for(field("thing", business_type))


@pytest.mark.parametrize("key", ["in_review", "in-review", "a.b", "ünter", "a" * 76])
def test_picklist_keys_liferay_cannot_store_are_refused(key):
    picklists = [{"externalReferenceCode": "ACME_STAGE", "name_i18n": {"en_US": "Stage"},
                  "listTypeEntries": [{"key": key, "name_i18n": {"en_US": "X"}}]}]  # fmt: skip
    assert "only ASCII letters and digits" in problems_for(picklists=picklists)


def test_picklist_field_needs_its_picklist():
    assert "needs its picklist ERC" in problems_for(field("stage", "Picklist"))


def test_relationship_must_include_this_object():
    other = {"name": "rel", "label": {"en_US": "R"}, "type": "oneToMany",
             "objectDefinitionExternalReferenceCode1": "A", "objectDefinitionExternalReferenceCode2": "B"}  # fmt: skip
    assert "one side must be this object" in problems_for(objectRelationships=[other])


def test_relationship_ends_default_to_this_object_as_parent():
    assert objects.relationship_ends({"objectDefinitionExternalReferenceCode2": "B"}, "A") == ("A", "B")


def test_site_scoped_workflow_needs_sites():
    assert "workflowSites" in problems_for(scope="site", workflow="Single Approver")
    assert problems_for(scope="site", workflow="Single Approver", workflowSites=["ACME"]) == ""


# ---- entries checks ------------------------------------------------------------------------------------------

STAGE = {"externalReferenceCode": "ACME_STAGE", "name_i18n": {"en_US": "Stage"},
         "listTypeEntries": [{"key": "open", "name_i18n": {"en_US": "Open"}}]}  # fmt: skip


def entry_problems(tmp_path, values, definition=None, **entry):
    definition = definition or definition_with(
        field("stage", "Picklist", listTypeDefinitionExternalReferenceCode="ACME_STAGE"),
        field("phone", "PhoneNumber", objectFieldSettings=[{"name": "countrySource", "value": "definedByUser"}]),
        field("due", "Date"),
        field("units", "Integer"),
        field(
            "receipt",
            "Attachment",
            objectFieldSettings=[
                {"name": "fileSource", "value": "documentsAndMedia"},
                {"name": "acceptedFileExtensions", "value": "pdf"},
                {"name": "maximumFileSize", "value": "10"},
            ],
        ),
        picklists=[STAGE],
    )
    data = {"object": "ACME_TICKET", "entries": [{"erc": "ACME_1", "values": {"title": "T", **values}, **entry}]}
    return "\n".join(objects.validate_entries(data, definition, tmp_path))


def test_entry_values_are_checked_against_the_definition(tmp_path):
    assert "is not a key of picklist" in entry_problems(tmp_path, {"stage": "closed"})
    assert "E.164" in entry_problems(tmp_path, {"phone": "+49 40 1234567"})
    assert "must be a date" in entry_problems(tmp_path, {"due": "2027-02-30"})
    assert "too large" in entry_problems(tmp_path, {"units": 2**31})
    assert "not a field" in entry_problems(tmp_path, {"color": "red"})
    assert "at most 280" in entry_problems(tmp_path, {"title": "x" * 281})
    assert entry_problems(tmp_path, {"stage": "open", "phone": "+49401234567", "due": "2027-02-28"}) == ""


def test_attachments_must_exist_with_an_accepted_extension(tmp_path):
    assert "not found" in entry_problems(tmp_path, {"receipt": "missing.pdf"})
    (tmp_path / "photo.png").write_bytes(b"x")
    assert "accepts only" in entry_problems(tmp_path, {"receipt": "photo.png"})
    (tmp_path / "receipt.pdf").write_bytes(b"%PDF")
    assert entry_problems(tmp_path, {"receipt": "receipt.pdf"}) == ""


def test_required_fields_and_workflow_steps(tmp_path):
    assert "required field 'title'" in "\n".join(
        objects.validate_entries({"object": "ACME_TICKET", "entries": [{"erc": "A", "values": {}}]}, BASE, tmp_path)
    )
    assert "need a workflow" in entry_problems(tmp_path, {}, transitions=["approve"])


@pytest.mark.parametrize(
    ("business_type", "expected", "stored"),
    [
        ("Picklist", "open", {"key": "open", "name": "Open"}),
        ("MultiselectPicklist", ["a", "b"], [{"key": "b"}, {"key": "a"}]),
        ("Date", "2027-01-20", "2027-01-20T00:00:00.000Z"),
        ("DateTime", "2027-01-22T14:30:00Z", "2027-01-22T14:30:00.000Z"),
        ("Decimal", 12.5, 12.5),
        ("EmailAddress", "Lars@Example.com", "lars@example.com"),
    ],
)
def test_stored_values_match_the_file(business_type, expected, stored):
    assert objects.stored_matches({"businessType": business_type}, expected, stored)


def test_changed_values_do_not_match():
    assert not objects.stored_matches({"businessType": "Picklist"}, "open", {"key": "closed"})
    assert not objects.stored_matches({"businessType": "Date"}, "2027-01-20", "2027-01-21T00:00:00.000Z")


def test_relationship_field_is_named_after_the_parent():
    definition = {"objectFields": [{"name": "r_customerCases_c_acmeCustomerId", "businessType": "Relationship"}]}
    assert objects.relationship_field(definition, "customerCases") == "r_customerCases_c_acmeCustomerId"
    assert objects.relationship_field(definition, "other") is None


# ---- read-only --verify ------------------------------------------------------------------------------------------


class ReadOnly:
    """A Liferay client that answers GETs from a table and fails the test on any write."""

    def __init__(self, answers):
        self.answers = answers

    def get(self, path):
        return self.answers.get(path, (404, {}))

    def request(self, method, path, body=None):
        if method != "GET":
            raise AssertionError(f"--verify wrote to Liferay: {method} {path}")
        return self.get(path)

    def as_guest(self):
        return self


STORED_DEFINITION = {
    "id": 7,
    "externalReferenceCode": "ACME_TICKET",
    "name": "AcmeTicket",
    "scope": "company",
    "status": {"label": "approved"},
    "label": {"en_US": "Acme Ticket"},
    "pluralLabel": {"en_US": "Acme Tickets"},
    "titleObjectFieldName": "title",
    "panelCategoryKey": "control_panel.object",
    "className": "com.liferay.object.model.ObjectDefinition#AB12",
    "restContextPath": "/o/c/acmetickets",
    "objectFields": [
        {"name": "title", "label": {"en_US": "Title"}, "businessType": "Text", "required": True, "localized": False}
    ],
    "objectRelationships": [],
}
DEFINITION_PATH = f"{objects.DEFINITIONS}/by-external-reference-code/ACME_TICKET"


def test_definition_verify_matches_without_writing():
    deployer = definition_script.Deployer(ReadOnly({DEFINITION_PATH: (200, STORED_DEFINITION)}), BASE)
    assert deployer.verify() == []


def test_definition_verify_names_a_difference():
    stored = copy.deepcopy(STORED_DEFINITION)
    stored["objectFields"][0]["label"] = {"en_US": "Headline"}
    deployer = definition_script.Deployer(ReadOnly({DEFINITION_PATH: (200, stored)}), BASE)
    assert deployer.verify() == ["field 'title': label is {'en_US': 'Headline'}, expected {'en_US': 'Title'}"]


def test_definition_verify_reports_a_missing_object():
    assert definition_script.Deployer(ReadOnly({}), BASE).verify() == ["object 'ACME_TICKET' does not exist"]


def entries_client(title, status="approved"):
    stored = {"id": 70, "externalReferenceCode": "ACME_TICKET_001", "title": title, "status": {"label": status}}
    return ReadOnly(
        {
            DEFINITION_PATH: (200, STORED_DEFINITION),
            "/o/c/acmetickets/by-external-reference-code/ACME_TICKET_001": (200, stored),
        }
    )


def test_entries_verify_matches_without_writing(tmp_path):
    title = BASE_ENTRIES["entries"][0]["values"]["title"]
    entries = entries_script.Entries(entries_client(title), BASE_ENTRIES, tmp_path)
    assert entries.verify(has_workflow=False) == []


def test_entries_verify_names_field_expected_and_found(tmp_path):
    entries = entries_script.Entries(entries_client("Changed in Liferay"), BASE_ENTRIES, tmp_path)
    [problem] = entries.verify(has_workflow=False)
    assert "ACME_TICKET_001" in problem and "'Changed in Liferay'" in problem and "expected" in problem


def test_entries_of_a_workflow_object_are_expected_pending(tmp_path):
    title = BASE_ENTRIES["entries"][0]["values"]["title"]
    entries = entries_script.Entries(entries_client(title), BASE_ENTRIES, tmp_path)
    assert entries.verify(has_workflow=True) == ["entry 'ACME_TICKET_001' is approved, expected pending"]


def test_an_entry_field_the_stored_object_lacks_is_refused_before_anything_is_sent(tmp_path):
    """The file was checked against the definition file, but Liferay may hold an older definition (#483): the script
    stopped with a KeyError traceback on the first such field."""
    data = copy.deepcopy(BASE_ENTRIES)
    data["entries"][0]["values"]["claimedAmount"] = 120.5
    data["entries"].append({"erc": "ACME_TICKET_002", "values": {"title": "Second", "stage": "open"}})
    with pytest.raises(entries_script.Stop) as stop:
        entries_script.Entries(entries_client("any"), data, tmp_path)
    message = str(stop.value)
    assert "nothing was sent" in message
    assert "entry 'ACME_TICKET_001': field 'claimedAmount'" in message
    assert "entry 'ACME_TICKET_002': field 'stage'" in message
    assert "Its fields: title." in message


def test_unchanged_entry_is_not_written_again(tmp_path):
    """A second run must not update an entry that already holds the file's values: every update restarts its
    workflow (#121), and skipping it makes the run idempotent (#120)."""
    title = BASE_ENTRIES["entries"][0]["values"]["title"]
    entries = entries_script.Entries(entries_client(title), BASE_ENTRIES, tmp_path)
    assert entries.deploy() == {"created": 0, "updated": 0, "unchanged": 1}


def test_demo_day_fields_are_left_to_demo_day(tmp_path):
    (tmp_path / "demo-day.json").write_text(
        json.dumps({"object": "ACME_TICKET", "entries": [{"erc": "ACME_TICKET_001", "dates": {"title": "today"}}]}),
        encoding="utf-8",
    )
    entries = entries_script.Entries(entries_client("moved by demo day"), BASE_ENTRIES, tmp_path)
    assert entries.verify(has_workflow=False) == []


def test_demo_day_verify_writes_nothing():
    stored = {"objectFields": [{"name": "due", "businessType": "Date"}], "restContextPath": "/o/c/acmetickets"}
    import datetime

    today = datetime.date(2027, 3, 1)
    client = ReadOnly(
        {
            f"{demo_day.DEFINITIONS}/ACME_TICKET": (200, stored),
            "/o/c/acmetickets/by-external-reference-code/ACME_1": (200, {"due": "2027-03-02T00:00:00.000Z"}),
        }
    )
    data = {"object": "ACME_TICKET", "entries": [{"erc": "ACME_1", "dates": {"due": "today+1"}}]}
    assert demo_day.apply(client, data, today, write=False)[1] == []
    data["entries"][0]["dates"]["due"] = "today+2"
    assert demo_day.apply(client, data, today, write=False)[1] == [
        "entry 'ACME_1': due is 2027-03-02T00:00:00.000Z, expected 2027-03-03"
    ]


def test_account_restriction_needs_the_relationship_to_accounts():
    assert "L_ACCOUNT" in problems_for(accountEntryRestricted=True)
    relationship = {"name": "accountTickets", "label": {"en_US": "Tickets"}, "type": "oneToMany",
                    "objectDefinitionExternalReferenceCode1": "L_ACCOUNT",
                    "objectDefinitionExternalReferenceCode2": "ACME_TICKET"}  # fmt: skip
    assert problems_for(accountEntryRestricted=True, objectRelationships=[relationship]) == ""
    assert "leave it out" in problems_for(accountEntryRestrictedObjectFieldName="r_x_accountEntryId")


def test_validation_rules_use_the_expression_builder():
    rule = {"name": {"en_US": "Limit"}, "errorLabel": {"en_US": "Too high"}, "engine": "groovy", "script": "x"}
    assert "must be 'ddm'" in problems_for(objectValidationRules=[rule])
    assert problems_for(objectValidationRules=[dict(rule, engine="ddm", script="amount <= 10000")]) == ""


def test_regex_rules_use_match_not_matches():
    """Liferay answers 'Syntax Error' to matches( in a ddm rule; match( works (#288)."""
    rule = {"name": {"en_US": "Code"}, "errorLabel": {"en_US": "Bad code"}, "engine": "ddm"}
    refused = problems_for(objectValidationRules=[dict(rule, script='matches(code, "^[A-Z]{3}$")')])
    assert "[liferay-objects.ddm-regex-match]" in refused
    assert problems_for(objectValidationRules=[dict(rule, script='match(code, "^[A-Z]{3}$")')]) == ""


@pytest.mark.parametrize("flag", ["portlet", "enableObjectEntryHistory", "enableComments", "enableCategorization"])
def test_feature_switches_must_be_booleans(flag):
    assert f"{flag}: must be true or false" in problems_for(**{flag: "yes"})


# ---- feature switches (#288, #342) ------------------------------------------------------------------------------


class Recorder(ReadOnly):
    """Answers GETs from a table and records writes."""

    def __init__(self, answers):
        super().__init__(answers)
        self.writes = []

    def request(self, method, path, body=None):
        if method == "GET":
            return self.get(path)
        self.writes.append((method, path, body))
        return 200, {}


def test_the_widget_is_off_unless_the_file_asks_for_it():
    deployer = definition_script.Deployer(ReadOnly({}), BASE)
    assert deployer.payload()["portlet"] is False
    assert "enableObjectEntryHistory" not in deployer.payload()
    assert definition_script.Deployer(ReadOnly({}), dict(BASE, portlet=True)).payload()["portlet"] is True


def test_verify_reports_a_widget_the_file_does_not_ask_for():
    stored = dict(STORED_DEFINITION, portlet=True)
    deployer = definition_script.Deployer(ReadOnly({DEFINITION_PATH: (200, stored)}), BASE)
    assert deployer.verify() == ["object 'ACME_TICKET': portlet is True, expected False"]


def test_verify_reports_history_that_liferay_dropped():
    data = dict(BASE, enableObjectEntryHistory=True)
    stored = dict(STORED_DEFINITION, enableObjectEntryHistory=False)
    deployer = definition_script.Deployer(ReadOnly({DEFINITION_PATH: (200, stored)}), data)
    assert deployer.verify() == ["object 'ACME_TICKET': enableObjectEntryHistory is False, expected True"]


def test_switches_the_file_leaves_out_keep_liferays_value():
    stored = dict(STORED_DEFINITION, enableComments=True, enableCategorization=False)
    deployer = definition_script.Deployer(ReadOnly({DEFINITION_PATH: (200, stored)}), BASE)
    assert deployer.verify() == []


def test_deploy_flags_patches_only_the_differing_switches_with_the_settings():
    settings = [{"name": "visible", "value": "true"}]
    stored = dict(STORED_DEFINITION, portlet=True, enableComments=True, objectDefinitionSettings=settings)
    client = Recorder({DEFINITION_PATH: (200, stored)})
    data = dict(BASE, enableObjectEntryHistory=True, enableComments=True)
    definition_script.Deployer(client, data).deploy_flags(stored)
    assert client.writes == [
        (
            "PATCH",
            f"{objects.DEFINITIONS}/7",
            {"enableObjectEntryHistory": True, "portlet": False, "objectDefinitionSettings": settings},
        )
    ]


def test_deploy_flags_writes_nothing_when_the_switches_match():
    client = Recorder({DEFINITION_PATH: (200, STORED_DEFINITION)})
    definition_script.Deployer(client, BASE).deploy_flags(STORED_DEFINITION)
    assert client.writes == []


class FakeWorkflow:
    """Answers the task search and next-transitions like Liferay does for an entry in a parallel review."""

    def __init__(self):
        self.taken = []

    def request(self, method, path, body=None):
        if path.endswith("/workflow-tasks?pageSize=20"):
            return 200, {"items": [{"id": 1, "name": "finance-review"}, {"id": 2, "name": "legal-review"}]}
        if path.endswith("/next-transitions"):
            return 200, {
                "workflowTaskTransitions": [
                    {"workflowTaskName": "finance-review", "transitions": [{"name": "finance-approve"}]},
                    {"workflowTaskName": "legal-review", "transitions": [{"name": "legal-approve"}]},
                ]
            }
        self.taken.append(path)
        return 200, {}


def test_take_transition_picks_the_task_that_offers_it():
    liferay = FakeWorkflow()
    line = objects.take_transition(liferay, "ACME_1", 42, "legal-approve")
    assert line == "Entry 'ACME_1': legal-review -> legal-approve."
    assert liferay.taken[-1].endswith("/workflow-tasks/2/change-transition")


def test_take_transition_names_the_open_tasks():
    with pytest.raises(objects.WorkflowError, match="finance-review, legal-review"):
        objects.take_transition(FakeWorkflow(), "ACME_1", 42, "approve")


# ---- workflow links (#255) ----------------------------------------------------------------------------------------

OBJECT_CLASS = "com.liferay.object.model.ObjectDefinition#W6A6"
CLASS_NAMES = {OBJECT_CLASS, "com.liferay.object.model.ObjectDefinition#47423"}
INSTANCE = [("ACME_TICKET_WORKFLOW", {"className": OBJECT_CLASS, "workflowDefinitionName": "b", "groupId": 0})]


def stored_link(erc, name, version, class_name=OBJECT_CLASS, site=""):
    return {"externalReferenceCode": erc, "className": class_name, "workflowDefinitionName": name,
            "workflowDefinitionVersion": version, "groupId": 43695 if site else 0,
            "groupExternalReferenceCode": site}  # fmt: skip


def plan(links, places=INSTANCE, version=1):
    fitting, detach, missing = definition_script.plan_workflow_links(places, links, "b", version, CLASS_NAMES)
    return ([x["externalReferenceCode"] for x in fitting], [x["externalReferenceCode"] for x in detach],
            [erc for erc, _ in missing])  # fmt: skip


def test_link_plan_keeps_a_fitting_link():
    assert plan([stored_link("ACME_TICKET_WORKFLOW", "b", 1), stored_link("OTHER", "b", 1, "x.Other#1")]) == (
        ["ACME_TICKET_WORKFLOW"], [], [])  # fmt: skip


def test_link_plan_replaces_a_link_to_another_workflow():
    assert plan([stored_link("ACME_TICKET_WORKFLOW", "a", 3)]) == (
        [],
        ["ACME_TICKET_WORKFLOW"],
        ["ACME_TICKET_WORKFLOW"],
    )


def test_link_plan_replaces_a_stale_version():
    """The state Liferay leaves after a PUT switched the link: the new name with the old version (#255)."""
    assert plan([stored_link("ACME_TICKET_WORKFLOW", "b", 3)], version=1)[1:] == (
        ["ACME_TICKET_WORKFLOW"], ["ACME_TICKET_WORKFLOW"])  # fmt: skip


def test_link_plan_detaches_wrong_links_of_the_object():
    links = [
        stored_link("ACME_TICKET_WORKFLOW", "b", 1),
        stored_link("BY_ID", "b", 1, "com.liferay.object.model.ObjectDefinition#47423"),
        stored_link("IN_A_SITE", "b", 1, site="ACME"),
    ]
    assert plan(links) == (["ACME_TICKET_WORKFLOW"], ["BY_ID", "IN_A_SITE"], [])


def test_link_plan_per_site():
    places = [
        (
            f"ACME_TICKET_WORKFLOW_{site}",
            {"className": OBJECT_CLASS, "workflowDefinitionName": "b", "groupExternalReferenceCode": site},
        )  # fmt: skip
        for site in ("ACME", "BETA")
    ]
    links = [stored_link("ACME_TICKET_WORKFLOW_ACME", "b", 1, site="ACME"), stored_link("OLD", "b", 1, site="GONE")]
    assert plan(links, places) == (["ACME_TICKET_WORKFLOW_ACME"], ["OLD"], ["ACME_TICKET_WORKFLOW_BETA"])


class FakeLinks:
    """Answers the workflow and link calls of create-object-definition.py; holds ERCs of detached links."""

    def __init__(self, links, taken_ercs=()):
        self.links = links
        self.taken_ercs = set(taken_ercs) | {x["externalReferenceCode"] for x in links}
        self.calls = []

    def get(self, path):
        if "/by-name/" in path:
            return 200, {"id": 2, "name": "b", "version": 1}
        if path.endswith("workflow-definitions?pageSize=200"):
            return 200, {"items": [{"id": 2, "name": "b"}]}
        return 200, {"items": self.links}

    def request(self, method, path, body=None):
        self.calls.append((method, body["externalReferenceCode"], body["workflowDefinitionName"]))
        if method == "POST" and body["externalReferenceCode"] in self.taken_ercs:
            return 400, {"title": "This external reference code is already in use."}
        return 200, body


def deploy_links(liferay):
    deployer = definition_script.Deployer(liferay, dict(BASE, workflow="b"))
    deployer.deploy_workflow({"className": OBJECT_CLASS, "id": 47423, "scope": "company"})
    return liferay.calls


def test_switching_detaches_the_old_link_and_posts_a_new_one():
    calls = deploy_links(FakeLinks([stored_link("ACME_TICKET_WORKFLOW", "b", 3)]))
    assert calls == [
        ("PUT", "ACME_TICKET_WORKFLOW", ""),
        ("POST", "ACME_TICKET_WORKFLOW", "b"),
        ("POST", "ACME_TICKET_WORKFLOW_2", "b"),
    ]


def test_an_unchanged_link_writes_nothing():
    assert deploy_links(FakeLinks([stored_link("ACME_TICKET_WORKFLOW", "b", 1)])) == []
