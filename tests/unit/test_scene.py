"""Unit tests for lib/lda/scene.py and lib/lda/storyboard.py (#36): drafting scene files from DEMO_PLAN.md,
validating them, {password} substitution and the test report."""

import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))
from lda import scene as sc  # noqa: E402
from lda import storyboard  # noqa: E402

PLAN = ROOT / "tests" / "unit" / "fixtures" / "DEMO_PLAN.md"


@pytest.fixture(scope="module")
def plan():
    problems, warnings = [], []
    data = storyboard.parse(PLAN.read_text(encoding="utf-8"), problems, warnings)
    assert problems == []
    return data


def test_parse_reads_scene_numbers_and_receipts(plan):
    assert [s["number"] for s in plan["scenes"]] == [1, 2]
    assert plan["scenes"][1]["name"] == "Submit a claim"
    assert plan["scenes"][0]["steps"][0]["receipt"] == "step_01_home.png"


def test_persona_user(plan):
    assert storyboard.persona_user(plan, "Guest") == "guest"
    assert storyboard.persona_user(plan, "Customer Buyer") == "anna.berger@acme-industries.com"
    assert storyboard.persona_user(plan, "Max Keller") == "max.keller@prospect.com"
    assert storyboard.persona_user(plan, "Nobody") is None


def test_draft_scene_one(plan):
    draft = sc.draft_scene(plan, plan["scenes"][0])
    assert sc.validate(draft) == []
    assert draft["start"] == {"as": "guest", "url": "https://acme.demo/web/acme"}
    first, login = draft["steps"]
    assert first["do"] == [{"goto": "https://acme.demo/web/acme"}]
    assert {"text": "Welcome to Acme Service"} in first["expect"]
    # A step with a password signs in through the form on screen; the password is never written
    assert login["do"] == [{"click": "Sign In"}, {"sign_in": "anna.berger@acme-industries.com"}]
    assert login["expect"][0] == {"signed_in": True}
    assert "Acme-Demo-2026" not in json.dumps(draft)


def test_draft_scene_two(plan):
    draft = sc.draft_scene(plan, plan["scenes"][1])
    assert sc.validate(draft) == []
    new_claim, submit, approve = draft["steps"]
    assert new_claim["do"] == [{"click": "Claims"}, {"click": "New Claim"}]
    assert submit["do"] == [
        {"fill": {"label": "Asset ID", "value": "PUMP-704B"}},
        {"select": {"label": "Urgency", "option": "High"}},
        {"upload": {"file": "C:\\demo\\assets\\invoice.pdf"}},
        {"click": "Submit"},
    ]
    # The persona changes without a sign-in step: switch directly, and say so
    assert approve["do"][0] == {"login": "max.keller@prospect.com"}
    assert approve["do"][1] == {"user_menu": "My Workflow Tasks"}
    assert {"text": "Water damage, Elm Street 12"} in approve["expect"]
    assert all(step["todo"] for step in draft["steps"])
    assert draft["storyboard"] == sc.fingerprint(plan["scenes"][1])


def test_fingerprint_changes_with_the_rows(plan):
    scene = json.loads(json.dumps(plan["scenes"][0]))
    before = sc.fingerprint(scene)
    scene["steps"][0]["exp"] = "Something else."
    assert sc.fingerprint(scene) != before


def step(**changes):
    base = {"step": 1, "as": "guest", "do": [{"goto": "/"}], "expect": [{"text": "Hi"}], "receipt": "step_01.png"}
    base.update(changes)
    return base


def scene_data(*steps):
    return {"scene": 1, "title": "T", "steps": list(steps)}


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"do": [{"teleport": "/"}]}, "unknown action 'teleport'"),
        ({"expect": [{"smell": "x"}]}, "unknown expectation 'smell'"),
        ({"expect": [{"no_errors": True}]}, "needs at least one expectation"),
        ({"receipt": "shots/step.png"}, "receipt"),
        ({"allow": {"contrast": ""}}, "reason"),
        ({"allow": {"colour": "x"}}, "'allow' maps check ids"),
        ({"checks": ["layout"]}, "'checks' may only be"),
        ({"do": [{"fill": {"label": "Password", "value": "secret"}}]}, "{password}"),
        ({"extra": 1}, "unknown key 'extra'"),
    ],
)
def test_validate_finds(changes, message):
    problems = sc.validate(scene_data(step(**changes)))
    assert any(message in p for p in problems), problems


