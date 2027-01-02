"""Unit tests for the read-only --verify modes of the space-site-management scripts (#182).

--verify validates the file, runs the deploy run's read-back and writes nothing. The fake client answers GETs from a
table and fails the test on any REST write and on every JSON-WS service except the reads the scripts may use.
"""

import copy
import importlib.util
import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "skills/space-site-management/scripts"


def load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


site_script = load("deploy_site")
menu_script = load("deploy_navigation_menu")
instance_script = load("deploy_instance_settings")


@pytest.fixture(autouse=True)
def no_guest_page(monkeypatch):
    """The instance's languages come from a guest request to the Guest site (#662): none in these tests."""
    monkeypatch.setattr(site_script.instance_locale, "read", lambda liferay: None)
    monkeypatch.setattr(instance_script.instance_locale, "read", lambda liferay: None)


# JSON-WS services that only read: the site's display URL (virtual host) and a Space's group (earlier CMS API)
JSONWS_READS = {"group/get-group-display-url", "group/get-group"}


class ReadOnly:
    """A Liferay client that answers GETs and JSON-WS reads from tables and fails the test on any write."""

    host = "https://liferay.test"

    def __init__(self, answers, jsonws=None):
        self.answers = answers
        self.jsonws_answers = jsonws or {}
        self.calls = []

    def get(self, path, headers=None):
        self.calls.append(("GET", path))
        return self.answers.get(path, (404, {}))

    def request(self, method, path, body=None, **kwargs):
        if method != "GET":
            raise AssertionError(f"--verify wrote to Liferay: {method} {path}")
        return self.get(path)

    def jsonws(self, method_path, **params):
        if method_path not in JSONWS_READS:
            raise AssertionError(f"--verify called a JSON-WS service that is not a read: {method_path}")
        self.calls.append(("JSONWS", method_path))
        return self.jsonws_answers.get(method_path, (404, {}))


# ---- deploy_site.py ---------------------------------------------------------------------------------------------

SITE_FILE = {
    "site": {
        "erc": "ACME_SITE",
        "name": {"en-US": "Acme Industries", "de-DE": "Acme Industrie"},
        "friendlyUrl": "/acme",
        "membershipType": "private",
        "defaultLanguage": "en-US",
        "languages": ["en-US", "de-DE"],
        "virtualHost": "acme.demo",
    },
    "spaces": [
        {
            "erc": "ACME_NEWSROOM",
            "name": {"en-US": "Acme Newsroom"},
            "friendlyUrl": "/acme-newsroom",
            "defaultLanguage": "en-US",
            "languages": ["en-US", "de-DE"],
            "connectedSites": [{"site": "ACME_SITE", "searchable": False}],
        },
        {"erc": "ACME_BRAND_ASSETS", "create": False},
    ],
    "designLibraries": [{"erc": "ACME_DESIGN", "name": "Acme Design"}],
}
SITES = site_script.SITES
SPACES = site_script.SPACES


def site_answers():
    """What Liferay returns for the deployed, unchanged site file (language keys in Liferay's own spellings)."""
    return {
        f"{SITES}/ACME_SITE": (
            200,
            {
                "id": 101,
                "externalReferenceCode": "ACME_SITE",
                "name_i18n": {"en-US": "Acme Industries", "de-DE": "Acme Industrie"},
                "friendlyUrlPath": "/acme",
                "membershipType": "private",
                "defaultLanguageId": "en_US",
                "locales": ["de-DE", "en-US"],
                "dateModified": "2026-12-29T10:00:00Z",
            },
        ),
        f"{SPACES}/ACME_NEWSROOM": (
            200,
            {
                "id": 7,
                "siteId": 201,
                "type": "Space",
                "name_i18n": {"en-US": "Acme Newsroom"},
                "friendlyURL": "/acme-newsroom",
                "settings": {"defaultLanguageId": "en_US", "availableLanguageIds": ["de_DE", "en_US"]},
            },
        ),
        f"{SPACES}/ACME_NEWSROOM/connected-sites?pageSize=200": (
            200,
            {"items": [{"externalReferenceCode": "ACME_SITE", "searchable": False}]},
        ),
        f"{SPACES}/ACME_BRAND_ASSETS": (200, {"id": 8, "siteId": 202, "type": "Space"}),
        f"{SPACES}/ACME_BRAND_ASSETS/connected-sites?pageSize=200": (
            200,
            {"items": [{"externalReferenceCode": "ACME_SITE", "searchable": True}]},
        ),
        f"{SPACES}/ACME_DESIGN": (
            200,
            {"id": 9, "siteId": 203, "type": "DesignLibrary", "name_i18n": {"en-US": "Acme Design"}},
        ),
        f"{SPACES}/ACME_DESIGN/connected-sites?pageSize=200": (
            200,
            {"items": [{"externalReferenceCode": "ACME_SITE", "searchable": True}]},
        ),
    }


