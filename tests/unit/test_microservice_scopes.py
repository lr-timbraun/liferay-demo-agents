"""Unit tests for the scope grant check by family (#298): object, REST, JSON web services and unknown families."""

import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "lib"))
from lda import microservices as ms  # noqa: E402

ALL = {"DELETE", "GET", "PATCH", "POST", "PUT"}
JSONWS_READ = {"everything.read", "everything.read.documents.download", "everything.read.userprofile"}


@pytest.mark.parametrize(
    "alias, family",
    [
        ("c_claim.everything", "object"),
        ("Liferay.Headless.Admin.Workflow.everything", "rest"),
        ("Liferay.Object.Admin.REST.everything.read", "rest"),
        ("liferay-json-web-services.everything.write", "json-ws"),
        ("analytics.read", None),
        ("Liferay.Headless.Delivery.read.some.thing", None),
    ],
)
def test_scope_family(alias, family):
    assert ms.scope_family(alias) == family


@pytest.mark.parametrize(
    "alias, granted",
    [
        ("c_claim.everything", ALL),
        ("c_claim.everything.read", {"GET"}),
        ("c_claim.everything.write", {"DELETE", "PATCH", "POST", "PUT"}),
        ("Liferay.Headless.Admin.Workflow.everything", ALL),
        # A REST application grants only the methods it has
        ("Liferay.Segments.Asah.REST.everything", {"DELETE", "GET", "POST"}),
        ("Liferay.Headless.Admin.User.everything.read", {"GET"}),
        ("Liferay.Headless.Admin.User.everything.write", {"POST"}),
        # Seen on 2026.Q4.3: what Liferay grants for the JSON web services aliases
        ("liferay-json-web-services.everything.read", JSONWS_READ),
        ("liferay-json-web-services.everything.write", {"everything.write"}),
        ("liferay-json-web-services.everything", JSONWS_READ | {"everything", "everything.write"}),
    ],
)
def test_complete_grants_pass(alias, granted):
    assert ms.compare_grants(alias, granted) == (None, None)


@pytest.mark.parametrize(
    "alias, granted, missing",
    [
        ("c_claim.everything", {"GET"}, "DELETE, PATCH, POST, PUT"),
        ("c_claim.everything.write", {"POST"}, "DELETE, PATCH, PUT"),
        ("Liferay.Headless.Admin.Workflow.everything", {"GET"}, "any write method"),
        ("Liferay.Headless.Admin.Workflow.everything", {"POST"}, "GET"),
        ("Liferay.Headless.Admin.User.everything.read", {"POST"}, "GET"),
        ("Liferay.Headless.Admin.User.everything.write", {"GET"}, "any write method"),
        ("liferay-json-web-services.everything.read", {"everything.read.userprofile"}, "everything.read"),
        ("liferay-json-web-services.everything", {"everything", "everything.read"}, "everything.write"),
    ],
)
def test_missing_grants_are_reported(alias, granted, missing):
    problem, notice = ms.compare_grants(alias, granted)
    assert problem.startswith(f"scope {alias} lacks {missing} (granted:")
    assert notice is None


def test_no_grants_is_a_problem_in_every_family():
    for alias in ("c_claim.everything", "Liferay.Headless.Delivery.everything", "analytics.read"):
        assert ms.compare_grants(alias, set()) == (f"scope {alias} has no grants", None)


def test_unknown_family_passes_with_one_grant_and_a_notice():
    problem, notice = ms.compare_grants("analytics.read", {"analytics.read"})
    assert problem is None
    assert "doesn't know" in notice and "analytics.read" in notice


def test_race_explains_only_object_and_rest_scopes():
    assert ms.race_explained(["'a': scope c_claim.everything lacks PATCH (granted: GET)"])
    assert ms.race_explained(["OAuth application 'a' is not registered in Liferay"])
    assert not ms.race_explained(
        ["'a': scope liferay-json-web-services.everything.read lacks everything.read (granted: x)"]
    )


def test_scope_report_marks_json_ws_problems_as_not_repairable(tmp_path, monkeypatch):
    (tmp_path / "client-extension.yaml").write_text(
        "x-oaua:\n    scopes:\n        -   c_claim.everything\n        -   liferay-json-web-services.everything.read\n"
        "        -   analytics.read\n    type: oAuthApplicationUserAgent\n",
        encoding="utf-8",
    )
    grants = {"c_claim.everything": ALL, "liferay-json-web-services.everything.read": {"x"}, "analytics.read": {"y"}}
    monkeypatch.setattr(ms, "stored_grants", lambda meta, erc: grants)
    report = ms.scope_report({}, tmp_path)
    assert report["problems"] == [
        "'x-oaua': scope liferay-json-web-services.everything.read lacks everything.read (granted: x)"
    ]
    assert report["repairable"] is False
    assert len(report["notices"]) == 1 and "analytics.read" in report["notices"][0]


def test_scope_report_of_complete_json_ws_scopes(tmp_path, monkeypatch):
    (tmp_path / "client-extension.yaml").write_text(
        "x-oaua:\n    scopes:\n        -   liferay-json-web-services.everything.read\n"
        "        -   liferay-json-web-services.everything.write\n    type: oAuthApplicationUserAgent\n",
        encoding="utf-8",
    )
    grants = {
        "liferay-json-web-services.everything.read": JSONWS_READ,
        "liferay-json-web-services.everything.write": {"everything.write"},
    }
    monkeypatch.setattr(ms, "stored_grants", lambda meta, erc: grants)
    assert ms.scope_report({}, tmp_path) == {"problems": [], "notices": [], "repairable": True}
