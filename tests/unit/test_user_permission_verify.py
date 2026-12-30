"""Unit tests for the read-only --verify modes of deploy_role.py and deploy_users.py (#184).

A fake Liferay client answers GETs from a table and fails the test on every write: a REST call other than GET, a
JSON-WS service other than the reads the scripts use, and any sign-in as a user (--verify never signs in).
"""

import copy
import importlib.util
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "skills/user-permission-management/scripts"


def load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


role_script = load("deploy_role")
users_script = load("deploy_users")

PASSWORD = "Acme-Demo-2026"


class ReadOnly:
    """Answers GETs from a table; any write fails the test. `reads` are the JSON-WS services allowed (genuine reads)."""

    host = "https://acme.demo"

    def __init__(self, answers, jsonws=None):
        self.answers = answers
        self.jsonws_answers = jsonws or {}
        self.calls = []

    def get(self, path, headers=None):
        self.calls.append(("GET", path))
        return self.answers.get(path, (404, {}))

    def request(self, method, path, body=None, form=None, files=None, headers=None):
        if method != "GET":
            raise AssertionError(f"--verify wrote to Liferay: {method} {path}")
        return self.get(path, headers)

    def jsonws(self, method_path, **params):
        if method_path not in self.jsonws_answers:
            raise AssertionError(f"--verify called a JSON-WS service that is not a read: {method_path}")
        self.calls.append(("JSONWS", method_path))
        return self.jsonws_answers[method_path]

    def as_user(self, email, password):
        raise AssertionError(f"--verify signed in as {email}")


# ---- deploy_role.py ------------------------------------------------------------------------------------------------

ROLE_FILE = {
    "erc": "ACME_CLAIMS_REVIEWER",
    "type": "regular",
    "name": "Acme Claims Reviewer",
    "title": {"en-US": "Claims Reviewer"},
    "description": {"en-US": "Reviews claims."},
    "permissions": [{"resource": "90", "actions": ["VIEW_CONTROL_PANEL"]}],
}
STORED_ROLE = {
    "id": 501,
    "externalReferenceCode": "ACME_CLAIMS_REVIEWER",
    "name": "Acme Claims Reviewer",
    "name_i18n": {"en-US": "Claims Reviewer"},
    "description_i18n": {"en-US": "Reviews claims.", "de-DE": ""},
    "roleType": "regular",
    "dateCreated": "2026-12-01T10:00:00Z",
    "rolePermissions": [
        {"resourceName": "90", "scope": 1, "primaryKey": "42", "actionIds": ["VIEW_CONTROL_PANEL"]},
        # A grant on a single page: individual scope, never compared.
        {"resourceName": "com.liferay.portal.kernel.model.Layout", "scope": 4, "primaryKey": "77", "actionIds": ["VIEW"]},
    ],
}  # fmt: skip
ROLE_PATH = f"{role_script.ROLES}/by-external-reference-code/ACME_CLAIMS_REVIEWER"
COMPANY = {"company/get-company-by-virtual-host": (200, {"companyId": 42})}


def role_client(stored):
    return ReadOnly({ROLE_PATH: (200, stored)} if stored else {}, jsonws=COMPANY)


def test_role_verify_matches_without_writing():
    fake = role_client(STORED_ROLE)
    assert role_script.verify(fake, ROLE_FILE) == []
    assert ("JSONWS", "company/get-company-by-virtual-host") in fake.calls


def test_role_verify_names_a_changed_permission():
    stored = copy.deepcopy(STORED_ROLE)
    stored["rolePermissions"][0]["actionIds"] = ["ACCESS_IN_CONTROL_PANEL"]
    assert role_script.verify(role_client(stored), ROLE_FILE) == [
        "role 'ACME_CLAIMS_REVIEWER': VIEW_CONTROL_PANEL on 90 (company scope, key 42) is not held, expected held",
        "role 'ACME_CLAIMS_REVIEWER': ACCESS_IN_CONTROL_PANEL on 90 (company scope, key 42) is held, expected not "
        "held (the file does not list it)",
    ]


def test_role_verify_names_changed_fields():
    stored = dict(STORED_ROLE, name_i18n={"en-US": "Claim Checker"}, description_i18n={})
    assert role_script.verify(role_client(stored), ROLE_FILE) == [
        "role 'ACME_CLAIMS_REVIEWER': title is {'en-US': 'Claim Checker'}, expected {'en-US': 'Claims Reviewer'}",
        "role 'ACME_CLAIMS_REVIEWER': description is {}, expected {'en-US': 'Reviews claims.'}",
    ]


