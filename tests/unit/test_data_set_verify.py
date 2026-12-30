"""Unit tests for deploy_data_set.py --verify: it compares Liferay with the file and writes nothing (#177)."""

import copy
import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location(
    "deploy_data_set", ROOT / "skills" / "data-set-creation" / "scripts" / "deploy_data_set.py"
)
deploy = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(deploy)

DEFINITION_PATH = f"{deploy.OBJECTS}/by-external-reference-code/ACME_TICKET"
DATA_SET_PATH = f"{deploy.DATA_SETS}/by-external-reference-code/ACME_TICKETS" + deploy.NESTED
ROWS_PATH = "/o/c/acmetickets/?pageSize=1"

DATA = {
    "erc": "ACME_TICKETS",
    "label": "Tickets",
    "source": {"object": "ACME_TICKET"},
    "columns": [
        {"field": "title", "label": "Title", "sortable": True},
        {"field": "priority.name", "label": {"en-US": "Priority"}},
    ],
    "list": {"title": "title", "description": "summary"},
    "filters": [{"type": "selection", "field": "priority", "label": "Priority", "picklist": "ACME_PRIORITY"}],
    "sorts": [{"field": "dateCreated", "direction": "desc", "label": "Newest", "default": True}],
    "actions": [{"label": "Open", "url": "/tickets/{id}"}],
}

DEFINITION = {
    "name": "AcmeTicket",
    "scope": "company",
    "restContextPath": "/o/c/acmetickets",
    "objectFields": [{"name": "title", "businessType": "Text"}, {"name": "summary", "businessType": "Text"}],
}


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


def stored_data_set():
    """The data set as Liferay returns it after a deploy of DATA: what was sent, plus fields Liferay fills in."""
    body = deploy.Deployer(ReadOnly({DEFINITION_PATH: (200, DEFINITION)}), DATA).prepare()
    stored = copy.deepcopy(body)
    stored.update(id=41, dateCreated="2026-12-01T10:00:00Z", dateModified="2026-12-02T10:00:00Z", description=None)
    for kind in deploy.CHILDREN:
        for n, child in enumerate(stored[f"dataSetToDataSet{kind}"]):
            child.update(id=100 + n, dateCreated="2026-12-01T10:00:00Z", r_dataSetToDataSet_c_dataSetId=41)
            if "label_i18n" in child:
                child["label"] = child["label_i18n"]["en_US"]
    return stored


def client(stored):
    answers = {DEFINITION_PATH: (200, DEFINITION), ROWS_PATH: (200, {"totalCount": 3, "items": []})}
    if stored is not None:
        answers[DATA_SET_PATH] = (200, stored)
    return ReadOnly(answers)


def test_an_unchanged_data_set_verifies_without_writing():
    assert deploy.Deployer(client(stored_data_set()), DATA).verify() == []


def test_a_changed_column_label_is_named_with_found_and_expected():
    stored = stored_data_set()
    stored["dataSetToDataSetTableSections"][0]["label_i18n"] = {"en_US": "Subject"}
    assert deploy.Deployer(client(stored), DATA).verify() == [
        "column 'ACME_TICKETS_COL_TITLE': label_i18n is {'en_US': 'Subject'}, expected {'en_US': 'Title'}"
    ]


def test_a_changed_data_set_field_is_named():
    stored = stored_data_set()
    stored["defaultItemsPerPage"] = 50
    assert deploy.Deployer(client(stored), DATA).verify() == [
        "data set 'ACME_TICKETS': defaultItemsPerPage is 50, expected 20"
    ]


def test_a_label_liferay_returns_only_in_the_default_language_is_compared():
    stored = stored_data_set()
    sort = stored["dataSetToDataSetSorts"][0]
    del sort["label_i18n"]
    sort["label"] = "Latest"
    assert deploy.Deployer(client(stored), DATA).verify() == [
        "sort 'ACME_TICKETS_SORT_DATECREATED_DESC': label is 'Latest', expected 'Newest'"
    ]


def test_missing_and_extra_children_are_reported():
    stored = stored_data_set()
    stored["dataSetToDataSetActions"] = []
    stored["dataSetToDataSetDateFilters"] = [{"id": 9, "externalReferenceCode": "ACME_TICKETS_FILTER_DUE"}]
    assert deploy.Deployer(client(stored), DATA).verify() == [
        "date filter 'ACME_TICKETS_FILTER_DUE' is in Liferay but not in the file",
        "action 'ACME_TICKETS_ACTION_ITEM_OPEN' does not exist",
    ]


def test_a_missing_data_set_is_reported():
    assert deploy.Deployer(client(None), DATA).verify() == ["data set 'ACME_TICKETS' does not exist"]
