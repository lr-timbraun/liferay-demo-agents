"""Unit tests for guest visibility as a Space rule (lib/lda/guest.py) and its use in deploy_content.py (#292).

guestView true ensures Guest's permission on a structure's items with the Space's group scope, false removes it
unless the Space is public (its CMS default permissions give Guest VIEW), absent leaves it. Guest grants on the
file's own items are removed; other roles' item permissions are sent back unchanged.
"""

import copy
import importlib.util
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))

from lda import guest  # noqa: E402

SPEC = importlib.util.spec_from_file_location(
    "deploy_content_guest", ROOT / "skills/liferay-content/scripts/deploy_content.py"
)
deploy_content = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(deploy_content)

ROLE = "/o/headless-admin-user/v1.0/roles/by-external-reference-code/L_GUEST"
ADMINS = [
    {
        "roleName": "Owner",
        "roleExternalReferenceCode": "L_OWNER",
        "actionIds": ["DELETE", "PERMISSIONS", "UPDATE", "VIEW"],
    },
    {"roleName": "User", "roleExternalReferenceCode": "L_USER", "actionIds": ["VIEW"]},
]


class FakeLiferay:
    """The Guest role, Space default permissions and item permission lists, as Liferay 2026.Q4.3 answers them."""

    def __init__(self, rules=None, public_spaces=(), items=None):
        self.rules = {k: set(v) for k, v in (rules or {}).items()}  # (resource, group) -> actions
        self.public_spaces = set(public_spaces)
        self.items = items or {}  # item path -> permission list
        self.role_puts = []
        self.removed = []
        self.item_puts = []
        self.policies = []  # Service Access Policy entries
        self.policy_writes = []

    def rule(self, resource, group):
        return self.rules.get((resource, str(group)), set())

    def get(self, path):
        if path == ROLE:
            permissions = [
                {
                    "resourceName": "com.liferay.portal.kernel.model.Layout",
                    "scope": 1,
                    "primaryKey": "10",
                    "actionIds": ["VIEW"],
                }
            ]
            permissions += [
                {"resourceName": r, "scope": 2, "primaryKey": g, "actionIds": sorted(a)}
                for (r, g), a in self.rules.items()
            ]
            return 200, {
                "id": 5,
                "name": "Guest",
                "roleType": "regular",
                "externalReferenceCode": "L_GUEST",
                "rolePermissions": permissions,
            }
        if path.startswith(guest.DEFAULT_PERMISSIONS):
            erc = path.split("%27")[1] if "%27" in path else path.split("'")[1]
            contents = {"Owner": ["VIEW"]}
            if erc in self.public_spaces:
                contents["Guest"] = ["VIEW"]
            entry = {
                "className": guest.SPACE_CLASS,
                "classExternalReferenceCode": erc,
                "defaultPermissions": json.dumps({"L_CONTENTS": contents}),
            }
            return 200, {"items": [entry]}
        if path.endswith("/permissions"):
            items = self.items.setdefault(path[: -len("/permissions")], copy.deepcopy(ADMINS))
            return 200, {"items": copy.deepcopy(items), "totalCount": len(items)}
        return 404, {}

    def request(self, method, path, body=None):
        if path == ROLE and method == "PUT":
            self.role_puts.append(body)
            for p in body["rolePermissions"]:
                assert p["scope"] == 2
                self.rules.setdefault((p["resourceName"], p["primaryKey"]), set()).update(p["actionIds"])
            return 200, {}
        if path.endswith("/permissions") and method == "PUT":
            self.item_puts.append((path, body))
            self.items[path[: -len("/permissions")]] = body
            return 200, {}
        return 404, {}

    def jsonws(self, method, **params):
        if method == "sap.sapentry/get-company-sap-entries":
            return 200, self.policies
        if method in ("sap.sapentry/add-sap-entry", "sap.sapentry/update-sap-entry"):
            self.policy_writes.append((method, params))
            entry = {
                **params,
                "sapEntryId": 9,
                "enabled": params["enabled"] == "true",
                "defaultSAPEntry": params["defaultSAPEntry"] == "true",
            }
            self.policies = [p for p in self.policies if p["name"] != params["name"]] + [entry]
            return 200, entry
        assert method == "resourcepermission/remove-resource-permission"
        assert params["scope"] == 2 and params["roleId"] == 5 and params["companyId"] == "10"
        self.rules[(params["name"], params["primKey"])].discard(params["actionId"])
        self.removed.append((params["name"], params["primKey"], params["actionId"]))
        return 200, {}


# ---- lda.guest -------------------------------------------------------------------------------------------------


def test_plan_true_adds_only_what_is_missing():
    assert guest.plan(True, {"VIEW"}, {"VIEW", "DOWNLOAD_FILE"}, False) == (["DOWNLOAD_FILE"], [], False)
    assert guest.plan(True, {"VIEW"}, {"VIEW"}, False) == ([], [], False)


def test_plan_false_removes_unless_the_space_is_public():
    assert guest.plan(False, {"VIEW", "UPDATE"}, {"VIEW"}, False) == ([], ["VIEW"], False)
    assert guest.plan(False, {"VIEW"}, {"VIEW"}, True) == ([], [], True)


def test_plan_absent_changes_nothing():
    assert guest.plan(None, set(), {"VIEW"}, False) == ([], [], False)
    assert guest.plan(None, {"VIEW"}, {"VIEW"}, True) == ([], [], False)


