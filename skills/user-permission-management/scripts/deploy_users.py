#!/usr/bin/env python3
"""
Creates or updates organizations, accounts, user groups and users from a users file, adds every
membership and role assignment it lists, and verifies the result (including that every user can log in).

  python <skill_dir>/scripts/deploy_users.py liferay/users/<slug>/users.json           Deploy and verify.
  python <skill_dir>/scripts/deploy_users.py liferay/users/<slug>/users.json --check   Validate the file offline.
  python <skill_dir>/scripts/deploy_users.py liferay/users/<slug>/users.json --verify  Compare with Liferay, write nothing.

Run it from the workspace root. The file format is documented in references/USERS_FILE_REFERENCE.md.
Everything is matched by external reference code (users also by email), so running the file again
updates in place. Memberships are only added, never removed. --verify reads everything back and compares it with
the file like a deploy's read-back, but neither signs in as the users nor checks the password.
"""

import argparse
import json
import mimetypes
import re
import sys
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import roles as lda_roles
from lda.languages import language_id
from lda.rest import Liferay, error_text, quote

USER_API = "/o/headless-admin-user/v1.0"
ADDRESS_API = "/o/headless-admin-address/v1.0"
SITES = "/o/headless-admin-site/v1.0/sites"
SPACES = "/o/headless-asset-library/v1.0/asset-libraries"
ERC = re.compile(r"^[A-Z0-9][A-Z0-9_]*$")
LANGUAGE = re.compile(r"^[a-z]{2,3}-[A-Z]{2}$")
EMAIL = re.compile(r"^[a-z0-9._%+-]+@[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,}$")
SCREEN_NAME = re.compile(r"^[a-z0-9._-]+$")
ACCOUNT_TYPES = ["business", "person"]
ADDRESS_TYPES = ["billing", "shipping", "billing-and-shipping"]
USER_ADDRESS_TYPES = ["personal", "business", "other"]
DATE = re.compile(r"^(19|20)\d\d-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$")
MEMBERSHIP_TYPES = ["regular", "site", "space", "organization", "account", "userGroup"]
# Domains Liferay rejects for accounts (and that are not real mail domains).
RESERVED_TLDS = (".example", ".test", ".invalid", ".localhost", ".local")
DEFAULT_ROLES = {"site": ["L_SITE_MEMBER"], "space": ["L_ASSET_LIBRARY_MEMBER"]}
# Liferay names a person account in order lists after the account's creator (CommerceOrderImpl), and an account's
# creator is always the caller: the API ignores a given owner (2026.Q4.3, #391; upstream #400). So a new person account is created
# by its person, who holds this role (Add Account on the portal) only for that call.
PERSON_ACCOUNT_ROLE = "LDA_PERSON_ACCOUNT_SETUP"
# Countries and regions carry their titles (title_i18n) only with this header; the read-back compares them.
ALL_LANGUAGES = {"X-Accept-All-Languages": "true"}


class Problems(list):
    def add(self, where, message):
        self.append(f"{where}: {message}")


def keys(item, allowed, where, problems):
    if not isinstance(item, dict):
        problems.add(where, "must be an object")
        return False
    for key in item:
        if key not in allowed:
            problems.add(where, f"unknown property '{key}' (allowed: {sorted(allowed)})")
    return True


def erc(value, where, problems, reserved_ok=False):
    if not isinstance(value, str) or not ERC.match(value) or (value.startswith("L_") and not reserved_ok):
        problems.add(
            where,
            "must be an ERC of uppercase letters, digits and '_'"
            + ("" if reserved_ok else " ('L_' is reserved for Liferay)"),
        )


def required_text(item, field, where, problems):
    if not isinstance(item.get(field), str) or not item[field].strip():
        problems.add(f"{where}.{field}", "is required")


