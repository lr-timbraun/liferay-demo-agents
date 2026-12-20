"""send_and_verify() of the page script: the first master page of a fresh instance keeps its draft specification in
Draft until the page is sent again (#529)."""

import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "page_assembly_api", ROOT / "skills" / "page-creation" / "scripts" / "page_assembly_api.py"
)
api = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(api)

DRAFT = "specification 'acme-master-draft' has status Draft, expected Approved"


def run(checks):
    """send_and_verify with a check() that answers `checks` in order; returns (problems, sends, sleeps)."""
    answers = iter(checks)
    sends, sleeps = [], []
    data, problems = api.send_and_verify(
        lambda: sends.append(1) or {"uuid": f"u{len(sends)}"}, lambda: next(answers), sleep=sleeps.append
    )
    return data, problems, len(sends), sleeps


def test_a_page_that_matches_is_sent_once():
    data, problems, sends, sleeps = run([[]])
    assert (problems, sends, sleeps, data) == ([], 1, [], {"uuid": "u1"})


def test_a_draft_still_in_draft_for_a_moment_is_read_again():
    _, problems, sends, sleeps = run([[DRAFT], []])
    assert (problems, sends, sleeps) == ([], 1, [5])


def test_a_draft_left_in_draft_is_sent_again(capsys):
    data, problems, sends, _ = run([[DRAFT], [DRAFT], []])
    assert (problems, sends, data) == ([], 2, {"uuid": "u2"})
    assert "sending it again" in capsys.readouterr().out


def test_a_draft_still_in_draft_after_the_second_send_is_reported():
    _, problems, sends, _ = run([[DRAFT], [DRAFT], [DRAFT]])
    assert (problems, sends) == ([DRAFT], 2)


def test_other_mismatches_are_not_sent_again():
    other = "specification 'acme-master' has 4 elements, expected 5"
    _, problems, sends, _ = run([[other], [other]])
    assert (problems, sends) == ([other], 1)