def test_without_guest_keeps_every_other_role():
    items = {"items": ADMINS + [{"roleName": "Guest", "roleExternalReferenceCode": "L_GUEST", "actionIds": ["VIEW"]}]}
    assert guest.without_guest(items) == [{"roleName": p["roleName"], "actionIds": p["actionIds"]} for p in ADMINS]
    assert guest.without_guest({"items": ADMINS}) is None
    assert guest.without_guest({"items": ADMINS + [{"roleName": "Guest", "actionIds": []}]}) is None


def test_space_is_public_reads_guest_view_on_contents():
    assert guest.space_is_public(FakeLiferay(public_spaces={"S"}), "S") is True
    assert guest.space_is_public(FakeLiferay(), "S") is False


def test_rule_grant_sends_one_group_scoped_permission():
    liferay = FakeLiferay()
    added, removed, kept = guest.GuestRule(liferay).apply("R", 77, True, {"VIEW"}, False)
    assert (added, removed, kept) == (["VIEW"], [], False)
    assert liferay.role_puts[0]["rolePermissions"] == [
        {"resourceName": "R", "actionIds": ["VIEW"], "scope": 2, "primaryKey": "77"}
    ]
    assert liferay.role_puts[0]["name"] == "Guest" and liferay.role_puts[0]["roleType"] == "regular"


def test_rule_in_place_changes_nothing():
    liferay = FakeLiferay(rules={("R", "77"): {"VIEW"}})
    assert guest.GuestRule(liferay).apply("R", 77, True, {"VIEW"}, False) == ([], [], False)
    assert liferay.role_puts == [] and liferay.removed == []


# ---- deploy_content.py -----------------------------------------------------------------------------------------

CLASS = "com.liferay.object.model.ObjectDefinition#A1B2"


def content(kind="content", **extra):
    structure = {
        "erc": "ACME_NEWS",
        "name": "News",
        "urlSeparator": "news",
        "titleField": "title",
        "fields": [{"name": "title", "label": "Title", "type": "text"}],
    }
    if kind == "file":
        structure["kind"] = "file"
    return {"space": "ACME_SPACE", "structure": structure, "items": [], **extra}


def deployer(liferay, data):
    d = deploy_content.Deployer(liferay, data, ROOT)
    d.definition = {"className": CLASS}
    d.space_group = 77
    return d


def test_guest_view_true_grants_view_on_the_structure_in_the_space():
    liferay = FakeLiferay()
    deployer(liferay, content(guestView=True)).deploy_guest_rule()
    assert liferay.rule(CLASS, 77) == {"VIEW"}


def test_file_type_also_grants_the_download():
    liferay = FakeLiferay()
    deployer(liferay, content("file", guestView=True)).deploy_guest_rule()
    assert liferay.rule(CLASS, 77) == {"VIEW", "DOWNLOAD_FILE"}


def test_guest_view_absent_leaves_the_rule():
    liferay = FakeLiferay(rules={(CLASS, "77"): {"VIEW"}})
    d = deployer(liferay, content())
    d.deploy_guest_rule()
    assert liferay.rule(CLASS, 77) == {"VIEW"} and liferay.role_puts == [] and liferay.removed == []
    assert d.guest_view is None


def test_guest_view_false_removes_the_rule():
    liferay = FakeLiferay(rules={(CLASS, "77"): {"VIEW", "DOWNLOAD_FILE"}})
    d = deployer(liferay, content("file", guestView=False))
    d.deploy_guest_rule()
    assert liferay.rule(CLASS, 77) == set()
    assert d.rule.problems(CLASS, 77, False, d.guest_actions(), False, "x") == []


def test_guest_view_false_keeps_the_rule_of_a_public_space(capsys):
    liferay = FakeLiferay(rules={(CLASS, "77"): {"VIEW"}}, public_spaces={"ACME_SPACE"})
    deployer(liferay, content(guestView=False)).deploy_guest_rule()
    assert liferay.rule(CLASS, 77) == {"VIEW"} and liferay.removed == []
    assert "is public" in capsys.readouterr().out


def test_item_grants_of_earlier_runs_are_removed_and_other_roles_kept():
    path = "/o/c/acmenews/42"
    legacy = copy.deepcopy(ADMINS) + [
        {"roleName": "Guest", "roleExternalReferenceCode": "L_GUEST", "actionIds": ["VIEW"]}
    ]
    liferay = FakeLiferay(items={path: legacy})
    assert guest.remove_item_grants(liferay, path, "item") == ["VIEW"]
    assert liferay.items[path] == [{"roleName": p["roleName"], "actionIds": p["actionIds"]} for p in ADMINS]
    assert guest.remove_item_grants(liferay, path, "item") == []  # a second run writes nothing
    assert len(liferay.item_puts) == 1


def test_guest_view_true_lets_guests_list_only_approved_items():
    liferay = FakeLiferay()
    deployer(liferay, content(guestView=True)).deploy_guest_rule()
    ((method, params),) = liferay.policy_writes
    assert method == "sap.sapentry/add-sap-entry" and params["name"] == "LDA_GUEST_CMS_LISTS"
    assert params["defaultSAPEntry"] == "true" and params["enabled"] == "true"
    # Only the approved list: the plain list would show guests the drafts of a guest-visible structure.
    assert params["allowedServiceSignatures"].splitlines() == [
        "com.liferay.object.rest.internal.resource.v1_0.ObjectEntryResourceImpl#getScopeScopeKeyApprovedPage"
    ]
    deployer(liferay, content(guestView=True)).deploy_guest_rule()
    assert len(liferay.policy_writes) == 1  # in place: a second run writes nothing


def test_guest_view_false_or_absent_leaves_the_list_policy():
    for value in (False, None):
        liferay = FakeLiferay()
        data = content(guestView=value) if value is not None else content()
        deployer(liferay, data).deploy_guest_rule()
        assert liferay.policy_writes == []