DISPLAY_URL = {"group/get-group-display-url": (200, "https://acme.demo/")}


def site_verify(answers=None, jsonws=None, data=None):
    site_body, spaces, problems = site_script.validate(copy.deepcopy(data or SITE_FILE))
    assert list(problems) == []
    client = ReadOnly(site_answers() if answers is None else answers, DISPLAY_URL if jsonws is None else jsonws)
    return site_script.verify(client, site_body, spaces), client


def test_site_verify_matches_without_writing():
    problems, client = site_verify()
    assert problems == []
    assert ("JSONWS", "group/get-group-display-url") in client.calls


def test_site_verify_names_changed_fields():
    answers = site_answers()
    answers[f"{SITES}/ACME_SITE"][1]["name_i18n"]["de-DE"] = "Acme GmbH"
    answers[f"{SPACES}/ACME_NEWSROOM"][1]["friendlyURL"] = "/newsroom"
    answers[f"{SPACES}/ACME_NEWSROOM/connected-sites?pageSize=200"][1]["items"][0]["searchable"] = True
    problems, _ = site_verify(answers)
    assert problems == [
        "site 'ACME_SITE': name (de-DE) is 'Acme GmbH', expected 'Acme Industrie'",
        "space 'ACME_NEWSROOM': friendly URL is '/newsroom', expected '/acme-newsroom'",
        "space 'ACME_NEWSROOM': searchable in site 'ACME_SITE' is True, expected False",
    ]


def test_site_verify_names_languages_and_a_lost_virtual_host():
    answers = site_answers()
    answers[f"{SITES}/ACME_SITE"][1]["locales"] = ["en-US"]
    problems, _ = site_verify(answers, {"group/get-group-display-url": (200, "https://localhost/web/acme")})
    assert problems == [
        "site 'ACME_SITE': languages is ['en-US'], expected ['de-DE', 'en-US']",
        "site 'ACME_SITE': virtual host is 'no virtual host (display URL https://localhost/web/acme)', "
        "expected 'acme.demo'",
    ]


def test_site_verify_reports_missing_items_and_connections():
    answers = site_answers()
    del answers[f"{SPACES}/ACME_DESIGN"]
    answers[f"{SPACES}/ACME_BRAND_ASSETS/connected-sites?pageSize=200"] = (200, {"items": []})
    problems, _ = site_verify(answers)
    assert problems == [
        "space 'ACME_BRAND_ASSETS' is not connected to site 'ACME_SITE'",
        "design library 'ACME_DESIGN' does not exist",
    ]
    problems, _ = site_verify({})
    assert problems[0] == "site 'ACME_SITE' does not exist"


def test_site_verify_ignores_what_liferay_fills_in():
    answers = site_answers()
    # Languages the file does not give, ids and dates are not compared; a map the response leaves out neither
    answers[f"{SITES}/ACME_SITE"][1].update(id=999, dateModified="2027-01-01T00:00:00Z")
    answers[f"{SPACES}/ACME_NEWSROOM"][1]["name_i18n"]["de-DE"] = "Acme Pressebereich"
    del answers[f"{SPACES}/ACME_DESIGN"][1]["name_i18n"]
    assert site_verify(answers)[0] == []


