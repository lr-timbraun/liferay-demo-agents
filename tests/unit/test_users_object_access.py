"""Unit tests for the object checks deploy_users.py runs as each demo user (#4)."""

import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "deploy_users", ROOT / "skills/user-permission-management/scripts/deploy_users.py"
)
users = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(users)

TICKET = "com.liferay.object.model.ObjectDefinition#AB12"
DEFINITIONS = {
    "items": [
        {
            "className": TICKET,
            "name": "Ticket",
            "scope": "company",
            "restContextPath": "/o/c/tickets",
            "objectFields": [{"name": "receipt", "businessType": "Attachment"}],
        }
    ]
}
ENTRY = {"id": 7, "receipt": {"id": 3, "name": "a.pdf", "link": {"href": "/documents/a.pdf"}}}


class FakeLiferay:
    """Answers GETs from a table; as_user returns a client with the user's own table."""

    def __init__(self, answers, user_answers=None):
        self.answers = answers
        self.user_answers = user_answers or {}

    def get(self, path):
        return self.answers.get(path, (404, {}))

    def as_user(self, email, password):
        return FakeLiferay(self.user_answers.get(email, {}))


def role(actions, scope=1):
    return (200, {"rolePermissions": [{"resourceName": TICKET, "scope": scope, "actionIds": actions}]})


def admin(role_answer, rows=(200, {"totalCount": 1, "items": [ENTRY]})):
    return {
        f"{users.OBJECT_ADMIN}?pageSize=500": (200, DEFINITIONS),
        f"{users.USER_API}/roles/by-external-reference-code/AGENT": role_answer,
        "/o/c/tickets?pageSize=20": rows,
    }


DATA = {"password": "x", "memberships": [{"type": "regular", "user": "a@example.com", "roles": ["AGENT"]}]}


def check(admin_answers, user_rows):
    liferay = FakeLiferay(admin_answers, {"a@example.com": {"/o/c/tickets?pageSize=20": user_rows}})
    return users.object_access_problems(liferay, DATA)


def test_user_who_reads_the_entries_passes():
    assert check(admin(role(["VIEW", "DOWNLOAD_FILE"])), (200, {"totalCount": 1, "items": [ENTRY]})) == []


def test_user_who_reads_none_of_the_entries_fails():
    problems = check(admin(role(["VIEW"])), (200, {"totalCount": 0, "items": []}))
    assert problems == ["user 'a@example.com' may view Ticket entries through its roles but reads 0 of 1"]


def test_forbidden_listing_fails():
    problems = check(admin(role(["VIEW"])), (403, {}))
    assert problems == ["user 'a@example.com' may view Ticket entries through its roles but reads HTTP 403"]


def test_missing_download_link_fails_only_with_download_file():
    unlinked = {"id": 7, "receipt": {"id": 3, "name": "a.pdf", "link": {"href": ""}}}
    rows = (200, {"totalCount": 1, "items": [unlinked]})
    assert check(admin(role(["VIEW"])), rows) == []
    problems = check(admin(role(["VIEW", "DOWNLOAD_FILE"])), rows)
    assert problems == ["user 'a@example.com' may download Ticket attachments but gets no download link (entry 7)"]


def test_roles_without_company_view_are_not_checked():
    assert check(admin(role(["UPDATE"])), (403, {})) == []
    assert check(admin(role(["VIEW"], scope=2)), (403, {})) == []


def test_no_regular_memberships_reads_nothing():
    liferay = FakeLiferay({})
    data = {"password": "x", "memberships": [{"type": "site", "user": "a@example.com", "site": "S"}]}
    assert users.object_access_problems(liferay, data) == []
