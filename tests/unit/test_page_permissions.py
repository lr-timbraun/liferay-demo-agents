"""Unit tests for page permissions in page_assembly_api.py (#305): grants a page's permissions cannot change."""

import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "page_assembly_api", ROOT / "skills/page-creation/scripts/page_assembly_api.py"
)
api = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(api)

LAYOUT = "com.liferay.portal.kernel.model.Layout"
SITE = 56499


def row(scope, actions, primary_key="0", resource=LAYOUT):
    return {"resourceName": resource, "scope": scope, "primaryKey": primary_key, "actionIds": actions}


def test_inherited_actions_count_company_own_and_this_sites_scope_only():
    role = {
        "rolePermissions": [
            row(3, ["VIEW", "UPDATE"]),
            row(1, ["DELETE"], "20097"),
            row(2, ["CUSTOMIZE"], str(SITE)),
            row(2, ["PERMISSIONS"], "99999"),  # another site
            row(4, ["ADD_DISCUSSION"], "275"),  # a grant on one page
            row(3, ["VIEW_SITE_ADMINISTRATION_MENU"], resource="com.liferay.portal.kernel.model.Group"),
        ]
    }
    assert api.inherited_actions(role, SITE) == {
        "VIEW": "own",
        "UPDATE": "own",
        "DELETE": "company",
        "CUSTOMIZE": "site",
    }


def test_listed_actions_leave_out_rows_without_actions():
    stored = {"items": [{"roleName": "Guest", "actionIds": []}, {"roleName": "Owner", "actionIds": ["VIEW"]}]}
    assert api.listed_actions(stored) == {"Owner": {"VIEW"}}


def test_unlisted_roles_keep_only_their_grants_on_the_page():
    # The list shows a site role's own-scope VIEW on every page; sending it back made it a grant on this page
    current = {
        "Owner": {"VIEW", "UPDATE"},
        "Guest": {"VIEW"},
        "Site Member": {"VIEW"},
        "Page Viewer": {"VIEW"},
        "Design Library Owner": {"UPDATE"},
        "Mixed": {"VIEW", "UPDATE"},
    }
    held = {"Page Viewer": {"VIEW": "own"}, "Design Library Owner": {"UPDATE": "company"}, "Mixed": {"VIEW": "own"}}
    wanted = {"Guest": [], "Site Member": [], "Insider": ["VIEW"]}
    body = api.permissions_to_send(current, wanted, held)
    assert body == [
        {"roleName": "Owner", "actionIds": ["UPDATE", "VIEW"]},
        {"roleName": "Mixed", "actionIds": ["UPDATE"]},
        {"roleName": "Insider", "actionIds": ["VIEW"]},
    ]


def test_listed_role_gets_its_actions_even_when_it_holds_them_already():
    body = api.permissions_to_send({"Editor": {"VIEW"}}, {"Editor": ["VIEW"]}, {"Editor": {"VIEW": "own"}})
    assert body == [{"roleName": "Editor", "actionIds": ["VIEW"]}]


def test_read_back_names_the_role_file_for_actions_the_page_cannot_remove():
    current = {"Editor": {"VIEW", "UPDATE"}}
    problems = api.permission_problems(current, {"Editor": []}, {"Editor": {"VIEW": "own", "UPDATE": "own"}})
    assert len(problems) == 1
    assert "keeps ['UPDATE', 'VIEW']" in problems[0]
    assert "own scope" in problems[0]
    assert "role's file" in problems[0]


def test_read_back_accepts_matching_roles_and_reports_plain_mismatches():
    current = {"Guest": set(), "Insider": {"VIEW"}, "Other": {"UPDATE"}}
    wanted = {"Guest": [], "Insider": ["VIEW"], "Other": ["VIEW"]}
    assert api.permission_problems(current, wanted, {}) == ["role 'Other' has actions ['UPDATE'], expected ['VIEW']"]


class FakeRoles:
    """Answers the roles list in pages of one role each."""

    def __init__(self, items):
        self.items, self.calls = items, []

    def request(self, method, path):
        self.calls.append(path)
        page = int(path.rsplit("page=", 1)[1])
        return 200, {"items": self.items[page - 1 : page], "lastPage": len(self.items)}


def test_roles_page_actions_reads_the_role_list_once_and_stops_when_all_are_found():
    liferay = FakeRoles(
        [
            {"name": "Editor", "rolePermissions": [row(3, ["VIEW"])]},
            {"name": "Guest", "rolePermissions": []},
            {"name": "Unused", "rolePermissions": []},
        ]
    )
    held = api.roles_page_actions(liferay, ["Editor", "Guest", "Missing"], SITE)
    assert held == {"Editor": {"VIEW": "own"}, "Guest": {}, "Missing": {}}
    assert len(liferay.calls) == 3
    liferay.calls.clear()
    assert api.roles_page_actions(liferay, ["Editor"], SITE) == {"Editor": {"VIEW": "own"}}
    assert len(liferay.calls) == 1