class Prefixed(ReadOnly):
    """Answers a GET by the longest table key the path starts with (for paths with queries built by the script)."""

    def get(self, path, headers=None):
        self.calls.append(("GET", path))
        keys = [key for key in self.answers if path.startswith(key)]
        return self.answers[max(keys, key=len)] if keys else (404, {})


def test_site_verify_reads_signed_in_view_back_without_writing():
    data = copy.deepcopy(SITE_FILE)
    data["spaces"][0]["signedInView"] = False
    answers = site_answers()
    answers.update(
        {
            f"{site_script.OBJECT_DEFINITIONS}?": (
                200,
                {
                    "items": [
                        {
                            "externalReferenceCode": "ACME_NEWS",
                            "className": "com.liferay.object.model.ObjectDefinition#N1",
                            "scope": "depot",
                            "restContextPath": "/o/c/acmenews",
                        }
                    ],
                    "lastPage": 1,
                },
            ),
            f"{site_script.DEFAULT_PERMISSIONS}?": (
                200,
                {
                    "items": [
                        {
                            "id": 5,
                            "classExternalReferenceCode": "ACME_NEWSROOM",
                            "defaultPermissions": json.dumps({"L_CONTENTS": {"Owner": ["VIEW"]}}),
                        }
                    ]
                },
            ),
            "/o/c/acmenews/scopes/ACME_NEWSROOM?": (200, {"items": [{"id": 11, "externalReferenceCode": "N1"}]}),
            "/o/c/acmenews/11/permissions": (200, {"items": [{"roleName": "User", "actionIds": ["VIEW"]}]}),
        }
    )
    _, spaces, _ = site_script.validate(data)
    site_body = site_script.validate(data)[0]
    problems = site_script.verify(Prefixed(answers, DISPLAY_URL), site_body, spaces)
    assert problems == ["space 'ACME_NEWSROOM': 1 item(s) still give User VIEW (ACME_NEWS N1)"]


def site_cli(monkeypatch, tmp_path, client, *args):
    path = tmp_path / "site.json"
    path.write_text(json.dumps(SITE_FILE), encoding="utf-8")
    monkeypatch.setattr(site_script, "Liferay", lambda: client)
    monkeypatch.setattr(sys, "argv", ["deploy_site.py", str(path), *args])
    return path


def test_site_verify_command_line(monkeypatch, tmp_path, capsys):
    path = site_cli(monkeypatch, tmp_path, ReadOnly(site_answers(), DISPLAY_URL), "--verify")
    site_script.main()
    assert f"Site 'ACME_SITE' with 2 Space(s), 1 design library(ies) matches {path}. Nothing was changed." in (
        capsys.readouterr().out
    )
    answers = site_answers()
    answers[f"{SITES}/ACME_SITE"][1]["friendlyUrlPath"] = "/acme-old"
    site_cli(monkeypatch, tmp_path, ReadOnly(answers, DISPLAY_URL), "--verify")
    with pytest.raises(SystemExit) as stop:
        site_script.main()
    assert stop.value.code == 1
    out = capsys.readouterr().out
    assert "Error: site 'ACME_SITE' differs from the file in 1 point(s):" in out
    assert "  - site 'ACME_SITE': friendly URL is '/acme-old', expected '/acme'" in out


def test_site_check_and_verify_exclude_each_other(monkeypatch, tmp_path):
    site_cli(monkeypatch, tmp_path, ReadOnly({}), "--check", "--verify")
    with pytest.raises(SystemExit) as stop:
        site_script.main()
    assert stop.value.code == 2


# ---- deploy_navigation_menu.py ----------------------------------------------------------------------------------

