"""Unit tests for lib/lda/personas.py and lib/lda/roles.py (#4)."""

import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))
from lda import personas, roles  # noqa: E402


@pytest.mark.parametrize(
    ("value", "ok"),
    [
        (None, True),
        ([{"user": "anna@acme.com", "sees": True}, {"user": "guest", "sees": False}], True),
        ([], False),
        ({"user": "guest", "sees": True}, False),
        ([{"user": "anna", "sees": True}], False),
        ([{"user": "guest", "sees": "yes"}], False),
        ([{"user": "guest"}], False),
        ([{"user": "guest", "sees": True, "extra": 1}], False),
    ],
)
def test_validate(value, ok):
    assert (personas.validate(value) == []) is ok


def test_password_comes_from_the_users_file_that_lists_the_user(tmp_path):
    for slug, email, password in (("staff", "anna@acme.com", "pw-staff"), ("customers", "max@client.com", "pw-c")):
        folder = tmp_path / "liferay" / "users" / slug
        folder.mkdir(parents=True)
        (folder / "users.json").write_text(
            json.dumps({"password": password, "users": [{"email": email}]}), encoding="utf-8"
        )
    assert personas.password("ANNA@acme.com", tmp_path) == "pw-staff"
    assert personas.password("max@client.com", tmp_path) == "pw-c"
    with pytest.raises(personas.PersonaError, match="no users file"):
        personas.password("nobody@acme.com", tmp_path)


class FakeClient:
    def __init__(self, user, answers):
        self.user, self.answers = user, answers

    def as_user(self, email, password):
        return FakeClient(email, self.answers)

    def as_guest(self):
        return FakeClient("guest", self.answers)

    def get(self, path):
        return self.answers[self.user]


def test_run_reports_each_mismatch(tmp_path):
    folder = tmp_path / "liferay" / "users" / "staff"
    folder.mkdir(parents=True)
    (folder / "users.json").write_text(
        json.dumps({"password": "pw", "users": [{"email": "anna@acme.com"}]}), encoding="utf-8"
    )
    answers = {"anna@acme.com": (200, {"totalCount": 0}), "guest": (200, {"totalCount": 3})}
    check_as = [{"user": "anna@acme.com", "sees": True}, {"user": "guest", "sees": False}]
    problems = personas.run(FakeClient("admin", answers), check_as, personas.rows("/o/c/tickets"), "the rows", tmp_path)
    assert problems == [
        "anna@acme.com does not see the rows (0 item(s) from /o/c/tickets)",
        "a guest sees the rows (3 item(s) from /o/c/tickets)",
    ]
    answers.update({"anna@acme.com": (200, {"totalCount": 2}), "guest": (403, {})})
    assert personas.run(FakeClient("admin", answers), check_as, personas.rows("/o/c/tickets"), "x", tmp_path) == []


def test_run_names_an_unknown_persona(tmp_path):
    problems = personas.run(
        FakeClient("admin", {}), [{"user": "x@y.com", "sees": True}], personas.rows("/o"), "x", tmp_path
    )
    assert problems and problems[0].startswith("cannot check as x@y.com")


def test_report():
    assert (
        personas.report([{"user": "a@b.c", "sees": True}, {"user": "guest", "sees": False}])
        == "checked as a@b.c, guest"
    )
    assert personas.report(None) == ""


GUEST_ROLE = {
    "externalReferenceCode": "L_GUEST",
    "name": "Guest",
    "roleType": "regular",
    "rolePermissions": [
        {
            "resourceName": "com.liferay.object.model.ObjectDefinition#A1",
            "actionIds": ["VIEW"],
            "scope": 1,
            "primaryKey": "77",
        },
        {
            "resourceName": "com.liferay.object.model.ObjectDefinition#B2",
            "actionIds": ["VIEW"],
            "scope": 4,
            "primaryKey": "9",
        },
    ],
}


def test_roles_holds_only_company_scope():
    assert roles.holds(GUEST_ROLE, "com.liferay.object.model.ObjectDefinition#A1", "VIEW")
    assert not roles.holds(GUEST_ROLE, "com.liferay.object.model.ObjectDefinition#B2", "VIEW")
    assert roles.company_id(GUEST_ROLE) == "77"