def test_role_without_description_matches_an_empty_map():
    data = {k: v for k, v in ROLE_FILE.items() if k != "description"}
    stored = dict(STORED_ROLE, description_i18n={"en-US": ""})
    assert role_script.differences(data, stored, {("90", 1, "42", "VIEW_CONTROL_PANEL")}) == []


def test_role_verify_reports_a_missing_role():
    assert role_script.verify(role_client(None), ROLE_FILE) == ["role 'ACME_CLAIMS_REVIEWER' does not exist"]


def run_main(module, monkeypatch, fake, file, *flags):
    monkeypatch.setattr(module, "Liferay", lambda: fake)
    monkeypatch.setattr(sys, "argv", ["script", str(file), *flags])
    module.main()


def test_role_verify_command_line(tmp_path, monkeypatch, capsys):
    import json

    file = tmp_path / "role.json"
    file.write_text(json.dumps(ROLE_FILE), encoding="utf-8")
    run_main(role_script, monkeypatch, role_client(STORED_ROLE), file, "--verify")
    assert f"matches {file}. Nothing was changed." in capsys.readouterr().out

    stored = dict(STORED_ROLE, name="Acme Claims Checker")
    with pytest.raises(SystemExit) as exit_info:
        run_main(role_script, monkeypatch, role_client(stored), file, "--verify")
    assert exit_info.value.code == 1
    out = capsys.readouterr().out
    assert "Error: role 'ACME_CLAIMS_REVIEWER' differs from the file in 1 point(s):" in out
    assert "  - role 'ACME_CLAIMS_REVIEWER': name is 'Acme Claims Checker', expected 'Acme Claims Reviewer'" in out


def test_role_verify_refuses_remove_item_grants(tmp_path, monkeypatch):
    file = tmp_path / "role.json"
    file.write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit) as exit_info:
        run_main(role_script, monkeypatch, role_client(STORED_ROLE), file, "--verify", "--remove-item-grants")
    assert exit_info.value.code == 2


# ---- deploy_users.py -----------------------------------------------------------------------------------------------

USER_API = users_script.USER_API
SPACES = users_script.SPACES
USERS_FILE = {
    "password": PASSWORD,
    "organizations": [{"erc": "ACME_ORG", "name": "Acme EMEA", "country": "DE", "description": "Sales region"}],
    "accounts": [
        {
            "erc": "ACME_ACC",
            "name": "Alpine Logistics GmbH",
            "domains": ["alpine-logistics.com"],
            "organizations": ["ACME_ORG"],
            "addresses": [
                {"erc": "ACME_ADDR", "name": "Head Office", "type": "billing-and-shipping", "street": "Leopoldstraße 12",
                 "postalCode": "80802", "city": "München", "region": "BY", "country": "DE", "defaultBilling": True}
            ],
        }
    ],
    "accountGroups": [{"erc": "ACME_AG", "name": "Gold Partners", "accounts": ["ACME_ACC"]}],
    "userGroups": [{"erc": "ACME_UG", "name": "Newsroom Editors"}],
    "users": [
        {"erc": "ACME_USR", "givenName": "Maria", "familyName": "Schulz", "email": "maria.schulz@alpine-logistics.com",
         "screenName": "maria.schulz", "jobTitle": "Purchasing Manager", "language": "de-DE", "birthDate": "1984-09-21",
         "image": "maria-schulz.jpg",
         "addresses": [{"erc": "ACME_USR_HOME", "street": "Lindenstraße 12", "postalCode": "80331", "city": "München",
                        "country": "DE", "primary": True}]}
    ],
    "memberships": [
        {"user": "maria.schulz@alpine-logistics.com", "type": "regular", "roles": ["ACME_BUYER_ROLE"]},
        {"user": "maria.schulz@alpine-logistics.com", "type": "site", "container": "ACME_SITE"},
        {"user": "maria.schulz@alpine-logistics.com", "type": "space", "container": "ACME_SPACE"},
        {"user": "maria.schulz@alpine-logistics.com", "type": "organization", "container": "ACME_ORG"},
        {"user": "maria.schulz@alpine-logistics.com", "type": "account", "container": "ACME_ACC", "roles": ["L_BUYER"]},
        {"user": "maria.schulz@alpine-logistics.com", "type": "userGroup", "container": "ACME_UG"},
        {"userGroup": "ACME_UG", "type": "space", "container": "ACME_SPACE", "roles": ["ACME_SPACE_EDITOR"]},
    ],
}  # fmt: skip