SITE_API = menu_script.SITE_API
MENU_FILE = {
    "site": "ACME_SITE",
    "erc": "ACME_MAIN",
    "name": "Main Navigation",
    "role": "primary",
    "items": [
        {"type": "page", "page": "acme-home"},
        {
            "type": "submenu",
            "label": {"en-US": "About", "de-DE": "Über uns"},
            "children": [
                {
                    "type": "url",
                    "erc": "ACME_MAIN_LINKEDIN",
                    "url": "https://www.example.com/acme",
                    "label": "LinkedIn",
                    "newTab": True,
                }
            ],
        },
    ],
}
MENU_PATH = f"{SITE_API}/ACME_SITE/navigation-menus/ACME_MAIN"


def stored_menu():
    """The menu as Liferay returns it after the deploy: names keyed by language tag, ids and titles filled in."""
    return {
        "id": 55,
        "externalReferenceCode": "ACME_MAIN",
        "name": "Main Navigation",
        "auto": False,
        "navigationType": "Primary",
        "navigationMenuItems": [
            {
                "id": 1,
                "externalReferenceCode": "ACME_MAIN_ACME_HOME",
                "type": "layout",
                "useCustomName": False,
                "name_i18n": {"en-US": "Home"},
                "navigationMenuItemSettings": {
                    "externalReferenceCode": "acme-home",
                    "privatePage": False,
                    "title": "Home",
                },
                "navigationMenuItems": [],
            },
            {
                "id": 2,
                "externalReferenceCode": "ACME_MAIN_ABOUT",
                "type": "node",
                "useCustomName": True,
                "name_i18n": {"en-US": "About", "de-DE": "Über uns"},
                "navigationMenuItems": [
                    {
                        "id": 3,
                        "externalReferenceCode": "ACME_MAIN_LINKEDIN",
                        "type": "url",
                        "useCustomName": True,
                        "name_i18n": {"en-US": "LinkedIn", "de-DE": "LinkedIn"},
                        "navigationMenuItemSettings": {"url": "https://www.example.com/acme", "useNewTab": "true"},
                    }
                ],
            },
        ],
    }


def menu_answers(menu=None):
    return {
        f"{SITE_API}/ACME_SITE": (
            200,
            {"id": 101, "friendlyUrlPath": "/acme", "defaultLanguageId": "en_US", "locales": ["en-US", "de-DE"]},
        ),
        f"{SITE_API}/ACME_SITE/site-pages/acme-home": (200, {"id": 9}),
        MENU_PATH: (200, menu or stored_menu()),
    }


def menu_verify(menu=None, data=None):
    data = copy.deepcopy(data or MENU_FILE)
    assert menu_script.validate(data) == []
    deployer = menu_script.Deployer(ReadOnly(menu_answers(menu)), data)
    deployer.expect()
    return deployer.verify()


def test_menu_verify_matches_without_writing():
    assert menu_verify() == []


def test_menu_verify_names_a_renamed_item():
    menu = stored_menu()
    menu["navigationMenuItems"][1]["name_i18n"]["de-DE"] = "Firma"
    assert menu_verify(menu) == ["item 'ACME_MAIN_ABOUT': name (de-DE) is 'Firma', expected 'Über uns'"]


def test_menu_verify_names_order_targets_and_menu_fields():
    menu = stored_menu()
    menu["name"] = "Navigation"
    menu["navigationType"] = "Secondary"
    menu["navigationMenuItems"][0]["navigationMenuItemSettings"]["externalReferenceCode"] = "acme-start"
    link = menu["navigationMenuItems"][1]["navigationMenuItems"][0]
    link["navigationMenuItemSettings"] = {"url": "https://www.example.com/other", "useNewTab": False}
    assert menu_verify(menu) == [
        "navigation menu 'ACME_MAIN': name is 'Navigation', expected 'Main Navigation'",
        "navigation menu 'ACME_MAIN': role is 'Secondary', expected 'Primary'",
        "item 'ACME_MAIN_ACME_HOME': externalReferenceCode is 'acme-start', expected 'acme-home'",
        "item 'ACME_MAIN_LINKEDIN': url is 'https://www.example.com/other', expected 'https://www.example.com/acme'",
        "item 'ACME_MAIN_LINKEDIN': useNewTab is False, expected True",
    ]
    menu = stored_menu()
    menu["navigationMenuItems"].reverse()
    assert menu_verify(menu) == [
        "navigation menu 'ACME_MAIN': items is ['ACME_MAIN_ABOUT', 'ACME_MAIN_ACME_HOME'], "
        "expected ['ACME_MAIN_ACME_HOME', 'ACME_MAIN_ABOUT']"
    ]


