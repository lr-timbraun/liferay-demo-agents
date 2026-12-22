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


# Picklists (#285): a user who may view or add an object's entries must also read the object's picklists.
PRIORITY_ENTRIES = f"{users.LIST_TYPES}/by-external-reference-code/PRIORITY/list-type-entries"
REQUEST = "com.liferay.object.model.ObjectDefinition#CD34"
PICKLIST_DEFINITIONS = {
    "items": [
        {
            "id": 34,
            "className": REQUEST,
            "name": "Request",
            "scope": "company",
            "restContextPath": "/o/c/requests",
            "objectFields": [
                {"name": "subject", "businessType": "Text"},
                {
                    "name": "priority",
                    "businessType": "Picklist",
                    "listTypeDefinitionExternalReferenceCode": "PRIORITY",
                },
            ],
        }
    ]
}


def picklist_check(permissions, user_answers):
    admin_answers = {
        f"{users.OBJECT_ADMIN}?pageSize=500": (200, PICKLIST_DEFINITIONS),
        f"{users.USER_API}/roles/by-external-reference-code/AGENT": (200, {"rolePermissions": permissions}),
        "/o/c/requests?pageSize=20": (200, {"totalCount": 1, "items": [{"id": 1}]}),
    }
    user_answers = {"/o/c/requests?pageSize=20": (200, {"totalCount": 1, "items": [{"id": 1}]}), **user_answers}
    liferay = FakeLiferay(admin_answers, {"a@example.com": user_answers})
    return users.object_access_problems(liferay, DATA)


VIEW_ROW = {"resourceName": REQUEST, "scope": 1, "actionIds": ["VIEW"]}
ADD_ROW = {"resourceName": "com.liferay.object#34", "scope": 1, "actionIds": ["ADD_OBJECT_ENTRY"]}
PICKLIST_PROBLEM = (
    "user 'a@example.com' may use Request entries but cannot read its picklist 'PRIORITY' (HTTP 404): a regular "
    "role of the user needs VIEW on com.liferay.list.type.model.ListTypeDefinition at company scope"
)


def test_user_who_reads_entries_but_not_the_picklists_fails():
    assert picklist_check([VIEW_ROW], {}) == [PICKLIST_PROBLEM]


def test_user_who_may_only_add_entries_must_read_the_picklists():
    assert picklist_check([ADD_ROW], {}) == [PICKLIST_PROBLEM]


def test_user_who_reads_the_picklists_passes():
    assert picklist_check([VIEW_ROW, ADD_ROW], {PRIORITY_ENTRIES: (200, {"items": []})}) == []


# CMS content structures (#318): scope depot, no unscoped list (409 for everyone); read per Space instead.
ARTICLE = "com.liferay.object.model.ObjectDefinition#EF56"
DEPOT_DEFINITIONS = {
    "items": [{"className": ARTICLE, "name": "Article", "scope": "depot", "restContextPath": "/o/c/articles"}]
}
CONFLICT = (409, {"title": "Conflict with getObjectEntriesPage"})
IN_NEWS = "/o/c/articles/scopes/NEWS?pageSize=20"
IN_EMPTY = "/o/c/articles/scopes/EMPTY?pageSize=20"
ONE = (200, {"totalCount": 1, "items": [{"id": 1}]})


def depot_check(
    user_rows,
    news=ONE,
    spaces=(200, {"items": [{"externalReferenceCode": "NEWS"}, {"externalReferenceCode": "EMPTY"}]}),
):
    admin_answers = {
        f"{users.OBJECT_ADMIN}?pageSize=500": (200, DEPOT_DEFINITIONS),
        f"{users.USER_API}/roles/by-external-reference-code/AGENT": (
            200,
            {"rolePermissions": [{"resourceName": ARTICLE, "scope": 1, "actionIds": ["VIEW"]}]},
        ),
        f"{users.SPACES}?pageSize=500": spaces,
        "/o/c/articles?pageSize=20": CONFLICT,
        IN_NEWS: news,
        IN_EMPTY: (200, {"totalCount": 0, "items": []}),
    }
    user_answers = {"/o/c/articles?pageSize=20": CONFLICT, IN_NEWS: user_rows, IN_EMPTY: (200, {"totalCount": 0})}
    liferay = FakeLiferay(admin_answers, {"a@example.com": user_answers})
    return users.object_access_problems(liferay, DATA)


def test_content_structure_is_read_per_space_not_unscoped():
    assert depot_check(ONE) == []


def test_user_who_reads_none_of_a_spaces_items_fails():
    problems = depot_check((200, {"totalCount": 0, "items": []}))
    assert problems == [
        "user 'a@example.com' may view Article entries in Space 'NEWS' through its roles but reads 0 of 1"
    ]


def test_user_forbidden_in_a_space_fails():
    problems = depot_check((403, {}))
    assert problems == [
        "user 'a@example.com' may view Article entries in Space 'NEWS' through its roles but reads HTTP 403"
    ]


def test_admin_read_failure_is_a_note_not_a_problem(capsys):
    assert depot_check((409, {}), news=CONFLICT) == []
    assert "could not be checked" in capsys.readouterr().out


def test_spaces_that_cannot_be_listed_skip_the_check(capsys):
    assert depot_check((403, {}), spaces=(403, {})) == []
    assert "Spaces cannot be listed" in capsys.readouterr().out


def test_company_object_whose_admin_read_fails_is_a_note(capsys):
    assert check(admin(role(["VIEW"]), rows=(500, {})), (403, {})) == []
    assert "could not be checked" in capsys.readouterr().out