def stored_users():
    """What Liferay returns for USERS_FILE after a deploy, with the fields Liferay fills in itself."""

    def briefs(erc, *roles):
        return {"externalReferenceCode": erc, "roleBriefs": [{"externalReferenceCode": r} for r in roles]}

    user = {
        "id": 63041,
        "externalReferenceCode": "ACME_USR",
        "givenName": "Maria",
        "familyName": "Schulz",
        "emailAddress": "maria.schulz@alpine-logistics.com",
        "alternateName": "maria.schulz",
        "jobTitle": "Purchasing Manager",
        "languageId": "de_DE",
        "birthDate": "1984-09-21T00:00:00Z",
        "dateCreated": "2026-12-01T10:00:00Z",
        "userAccountContactInformation": {
            "postalAddresses": [
                {
                    "id": 9,
                    "externalReferenceCode": "ACME_USR_HOME",
                    "addressType": "personal",
                    "streetAddressLine1": "Lindenstraße 12",
                    "streetAddressLine2": None,
                    "postalCode": "80331",
                    "addressLocality": "München",
                    "addressCountry": "Germany",
                    "primary": True,
                }
            ]
        },
        "roleBriefs": [briefs("ACME_BUYER_ROLE"), briefs("L_USER")],
        "siteBriefs": [briefs("ACME_SITE", "L_SITE_MEMBER")],
        "organizationBriefs": [briefs("ACME_ORG")],
        "accountBriefs": [briefs("ACME_ACC", "L_BUYER")],
        "userGroupBriefs": [{"externalReferenceCode": "ACME_UG"}],
    }
    return {
        f"{users_script.ADDRESS_API}/countries/by-a2/DE": (
            200, {"id": 3, "name": "germany", "title_i18n": {"en-US": "Germany", "de-DE": "Deutschland"}}),
        f"{users_script.ADDRESS_API}/countries/3/regions/by-region-code/BY": (
            200, {"id": 30, "name": "Bayern", "title_i18n": {"en-US": "Bavaria"}}),
        f"{USER_API}/organizations/by-external-reference-code/ACME_ORG": (
            200, {"id": 1, "name": "Acme EMEA", "comment": "Sales region", "location": {"addressCountry": "Germany"}}),
        f"{USER_API}/user-accounts/by-external-reference-code/ACME_USR": (200, user),
        f"{USER_API}/accounts/by-external-reference-code/ACME_ACC": (
            200, {"id": 5, "name": "Alpine Logistics GmbH", "type": "business", "description": "", "taxId": None,
                  "domains": ["alpine-logistics.com"], "organizationExternalReferenceCodes": ["ACME_ORG"],
                  "defaultBillingAddressId": 11, "defaultShippingAddressId": 0}),
        f"{USER_API}/accounts/by-external-reference-code/ACME_ACC/postal-addresses?pageSize=100": (
            200, {"items": [{"id": 11, "externalReferenceCode": "ACME_ADDR", "name": "Head Office",
                             "addressType": "billing-and-shipping", "streetAddressLine1": "Leopoldstraße 12",
                             "postalCode": "80802", "addressLocality": "München", "addressCountry": "Germany",
                             "addressRegion": "Bavaria"}]}),
        f"{USER_API}/account-groups/by-external-reference-code/ACME_AG": (200, {"name": "Gold Partners"}),
        f"{USER_API}/account-groups/by-external-reference-code/ACME_AG/accounts?pageSize=500": (
            200, {"items": [{"externalReferenceCode": "ACME_ACC"}]}),
        f"{USER_API}/user-groups/by-external-reference-code/ACME_UG": (200, {"name": "Newsroom Editors", "description": ""}),
        f"{SPACES}/ACME_SPACE/user-accounts/ACME_USR": (200, {}),
        f"{SPACES}/ACME_SPACE/user-accounts/ACME_USR/roles": (
            200, {"items": [{"externalReferenceCode": "L_ASSET_LIBRARY_MEMBER"}]}),
        f"{USER_API}/accounts/by-external-reference-code/ACME_ACC/user-accounts/by-external-reference-code/ACME_USR/account-roles": (
            200, {"items": [{"externalReferenceCode": "L_BUYER"}]}),
        f"{SPACES}/ACME_SPACE/user-groups/ACME_UG/roles": (200, {"items": [{"externalReferenceCode": "ACME_SPACE_EDITOR"}]}),
    }  # fmt: skip


