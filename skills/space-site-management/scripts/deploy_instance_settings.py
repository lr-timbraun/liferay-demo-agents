#!/usr/bin/env python3
"""
Sets the instance-wide landing and logout pages from the instance file, then checks that the pages exist.

  python <skill_dir>/scripts/deploy_instance_settings.py liferay/instance.json           Deploy and check.
  python <skill_dir>/scripts/deploy_instance_settings.py liferay/instance.json --check   Validate the file offline.

Run it from the workspace root. The file format is documented in references/INSTANCE_FILE_REFERENCE.md.

Liferay has no headless API for these settings, so the script uses the JSON-WS method
company/update-preferences. That call changes only the keys it sends and keeps every other instance setting.
Liferay offers no remote way to read the values back, so the script checks that each target page answers
instead and warns when one does not exist yet (pages are often built after the site).
"""

import argparse
import json
import re
import ssl
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda.rest import Liferay, error_text

PATH = re.compile(r"^/[A-Za-z0-9/_~.-]*$")
SETTINGS = {
    "landingPage": "default.landing.page.path",  # where users land after signing in
    "logoutPage": "default.logout.page.path",  # where users land after signing out
}


def validate(data):
    problems = []
    if not isinstance(data, dict):
        return {}, ["file: must be a JSON object"]
    for key in data:
        if key not in SETTINGS:
            problems.append(f"file: unknown property '{key}' (allowed: {sorted(SETTINGS)})")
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
    if not values and not problems:
        problems.append(f"file: sets nothing; use one of {sorted(SETTINGS)}")
    return values, problems


def page_status(liferay, path):
    """HTTP status of a page as a guest, without following redirects (a private page redirects to sign in)."""

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None

    opener = urllib.request.build_opener(
        NoRedirect, urllib.request.HTTPSHandler(context=ssl._create_unverified_context())
    )
    try:
        with opener.open(liferay.host + path, timeout=60) as response:
            return response.status
    except urllib.error.HTTPError as error:
        return error.code
    except urllib.error.URLError as error:
        sys.exit(f"Error: cannot reach Liferay at {liferay.host} ({error.reason}). Is the instance running?")


def deploy(liferay, values):
    status, user = liferay.jsonws("user/get-current-user")
    if status != 200 or not isinstance(user, dict):
        sys.exit(f"Error: cannot read the current user (HTTP {status}): {error_text(user)}")
    company = user["companyId"]
    changed = {k: v for k, v in values.items() if v}
    reset = [k for k, v in values.items() if not v]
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
    warnings = []
    for key, preference in SETTINGS.items():
        path = values.get(preference)
        if not path:
            continue
        code = page_status(liferay, path)
        if code == 404:
            warnings.append(
                f"{key} '{path}' does not exist yet (HTTP 404): it works once that page is deployed; check the path if it should exist"
            )
        elif code >= 400:
            warnings.append(f"{key} '{path}' answers with HTTP {code}")
    return company, warnings


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", help="the instance file (liferay/instance.json)")
    parser.add_argument("--check", action="store_true", help="validate the file offline, without Liferay")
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
    company, warnings = deploy(Liferay(), values)
    for warning in warnings:
        print(f"Warning: {warning}")
    shown = ", ".join(f"{key} {data[key] or '(Liferay default)'}" for key in SETTINGS if key in data)
    print(f"Instance settings (company {company}) saved: {shown}.")


if __name__ == "__main__":
    main()