def validate(data):
    problems = Problems()
    if not keys(
        data,
        {
            "password",
            "defaultLanguage",
            "organizations",
            "accounts",
            "accountGroups",
            "userGroups",
            "users",
            "memberships",
        },
        "file",
        problems,
    ):
        return problems
    password = data.get("password")
    if (
        not isinstance(password, str)
        or len(password) < 8
        or not re.search(r"[A-Za-z]", password)
        or not re.search(r"[0-9]", password)
    ):
        problems.add(
            "password",
            "[user-permission-management.demo-password] the shared demo password must have at least 8 characters with letters and digits",
        )
    default_language = data.get("defaultLanguage", "en-US")
    if not isinstance(default_language, str) or not LANGUAGE.match(default_language):
        problems.add(
            "defaultLanguage", "[user-permission-management.bcp47-languages] must be a language code such as 'en-US'"
        )

    seen = {}

    def unique(kind, value, where):
        if (kind, value) in seen:
            problems.add(where, f"{kind} '{value}' is defined twice (also at {seen[(kind, value)]})")
        seen[(kind, value)] = where

    organizations = data.get("organizations", []) or []
    org_ercs = []
    for i, org in enumerate(organizations):
        where = f"organizations[{i}]"
        if not keys(org, {"erc", "name", "parent", "country", "region", "description"}, where, problems):
            continue
        erc(org.get("erc"), f"{where}.erc", problems)
        unique("organization", org.get("erc"), where)
        required_text(org, "name", where, problems)
        if org.get("parent") is not None and org["parent"] not in org_ercs:
            problems.add(
                f"{where}.parent",
                f"[user-permission-management.org-parent-order] '{org['parent']}' must be an organization listed before this one",
            )
        if org.get("country") is not None and not re.match(r"^[A-Z]{2}$", str(org["country"])):
            problems.add(
                f"{where}.country",
                "[user-permission-management.country-alpha2] must be an ISO 3166 alpha-2 code such as 'DE'",
            )
        if org.get("region") is not None and org.get("country") is None:
            problems.add(f"{where}.region", "needs a country")
        org_ercs.append(org.get("erc"))

    account_ercs = []
    person_accounts = {}
    for i, account in enumerate(data.get("accounts", []) or []):
        where = f"accounts[{i}]"
        if not keys(
            account,
            {"erc", "name", "type", "description", "taxId", "domains", "parent", "organizations", "addresses"},
            where,
            problems,
        ):
            continue
        erc(account.get("erc"), f"{where}.erc", problems)
        unique("account", account.get("erc"), where)
        required_text(account, "name", where, problems)
        if account.get("type", "business") not in ACCOUNT_TYPES:
            problems.add(f"{where}.type", f"[user-permission-management.account-type] must be one of {ACCOUNT_TYPES}")
        for domain in account.get("domains", []) or []:
            if (
                not isinstance(domain, str)
                or not re.match(r"^[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,}$", domain)
                or domain.endswith(RESERVED_TLDS)
            ):
                problems.add(
                    f"{where}.domains",
                    f"[user-permission-management.account-domains] '{domain}' must be a regular domain such as 'acme-industries.com' (Liferay rejects reserved endings like .example)",
                )
        if account.get("parent") is not None and account["parent"] not in account_ercs:
            problems.add(
                f"{where}.parent",
                f"[user-permission-management.same-file-references] '{account['parent']}' must be an account listed before this one",
            )
        for org in account.get("organizations", []) or []:
            if org not in org_ercs:
                problems.add(
                    f"{where}.organizations",
                    f"[user-permission-management.same-file-references] '{org}' is not an organization in this file",
                )
        defaults = {"defaultBilling": 0, "defaultShipping": 0}
        for j, address in enumerate(account.get("addresses", []) or []):
            a_where = f"{where}.addresses[{j}]"
            if not keys(
                address,
                {
                    "erc",
                    "name",
                    "type",
                    "street",
                    "postalCode",
                    "city",
                    "region",
                    "country",
                    "defaultBilling",
                    "defaultShipping",
                },
                a_where,
                problems,
            ):
                continue
            erc(address.get("erc"), f"{a_where}.erc", problems)
            unique("address", address.get("erc"), a_where)
            for field in ("name", "street", "postalCode", "city"):
                required_text(address, field, a_where, problems)
            if address.get("type") not in ADDRESS_TYPES:
                problems.add(
                    f"{a_where}.type", f"[user-permission-management.address-types] must be one of {ADDRESS_TYPES}"
                )
            if not re.match(r"^[A-Z]{2}$", str(address.get("country", ""))):
                problems.add(
                    f"{a_where}.country",
                    "[user-permission-management.country-alpha2] must be an ISO 3166 alpha-2 code such as 'DE'",
                )
            for flag in defaults:
                if address.get(flag):
                    defaults[flag] += 1
        for flag, count in defaults.items():
            if count > 1:
                problems.add(where, f"only one address can be {flag}")
        account_ercs.append(account.get("erc"))
        if account.get("type") == "person":
            person_accounts[account.get("erc")] = where

    for i, group in enumerate(data.get("accountGroups", []) or []):
        where = f"accountGroups[{i}]"
        if not keys(group, {"erc", "name", "description", "accounts"}, where, problems):
            continue
        erc(group.get("erc"), f"{where}.erc", problems)
        unique("account group", group.get("erc"), where)
        required_text(group, "name", where, problems)
        for account in group.get("accounts", []) or []:
            if account not in account_ercs:
                problems.add(
                    f"{where}.accounts",
                    f"[user-permission-management.same-file-references] '{account}' is not an account in this file",
                )

    group_ercs = []
    for i, group in enumerate(data.get("userGroups", []) or []):
        where = f"userGroups[{i}]"
        if not keys(group, {"erc", "name", "description"}, where, problems):
            continue
        erc(group.get("erc"), f"{where}.erc", problems)
        unique("user group", group.get("erc"), where)
        required_text(group, "name", where, problems)
        group_ercs.append(group.get("erc"))

    emails = []
    email_at = {}
    for i, user in enumerate(data.get("users", []) or []):
        where = f"users[{i}]"
        if not keys(
            user,
            {
                "erc",
                "givenName",
                "familyName",
                "email",
                "screenName",
                "jobTitle",
                "language",
                "image",
                "birthDate",
                "addresses",
            },
            where,
            problems,
        ):
            continue
        if user.get("birthDate") is not None and not DATE.match(str(user["birthDate"])):
            problems.add(f"{where}.birthDate", "must be a date such as '1985-04-12'")
        primaries = 0
        for j, address in enumerate(user.get("addresses", []) or []):
            a_where = f"{where}.addresses[{j}]"
            if not keys(
                address,
                {"erc", "type", "street", "street2", "postalCode", "city", "region", "country", "primary"},
                a_where,
                problems,
            ):
                continue
            erc(address.get("erc"), f"{a_where}.erc", problems)
            unique("address", address.get("erc"), a_where)
            for field in ("street", "postalCode", "city"):
                required_text(address, field, a_where, problems)
            if address.get("type", "personal") not in USER_ADDRESS_TYPES:
                problems.add(f"{a_where}.type", f"must be one of {USER_ADDRESS_TYPES}")
            if not re.match(r"^[A-Z]{2}$", str(address.get("country", ""))):
                problems.add(f"{a_where}.country", "must be a two-letter country code such as 'DE'")
            primaries += bool(address.get("primary"))
        if primaries > 1:
            problems.add(f"{where}.addresses", "only one address can be primary")
        erc(user.get("erc"), f"{where}.erc", problems)
        unique("user", user.get("erc"), where)
        for field in ("givenName", "familyName"):
            required_text(user, field, where, problems)
        email = user.get("email")
        if not isinstance(email, str) or not EMAIL.match(email):
            problems.add(f"{where}.email", "[user-permission-management.user-email] must be a lowercase email address")
        elif email.endswith(RESERVED_TLDS):
            problems.add(
                f"{where}.email",
                "[user-permission-management.user-email] must use the demo's regular domain, not a reserved ending like .example",
            )
        if isinstance(email, str) and email in email_at:
            problems.add(
                f"{where}.email",
                f"[user-permission-management.user-email] '{email}' is defined twice (also at {email_at[email]})",
            )
        email_at.setdefault(email, where)
        if not isinstance(user.get("screenName"), str) or not SCREEN_NAME.match(user["screenName"]):
            problems.add(
                f"{where}.screenName",
                "[user-permission-management.screen-name] must be lowercase letters, digits, '.', '_' or '-'",
            )
        if user.get("language") is not None and not LANGUAGE.match(str(user["language"])):
            problems.add(
                f"{where}.language",
                "[user-permission-management.bcp47-languages] must be a language code such as 'en-US'",
            )
        emails.append(email)

    person_users = {}
    for i, membership in enumerate(data.get("memberships", []) or []):
        where = f"memberships[{i}]"
        if not keys(membership, {"user", "userGroup", "type", "container", "roles"}, where, problems):
            continue
        kind = membership.get("type")
        if kind not in MEMBERSHIP_TYPES:
            problems.add(f"{where}.type", f"must be one of {MEMBERSHIP_TYPES}")
            continue
        if ("user" in membership) == ("userGroup" in membership):
            problems.add(
                where,
                "needs exactly one of 'user' (an email of this file) or 'userGroup' (a user group ERC of this file)",
            )
        elif "user" in membership and membership["user"] not in emails:
            problems.add(
                f"{where}.user",
                f"[user-permission-management.same-file-references] '{membership['user']}' is not a user in this file",
            )
        elif "userGroup" in membership:
            if membership["userGroup"] not in group_ercs:
                problems.add(
                    f"{where}.userGroup",
                    f"[user-permission-management.same-file-references] '{membership['userGroup']}' is not a user group in this file",
                )
            if kind != "space":
                problems.add(
                    f"{where}.userGroup",
                    "[user-permission-management.user-group-space-only] user groups can only be given Space memberships; list the users for other containers",
                )
        container = membership.get("container")
        if kind == "regular":
            if container is not None:
                problems.add(
                    f"{where}.container",
                    "[user-permission-management.regular-membership] regular roles have no container; leave it out",
                )
        else:
            erc(container, f"{where}.container", problems, reserved_ok=True)
            if kind == "organization" and container not in org_ercs:
                problems.add(
                    f"{where}.container",
                    f"[user-permission-management.same-file-references] '{container}' is not an organization in this file",
                )
            if kind == "account" and container not in account_ercs:
                problems.add(
                    f"{where}.container",
                    f"[user-permission-management.same-file-references] '{container}' is not an account in this file",
                )
            if kind == "userGroup" and container not in group_ercs:
                problems.add(
                    f"{where}.container",
                    f"[user-permission-management.same-file-references] '{container}' is not a user group in this file",
                )
        if kind == "account" and container in person_accounts and "user" in membership:
            person_users.setdefault(container, set()).add(membership["user"])
        roles = membership.get("roles", [])
        if not isinstance(roles, list) or not all(isinstance(r, str) and ERC.match(r) for r in roles):
            problems.add(f"{where}.roles", "must be a list of role ERCs")
        elif kind == "regular" and not roles:
            problems.add(
                f"{where}.roles",
                "[user-permission-management.regular-membership] a regular membership needs at least one role",
            )
        elif (
            kind == "account"
            and container in person_accounts
            and "L_BUYER" in roles
            and "L_ACCOUNT_ADMINISTRATOR" not in roles
        ):
            # Liferay places an order for a person account only for a user with UPDATE on that account.
            problems.add(
                f"{where}.roles",
                "[user-permission-management.person-account-buyer] the buyer of a person account also needs L_ACCOUNT_ADMINISTRATOR on it, or every add to cart answers 403",
            )
        elif kind == "userGroup" and roles:
            problems.add(
                f"{where}.roles",
                "[user-permission-management.user-group-no-roles] user groups have no roles; leave it out",
            )
    for account_erc, where in person_accounts.items():
        count = len(person_users.get(account_erc, ()))
        if count != 1:
            # Liferay refuses a second user on a person account (HTTP 500, 2026.Q4.3). Without one, the
            # account is created by the admin, so order lists name it after the admin (see create_as_person).
            problems.add(
                where,
                f"[user-permission-management.person-account-one-user] a person account has exactly one user in its "
                f"'account' memberships; '{account_erc}' has {count}. Use a business account for several users.",
            )
    return problems


