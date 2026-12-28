"""Unit tests for .github/scripts/release_check_issue.py (#623): which milestone and Roadmap fields a release check's
issue gets. Pure functions only: no gh, no GitHub."""

import importlib.util
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location(
    "release_check_issue", ROOT / ".github" / "scripts" / "release_check_issue.py"
)
rci = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rci)

PATCH = {"number": 24, "title": "v1.0.2: Release and test fixes"}
NEXT_PATCH = {"number": 25, "title": "v1.0.3: Upgrade verification"}
MINOR = {"number": 21, "title": "v1.1: Site copy"}
MILESTONES = [
    {"number": 9, "title": "Liferay Data Platform"},
    {"number": 10, "title": "v1.3: AI Hub"},
    MINOR,
    {"number": 23, "title": "Backlog"},
    NEXT_PATCH,
    PATCH,
    {"number": 26, "title": "Upstream: waiting for a fix"},
]


def test_milestone_version_reads_release_titles_only():
    assert rci.milestone_version("v1.0.2: Release and test fixes") == ("v1.0.2", (1, 0, 2))
    assert rci.milestone_version("v1.1: Site copy") == ("v1.1", (1, 1, 0))
    for other in ("Backlog", "Upstream: waiting for a fix", "Site templates", "v1.x later", "", None):
        assert rci.milestone_version(other) is None


def test_the_next_release_is_the_earliest_open_release_milestone():
    assert rci.next_milestone(MILESTONES) == PATCH  # not v1.1, which develop's manifests lead to
    assert rci.next_milestone([m for m in MILESTONES if m not in (PATCH, NEXT_PATCH)]) == MINOR
    assert rci.next_milestone([{"number": 23, "title": "Backlog"}]) is None


@pytest.mark.parametrize(
    "current, moves",
    [
        (None, True),
        ({"number": 23, "title": "Backlog"}, True),
        ({"number": 8, "title": "v1.0.1: Release fixes"}, True),  # an earlier release's
        (PATCH, False),
        (NEXT_PATCH, False),  # a later release's, set by hand
        (MINOR, False),
    ],
)
def test_an_open_issue_moves_from_no_or_an_earlier_milestone_only(current, moves):
    assert rci.should_move(current, PATCH) is moves


OPTIONS = [{"id": f"id-{name}", "name": name} for name in ("v1.0.1", "v1.0.2", "v1.1", "v1.x")]


def test_the_target_version_is_named_like_the_milestone():
    assert rci.target_option(PATCH["title"], OPTIONS)["name"] == "v1.0.2"
    assert rci.target_option(MINOR["title"], OPTIONS)["name"] == "v1.1"
    assert rci.target_option("v1.1.0: Site copy", OPTIONS)["name"] == "v1.1"
    assert rci.target_option(NEXT_PATCH["title"], OPTIONS) is None


FIELDS = [
    {"id": "f-status", "name": "Status", "options": [{"id": "s-todo", "name": "Todo"}]},
    {"id": "f-prio", "name": "Priority", "options": [{"id": "p1", "name": "P1"}, {"id": "p2", "name": "P2"}]},
    {"id": "f-area", "name": "Area", "options": [{"id": "a-ci", "name": "Repository / CI"}]},
    {"id": "f-target", "name": "Target version", "options": OPTIONS},
    {},  # a field that isn't single select
]


def test_roadmap_values_for_a_new_and_an_open_issue():
    new = {f["name"]: o["name"] for f, o in rci.roadmap_values(PATCH["title"], FIELDS, created=True)}
    assert new == {"Status": "Todo", "Priority": "P1", "Area": "Repository / CI", "Target version": "v1.0.2"}
    open_issue = {f["name"] for f, _ in rci.roadmap_values(PATCH["title"], FIELDS, created=False)}
    assert "Status" not in open_issue  # an open issue keeps its Status (In Progress, Blocked)


def test_roadmap_values_refuse_a_missing_option():
    with pytest.raises(RuntimeError, match="Target version"):
        rci.roadmap_values(NEXT_PATCH["title"], FIELDS, created=False)
    renamed = [f if f.get("name") != "Area" else {**f, "options": []} for f in FIELDS]
    with pytest.raises(RuntimeError, match="Area"):
        rci.roadmap_values(PATCH["title"], renamed, created=False)
