#!/usr/bin/env python3
"""
Sets the instance's default language, available languages, home URL, name, landing and logout pages from the
instance file, then checks them.

  python <skill_dir>/scripts/deploy_instance_settings.py liferay/instance.json           Deploy and check.
  python <skill_dir>/scripts/deploy_instance_settings.py liferay/instance.json --check   Validate the file offline.
  python <skill_dir>/scripts/deploy_instance_settings.py liferay/instance.json --verify  Check the pages, write nothing.

Run it from the workspace root. The file format is documented in references/INSTANCE_FILE_REFERENCE.md.

Liferay has no headless API for these settings, so the script uses JSON-WS. The languages come first, before any
site exists: the script adds the file's languages to the instance's available ones (the `locales` preference,
through company/update-preferences) and never removes one, then sets the default language with
company/update-display, sending back the time zone it reads first. It reads them from a guest's view of the Guest
site (lda.instance_locale), since Liferay reports them nowhere else. The landing and logout pages go
through company/update-preferences, which changes only the keys it sends and keeps every other instance setting.
The home URL goes through company/update-company, Liferay's only remote call for it: that call also writes the
instance name and the legal details, which Liferay does not report (JSON-WS returns them as null, verified on
2026.Q4), so the script sends the file's name, empty legal details, and the virtual host and mail domain it reads
first. Liferay offers no remote way to read these values back, so the script checks what a guest sees instead:
each target page answers, and '/' shows the home page with the instance name in its title. A page that does not
exist yet only gives a warning (pages are often built after the site). --verify makes the same checks without
saving anything and fails when a page does not exist or '/' shows something else.
"""

import argparse
import html
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import instance_locale, tls
from lda.languages import language_code, language_id
from lda.rest import Liferay, error_text

PATH = re.compile(r"^/[A-Za-z0-9/_~.-]*$")
SETTINGS = {
    "landingPage": "default.landing.page.path",  # where users land after signing in
    "logoutPage": "default.logout.page.path",  # where users land after signing out
}
LOCALE = ("defaultLanguage", "languages")
LANGUAGE = re.compile(r"^[a-z]{2,3}(-[A-Za-z0-9]{2,8})+$")
# Written together by company/update-company, never one without the other: Liferay can't report either.
COMPANY = ("homeUrl", "name")
PORTAL_INSTANCES = "/o/headless-portal-instances/v1.0/portal-instances"
SITES = "/o/headless-admin-site/v1.0/sites"
SPACES = "/o/headless-asset-library/v1.0/asset-libraries"
TITLE = re.compile(r"<title>(.*?)</title>", re.S | re.I)


def validate(data):
    problems = []
    if not isinstance(data, dict):
        return {}, ["file: must be a JSON object"]
    allowed = sorted([*SETTINGS, *COMPANY, *LOCALE])
    for key in data:
        if key not in SETTINGS and key not in COMPANY and key not in LOCALE:
            problems.append(f"file: unknown property '{key}' (allowed: {allowed})")
    values = {}
    for key, preference in SETTINGS.items():
        if key not in data:
            continue
        value = data[key]
        if value == "":
            values[preference] = ""  # an empty value resets the setting to Liferay's default
        elif not isinstance(value, str) or not PATH.match(value) or "//" in value:
            problems.append(
                f"{key}: must be a path on this instance such as '/web/acme/home', or \"\" for Liferay's default"
            )
        else:
            values[preference] = value
    locale = locale_values(data, problems)
    if locale:
        values["locale"] = locale
    if ("homeUrl" in data) != ("name" in data):
        problems.append(  # builder-only
            "homeUrl, name: set both or neither; Liferay writes the home URL and the instance name in one call"
        )
    elif "homeUrl" in data:
        home = data["homeUrl"]
        if home != "" and (not isinstance(home, str) or not PATH.match(home) or "//" in home):
            problems.append(  # builder-only
                "homeUrl: must be a path on this instance such as '/web/acme/home', or \"\" for Liferay's default"
            )
        name = data["name"]
        if not isinstance(name, str) or not name.strip() or len(name) > 100 or name != name.strip():
            problems.append(
                "name: must be the instance name, 1 to 100 characters without leading or trailing spaces"
            )  # builder-only
        else:
            values["company"] = {"homeURL": home, "name": name}
    if not values and not problems:
        problems.append(f"file: sets nothing; use one of {allowed}")
    return values, problems