class Deployer:
    def __init__(self, liferay, data, base_dir):
        self.liferay = liferay
        self.data = data
        self.base_dir = base_dir
        self.countries = {}
        self.regions = {}
        self.ids = {}  # (kind, erc) -> numeric id
        self.warnings = []

    # ---- helpers ---------------------------------------------------------------------------------

    def call(self, method, path, body=None, ok=(200, 201, 204), what=""):
        status, data = self.liferay.request(method, path, body)
        if status not in ok:
            sys.exit(f"Error: {what} failed (HTTP {status}): {error_text(data)}")
        return data

    def lookup_id(self, kind, path, what):
        if (kind, path) not in self.ids:
            status, data = self.liferay.get(path)
            if status != 200:
                sys.exit(
                    f"Error: [user-permission-management.dependencies-first] {what} does not exist; deploy it before these users."
                )
            self.ids[(kind, path)] = data.get("siteId") if kind == "space" else data["id"]
        return self.ids[(kind, path)]

    def country(self, code):
        if code not in self.countries:
            status, data = self.liferay.get(f"{ADDRESS_API}/countries/by-a2/{quote(code)}", headers=ALL_LANGUAGES)
            if status != 200:
                sys.exit(f"Error: unknown country code '{code}'.")
            self.countries[code] = data
        return self.countries[code]

    def region(self, country_code, region_code):
        if (country_code, region_code) not in self.regions:
            country = self.country(country_code)
            status, data = self.liferay.get(
                f"{ADDRESS_API}/countries/{country['id']}/regions/by-region-code/{quote(region_code)}",
                headers=ALL_LANGUAGES,
            )
            if status != 200:
                sys.exit(f"Error: country '{country_code}' has no region with code '{region_code}'.")
            self.regions[(country_code, region_code)] = data
        return self.regions[(country_code, region_code)]

    def region_name(self, country_code, region_code):
        return self.region(country_code, region_code)["name"]

    def put(self, collection, erc_value, body, label):
        # The ERC must also be in the body: Liferay ignores the one in the path when creating.
        body = dict(body, externalReferenceCode=erc_value)
        data = self.call(
            "PUT",
            f"{USER_API}/{collection}/by-external-reference-code/{quote(erc_value)}",
            body,
            what=f"saving {label} '{erc_value}'",
        )
        print(f"{label.capitalize()} '{erc_value}' (id {data.get('id')}) saved.")
        return data

    # ---- deployment ------------------------------------------------------------------------------

    def deploy(self):
        data = self.data
        for org in data.get("organizations", []) or []:
            body = {"name": org["name"], "comment": org.get("description", "")}
            if org.get("parent"):
                body["parentOrganization"] = {"externalReferenceCode": org["parent"]}
            if org.get("country"):
                location = {"addressCountry": self.country(org["country"])["name"]}
                if org.get("region"):
                    location["addressRegion"] = self.region_name(org["country"], org["region"])
                body["location"] = location
            self.put("organizations", org["erc"], body, "organization")

        user_ids = {}
        default_language = data.get("defaultLanguage", "en-US")
        for user in data.get("users", []) or []:
            body = {
                "givenName": user["givenName"],
                "familyName": user["familyName"],
                "emailAddress": user["email"],
                "alternateName": user["screenName"],
                "jobTitle": user.get("jobTitle", ""),
                "languageId": language_id(user.get("language", default_language)),
            }
            if user.get("birthDate"):
                body["birthDate"] = f"{user['birthDate']}T00:00:00Z"
            # PUT replaces the contact information: the file's addresses are the user's addresses. Liferay matches
            # existing addresses by id, not ERC (a second run without ids fails with "external reference code is
            # already in use", 2026.Q4.1), so the ids of addresses the user already has are sent along.
            status, existing = self.liferay.get(
                f"{USER_API}/user-accounts/by-external-reference-code/{quote(user['erc'])}"
            )
            held = (
                {
                    a.get("externalReferenceCode"): a.get("id")
                    for a in ((existing or {}).get("userAccountContactInformation") or {}).get("postalAddresses") or []
                }
                if status == 200
                else {}
            )
            addresses = []
            for address in user.get("addresses", []) or []:
                entry = {
                    "externalReferenceCode": address["erc"],
                    "addressType": address.get("type", "personal"),
                    "streetAddressLine1": address["street"],
                    "streetAddressLine2": address.get("street2", ""),
                    "postalCode": address["postalCode"],
                    "addressLocality": address["city"],
                    "addressCountry": self.country(address["country"])["name"],
                    "primary": bool(address.get("primary")),
                }
                if address.get("region"):
                    entry["addressRegion"] = self.region_name(address["country"], address["region"])
                if held.get(address["erc"]):
                    entry["id"] = held[address["erc"]]
                addresses.append(entry)
            body["userAccountContactInformation"] = {"postalAddresses": addresses}
            # Liferay's password policy refuses setting the current password again, so the password
            # is only sent when the demo login does not work yet (new user, or a changed password).
            if self.liferay.as_user(user["email"], data["password"]).get(f"{USER_API}/my-user-account")[0] != 200:
                body["password"] = data["password"]
            saved = self.put("user-accounts", user["erc"], body, "user")
            user_ids[user["email"]] = saved["id"]
            if user.get("image"):
                self.upload_image(user, saved["id"])
        self.user_ids = user_ids
        self.user_ercs = {u["email"]: u["erc"] for u in data.get("users", []) or []}

        for account in data.get("accounts", []) or []:
            person = self.person_of(account)
            if (
                person
                and self.liferay.get(f"{USER_API}/accounts/by-external-reference-code/{quote(account['erc'])}")[0]
                != 200
            ):
                self.create_as_person(account, person)
            # PUT replaces the whole account, so every field is sent on every run.
            addresses = []
            body = {
                "name": account["name"],
                "type": account.get("type", "business"),
                "description": account.get("description", ""),
                "taxId": account.get("taxId", ""),
                "domains": account.get("domains", []) or [],
                "organizationExternalReferenceCodes": account.get("organizations", []) or [],
            }
            if account.get("parent"):
                body["parentAccountExternalReferenceCode"] = account["parent"]
            for address in account.get("addresses", []) or []:
                entry = {
                    "externalReferenceCode": address["erc"],
                    "name": address["name"],
                    "addressType": address["type"],
                    "streetAddressLine1": address["street"],
                    "postalCode": address["postalCode"],
                    "addressLocality": address["city"],
                    "addressCountry": self.country(address["country"])["name"],
                    "primary": bool(address.get("defaultBilling") or address.get("defaultShipping")),
                }
                if address.get("region"):
                    entry["addressRegion"] = self.region_name(address["country"], address["region"])
                addresses.append(entry)
                if address.get("defaultBilling"):
                    body["defaultBillingAddressExternalReferenceCode"] = address["erc"]
                if address.get("defaultShipping"):
                    body["defaultShippingAddressExternalReferenceCode"] = address["erc"]
            body["postalAddresses"] = addresses
            self.put("accounts", account["erc"], body, "account")

        for group in data.get("accountGroups", []) or []:
            self.put(
                "account-groups",
                group["erc"],
                {"name": group["name"], "description": group.get("description", "")},
                "account group",
            )
            # Adding an account that is already a member fails with HTTP 500, so only missing ones are added.
            status, members = self.liferay.get(
                f"{USER_API}/account-groups/by-external-reference-code/{quote(group['erc'])}/accounts?pageSize=500"
            )
            held = (
                {m.get("externalReferenceCode") for m in (members or {}).get("items", [])} if status == 200 else set()
            )
            for account in [a for a in group.get("accounts", []) or [] if a not in held]:
                # The path names the account first and the group second, despite its parameter names.
                self.associate(
                    f"{USER_API}/account-groups/by-external-reference-code/{quote(account)}/accounts/by-external-reference-code/{quote(group['erc'])}",
                    f"adding account '{account}' to account group '{group['erc']}'",
                )

        for group in data.get("userGroups", []) or []:
            self.put(
                "user-groups",
                group["erc"],
                {"name": group["name"], "description": group.get("description", "")},
                "user group",
            )

        for membership in data.get("memberships", []) or []:
            self.add_membership(membership)

    def person_of(self, account):
        """The email of a person account's person: its member with Account Administrator, else its first member."""
        if account.get("type") != "person":
            return None
        members = [
            m
            for m in self.data.get("memberships", []) or []
            if m.get("type") == "account" and m.get("container") == account["erc"] and m.get("user")
        ]
        admins = [m for m in members if "L_ACCOUNT_ADMINISTRATOR" in (m.get("roles") or [])]
        return (admins or members or [{}])[0].get("user")

    def create_as_person(self, account, email):
        stored = lda_roles.find(self.liferay, "User")
        company_id = lda_roles.company_id(stored)
        if company_id is None:
            sys.exit("Error: cannot determine the instance's company id from the User role.")  # builder-only
        role_path = f"{USER_API}/roles/by-external-reference-code/{PERSON_ACCOUNT_ROLE}"
        body = {
            "externalReferenceCode": PERSON_ACCOUNT_ROLE,
            "name": "LDA Person Account Setup",
            "name_i18n": {"en-US": "LDA Person Account Setup"},
            "description_i18n": {
                "en-US": "Held for a moment by a demo user while LDA creates their person account; removed afterwards."
            },
            "roleType": "regular",
            # Add Account is a portal permission (resource 90), company scope.
            "rolePermissions": [
                {"actionIds": ["ADD_ACCOUNT_ENTRY"], "primaryKey": company_id, "resourceName": "90", "scope": 1}
            ],
        }
        status, saved = self.liferay.request("PUT", role_path, body)
        if status == 404:
            status, saved = self.liferay.request("POST", f"{USER_API}/roles", body)
        if status not in (200, 201):
            sys.exit(
                f"Error: creating role '{PERSON_ACCOUNT_ROLE}' failed (HTTP {status}): {error_text(saved)}"
            )  # builder-only
        user_id = self.user_ids[email]
        association = f"{role_path}/association/user-account/{user_id}"
        try:
            self.call("POST", association, what=f"giving '{email}' the right to create their person account")
            status, created = self.liferay.as_user(email, self.data["password"]).request(
                "POST",
                f"{USER_API}/accounts",
                {"externalReferenceCode": account["erc"], "name": account["name"], "type": "person"},
            )
            if status not in (200, 201):
                sys.exit(  # builder-only
                    f"Error: creating person account '{account['erc']}' as '{email}' failed (HTTP {status}): {error_text(created)}"
                )
        finally:
            self.liferay.request("DELETE", association)
            self.liferay.request("DELETE", role_path)
        print(f"Person account '{account['erc']}' created by its person '{email}'.")

    def account_owner(self, erc):
        """The user id of an account's creator. The headless account API does not return it; JSON-WS does."""
        status, account = self.liferay.get(f"{USER_API}/accounts/by-external-reference-code/{quote(erc)}")
        if status != 200:
            return None
        status, entry = self.liferay.jsonws("account.accountentry/get-account-entry", accountEntryId=account["id"])
        return int(entry["userId"]) if status == 200 and isinstance(entry, dict) and entry.get("userId") else None

    def upload_image(self, user, user_id):
        path = (self.base_dir / user["image"]).resolve()
        if not path.is_file():
            self.warnings.append(
                f"user '{user['erc']}': image {user['image']} not found next to the users file; no profile image set"
            )
            return
        content_type = mimetypes.guess_type(path.name)[0] or "image/jpeg"
        status, data = self.liferay.request(
            "POST",
            f"{USER_API}/user-accounts/{user_id}/image",
            files={"image": (path.name, path.read_bytes(), content_type)},
        )
        if status not in (200, 201, 204):
            self.warnings.append(
                f"user '{user['erc']}': profile image upload failed (HTTP {status}): {error_text(data)}"
            )
        else:
            print(f"Profile image set for '{user['erc']}'.")

    def add_membership(self, m):
        kind, container = m["type"], m.get("container")
        roles = m.get("roles") or DEFAULT_ROLES.get(kind, [])
        if "userGroup" in m:
            group = m["userGroup"]
            self.call(
                "PUT",
                f"{SPACES}/{quote(container)}/user-groups/{quote(group)}",
                what=f"adding user group '{group}' to space '{container}'",
            )
            self.call(
                "PUT",
                f"{SPACES}/{quote(container)}/user-groups/{quote(group)}/roles",
                self.space_roles(roles),
                what=f"setting roles of user group '{group}' in space '{container}'",
            )
            print(f"User group '{group}' added to space '{container}' ({', '.join(roles)}).")
            return
        email = m["user"]
        user_id, user_erc = self.user_ids[email], self.user_ercs[email]
        label = f"'{email}'"
        if kind == "regular":
            for role in roles:
                self.associate(
                    f"{USER_API}/roles/by-external-reference-code/{quote(role)}/association/user-account/{user_id}",
                    f"role '{role}' for {label}",
                )
        elif kind == "site":
            site_id = self.lookup_id("site", f"{SITES}/{quote(container)}", f"site '{container}'")
            # A site role also makes the user a member of the site; L_SITE_MEMBER alone is plain membership.
            for role in roles:
                self.associate(
                    f"{USER_API}/roles/by-external-reference-code/{quote(role)}/association/user-account/{user_id}/site/{site_id}",
                    f"site role '{role}' in '{container}' for {label}",
                )
        elif kind == "space":
            self.lookup_id("space", f"{SPACES}/{quote(container)}", f"space '{container}'")
            self.call(
                "PUT",
                f"{SPACES}/{quote(container)}/user-accounts/{quote(user_erc)}",
                what=f"adding {label} to space '{container}'",
            )
            self.call(
                "PUT",
                f"{SPACES}/{quote(container)}/user-accounts/{quote(user_erc)}/roles",
                self.space_roles(roles),
                what=f"setting roles of {label} in space '{container}'",
            )
        elif kind == "organization":
            org_id = self.lookup_id(
                "organization",
                f"{USER_API}/organizations/by-external-reference-code/{quote(container)}",
                f"organization '{container}'",
            )
            self.associate(
                f"{USER_API}/organizations/by-external-reference-code/{quote(container)}/user-accounts/by-email-address/{quote(email)}",
                f"membership of {label} in organization '{container}'",
            )
            for role in roles:
                self.associate(
                    f"{USER_API}/roles/by-external-reference-code/{quote(role)}/association/user-account/{user_id}/organization/{org_id}",
                    f"organization role '{role}' in '{container}' for {label}",
                )
        elif kind == "account":
            self.associate(
                f"{USER_API}/accounts/by-external-reference-code/{quote(container)}/user-accounts/by-email-address/{quote(email)}",
                f"membership of {label} in account '{container}'",
            )
            for role in roles:
                self.associate(
                    f"{USER_API}/accounts/by-external-reference-code/{quote(container)}/account-roles/by-external-reference-code/{quote(role)}/user-accounts/by-email-address/{quote(email)}",
                    f"account role '{role}' in '{container}' for {label}",
                )
        elif kind == "userGroup":
            self.associate(
                f"{USER_API}/user-groups/by-external-reference-code/{quote(container)}/user-group-users",
                f"{label} in user group '{container}'",
                body=[user_id],
            )
        print(
            f"{label} added: {kind}{' ' + container if container else ''}{' (' + ', '.join(roles) + ')' if roles else ''}."
        )

    def space_roles(self, roles):
        """The Space role endpoints identify roles by name only (ERC and id return 404), and replace the list."""
        names = []
        for role in roles:
            status, data = self.liferay.get(f"{USER_API}/roles/by-external-reference-code/{quote(role)}")
            if status != 200:
                sys.exit(
                    f"Error: [user-permission-management.dependencies-first] role '{role}' does not exist; deploy it before these users."
                )
            names.append({"name": data["name"]})
        return names

    def associate(self, path, what, body=None):
        """POSTs an association. A repeat on a re-run may be refused; the verification decides."""
        status, data = self.liferay.request("POST", path, body)
        if status >= 500 or status in (401, 403, 404):
            sys.exit(f"Error: {what} failed (HTTP {status}): {error_text(data)}")

    # ---- verification ----------------------------------------------------------------------------

    def place_difference(self, item, field, found, country_code, region_code=None):
        """A country or region Liferay reports by its localized title: compared with the country's (or region's) name
        and titles, ignoring case, spaces and punctuation. Returns a difference or None."""
        place = self.region(country_code, region_code) if region_code else self.country(country_code)
        if place_key(found) in place_keys(place):
            return None
        title = (place.get("title_i18n") or {}).get("en-US") or place.get("name")
        expected = f"{title} ({region_code or country_code})"
        return f"{item}: {field} is {found!r}, expected {expected!r}"

    def verify(self, sign_in=True):
        """Reads every item of the file back and compares it with the file; one line per difference (empty: they match).

        The deploy run's read-back and --verify both use it; it writes nothing. Ids, dates, generated keys, the profile
        image and passwords are not compared. Memberships, roles in containers, account group members and account
        addresses are only added by a deploy, so only missing ones count. sign_in (deploy only) also signs in as every
        user with the demo password; --verify does not, since a sign-in can change the user's login data."""
        problems = []
        data = self.data
        default_language = data.get("defaultLanguage", "en-US")

        for org in data.get("organizations", []) or []:
            item = f"organization '{org['erc']}'"
            status, stored = self.liferay.get(
                f"{USER_API}/organizations/by-external-reference-code/{quote(org['erc'])}"
            )
            if status != 200 or not isinstance(stored, dict):
                problems.append(f"{item} does not exist")  # builder-only
                continue
            problems += field_differences(
                item,
                (
                    ("name", text(stored.get("name")), org["name"]),
                    ("comment", text(stored.get("comment")), org.get("description", "")),
                    (
                        "parentOrganization",
                        (stored.get("parentOrganization") or {}).get("externalReferenceCode"),
                        org.get("parent"),
                    ),
                ),
            )
            location = stored.get("location") or {}
            if org.get("country"):
                places = [("addressCountry", location.get("addressCountry"), org["country"], None)]
                if org.get("region"):
                    places.append(("addressRegion", location.get("addressRegion"), org["country"], org["region"]))
                for field, found, country, region in places:
                    difference = self.place_difference(item, field, found, country, region)
                    if difference:
                        problems.append(difference)

        users = {}
        for user in data.get("users", []) or []:
            item = f"user '{user['erc']}'"
            status, stored = self.liferay.get(
                f"{USER_API}/user-accounts/by-external-reference-code/{quote(user['erc'])}"
            )
            if status != 200 or not isinstance(stored, dict):
                problems.append(f"{item} does not exist")  # builder-only
                continue
            users[user["email"]] = stored
            problems += field_differences(
                item,
                (
                    ("givenName", text(stored.get("givenName")), user["givenName"]),
                    ("familyName", text(stored.get("familyName")), user["familyName"]),
                    # Liferay stores email addresses and screen names in lower case; the file's are lower case too.
                    ("emailAddress", text(stored.get("emailAddress")).lower(), user["email"]),
                    ("alternateName", text(stored.get("alternateName")).lower(), user["screenName"]),
                    ("jobTitle", text(stored.get("jobTitle")), user.get("jobTitle", "")),
                    ("languageId", stored.get("languageId"), language_id(user.get("language", default_language))),
                ),
            )
            if user.get("birthDate"):
                # Only the date: Liferay returns it with a time of day.
                problems += field_differences(
                    item, (("birthDate", text(stored.get("birthDate"))[:10], user["birthDate"]),)
                )
            held = {
                a.get("externalReferenceCode"): a
                for a in (stored.get("userAccountContactInformation") or {}).get("postalAddresses") or []
            }
            for address in user.get("addresses", []) or []:
                found = held.get(address["erc"])
                if found is None:
                    problems.append(f"user '{user['erc']}' has no address '{address['erc']}'")
                    continue
                a_item = f"address '{address['erc']}' of user '{user['erc']}'"
                problems += field_differences(
                    a_item,
                    (
                        ("addressType", found.get("addressType"), address.get("type", "personal")),
                        ("streetAddressLine1", text(found.get("streetAddressLine1")), address["street"]),
                        ("streetAddressLine2", text(found.get("streetAddressLine2")), address.get("street2", "")),
                        ("postalCode", text(found.get("postalCode")), address["postalCode"]),
                        ("addressLocality", text(found.get("addressLocality")), address["city"]),
                        ("primary", bool(found.get("primary")), bool(address.get("primary"))),
                    ),
                )
                problems += [
                    d
                    for d in (
                        self.place_difference(
                            a_item, "addressCountry", found.get("addressCountry"), address["country"]
                        ),
                        self.place_difference(
                            a_item, "addressRegion", found.get("addressRegion"), address["country"], address["region"]
                        )
                        if address.get("region")
                        else None,
                    )
                    if d
                ]
            # A deploy replaces the user's addresses with the file's, so an address the file does not list was added
            # in Liferay.
            listed = {a["erc"] for a in user.get("addresses", []) or []}
            for extra in sorted(str(erc) for erc in held if erc not in listed):
                problems.append(  # builder-only
                    f"{item}: address '{extra}' is in Liferay, expected not there (the file lists all of the user's "
                    "addresses)"
                )
            if sign_in:
                status, _ = self.liferay.as_user(user["email"], data["password"]).get(f"{USER_API}/my-user-account")
                if status != 200:
                    problems.append(f"user '{user['email']}' cannot log in with the demo password (HTTP {status})")

        for account in data.get("accounts", []) or []:
            item = f"account '{account['erc']}'"
            path = f"{USER_API}/accounts/by-external-reference-code/{quote(account['erc'])}"
            status, stored = self.liferay.get(path)
            if status != 200 or not isinstance(stored, dict):
                problems.append(f"{item} does not exist")  # builder-only
                continue
            pairs = [
                ("name", text(stored.get("name")), account["name"]),
                ("type", stored.get("type"), account.get("type", "business")),
                ("description", text(stored.get("description")), account.get("description", "")),
                ("taxId", text(stored.get("taxId")), account.get("taxId", "")),
                ("domains", sorted(stored.get("domains") or []), sorted(account.get("domains", []) or [])),
            ]
            # Compared only where the release returns them.
            if stored.get("organizationExternalReferenceCodes") is not None:
                pairs.append(
                    (
                        "organizationExternalReferenceCodes",
                        sorted(stored["organizationExternalReferenceCodes"]),
                        sorted(account.get("organizations", []) or []),
                    )
                )
            if "parentAccountExternalReferenceCode" in stored:
                pairs.append(
                    (
                        "parentAccountExternalReferenceCode",
                        text(stored.get("parentAccountExternalReferenceCode")),
                        account.get("parent") or "",
                    )
                )
            problems += field_differences(item, pairs)
            status, addresses = self.liferay.get(f"{path}/postal-addresses?pageSize=100")
            held = (
                {a.get("externalReferenceCode"): a for a in (addresses or {}).get("items", [])}
                if status == 200 and isinstance(addresses, dict)
                else {}
            )
            for address in account.get("addresses", []) or []:
                found = held.get(address["erc"])
                if found is None:
                    problems.append(f"account '{account['erc']}' has no address '{address['erc']}'")
                    continue
                a_item = f"address '{address['erc']}' of account '{account['erc']}'"
                problems += field_differences(
                    a_item,
                    (
                        ("name", text(found.get("name")), address["name"]),
                        ("addressType", found.get("addressType"), address["type"]),
                        ("streetAddressLine1", text(found.get("streetAddressLine1")), address["street"]),
                        ("postalCode", text(found.get("postalCode")), address["postalCode"]),
                        ("addressLocality", text(found.get("addressLocality")), address["city"]),
                    ),
                )
                problems += [
                    d
                    for d in (
                        self.place_difference(
                            a_item, "addressCountry", found.get("addressCountry"), address["country"]
                        ),
                        self.place_difference(
                            a_item, "addressRegion", found.get("addressRegion"), address["country"], address["region"]
                        )
                        if address.get("region")
                        else None,
                    )
                    if d
                ]
            ids = {a.get("id"): erc for erc, a in held.items() if a.get("id") is not None}
            for flag, field in (
                ("defaultBilling", "defaultBillingAddressId"),
                ("defaultShipping", "defaultShippingAddressId"),
            ):
                wanted = next((a["erc"] for a in account.get("addresses", []) or [] if a.get(flag)), None)
                if wanted and field in stored:
                    found = ids.get(stored.get(field))
                    if found != wanted:
                        problems.append(  # builder-only
                            f"{item}: {flag} address is {found!r}, expected {wanted!r}"
                        )
            person = self.person_of(account)
            person_id = (users.get(person) or {}).get("id") if person else None
            if person_id is not None and self.account_owner(account["erc"]) != person_id:
                # Liferay cannot change an account's creator: only a new account fixes it.
                self.warnings.append(
                    f"person account '{account['erc']}' was created by another user than '{person}' (an earlier LDA "
                    "created person accounts as the admin): order lists show that user's name as its account. Give "
                    "the account a new ERC to create it again by its person."
                )

        for group in data.get("accountGroups", []) or []:
            item = f"account group '{group['erc']}'"
            path = f"{USER_API}/account-groups/by-external-reference-code/{quote(group['erc'])}"
            status, stored = self.liferay.get(path)
            if status != 200 or not isinstance(stored, dict):
                problems.append(f"{item} does not exist")  # builder-only
                continue
            problems += field_differences(
                item,
                (
                    ("name", text(stored.get("name")), group["name"]),
                    ("description", text(stored.get("description")), group.get("description", "")),
                ),
            )
            status, members = self.liferay.get(f"{path}/accounts?pageSize=500")
            held = (
                {a.get("externalReferenceCode") for a in members.get("items", [])}
                if status == 200 and isinstance(members, dict)
                else set()
            )
            for account in sorted(set(group.get("accounts", []) or []) - held):
                problems.append(f"account '{account}' is not in account group '{group['erc']}'")

        for group in data.get("userGroups", []) or []:
            item = f"user group '{group['erc']}'"
            status, stored = self.liferay.get(
                f"{USER_API}/user-groups/by-external-reference-code/{quote(group['erc'])}"
            )
            if status != 200 or not isinstance(stored, dict):
                problems.append(f"{item} does not exist")  # builder-only
                continue
            problems += field_differences(
                item,
                (
                    ("name", text(stored.get("name")), group["name"]),
                    ("description", text(stored.get("description")), group.get("description", "")),
                ),
            )

        def role_ercs(briefs, container):
            for brief in briefs or []:
                if brief.get("externalReferenceCode") == container:
                    return {r.get("externalReferenceCode") for r in brief.get("roleBriefs") or []}
            return None

        def lacking(item, held, roles):
            return [f"{item}: roles are {sorted(held)!r}, expected to include {sorted(roles)!r}"]  # builder-only

        for m in data.get("memberships", []) or []:
            kind, container = m["type"], m.get("container")
            roles = set(m.get("roles") or DEFAULT_ROLES.get(kind, []))
            if "userGroup" in m:
                status, stored = self.liferay.get(
                    f"{SPACES}/{quote(container)}/user-groups/{quote(m['userGroup'])}/roles"
                )
                if status != 200 or not isinstance(stored, dict):
                    problems.append(
                        f"user group '{m['userGroup']}' is not a member of space '{container}'"
                    )  # builder-only
                    continue
                held = {r.get("externalReferenceCode") for r in stored.get("items", [])}
                if not roles <= held:
                    problems += lacking(f"user group '{m['userGroup']}' in space '{container}'", held, roles)
                continue
            stored = users.get(m["user"])
            if stored is None:
                continue
            who = m["user"]
            item = f"'{who}' in {kind}{' ' + repr(container) if container else ''}"
            if kind == "regular":
                held = {r.get("externalReferenceCode") for r in stored.get("roleBriefs") or []}
                missing = roles - held
            elif kind in ("site", "organization", "account"):
                field = {"site": "siteBriefs", "organization": "organizationBriefs", "account": "accountBriefs"}[kind]
                held = role_ercs(stored.get(field), container)
                if held is None:
                    problems.append(f"'{who}' is not a member of {kind} '{container}'")
                    continue
                if kind == "account":
                    status, account_roles = self.liferay.get(
                        f"{USER_API}/accounts/by-external-reference-code/{quote(container)}/user-accounts/by-external-reference-code/{quote(stored['externalReferenceCode'])}/account-roles"
                    )
                    held = (
                        {r.get("externalReferenceCode") for r in (account_roles or {}).get("items", [])}
                        if status == 200
                        else held
                    )
                missing = roles - held - {"L_SITE_MEMBER"}
            elif kind == "space":
                # The user's assetLibraryBriefs stay empty; the Space's member endpoint is authoritative.
                if (
                    self.liferay.get(
                        f"{SPACES}/{quote(container)}/user-accounts/{quote(stored['externalReferenceCode'])}"
                    )[0]
                    != 200
                ):
                    problems.append(f"'{who}' is not a member of space '{container}'")
                    continue
                status, space_roles = self.liferay.get(
                    f"{SPACES}/{quote(container)}/user-accounts/{quote(stored['externalReferenceCode'])}/roles"
                )
                held = (
                    {r.get("externalReferenceCode") for r in (space_roles or {}).get("items", [])}
                    if status == 200
                    else set()
                )
                missing = roles - held
            else:  # userGroup
                if container not in {b.get("externalReferenceCode") for b in stored.get("userGroupBriefs") or []}:
                    problems.append(f"'{who}' is not in user group '{container}'")
                continue
            if missing:
                problems += lacking(item, held, roles - ({"L_SITE_MEMBER"} if kind != "regular" else set()))
        return problems


