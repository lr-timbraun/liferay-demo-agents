"""Unit tests for native browser dialogs in lib/lda/browser.py (#527): every confirm, alert or prompt is answered
and recorded; a {"dialog": ...} action says how the next one is answered and checks its text; without one it is
dismissed as before, but named; the dialog expectation; scene file validation and drafting."""

import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))
from lda import browser as lb  # noqa: E402
from lda import scene as sc  # noqa: E402


class FakeDialog:
    def __init__(self, kind, message):
        self.type, self.message, self.answer = kind, message, None

    def accept(self, value=None):
        self.answer = ("accept", value)

    def dismiss(self):
        self.answer = ("dismiss", None)


class FakePage:
    url = "https://demo.local/web/acme/tickets"

    def evaluate(self, *args):
        return True

    def wait_for_load_state(self, *args, **kwargs):
        pass


class FakeBrowser:
    timeout = 1.0
    root = pathlib.Path(".")


@pytest.fixture
def session(monkeypatch):
    session = lb.Session(FakeBrowser(), "guest")
    session.page = FakePage()
    opened = []

    def open_dialog(session, arg, timeout):
        dialog = FakeDialog(arg.get("type", "confirm"), arg["message"])
        opened.append(dialog)
        session._dialog(dialog)

    monkeypatch.setitem(lb.ACTIONS, "open_dialog", open_dialog)
    session.opened = opened
    return session


def test_a_dialog_without_an_action_is_dismissed_and_named(session):
    session.run([{"open_dialog": {"message": "Archive this ticket?"}}])
    assert session.opened[0].answer == ("dismiss", None)
    [note] = session.dialog_notes()
    assert note.startswith('a confirm dialog "Archive this ticket?" was dismissed')
    assert '{"dialog": "accept"}' in note


def test_accept_answers_the_next_dialog(session):
    session.run([{"dialog": "accept"}, {"open_dialog": {"message": "Archive this ticket?"}}])
    assert session.opened[0].answer == ("accept", None)
    assert session.dialogs()[0]["answer"] == "accepted"
    assert session.dialog_notes() == []


def test_the_text_is_checked_and_a_wrong_question_is_dismissed(session):
    with pytest.raises(LookupError) as error:
        session.run(
            [
                {"dialog": {"accept": True, "text": "Archive this ticket?"}},
                {"open_dialog": {"message": "Delete all tickets?"}},
            ]
        )
    assert session.opened[0].answer == ("dismiss", None)
    assert 'said "Delete all tickets?", not "Archive this ticket?"' in str(error.value)


def test_a_prompt_gets_its_value(session):
    session.run(
        [{"dialog": {"accept": True, "value": "Q3 review"}}, {"open_dialog": {"type": "prompt", "message": "Name?"}}]
    )
    assert session.opened[0].answer == ("accept", "Q3 review")


def test_a_dialog_action_without_a_dialog_fails(session):
    with pytest.raises(LookupError, match="no native dialog appeared"):
        session.run([{"dialog": "accept"}])
    assert session.dialog_answers == []


def test_answers_do_not_leak_into_the_next_run(session):
    with pytest.raises(LookupError):
        session.run([{"dialog": "accept"}])
    session.run([{"open_dialog": {"message": "Leave the page?"}}])
    assert session.opened[0].answer == ("dismiss", None)


def test_the_dialog_expectation(session):
    mark = session.mark()
    assert session.expect([{"dialog": "Archive"}], since=mark, timeout=0.1) == [
        'no native dialog appeared (expected one saying "Archive")'
    ]
    session.run([{"dialog": "accept"}, {"open_dialog": {"message": "Archive this ticket?"}}])
    assert session.expect([{"dialog": "archive this"}], since=mark, timeout=0.1) == []
    [problem] = session.expect([{"dialog": "Delete"}], since=mark, timeout=0.1)
    assert 'seen: "Archive this ticket?"' in problem


def test_a_dialog_is_recorded(session):
    session.run([{"open_dialog": {"message": "Archive this ticket?"}}])
    assert session.dialogs()[0] == {
        "type": "confirm",
        "message": "Archive this ticket?",
        "answer": "dismissed",
        "asked": False,
    }


@pytest.mark.parametrize(
    "arg, ok",
    [
        ("accept", True),
        ("dismiss", True),
        ({"accept": True, "text": "Archive?"}, True),
        ({"accept": False}, True),
        ({"accept": True, "value": "x"}, True),
        ("yes", False),
        ({"text": "Archive?"}, False),
        ({"accept": True, "text": ""}, False),
        ({"accept": True, "button": "OK"}, False),
    ],
)
def test_dialog_arguments_are_checked(arg, ok):
    assert (lb.check_dialog(arg) == []) is ok


def test_scene_validation_checks_the_dialog_argument():
    data = {
        "scene": 1,
        "title": "Tickets",
        "steps": [
            {
                "step": 1,
                "as": "guest",
                "do": [{"dialog": "yes"}, {"click": "Archive"}],
                "expect": [{"dialog": "Archive this ticket?"}],
                "receipt": "step_01.png",
            }
        ],
    }
    problems = sc.validate(data)
    assert len(problems) == 1 and "dialog takes" in problems[0]
    data["steps"][0]["do"][0] = {"dialog": "accept"}
    assert sc.validate(data) == []


def test_the_drafter_answers_a_confirmation():
    row = {"act": "Click **Archive** and confirm.", "ins": []}
    actions, todos = sc.draft_actions(row, "guest")
    assert actions == [{"dialog": "accept"}, {"click": "Archive"}]
    assert any(t.startswith("dialog:") for t in todos)
    plain, _ = sc.draft_actions({"act": "Click **Archive**.", "ins": []}, "guest")
    assert plain == [{"click": "Archive"}]


def test_the_report_lists_dismissed_dialogs():
    result = {
        "scene": 1,
        "title": "Tickets",
        "step": 3,
        "as": "guest",
        "status": "failed",
        "seconds": 1.0,
        "problems": ["text not visible"],
        "screenshot": None,
        "allowed": {},
        "api_calls": [],
        "dialogs": [{"type": "confirm", "message": "Archive this ticket?", "answer": "dismissed", "asked": False}],
    }
    text = sc.report([result], "tests/receipts/x", "now", "https://demo.local")
    assert "## Dismissed Browser Dialogs" in text
    assert '- Step 3: confirm "Archive this ticket?"' in text
