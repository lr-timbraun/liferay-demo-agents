"""Unit tests for the argument checks of lib/lda/liferay_ui.py (#281): the page editor actions (add_fragment, map,
widget_config) and the older Liferay UI actions, and that scene files and Session.run use them."""

import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))
from lda import liferay_ui as ui  # noqa: E402
from lda import scene as sc  # noqa: E402


@pytest.mark.parametrize(
    "arg",
    [
        {"name": "Paragraph", "below": "Spring Campaign"},
        {"name": "Heading", "above": {"text": "Our offers"}},
        {"name": "Language Selector", "into": {"selector": ".lfr-layout-structure-item-topper-main"}},
    ],
)
def test_add_fragment_accepts(arg):
    assert ui.check_add_fragment(arg) == []


@pytest.mark.parametrize(
    ("arg", "message"),
    [
        ("Paragraph", "needs an object"),
        ({"below": "Spring Campaign"}, "needs 'name'"),
        ({"name": "", "below": "x"}, "'name' must be"),
        ({"name": "Paragraph"}, "exactly one of"),
        ({"name": "Paragraph", "below": "a", "above": "b"}, "exactly one of"),
        ({"name": "Paragraph", "below": ""}, "must not be empty"),
        ({"name": "Paragraph", "below": {"nth": 1}}, "needs role, label"),
        ({"name": "Paragraph", "below": 3}, "text or a target object"),
        ({"name": "Paragraph", "after": "x"}, "unknown key 'after'"),
    ],
)
def test_add_fragment_finds(arg, message):
    problems = ui.check_add_fragment(arg)
    assert any(message in p for p in problems), problems


def test_map_accepts():
    assert ui.check_map({"editable": "Our offers", "item": "Winter Service Offer", "field": "Teaser"}) == []
    assert (
        ui.check_map({"editable": {"selector": "[data-lfr-editable-id=title]"}, "item": "A", "field": "B", "type": "T"})
        == []
    )


@pytest.mark.parametrize(
    ("arg", "message"),
    [
        ({"editable": "x", "item": "A"}, "needs 'field'"),
        ({"item": "A", "field": "B"}, "needs 'editable'"),
        ({"editable": "x", "item": "", "field": "B"}, "'item' must be a text"),
        ({"editable": "x", "item": "A", "field": "B", "type": 2}, "'type' must be a text"),
        ({"editable": "x", "item": "A", "field": "B", "source": "cms"}, "unknown key 'source'"),
        (["x"], "needs an object"),
    ],
)
def test_map_finds(arg, message):
    problems = ui.check_map(arg)
    assert any(message in p for p in problems), problems


def test_widget_config_accepts():
    arg = {"widget": "Language Selector", "set": {"Display Template": "Short Text", "Display Current Locale": False}}
    assert ui.check_widget_config(arg) == []
    assert ui.check_widget_config({**arg, "save": False}) == []


@pytest.mark.parametrize(
    ("arg", "message"),
    [
        ({"widget": "Language Selector"}, "needs 'set'"),
        ({"widget": "Language Selector", "set": {}}, "'set' maps field labels"),
        ({"widget": "Language Selector", "set": {"Display Template": ["a"]}}, "'set' maps field labels"),
        ({"widget": "Language Selector", "set": {"A": "b"}, "save": "yes"}, "'save' must be true or false"),
        ({"widget": "", "set": {"A": "b"}}, "must not be empty"),
    ],
)
def test_widget_config_finds(arg, message):
    problems = ui.check_widget_config(arg)
    assert any(message in p for p in problems), problems


@pytest.mark.parametrize(
    ("name", "arg", "ok"),
    [
        ("menu", ["Control Panel", "Roles"], True),
        ("menu", [], False),
        ("product_menu", "Content & Data", True),
        ("user_menu", ["My Workflow Tasks", ""], False),
        ("sign_in", "anna@example.com", True),
        ("sign_in", "", False),
        ("workflow_task", {"item": "Water damage", "transition": "Approve"}, True),
        ("workflow_task", {"item": "Water damage"}, False),
        ("workflow_task", {"item": "Water damage", "transition": "Approve", "note": "x"}, False),
    ],
)
def test_older_actions_are_checked_too(name, arg, ok):
    assert (ui.ARG_CHECKS[name](arg) == []) is ok


def test_every_checked_action_exists():
    assert set(ui.ARG_CHECKS) <= set(ui.ACTIONS)


def _scene(*actions):
    step = {"step": 1, "as": "admin", "do": list(actions), "expect": [{"text": "Saved"}], "receipt": "step_01.png"}
    return {"scene": 1, "title": "T", "steps": [step]}


def test_scene_validation_reports_bad_arguments():
    problems = sc.validate(_scene({"add_fragment": {"name": "Paragraph"}}, {"map": {"editable": "x"}}))
    assert any("action 1: add_fragment needs exactly one of" in p for p in problems), problems
    assert any("action 2: map needs 'item'" in p for p in problems), problems


def test_scene_validation_accepts_page_editor_steps():
    actions = [
        {"goto": "/web/acme/campaign?p_l_mode=edit"},
        {"add_fragment": {"name": "Paragraph", "below": "Spring Campaign"}},
        {"map": {"editable": "A paragraph is", "type": "Offers", "item": "Winter Offer", "field": "Teaser"}},
        {"widget_config": {"widget": "Language Selector", "set": {"Display Template": "Short Text"}}},
        {"click": {"role": "button", "name": "Submit for Workflow"}},
    ]
    assert sc.validate(_scene(*actions)) == []


def test_run_refuses_a_bad_argument_before_touching_the_page():
    class NoPage:
        timeout = 1

    from lda.browser import Session

    with pytest.raises(ValueError, match="add_fragment needs exactly one of"):
        Session.run(NoPage(), [{"add_fragment": {"name": "Paragraph"}}])