def text(value):
    """A text field as a string: Liferay returns an unset one as null, an empty string or not at all."""
    return "" if value is None else str(value)


def field_differences(item, pairs):
    """One line per (field, found, expected) that differs."""
    problems = []
    for field, found, expected in pairs:
        if found != expected:
            problems.append(f"{item}: {field} is {found!r}, expected {expected!r}")  # builder-only
    return problems


def place_key(name):
    """A country or region name for comparison: lower case, letters and digits only."""
    return re.sub(r"[\W_]", "", str(name or "").casefold())


def place_keys(place):
    """Every name Liferay may report for a country or region: its name and its titles."""
    names = [place.get("name"), *(place.get("title_i18n") or {}).values()]
    return {place_key(n) for n in names if n}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", help="the users file (liferay/users/<slug>/users.json)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="validate the file offline, without Liferay")
    mode.add_argument("--verify", action="store_true", help="compare Liferay with the file and write nothing")
    args = parser.parse_args()
    path = Path(args.file)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        sys.exit(f"Error: cannot read {args.file}: {error}")
    problems = validate(data)
    if problems:
        print(f"Error: {args.file} has {len(problems)} problem(s):")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    counts = ", ".join(
        f"{len(data.get(k) or [])} {k}"
        for k in ("organizations", "accounts", "accountGroups", "userGroups", "users", "memberships")
    )
    if args.check:
        print(f"OK: {args.file} is valid ({counts}). Liferay was not contacted.")
        return
    if args.verify:
        verify(Deployer(Liferay(), data, path.parent), args.file, counts)
        return
    deployer = Deployer(Liferay(), data, path.parent)
    deployer.deploy()
    problems = deployer.verify()
    problems += object_access_problems(deployer.liferay, data) if not problems else []
    for warning in deployer.warnings:
        print(f"Warning: {warning}")
    if problems:
        print(f"Error: the users were sent but do not match the file in {len(problems)} point(s):")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    print(
        f"Users deployed and verified ({counts}); every user can log in with the demo password and read the "
        "objects their roles grant."
    )


