"""Unit tests for deploy_users.py's file check: duplicate emails carry their rule id (#366)."""

import copy
import importlib.util
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "deploy_users", ROOT / "skills/user-permission-management/scripts/deploy_users.py"
)
users = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(users)

TEMPLATE = json.loads((ROOT / "skills/user-permission-management/templates/users.json").read_text("utf-8"))


def test_the_template_passes():
    assert list(users.validate(copy.deepcopy(TEMPLATE))) == []


def test_a_duplicate_email_is_refused_with_its_rule_id():
    data = copy.deepcopy(TEMPLATE)
    twin = copy.deepcopy(data["users"][0])
    twin.update(erc="USR_TWIN", screenName="twin.user")
    twin.pop("addresses", None)
    data["users"].append(twin)
    problems = [p for p in users.validate(data) if "defined twice" in p]
    assert problems == [
        f"users[{len(data['users']) - 1}].email: [user-permission-management.user-email] "
        f"'{twin['email']}' is defined twice (also at users[0])"
    ]


def person_account_membership(roles):
    data = copy.deepcopy(TEMPLATE)
    data["accounts"].append({"erc": "ACME_ACC_JONAS", "name": "Jonas Weber", "type": "person"})
    data["memberships"].append(
        {"user": data["users"][0]["email"], "type": "account", "container": "ACME_ACC_JONAS", "roles": roles}
    )
    return [p for p in users.validate(data) if "person-account-buyer" in p]


def test_a_person_account_buyer_needs_account_administrator():
    assert len(person_account_membership(["L_BUYER"])) == 1
    assert person_account_membership(["L_ACCOUNT_ADMINISTRATOR", "L_BUYER"]) == []


def test_a_business_account_buyer_needs_only_buyer():
    data = copy.deepcopy(TEMPLATE)
    for membership in data["memberships"]:
        if membership["type"] == "account":
            membership["roles"] = ["L_BUYER"]
    assert [p for p in users.validate(data) if "person-account-buyer" in p] == []


def rule_problems(data, rule):
    return [p for p in users.validate(data) if f"[user-permission-management.{rule}]" in p]


def with_person_account(members):
    data = copy.deepcopy(TEMPLATE)
    data["accounts"].append({"erc": "ACME_ACC_JONAS", "name": "Jonas Weber", "type": "person"})
    for user in data["users"][:members]:
        data["memberships"].append(
            {
                "user": user["email"],
                "type": "account",
                "container": "ACME_ACC_JONAS",
                "roles": ["L_ACCOUNT_ADMINISTRATOR", "L_BUYER"],
            }
        )
    return data


def test_a_person_account_has_exactly_one_user():
    assert rule_problems(with_person_account(1), "person-account-one-user") == []
    assert len(rule_problems(with_person_account(0), "person-account-one-user")) == 1
    assert len(rule_problems(with_person_account(2), "person-account-one-user")) == 1


def test_a_second_row_for_the_same_person_counts_once():
    data = with_person_account(1)
    data["memberships"].append(dict(data["memberships"][-1], roles=["L_ACCOUNT_MEMBER"]))
    assert rule_problems(data, "person-account-one-user") == []


def test_an_account_membership_may_have_no_roles():
    # A member without roles reads the account like L_ACCOUNT_MEMBER (2026.Q4.3, #373): no rule asks for a role.
    data = copy.deepcopy(TEMPLATE)
    next(m for m in data["memberships"] if m["type"] == "account").pop("roles")
    assert list(users.validate(data)) == []