def locale_values(data, problems):
    """The languages the file sets, as {"default": language ID or None, "languages": [language IDs]}, or None."""
    if not any(key in data for key in LOCALE):
        return None
    codes = []
    default = data.get("defaultLanguage")
    if "defaultLanguage" in data:
        if isinstance(default, str) and LANGUAGE.match(default) and instance_locale.known(default):
            codes.append(default)
        else:
            problems.append(
                "defaultLanguage: [space-site-management.bcp47-languages] must be a language code Liferay knows, "
                "such as 'de-DE'"
            )
            default = None
    languages = data.get("languages", [])
    if not isinstance(languages, list) or not all(
        isinstance(code, str) and LANGUAGE.match(code) and instance_locale.known(code) for code in languages
    ):
        problems.append(
            "languages: [space-site-management.bcp47-languages] must be a list of language codes Liferay knows, "
            "such as ['de-DE', 'nl-NL']"
        )
        languages = []
    for code in languages:
        if language_id(code) not in [language_id(c) for c in codes]:
            codes.append(code)
    return {"default": language_id(default) if default else None, "languages": [language_id(c) for c in codes]}


def read_locale(liferay):
    state = instance_locale.read(liferay)
    if not state:
        sys.exit(  # builder-only
            f"Error: cannot read the instance's languages: the Guest site ({instance_locale.GUEST_SITE}) does not "
            "show a guest its default language. Is the instance running, and does the Guest site have a public page?"
        )
    return state


def update_locale(liferay, company_id, wanted):
    """Adds the file's languages to the instance's available ones (never removes one: Liferay's own items and the
    users may use them) and sets the default language. JSON-WS: no headless API covers these settings."""
    default, available, time_zone = read_locale(liferay)
    missing = [lang for lang in wanted["languages"] if lang not in available]
    if missing:
        status, data = liferay.jsonws(
            "company/update-preferences",
            companyId=company_id,
            unicodeProperties=json.dumps({"locales": ",".join(available + missing)}),
        )
        if status != 200:
            sys.exit(
                f"Error: Liferay rejected the available languages (HTTP {status}): {error_text(data)}"
            )  # builder-only
        print(f"Instance languages added: {', '.join(language_code(lang) for lang in missing)}.")
    if wanted["default"] and wanted["default"] != default:
        status, data = liferay.jsonws(
            "company/update-display", companyId=company_id, languageId=wanted["default"], timeZoneId=time_zone or "UTC"
        )
        if status != 200:
            sys.exit(
                f"Error: Liferay rejected the default language (HTTP {status}): {error_text(data)}"
            )  # builder-only
        print(f"Instance default language: {language_code(default)} -> {language_code(wanted['default'])}.")


def locale_problems(liferay, values):
    """The file's languages compared with what the Guest site shows a guest; both modes use it."""
    wanted = values.get("locale")
    if not wanted:
        return []
    default, available, _ = read_locale(liferay)
    problems = []
    if wanted["default"] and default != wanted["default"]:
        problems.append(  # builder-only
            f"defaultLanguage is {language_code(default)!r}, expected {language_code(wanted['default'])!r}"
        )
    lacking = [language_code(lang) for lang in wanted["languages"] if lang not in available]
    if lacking:
        problems.append(f"languages: the instance does not offer {', '.join(lacking)}")  # builder-only
    return problems


def page_status(liferay, path):
    """HTTP status of a page as a guest, without following redirects (a private page redirects to sign in)."""
    return guest_page(liferay, path)[0]


def guest_page(liferay, path):
    """(HTTP status, page title) of a page as a guest, without following redirects; the title is None when the
    page has none or did not answer 200."""

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None

    opener = urllib.request.build_opener(NoRedirect, urllib.request.HTTPSHandler(context=tls.context_for(liferay.host)))
    try:
        with opener.open(liferay.host + path, timeout=60) as response:
            match = TITLE.search(response.read().decode("utf-8", "replace"))
            return response.status, html.unescape(match.group(1)).strip() if match else None
    except urllib.error.HTTPError as error:
        return error.code, None
    except urllib.error.URLError as error:
        sys.exit(f"Error: cannot reach Liferay at {liferay.host} ({error.reason}). Is the instance running?")