def verify(deployer, file, counts):
    """--verify: the deploy run's read-back without its writes, sign-ins and password check; exits 1 on a difference."""
    problems = deployer.verify(sign_in=False)
    for warning in deployer.warnings:
        print(f"Warning: {warning}")
    if problems:
        print(f"Error: the items of {file} differ from the file in {len(problems)} point(s):")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    print(
        f"Liferay's organizations, accounts, user groups, users and memberships ({counts}) match {file}. Nothing was "
        "changed. Passwords and sign-ins were not checked."
    )


OBJECT_ADMIN = "/o/object-admin/v1.0/object-definitions"
OBJECT_ENTRY_PREFIX = "com.liferay.object.model.ObjectDefinition#"
OBJECT_ADD_PREFIX = "com.liferay.object#"
LIST_TYPES = "/o/headless-admin-list-type/v1.0/list-type-definitions"
PICKLIST_TYPES = {"Picklist", "MultiselectPicklist"}


def object_access_problems(liferay, data):
    """As each user: the objects their regular roles may view (company scope) list the entries the admin sees, and
    where a role may download files, the entries carry their attachments' download links (#4); and where a role may
    view or add entries, the user reads the object's picklists (#285). Roles deploy before their users exist, so this
    is where a role's permissions are first checked as a holder.

    CMS content structures (scope depot) have no unscoped list: it answers 409 for every caller. They are read per
    Space, in each Space where the admin sees items (#318). When the admin's own read fails, the check cannot run:
    that is printed as a note, not reported against the user."""
    roles_by_user = {}
    for membership in data.get("memberships", []) or []:
        if membership.get("type") == "regular" and membership.get("user"):
            roles_by_user.setdefault(membership["user"], set()).update(membership.get("roles") or [])
    if not roles_by_user:
        return []
    status, listing = liferay.get(f"{OBJECT_ADMIN}?pageSize=500")
    if status != 200:
        return [f"cannot list the object definitions (HTTP {status})"]
    definitions = {d["className"]: d for d in listing.get("items", []) if d.get("scope") != "site"}
    # The add-entry resource of each object, mapped to its entry resource.
    add_resources = {f"{OBJECT_ADD_PREFIX}{d['id']}": name for name, d in definitions.items() if d.get("id")}
    granted = {}
    for erc in sorted(set().union(*roles_by_user.values())):
        status, role = liferay.get(f"{USER_API}/roles/by-external-reference-code/{quote(erc)}")
        if status != 200:
            continue
        role = lda_roles.normalize(liferay, role)
        actions = {}
        for permission in role.get("rolePermissions") or []:
            name = permission.get("resourceName", "")
            name = add_resources.get(name, name)
            if name.startswith(OBJECT_ENTRY_PREFIX) and name in definitions and int(permission.get("scope", 0)) == 1:
                actions.setdefault(name, set()).update(permission.get("actionIds") or [])
        granted[erc] = actions
    problems = []
    reads = AdminReads(liferay)
    for email, role_ercs in sorted(roles_by_user.items()):
        merged = {}
        for erc in role_ercs:
            for name, actions in granted.get(erc, {}).items():
                merged.setdefault(name, set()).update(actions)
        as_user = liferay.as_user(email, data["password"])
        for name, actions in sorted(merged.items()):
            definition = definitions[name]
            if actions & {"VIEW", "ADD_OBJECT_ENTRY"}:
                problems += picklist_problems(as_user, email, definition)
            if "VIEW" not in actions:
                continue
            files = [f["name"] for f in definition.get("objectFields") or [] if f.get("businessType") == "Attachment"]
            for path, where, total in reads.listings(definition):
                status, rows = as_user.get(path)
                seen = rows.get("totalCount", 0) if status == 200 and isinstance(rows, dict) else 0
                if status != 200 or (total and not seen):
                    problems.append(  # builder-only
                        f"user '{email}' may view {definition['name']} entries{where} through its roles but reads "
                        + (f"HTTP {status}" if status != 200 else f"0 of {total}")
                    )
                    continue
                if "DOWNLOAD_FILE" in actions and files:
                    problems += download_problems(email, definition, files, rows)
    return problems


