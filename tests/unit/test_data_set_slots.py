"""Unit tests for the list and card slot check of deploy_data_set.py (#528): Liferay applies no renderer to list and
card slots, so dates show as ISO strings, booleans as nothing, and a picklist object breaks the whole data set."""

import importlib.util
import pathlib

import pytest

_spec = importlib.util.spec_from_file_location(
    "deploy_data_set",
    pathlib.Path(__file__).resolve().parents[2] / "skills" / "data-set-creation" / "scripts" / "deploy_data_set.py",
)
deploy = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(deploy)

DEFINITION = {
    "objectFields": [
        {"name": "subject", "businessType": "Text"},
        {"name": "notes", "businessType": "LongText"},
        {"name": "estimate", "businessType": "Integer"},
        {"name": "stage", "businessType": "Picklist"},
        {"name": "tags", "businessType": "MultiselectPicklist"},
        {"name": "dueDate", "businessType": "Date"},
        {"name": "closedAt", "businessType": "DateTime"},
        {"name": "urgent", "businessType": "Boolean"},
        {"name": "status", "businessType": "Text"},  # how a definition lists the system field
        {"name": "r_customerTickets_c_customerId", "businessType": "Relationship"},
    ]
}


def problems(**views):
    return deploy.slot_problems({"erc": "T", "label": "T", "source": {"object": "T"}, **views}, DEFINITION)


@pytest.mark.parametrize(
    "field",
    ["subject", "notes", "estimate", "stage.name", "stage.key", "status.label", "creator.name", "customer.name"],
)
def test_readable_fields_pass(field):
    assert problems(list={"title": field}, cards={"description": field}) == []


@pytest.mark.parametrize(
    "field, kind",
    [
        ("dueDate", "Date"),
        ("closedAt", "DateTime"),
        ("urgent", "Boolean"),
        ("stage", "Picklist"),
        ("tags", "MultiselectPicklist"),
        ("tags.name", "MultiselectPicklist"),
        ("dateCreated", "DateTime"),
        ("status", "Object"),
        ("creator", "Object"),
    ],
)
def test_raw_fields_are_refused(field, kind):
    [problem] = problems(cards={"description": field})
    assert problem.startswith(f"cards.description: [data-set-creation.slot-field-types] '{field}' ({kind})")


def test_a_picklist_names_its_fix():
    [problem] = problems(list={"title": "stage"})
    assert "'<picklist>.name'" in problem


def test_every_slot_of_both_views_is_checked():
    found = problems(list={"title": "urgent", "description": "dueDate"}, cards={"title": "stage", "symbol": "subject"})
    assert [p.split(":")[0] for p in found] == ["list.title", "list.description", "cards.title"]


def test_a_rest_source_without_definition_is_not_checked():
    assert deploy.slot_problems({"list": {"title": "dueDate"}}, None) == []