def test_menu_verify_names_a_removed_submenu_item_and_a_changed_type():
    menu = stored_menu()
    menu["navigationMenuItems"][1]["navigationMenuItems"] = []
    menu["navigationMenuItems"][0]["type"] = "url"
    assert menu_verify(menu) == [
        "item 'ACME_MAIN_ACME_HOME': type is 'url', expected 'layout'",
        "item 'ACME_MAIN_ABOUT': items is [], expected ['ACME_MAIN_LINKEDIN']",
    ]


def test_menu_verify_reports_a_missing_menu():
    data = copy.deepcopy(MENU_FILE)
    answers = menu_answers()
    del answers[MENU_PATH]
    deployer = menu_script.Deployer(ReadOnly(answers), data)
    deployer.expect()
    assert deployer.verify() == ["navigation menu 'ACME_MAIN' does not exist on site 'ACME_SITE'"]


def test_menu_verify_command_line(monkeypatch, tmp_path, capsys):
    path = tmp_path / "navigation-menu.json"
    path.write_text(json.dumps(MENU_FILE), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["deploy_navigation_menu.py", str(path), "--verify"])
    monkeypatch.setattr(menu_script, "Liferay", lambda: ReadOnly(menu_answers()))
    menu_script.main()
    assert f"Navigation menu 'ACME_MAIN' on site 'ACME_SITE' matches {path}. Nothing was changed." in (
        capsys.readouterr().out
    )
    menu = stored_menu()
    menu["navigationMenuItems"][1]["navigationMenuItems"][0]["name_i18n"]["en-US"] = "Our LinkedIn"
    monkeypatch.setattr(menu_script, "Liferay", lambda: ReadOnly(menu_answers(menu)))
    with pytest.raises(SystemExit) as stop:
        menu_script.main()
    assert stop.value.code == 1
    out = capsys.readouterr().out
    assert "Error: navigation menu 'ACME_MAIN' differs from the file in 1 point(s):" in out
    assert "  - item 'ACME_MAIN_LINKEDIN': name (en-US) is 'Our LinkedIn', expected 'LinkedIn'" in out


# ---- deploy_instance_settings.py --------------------------------------------------------------------------------


def instance_cli(monkeypatch, tmp_path, pages):
    path = tmp_path / "instance.json"
    path.write_text(json.dumps({"landingPage": "/web/acme/dashboard", "logoutPage": "/web/acme"}), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["deploy_instance_settings.py", str(path), "--verify"])
    monkeypatch.setattr(instance_script, "Liferay", lambda: ReadOnly({}))
    monkeypatch.setattr(instance_script, "page_status", lambda liferay, page: pages[page])
    return path


def test_instance_verify_checks_the_pages_without_writing(monkeypatch, tmp_path, capsys):
    path = instance_cli(monkeypatch, tmp_path, {"/web/acme/dashboard": 302, "/web/acme": 200})
    instance_script.main()
    out = capsys.readouterr().out
    assert f"match {path}" in out
    assert "Nothing was changed." in out


def test_instance_verify_names_a_missing_page(monkeypatch, tmp_path, capsys):
    instance_cli(monkeypatch, tmp_path, {"/web/acme/dashboard": 404, "/web/acme": 403})
    with pytest.raises(SystemExit) as stop:
        instance_script.main()
    assert stop.value.code == 1
    out = capsys.readouterr().out
    assert "Warning: logoutPage '/web/acme' answers with HTTP 403" in out
    assert "Error: the instance settings differ from the file in 1 point(s):" in out
    assert "  - landingPage '/web/acme/dashboard': the page answers HTTP 404, expected an existing page" in out