class AdminReads:
    """The admin's side of the view check: which listings to read as the user, and how many entries the admin sees in
    each. Reads and notes happen once per object, whatever the number of users."""

    def __init__(self, liferay):
        self.liferay = liferay
        self.cache = {}
        self.spaces = None

    def listings(self, definition):
        """(path, where, admin total) for each listing of the object's entries the user should read."""
        name = definition["className"]
        if name not in self.cache:
            self.cache[name] = self._listings(definition)
        return self.cache[name]

    def _listings(self, definition):
        rest, label = definition["restContextPath"], definition["name"]
        if definition.get("scope") != "depot":
            total = self._total(f"{rest}?pageSize=20", label, "")
            return [] if total is None else [(f"{rest}?pageSize=20", "", total)]
        result = []
        for space in self._spaces():
            path = f"{rest}/scopes/{quote(space)}?pageSize=20"
            total = self._total(path, label, f" in Space '{space}'")
            if total:
                result.append((path, f" in Space '{space}'", total))
        if not result and self.spaces:
            print(f"Note: no Space holds {label} entries the admin can read; whether users see them was not checked.")
        return result

    def _total(self, path, label, where):
        status, rows = self.liferay.get(path)
        if status != 200 or not isinstance(rows, dict):
            print(
                f"Note: whether users see {label} entries{where} could not be checked: the admin's own read of "
                f"{path} answers HTTP {status}."
            )
            return None
        return rows.get("totalCount", 0)

    def _spaces(self):
        if self.spaces is None:
            status, listing = self.liferay.get(f"{SPACES}?pageSize=500")
            if status != 200 or not isinstance(listing, dict):
                print(f"Note: the Spaces cannot be listed (HTTP {status}); CMS content views were not checked.")
                self.spaces = []
            else:
                self.spaces = sorted(
                    s["externalReferenceCode"] for s in listing.get("items", []) if s.get("externalReferenceCode")
                )
        return self.spaces