def users_verify(answers, data=USERS_FILE):
    fake = ReadOnly(answers, jsonws={"account.accountentry/get-account-entry": (200, {"userId": 63041})})
    return users_script.Deployer(fake, data, ROOT).verify(sign_in=False)


def test_users_verify_matches_without_writing():
    assert users_verify(stored_users()) == []


def test_users_verify_names_changed_fields():
    answers = stored_users()
    user = answers[f"{USER_API}/user-accounts/by-external-reference-code/ACME_USR"][1]
    user["jobTitle"] = "Head of Purchasing"
    user["userAccountContactInformation"]["postalAddresses"][0]["addressCountry"] = "Austria"
    answers[f"{USER_API}/organizations/by-external-reference-code/ACME_ORG"][1]["name"] = "Acme Europe"
    assert users_verify(answers) == [
        "organization 'ACME_ORG': name is 'Acme Europe', expected 'Acme EMEA'",
        "user 'ACME_USR': jobTitle is 'Head of Purchasing', expected 'Purchasing Manager'",
        "address 'ACME_USR_HOME' of user 'ACME_USR': addressCountry is 'Austria', expected 'Germany (DE)'",
    ]


def test_users_verify_names_missing_memberships_and_items():
    answers = stored_users()
    user = answers[f"{USER_API}/user-accounts/by-external-reference-code/ACME_USR"][1]
    user["roleBriefs"] = [{"externalReferenceCode": "L_USER"}]
    user["organizationBriefs"] = []
    del answers[f"{SPACES}/ACME_SPACE/user-groups/ACME_UG/roles"]
    del answers[f"{USER_API}/account-groups/by-external-reference-code/ACME_AG"]
    answers[f"{USER_API}/accounts/by-external-reference-code/ACME_ACC/postal-addresses?pageSize=100"] = (
        200,
        {"items": []},
    )
    assert users_verify(answers) == [
        "account 'ACME_ACC' has no address 'ACME_ADDR'",
        "account 'ACME_ACC': defaultBilling address is None, expected 'ACME_ADDR'",
        "account group 'ACME_AG' does not exist",
        "'maria.schulz@alpine-logistics.com' in regular: roles are ['L_USER'], expected to include ['ACME_BUYER_ROLE']",
        "'maria.schulz@alpine-logistics.com' is not a member of organization 'ACME_ORG'",
        "user group 'ACME_UG' is not a member of space 'ACME_SPACE'",
    ]  # fmt: skip


def test_users_verify_reports_an_address_added_in_liferay():
    answers = stored_users()
    user = answers[f"{USER_API}/user-accounts/by-external-reference-code/ACME_USR"][1]
    user["userAccountContactInformation"]["postalAddresses"].append({"externalReferenceCode": "EXTRA"})
    assert users_verify(answers) == [
        "user 'ACME_USR': address 'EXTRA' is in Liferay, expected not there (the file lists all of the user's addresses)"
    ]


def test_users_verify_reports_a_missing_user():
    answers = stored_users()
    del answers[f"{USER_API}/user-accounts/by-external-reference-code/ACME_USR"]
    assert users_verify(answers) == ["user 'ACME_USR' does not exist"]


def test_users_verify_command_line_never_prints_the_password(tmp_path, monkeypatch, capsys):
    import json

    file = tmp_path / "users.json"
    file.write_text(json.dumps(USERS_FILE), encoding="utf-8")
    fake = ReadOnly(stored_users())
    run_main(users_script, monkeypatch, fake, file, "--verify")
    out = capsys.readouterr().out
    assert f"match {file}. Nothing was changed." in out
    assert PASSWORD not in out

    answers = stored_users()
    answers[f"{USER_API}/user-groups/by-external-reference-code/ACME_UG"][1]["name"] = "Editors"
    with pytest.raises(SystemExit) as exit_info:
        run_main(users_script, monkeypatch, ReadOnly(answers), file, "--verify")
    assert exit_info.value.code == 1
    out = capsys.readouterr().out
    assert f"Error: the items of {file} differ from the file in 1 point(s):" in out
    assert "  - user group 'ACME_UG': name is 'Editors', expected 'Newsroom Editors'" in out
    assert PASSWORD not in out
