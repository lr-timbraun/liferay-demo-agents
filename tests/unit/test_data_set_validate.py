"""Unit tests for the refusals of deploy_data_set.py's file check: the template passes, each broken property is
refused with its message (#463)."""

import copy
import importlib.util
import json
import pathlib

import pytest
from spec_changes import append, changed, drop, refused, set_

ROOT = pathlib.Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location(
    "deploy_data_set", ROOT / "skills" / "data-set-creation" / "scripts" / "deploy_data_set.py"
)
deploy = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(deploy)

TEMPLATE = json.loads((ROOT / "skills/data-set-creation/templates/data-set.json").read_text(encoding="utf-8"))


def problems_after(change):
    return deploy.validate(changed(TEMPLATE, change))


def test_the_template_passes():
    assert deploy.validate(copy.deepcopy(TEMPLATE)) == []


def test_a_file_that_is_not_an_object_is_refused():
    assert deploy.validate([TEMPLATE]) == ["file: must be a JSON object"]


CASES = {
    "unknown property": (set_(["color"], "red"), "file: unknown property 'color'"),
    "erc format": (set_(["erc"], "acme-tickets"), "erc: [data-set-creation.erc-format]"),
    "no erc": (drop("erc"), "erc: [data-set-creation.erc-format]"),
    "no label": (set_(["label"], " "), "label: the data set name is required"),
    "label not a string": (set_(["label"], {"en-US": "Tickets"}), "label: the data set name is required"),
    "bad source": (set_(["source"], {"object": "A", "space": "B"}), "source: {"),
    "drafts not a boolean": (
        set_(["source"], {"structure": "ACME_NEWS", "space": "ACME_SPACE", "drafts": "yes"}),
        "source.drafts: true or false",
    ),
    "no view": (lambda d: [d.pop(k) for k in ("columns", "cards")], "file: define at least one view"),
    "default view not defined": (set_(["defaultView"], "list"), "defaultView: must be one of the defined views"),
    "column without field": (set_(["columns", 0], {"label": "Subject"}), "columns[0]: needs a 'field'"),
    "column field malformed": (set_(["columns", 0, "field"], "due date"), "columns[0]: needs a 'field'"),
    "column not an object": (set_(["columns", 0], "subject"), "columns[0]: needs a 'field'"),
    "two columns on one field": (
        set_(["columns", 1, "field"], "subject"),
        "columns[1]: [data-set-creation.one-column-per-field] field 'subject'",
    ),
    "column label": (set_(["columns", 0, "label"], {"english": "Subject"}), "columns[0].label"),
    "unknown renderer": (
        set_(["columns", 0, "renderer"], "chart"),
        "columns[0].renderer: [data-set-creation.renderers]",
    ),
    "sortable dotted field": (
        set_(["columns", 1, "sortable"], True),
        "columns[1].sortable: [data-set-creation.sortable-direct-only]",
    ),
    "unknown card slot": (set_(["cards", "subtitle"], "subject"), "cards: must map slots"),
    "empty list view": (set_(["list"], {}), "list: must map slots"),
    "card slot not a field": (set_(["cards", "title"], "the subject"), "cards: must map slots"),
    "filter type": (set_(["filters", 1, "type"], "range"), "filters[1]: needs 'type' (selection, date, dateTime)"),
    "filter without field": (drop("filters", 1, "field"), "filters[1]: needs 'type'"),
    "filter not an object": (set_(["filters", 1], "dueDate"), "filters[1]: needs 'type'"),
    "two filters on one field": (
        set_(["filters", 1, "field"], "status"),
        "filters[1]: [data-set-creation.one-filter-per-field] field 'status'",
    ),
    "filter label": (drop("filters", 1, "label"), "filters[1].label"),
    "selection filter without values": (
        drop("filters", 0, "picklist"),
        "filters[0]: a selection filter needs 'picklist'",
    ),
    "sort direction": (set_(["sorts", 1, "direction"], "down"), "sorts[1]: needs 'field' and 'direction'"),
    "sort without field": (drop("sorts", 1, "field"), "sorts[1]: needs 'field' and 'direction'"),
    "sort label": (set_(["sorts", 1, "label"], ""), "sorts[1].label"),
    "two default sorts": (set_(["sorts", 1, "default"], True), "sorts: only one sort can be the default"),
    "action without url": (drop("actions", 0, "url"), "actions[0]: [data-set-creation.action-targets]"),
    "action target": (
        set_(["creationActions", 0, "target"], "popup"),
        "creationActions[0]: [data-set-creation.action-targets]",
    ),
    "action not an object": (append("actions", "/web/acme"), "actions[1]: [data-set-creation.action-targets]"),
    "action label": (drop("actions", 0, "label"), "actions[0].label"),
    "action key": (set_(["actions", 0, "key"], "Open_Ticket"), "actions[0].key: lowercase letters"),
}


@pytest.mark.parametrize("change, expected", CASES.values(), ids=CASES.keys())
def test_a_broken_property_is_refused(change, expected):
    problems = problems_after(change)
    assert refused(problems, expected), problems


def test_valid_alternatives_pass():
    def change(data):
        data["source"] = {"structure": "ACME_NEWS", "space": "ACME_SPACE", "drafts": True}
        data["columns"][0]["renderer"] = "LXC:acme-status-renderer"
        data["list"] = {"title": "subject", "symbol": "status.name"}
        data["filters"][0] = {
            "type": "selection",
            "field": "account",
            "label": "Account",
            "object": {"erc": "A", "labelField": "name"},
        }
        data["actions"][0].update(target="sidePanel", key="open-ticket")

    assert problems_after(change) == []