def download_problems(email, definition, files, rows):
    """Where a role may download files, the first entry with attachments carries a download link for each (#4)."""
    for entry in rows.get("items", []):
        attached = [entry[f] for f in files if isinstance(entry.get(f), dict)]
        if attached:
            if not all((a.get("link") or {}).get("href") for a in attached):
                return [  # builder-only
                    f"user '{email}' may download {definition['name']} attachments but gets no download link "
                    f"(entry {entry.get('id')})"
                ]
            break
    return []


def picklist_problems(as_user, email, definition):
    """A user who may view or add an object's entries must read the picklists of its fields, or forms and custom
    elements offer no options (#285)."""
    problems = []
    picklists = sorted(
        {
            f["listTypeDefinitionExternalReferenceCode"]
            for f in definition.get("objectFields") or []
            if f.get("businessType") in PICKLIST_TYPES and f.get("listTypeDefinitionExternalReferenceCode")
        }
    )
    for picklist in picklists:
        status, _ = as_user.get(f"{LIST_TYPES}/by-external-reference-code/{quote(picklist)}/list-type-entries")
        if status != 200:
            problems.append(
                f"user '{email}' may use {definition['name']} entries but cannot read its picklist '{picklist}' "
                f"(HTTP {status}): a regular role of the user needs VIEW on "
                "com.liferay.list.type.model.ListTypeDefinition at company scope"
            )
    return problems


if __name__ == "__main__":
    main()