def page_answers(liferay, values):
    """(setting, path, HTTP status) of each target page the file sets, asked as a guest. Both modes use it."""
    answers = [
        (key, values[preference], page_status(liferay, values[preference]))
        for key, preference in SETTINGS.items()
        if values.get(preference)
    ]
    home = values.get("company", {}).get("homeURL")
    return answers + ([("homeUrl", home, page_status(liferay, home))] if home else [])


def home_problems(liferay, values):
    """What a guest sees at '/' compared with the file: the home page (same title) and the instance name at the end
    of the title. Returns (problems, warnings). When the home page does not answer a guest yet (pages are often
    built after the instance settings), '/' can't be compared: a warning only."""
    company = values.get("company")
    if not company:
        return [], []
    name = company["name"]
    home_title = None
    if company["homeURL"]:
        home_status, home_title = guest_page(liferay, company["homeURL"])
        if home_status != 200 or not home_title:
            return [], [
                f"homeUrl '{company['homeURL']}' answers HTTP {home_status} to a guest, so '/' was not compared with "
                "it; deploy the file again once the page exists and is public"
            ]
    status, root_title = guest_page(liferay, "/")
    if status != 200 or not root_title:
        return [f"'/' answers HTTP {status} without a page title, expected a page"], []  # builder-only
    problems = []
    if home_title and home_title != root_title:
        problems.append(f"homeUrl: '/' shows {root_title!r}, expected the home page {home_title!r}")  # builder-only
    if not root_title.endswith(f" - {name}") and root_title != name:
        problems.append(
            f"instance name: '/' has the title {root_title!r}, expected it to end with {name!r}"
        )  # builder-only
    return problems, []


def name_clash(liferay, name):
    """The site or Space that already has the instance name: Liferay refuses an instance name that a site or Space
    (both are groups) has exactly, with HTTP 500 and an empty body (CompanyNameException, verified on 2026.Q4)."""
    for collection, label in ((SITES, "site"), (SPACES, "Space")):
        page = 1
        while True:
            status, data = liferay.get(f"{collection}?pageSize=200&page={page}")
            if status != 200 or not isinstance(data, dict):
                break
            for item in data.get("items") or []:
                if item.get("name") == name:
                    return f"{label} '{item.get('externalReferenceCode')}'"
            if page >= (data.get("lastPage") or 1):
                break
            page += 1
    return None


def update_company(liferay, company_id, company):
    """Sets the home URL and the instance name. JSON-WS company/update-company is Liferay's only remote call for the
    home URL; it also writes the virtual host and mail domain (sent back as read), the logo (kept: hasLogo without
    new bytes) and the legal details, which Liferay does not report and which a demo instance does not use: they
    are cleared."""
    clash = name_clash(liferay, company["name"])
    if clash:
        sys.exit(
            f"Error: [space-site-management.instance-name-unique] the instance name '{company['name']}' is the name "
            f"of {clash}; Liferay refuses an instance name that a site or Space has. Choose another name."
        )
    status, stored = liferay.jsonws("company/get-company-by-id", companyId=company_id)
    if status != 200 or not isinstance(stored, dict):
        sys.exit(f"Error: cannot read the instance (HTTP {status}): {error_text(stored)}")  # builder-only
    status, instances = liferay.get(f"{PORTAL_INSTANCES}?pageSize=-1")
    if status != 200 or not isinstance(instances, dict):
        sys.exit(
            f"Error: cannot read the instance's virtual host (HTTP {status}): {error_text(instances)}"
        )  # builder-only
    host = next(
        (i.get("virtualHost") for i in instances.get("items") or [] if str(i.get("companyId")) == str(company_id)),
        None,
    )
    if not host:
        sys.exit(
            f"Error: the portal instances API does not report the virtual host of instance {company_id}."
        )  # builder-only
    form = {
        "companyId": str(company_id),
        "virtualHost": host,
        "mx": stored.get("mx") or "",
        "homeURL": company["homeURL"],
        "hasLogo": "true",
        "-logoBytes": "",  # JSON-WS: null, so the stored logo stays
        "name": company["name"],
        **dict.fromkeys(
            ("legalName", "legalId", "legalType", "sicCode", "tickerSymbol", "industry", "type", "size"), ""
        ),
    }
    status, data = liferay.request("POST", "/api/jsonws/company/update-company", form=form)
    if status != 200:
        sys.exit(
            f"Error: Liferay rejected the home URL and instance name (HTTP {status}): {error_text(data)}"
        )  # builder-only


