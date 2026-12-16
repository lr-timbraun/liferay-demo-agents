"""Unit tests for the Guest permissions of create-object-definition.py: guestView and guestAdd are company-scope
rules on the object, never grants on single entries (#326), and they let guests read the object's picklists through a
company-scope VIEW rule on ListTypeDefinition and a default Service Access Policy entry (#323)."""

import copy
import importlib.util
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))

from lda import access_policies, objects, roles  # noqa: E402

spec = importlib.util.spec_from_file_location(
    "create_object_definition_guest", ROOT / "skills/liferay-objects/scripts/create-object-definition.py"
)
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)

COMPANY = "20097"
GUEST = {
    "id": 11,
    "name": "Guest",
    "externalReferenceCode": "GUEST_ERC",
    "roleType": "regular",
    "rolePermissions": [
        {
            "resourceName": "com.liferay.portal.kernel.model.Layout",
            "actionIds": ["VIEW"],
            "scope": 1,
            "primaryKey": COMPANY,
        }
    ],
}
PICKLIST_ENTRIES = f"{objects.PICKLISTS}/by-external-reference-code/ACME_STAGE/list-type-entries"


class FakeLiferay:
    """Answers the roles API, the Service Access Policy JSON-WS calls and a guest's picklist read; records writes."""

    def __init__(self, guest=None, policies=(), guest_status=200):
        self.guest = copy.deepcopy(guest or GUEST)
        self.policies = [copy.deepcopy(p) for p in policies]
        self.guest_status = guest_status
        self.writes = []

    def get(self, path):
        if path.startswith(f"{roles.ROLES}?"):
            return 200, {"items": [{"id": self.guest["id"], "name": "Guest"}, {"id": 12, "name": "User"}]}
        if path == f"{roles.ROLES}/{self.guest['id']}":
            return 200, self.guest
        if path == PICKLIST_ENTRIES:
            return self.guest_status, {"items": [{"key": "open"}]}
        return 404, {}

    def request(self, method, path, body=None):
        if method == "GET":
            return self.get(path)
        self.writes.append((method, path, body))
        return 200, {}

    def jsonws(self, method_path, **params):
        if method_path == access_policies.LIST:
            return 200, self.policies
        self.writes.append(("JSONWS", method_path, params))
        return 200, {"sapEntryId": 99, **params}

    def as_guest(self):
        return self


def data(**flags):
    return {
        "externalReferenceCode": "ACME_TICKET",
        "objectFields": [
            {"name": "title", "businessType": "Text"},
            {"name": "stage", "businessType": "Picklist", "listTypeDefinitionExternalReferenceCode": "ACME_STAGE"},
        ],
        **flags,
    }


def policy(signatures=script.PICKLIST_SIGNATURES, default=True, enabled=True):
    return {
        "sapEntryId": 5,
        "name": script.PICKLIST_POLICY,
        "allowedServiceSignatures": "\n".join(signatures),
        "defaultSAPEntry": default,
        "enabled": enabled,
    }


def guest_with_picklist_view():
    guest = copy.deepcopy(GUEST)
    guest["rolePermissions"].append(
        {"resourceName": script.PICKLIST_RESOURCE, "actionIds": ["VIEW"], "scope": 1, "primaryKey": COMPANY}
    )
    return guest


def test_guests_read_picklists_only_with_guest_view_or_add():
    assert script.Deployer(FakeLiferay(), data()).guest_picklists() == []
    assert script.Deployer(FakeLiferay(), data(guestView=True)).guest_picklists() == ["ACME_STAGE"]
    assert script.Deployer(FakeLiferay(), data(guestAdd=True)).guest_picklists() == ["ACME_STAGE"]


def test_picklist_view_is_a_company_scope_rule_not_a_grant_per_picklist():
    liferay = FakeLiferay()
    deployer = script.Deployer(liferay, data(guestAdd=True))
    deployer.grant_guest(script.PICKLIST_RESOURCE, "VIEW", "read picklists")
    [(method, path, body)] = liferay.writes
    assert method == "PUT" and path.endswith("/by-external-reference-code/GUEST_ERC")
    assert body["rolePermissions"] == [
        {"resourceName": script.PICKLIST_RESOURCE, "actionIds": ["VIEW"], "scope": 1, "primaryKey": COMPANY}
    ]