def test_validate_accepts_a_complete_step():
    assert sc.validate(scene_data(step(allow={"h1": "accepted by the User"}, checks=["page"]))) == []
    assert sc.validate(scene_data(step(do=[{"fill": {"label": "Password", "value": "{password}"}}]))) == []


def test_validate_finds_duplicate_receipts():
    problems = sc.validate(scene_data(step(), step(step=2)))
    assert any("used twice" in p for p in problems)


def test_a_draft_step_may_lack_an_outcome_expectation():
    assert sc.validate(scene_data(step(expect=[{"no_errors": True}], todo=["add one"]))) == []


def test_substitute_reads_the_password_from_the_users_file(tmp_path):
    folder = tmp_path / "liferay" / "users" / "staff"
    folder.mkdir(parents=True)
    (folder / "users.json").write_text(
        json.dumps({"password": "pw-1", "users": [{"email": "anna@acme.com"}]}), encoding="utf-8"
    )
    actions = [{"fill": {"label": "Password", "value": "{password}"}}, {"fill": {"label": "E", "value": "{email}"}}]
    assert sc.substitute(actions, "anna@acme.com", tmp_path) == [
        {"fill": {"label": "Password", "value": "pw-1"}},
        {"fill": {"label": "E", "value": "anna@acme.com"}},
    ]


def test_report_lists_failures_wait_times_and_deviations():
    results = [
        {
            "scene": 1,
            "title": "A",
            "step": 1,
            "as": "guest",
            "status": "passed",
            "seconds": 7.2,
            "problems": [],
            "screenshot": "tests/receipts/r/step_01.png",
            "allowed": {"h1": "accepted"},
        },
        {
            "scene": 1,
            "title": "A",
            "step": 2,
            "as": "guest",
            "status": "failed",
            "seconds": 1.0,
            "problems": ['text "X" not visible'],
            "screenshot": "tests/receipts/r/step_02.png",
            "allowed": {},
        },
        {
            "scene": 1,
            "title": "A",
            "step": 3,
            "as": "guest",
            "status": "skipped",
            "seconds": 0,
            "problems": ["step 2 failed"],
            "screenshot": None,
            "allowed": {},
        },
    ]
    text = sc.report(results, "tests/receipts/r", "2026-12-14 10:00:00", "https://acme.demo")
    assert "FAILED: 1 passed, 1 failed, 1 skipped" in text
    assert "(receipts/r/step_01.png)" in text
    assert '- text "X" not visible' in text
    assert "- Step 1: 7.2 s" in text
    assert "check `h1` skipped: accepted" in text


def test_outcome_texts():
    assert sc.outcome_texts('The message **Saved** shows next to *Anna* and "Order 7".') == ["Saved", "Anna", "Order 7"]


@pytest.mark.parametrize(
    ("act", "action"),
    [
        (
            "Drag **Paragraph** from the Components panel below the heading **Spring Campaign**.",
            {"add_fragment": {"name": "Paragraph", "below": "Spring Campaign"}},
        ),
        ("Drag **Banner** above **Our offers**.", {"add_fragment": {"name": "Banner", "above": "Our offers"}}),
        ("Drag **Heading** into the **Container**.", {"add_fragment": {"name": "Heading", "into": "Container"}}),
        (
            "Select the text, choose the item **Winter Offer** and the field **Teaser**.",
            {"map": {"editable": sc.EDITABLE_PLACEHOLDER, "item": "Winter Offer", "field": "Teaser"}},
        ),
    ],
)
def test_draft_actions_for_the_page_editor(act, action):
    # #281
    actions, guessed = sc.draft_actions({"act": act, "ins": []}, "admin")
    assert actions == [action]
    assert any(next(iter(action)) in g for g in guessed)