def deploy(liferay, values):
    status, user = liferay.jsonws("user/get-current-user")
    if status != 200 or not isinstance(user, dict):
        sys.exit(f"Error: cannot read the current user (HTTP {status}): {error_text(user)}")
    company = user["companyId"]
    if values.get("locale"):
        update_locale(liferay, company, values["locale"])
    preferences = {k: v for k, v in values.items() if k not in ("company", "locale")}
    changed = {k: v for k, v in preferences.items() if v}
    reset = [k for k, v in preferences.items() if not v]
    if changed:
        status, data = liferay.jsonws(
            "company/update-preferences", companyId=company, unicodeProperties=json.dumps(changed)
        )
        if status != 200:
            sys.exit(f"Error: Liferay rejected the instance settings (HTTP {status}): {error_text(data)}")
    if reset:
        status, data = liferay.jsonws("company/remove-preferences", companyId=company, keys=json.dumps(reset))
        if status != 200:
            sys.exit(f"Error: Liferay rejected resetting {reset} (HTTP {status}): {error_text(data)}")
    if values.get("company"):
        update_company(liferay, company, values["company"])
    warnings = []
    for key, path, code in page_answers(liferay, values):
        if code == 404:
            warnings.append(
                f"{key} '{path}' does not exist yet (HTTP 404): it works once that page is deployed; check the path if it should exist"
            )
        elif code >= 400:
            warnings.append(f"{key} '{path}' answers with HTTP {code}")
    problems, home_warnings = home_problems(liferay, values)
    return company, warnings + home_warnings, locale_problems(liferay, values) + problems


def verify(liferay, data, values, file):
    """--verify: the deploy run's page check without saving the settings; exits 1 when a page does not exist (the
    deploy only warns, since pages are often built after the instance settings)."""
    problems = []
    for key, path, code in page_answers(liferay, values):
        if code == 404:
            problems.append(f"{key} '{path}': the page answers HTTP 404, expected an existing page")  # builder-only
        elif code >= 400:
            # A private page answers 403 or sends guests to sign in: it exists
            print(f"Warning: {key} '{path}' answers with HTTP {code}")
    home, home_warnings = home_problems(liferay, values)
    problems += locale_problems(liferay, values) + home
    for warning in home_warnings:
        print(f"Warning: {warning}")
    if problems:
        print(f"Error: the instance settings differ from the file in {len(problems)} point(s):")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    print(
        f"The instance settings match {file} ({shown_settings(data)}). Nothing was changed. Liferay does not report "
        "the stored values, so what a guest sees was checked."
    )


def shown_settings(data):
    return ", ".join(
        f"{key} {data[key] or '(Liferay default)'}" for key in [*LOCALE, *COMPANY, *SETTINGS] if key in data
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", help="the instance file (liferay/instance.json)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="validate the file offline, without Liferay")
    mode.add_argument("--verify", action="store_true", help="check the pages the file sets and write nothing")
    args = parser.parse_args()
    try:
        data = json.loads(Path(args.file).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        sys.exit(f"Error: cannot read {args.file}: {error}")
    values, problems = validate(data)
    if problems:
        print(f"Error: {args.file} has {len(problems)} problem(s):")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    if args.check:
        print(f"OK: {args.file} is valid ({len(values)} setting(s)). Liferay was not contacted.")
        return
    if args.verify:
        verify(Liferay(), data, values, args.file)
        return
    company, warnings, problems = deploy(Liferay(), values)
    for warning in warnings:
        print(f"Warning: {warning}")
    if problems:
        print(f"Error: the instance settings were sent but do not match the file in {len(problems)} point(s):")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    print(f"Instance settings (company {company}) saved and checked: {shown_settings(data)}.")


if __name__ == "__main__":
    main()
