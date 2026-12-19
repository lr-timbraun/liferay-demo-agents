"""Unit tests for person accounts in deploy_users.py (#391).

Liferay names a person account in order lists after the account's creator, and the API makes the caller the creator.
A new person account is therefore created by its person, who holds Add Account through a role only for that call.
"""

import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "deploy_users", ROOT / "skills/user-permission-management/scripts/deploy_users.py"
)
users = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(users)

ROLE = f"{users.USER_API}/roles/by-external-reference-code/{users.PERSON_ACCOUNT_ROLE}"


def users_file():
    return {
        "password": "secret",
        "accounts": [{"erc": "ACME_ACC_LENA", "name": "Lena Hoff", "type": "person"}],
        "users": [],
        "memberships": [
            {"user": "other@acme.com", "type": "account", "container": "ACME_ACC_LENA", "roles": ["L_BUYER"]},
            {
                "user": "lena.hoff@acme.com",
                "type": "account",
                "container": "ACME_ACC_LENA",
                "roles": ["L_ACCOUNT_ADMINISTRATOR", "L_BUYER"],
            },
        ],
    }


class FakeLiferay:
    def __init__(self, person_status=201):
        self.calls = []
        self.person_calls = []
        self.person_status = person_status

    def request(self, method, path, body=None):
        self.calls.append((method, path, body))
        if method == "GET" and "/roles?" in path:
            return 200, {"items": [{"id": 1, "name": "User"}]}
        if method == "GET" and path.endswith("/roles/1"):
            return 200, {"rolePermissions": [{"scope": 1, "primaryKey": "20100"}]}
        return 200, {}

    def get(self, path):
        return self.request("GET", path)

    def as_user(self, email, password):
        outer = self

        class Person:
            def request(self, method, path, body=None):
                outer.person_calls.append((email, password, method, path, body))
                return outer.person_status, {"id": 9}

        return Person()


def deployer(fake):
    d = users.Deployer(fake, users_file(), ROOT)
    d.user_ids = {"lena.hoff@acme.com": 63041}
    return d


def test_the_person_is_the_account_administrator_member():
    d = deployer(FakeLiferay())
    assert d.person_of(users_file()["accounts"][0]) == "lena.hoff@acme.com"
    assert d.person_of({"erc": "ACME_ACC_LENA", "type": "business"}) is None


def test_a_person_account_is_created_by_its_person_and_the_role_is_removed():
    fake = FakeLiferay()
    deployer(fake).create_as_person(users_file()["accounts"][0], "lena.hoff@acme.com")
    [(email, password, method, path, body)] = fake.person_calls
    assert (email, password, method, path) == ("lena.hoff@acme.com", "secret", "POST", f"{users.USER_API}/accounts")
    assert body == {"externalReferenceCode": "ACME_ACC_LENA", "name": "Lena Hoff", "type": "person"}
    [(_, _, role)] = [c for c in fake.calls if c[:2] == ("PUT", ROLE)]
    assert role["rolePermissions"] == [
        {"actionIds": ["ADD_ACCOUNT_ENTRY"], "primaryKey": "20100", "resourceName": "90", "scope": 1}
    ]
    association = f"{ROLE}/association/user-account/63041"
    assert ("POST", association, None) in fake.calls
    assert fake.calls[-2:] == [("DELETE", association, None), ("DELETE", ROLE, None)]


def test_the_role_is_removed_also_when_the_person_cannot_create_the_account():
    fake = FakeLiferay(person_status=403)
    try:
        deployer(fake).create_as_person(users_file()["accounts"][0], "lena.hoff@acme.com")
    except SystemExit as error:
        assert "creating person account 'ACME_ACC_LENA'" in str(error)
    else:
        raise AssertionError("expected the script to stop")
    assert fake.calls[-1] == ("DELETE", ROLE, None)