class FakeLiferay:
    def __init__(self):
        self.sent = []

    def get(self, path):
        if "?" in path:
            return 200, {"items": [{"id": 5, "name": "Guest"}, {"id": 6, "name": "Guest Plus"}]}
        return 200, GUEST_ROLE

    def request(self, method, path, body):
        self.sent.append((method, path, body))
        return 200, {}


def test_grant_sends_only_missing_actions_and_keeps_the_role():
    liferay = FakeLiferay()
    assert roles.grant(liferay, "Guest", "com.liferay.object.model.ObjectDefinition#A1", ["VIEW"]) == []
    assert liferay.sent == []
    added = roles.grant(liferay, "Guest", "com.liferay.object.model.ObjectDefinition#C3", ["VIEW"])
    assert added == ["VIEW"]
    method, path, body = liferay.sent[0]
    assert (method, path) == ("PUT", "/o/headless-admin-user/v1.0/roles/by-external-reference-code/L_GUEST")
    assert body["name"] == "Guest" and body["roleType"] == "regular"
    assert body["rolePermissions"] == [
        {
            "resourceName": "com.liferay.object.model.ObjectDefinition#C3",
            "actionIds": ["VIEW"],
            "scope": 1,
            "primaryKey": "77",
        }
    ]


class PathClient(FakeClient):
    """Answers per user and records the paths it was asked for."""

    paths = []

    def as_user(self, email, password):
        return PathClient(email, self.answers)

    def get(self, path):
        PathClient.paths.append(path)
        return self.answers[self.user]


def _users(tmp_path, *emails):
    folder = tmp_path / "liferay" / "users" / "staff"
    folder.mkdir(parents=True)
    (folder / "users.json").write_text(
        json.dumps({"password": "pw", "users": [{"email": e} for e in emails]}), encoding="utf-8"
    )


@pytest.mark.parametrize(
    ("status", "sees", "problem"),
    [
        (200, True, None),
        (403, False, None),
        (404, False, None),
        (200, False, "anna@acme.com sees the page"),
        (404, True, "anna@acme.com does not see the page"),
    ],
)
def test_page_probe_reads_without_the_page_definition(tmp_path, status, sees, problem):
    _users(tmp_path, "anna@acme.com")
    PathClient.paths = []
    probe = personas.page("/o/headless-delivery/v1.0/sites/1/site-pages/members", "/web/acme/members")
    problems = personas.run(
        PathClient("admin", {"anna@acme.com": (status, {})}),
        [{"user": "anna@acme.com", "sees": sees}],
        probe,
        "the page",
        tmp_path,
    )
    assert PathClient.paths == ["/o/headless-delivery/v1.0/sites/1/site-pages/members?restrictFields=pageDefinition"]
    assert problems[0].startswith(problem) if problem else problems == []


@pytest.mark.parametrize("sees", [True, False])
def test_a_server_error_is_never_a_permission_result(tmp_path, sees):
    _users(tmp_path, "anna@acme.com")
    answers = {"anna@acme.com": (500, {"status": "INTERNAL_SERVER_ERROR", "title": "Internal Server Error"})}
    probe = personas.page("/o/headless-delivery/v1.0/sites/1/site-pages/members", "/web/acme/members")
    problems = personas.run(
        PathClient("admin", answers), [{"user": "anna@acme.com", "sees": sees}], probe, "x", tmp_path
    )
    assert problems == [
        "cannot check as anna@acme.com: Liferay answered HTTP 500 for "
        "/o/headless-delivery/v1.0/sites/1/site-pages/members: Internal Server Error; "
        "this is a Liferay error, not a permission problem"
    ]


def test_rows_probe_reports_a_server_error(tmp_path):
    _users(tmp_path, "anna@acme.com")
    answers = {"anna@acme.com": (502, {"detail": "proxy down"})}
    problems = personas.run(
        PathClient("admin", answers),
        [{"user": "anna@acme.com", "sees": False}],
        personas.rows("/o/c/x"),
        "rows",
        tmp_path,
    )
    assert problems and "HTTP 502 for /o/c/x: proxy down" in problems[0]
