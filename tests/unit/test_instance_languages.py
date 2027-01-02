"""Unit tests for the instance's languages (#662): the instance file sets the default language and adds the demo's
languages, the state is read from a guest's view of the Guest site, and the site script refuses languages the
instance does not offer and sends a name in the instance's default language so Liferay can create the site.
"""

import importlib.util
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "skills/space-site-management/scripts"
sys.path.insert(0, str(ROOT / "lib"))

from lda import instance_locale  # noqa: E402


def load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


instance_script = load("deploy_instance_settings")
site_script = load("deploy_site")

GUEST_PAGE = """<html class="ltr" dir="ltr" lang="en-US"><head>
<link href="https://acme.demo/web/guest" hreflang="en-US" rel="alternate" />
<link href="https://acme.demo/de/web/guest" hreflang="de-DE" rel="alternate" />
<link href="https://acme.demo/nl/web/guest" hreflang="nl-NL" rel="alternate" />
<link href="https://acme.demo/web/guest" hreflang="x-default" rel="alternate" />
<script>Liferay.ThemeDisplay = {getDefaultLanguageId: () => 'en_US', getLanguageId: () => 'en_US',
getTimeZone: () => 'Europe/Berlin'};</script></head></html>"""


class Fake:
    host = "https://acme.demo"

    def __init__(self):
        self.calls = []

    def jsonws(self, method_path, **params):
        self.calls.append((method_path, params))
        return 200, {}


# ---- reading the instance's languages ---------------------------------------------------------------------------


def test_guest_page_gives_default_available_languages_and_time_zone():
    default, available, time_zone = instance_locale.parse(GUEST_PAGE)
    assert default == "en_US"
    assert available == ["en_US", "de_DE", "nl_NL"]
    assert time_zone == "Europe/Berlin"


def test_a_single_language_instance_offers_its_default():
    default, available, _ = instance_locale.parse("<script>getDefaultLanguageId: () => 'de_DE'</script>")
    assert (default, available) == ("de_DE", ["de_DE"])


@pytest.mark.parametrize(("code", "known"), [("de-DE", True), ("pl-PL", True), ("xx-XX", False), ("en-XX", False)])
def test_only_real_language_and_country_pairs_are_known(code, known):
    assert instance_locale.known(code) is known


# ---- the instance file ------------------------------------------------------------------------------------------


def test_default_and_languages_become_one_locale_setting():
    values, problems = instance_script.validate({"defaultLanguage": "de-DE", "languages": ["nl-NL", "de-DE"]})
    assert problems == []
    assert values == {"locale": {"default": "de_DE", "languages": ["de_DE", "nl_NL"]}}


@pytest.mark.parametrize(
    "data", [{"defaultLanguage": "xx-XX"}, {"defaultLanguage": "de_DE"}, {"languages": ["de-DE", "zz-ZZ"]}]
)
def test_unknown_or_malformed_languages_are_refused(data):
    _, problems = instance_script.validate(data)
    assert any("[space-site-management.bcp47-languages]" in p for p in problems)


def test_update_adds_missing_languages_and_keeps_the_time_zone(monkeypatch):
    monkeypatch.setattr(instance_locale, "read", lambda liferay: ("en_US", ["en_US", "de_DE"], "Europe/Berlin"))
    client = Fake()
    instance_script.update_locale(client, 42, {"default": "de_DE", "languages": ["de_DE", "pl_PL"]})
    (prefs, prefs_params), (display, display_params) = client.calls
    assert prefs == "company/update-preferences"
    assert '"locales": "en_US,de_DE,pl_PL"' in prefs_params["unicodeProperties"]
    assert display == "company/update-display"
    assert display_params == {"companyId": 42, "languageId": "de_DE", "timeZoneId": "Europe/Berlin"}


def test_update_changes_nothing_when_the_instance_already_matches(monkeypatch):
    monkeypatch.setattr(instance_locale, "read", lambda liferay: ("de_DE", ["de_DE", "nl_NL"], "UTC"))
    client = Fake()
    instance_script.update_locale(client, 42, {"default": "de_DE", "languages": ["de_DE", "nl_NL"]})
    assert client.calls == []


def test_locale_problems_name_the_default_and_the_missing_languages(monkeypatch):
    monkeypatch.setattr(instance_locale, "read", lambda liferay: ("en_US", ["en_US", "de_DE"], "UTC"))
    problems = instance_script.locale_problems(
        Fake(), {"locale": {"default": "de_DE", "languages": ["de_DE", "pl_PL"]}}
    )
    assert problems == [
        "defaultLanguage is 'en-US', expected 'de-DE'",
        "languages: the instance does not offer pl-PL",
    ]


# ---- the site file ----------------------------------------------------------------------------------------------

SITE_FILE = {
    "site": {
        "erc": "ACME_SITE",
        "name": {"de-DE": "Acme Industrie", "nl-NL": "Acme Industrie"},
        "friendlyUrl": "/acme",
        "defaultLanguage": "de-DE",
        "languages": ["de-DE", "nl-NL"],
    },
    "spaces": [
        {
            "erc": "ACME_NEWS",
            "name": "Acme Nachrichten",
            "friendlyUrl": "/acme-news",
            "defaultLanguage": "de-DE",
            "languages": ["de-DE", "pl-PL"],
            "connectedSites": [{"site": "ACME_SITE", "searchable": True}],
        }
    ],
}


def site_parts():
    site_body, spaces, problems = site_script.validate(SITE_FILE)
    assert list(problems) == []
    return site_body, spaces


def test_site_refuses_languages_the_instance_does_not_offer():
    site_body, spaces = site_parts()
    with pytest.raises(SystemExit) as stop:
        site_script.refuse_unoffered_languages(("de_DE", ["de_DE", "nl_NL"], "UTC"), site_body, spaces)
    assert "[space-site-management.instance-languages]" in str(stop.value)
    assert "pl-PL" in str(stop.value)


def test_site_accepts_languages_the_instance_offers_and_an_unknown_state():
    site_body, spaces = site_parts()
    site_script.refuse_unoffered_languages(("de_DE", ["de_DE", "nl_NL", "pl_PL"], "UTC"), site_body, spaces)
    site_script.refuse_unoffered_languages(None, site_body, spaces)


def test_site_gets_a_name_in_the_instance_default_language():
    site_body, _ = site_parts()
    body = site_script.with_instance_name(("en_US", ["en_US", "de_DE", "nl_NL"], "UTC"), site_body)
    assert body["name_i18n"]["en-US"] == "Acme Industrie"
    assert body["locales"] == site_body["locales"]


def test_site_name_is_unchanged_when_it_has_the_instance_default_language():
    site_body, _ = site_parts()
    assert site_script.with_instance_name(("de_DE", ["de_DE"], "UTC"), site_body) is site_body