def test_policy_entry_is_created_default_and_enabled_with_every_read_method():
    liferay = FakeLiferay()
    script.Deployer(liferay, data(guestView=True)).open_picklists_to_guests()
    [(kind, method, params)] = liferay.writes
    assert (kind, method) == ("JSONWS", access_policies.ADD)
    assert params["defaultSAPEntry"] == "true" and params["enabled"] == "true"
    assert params["name"] == script.PICKLIST_POLICY
    assert set(params["allowedServiceSignatures"].splitlines()) == set(script.PICKLIST_SIGNATURES)
    assert json.loads(params["titleMap"]) == {"en_US": script.PICKLIST_POLICY_TITLE}


def test_policy_entry_in_place_is_left_alone():
    liferay = FakeLiferay(policies=[policy()])
    script.Deployer(liferay, data(guestView=True)).open_picklists_to_guests()
    assert liferay.writes == []


def test_incomplete_policy_entry_is_extended_and_keeps_other_signatures():
    other = "com.example.OtherResourceImpl#getThing"
    liferay = FakeLiferay(policies=[policy(signatures=[other], default=False)])
    script.Deployer(liferay, data(guestView=True)).open_picklists_to_guests()
    [(kind, method, params)] = liferay.writes
    assert (kind, method) == ("JSONWS", access_policies.UPDATE)
    assert params["sapEntryId"] == 5 and params["defaultSAPEntry"] == "true"
    assert set(params["allowedServiceSignatures"].splitlines()) == set(script.PICKLIST_SIGNATURES) | {other}


def test_verify_accepts_rule_policy_and_guest_read():
    liferay = FakeLiferay(guest=guest_with_picklist_view(), policies=[policy()])
    deployer = script.Deployer(liferay, data(guestAdd=True))
    assert deployer.guest_picklist_differences() == []
    assert liferay.writes == []


def test_verify_names_missing_policy_and_failed_read():
    liferay = FakeLiferay(guest_status=403)
    problems = script.Deployer(liferay, data(guestAdd=True)).guest_picklist_differences()
    assert problems == [
        f"Service Access Policy '{script.PICKLIST_POLICY}' does not exist",
        "a visitor who is not signed in cannot read picklist 'ACME_STAGE' (HTTP 403)",
    ]
    assert liferay.writes == []


def test_verify_names_a_policy_that_guests_do_not_get():
    problems = access_policies.differences(
        policy(default=False, enabled=False), script.PICKLIST_POLICY, script.PICKLIST_SIGNATURES
    )
    assert len(problems) == 2 and "disabled" in problems[0] and "not a default policy" in problems[1]


# ---- guestView and guestAdd are rules on the object (#326) ---------------------------------------------------------

STORED = {"id": 7, "className": "com.liferay.object.model.ObjectDefinition#AB12", "scope": "company"}


def test_guest_view_and_add_are_rules_on_the_object():
    deployer = script.Deployer(
        FakeLiferay(), {"externalReferenceCode": "ACME_NOTE", "objectFields": [], "guestView": True, "guestAdd": True}
    )
    assert deployer.guest_rules(STORED) == [
        ("com.liferay.object.model.ObjectDefinition#AB12", "VIEW", "view the entries"),
        ("com.liferay.object#7", "ADD_OBJECT_ENTRY", "add entries"),
    ]


def test_guest_view_rule_is_company_scope_and_touches_no_entry():
    liferay = FakeLiferay()
    deployer = script.Deployer(liferay, {"externalReferenceCode": "ACME_NOTE", "objectFields": [], "guestView": True})
    for rule in deployer.guest_rules(STORED):
        deployer.grant_guest(*rule)
    [(method, path, body)] = liferay.writes
    assert method == "PUT" and path.startswith(roles.ROLES)
    assert body["rolePermissions"] == [
        {"resourceName": STORED["className"], "actionIds": ["VIEW"], "scope": 1, "primaryKey": COMPANY}
    ]


def test_picklist_rule_joins_the_guest_rules():
    rules = script.Deployer(FakeLiferay(), data(guestView=True)).guest_rules(STORED)
    assert rules[-1] == (script.PICKLIST_RESOURCE, "VIEW", "read picklists")


def test_verify_names_a_missing_guest_rule():
    liferay = FakeLiferay(policies=[policy()])
    problems = script.Deployer(liferay, data(guestAdd=True)).guest_differences(STORED)
    assert problems == ["Guest may not add entries", "Guest may not read picklists"]
    assert liferay.writes == []
