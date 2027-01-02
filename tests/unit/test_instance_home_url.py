"""Unit tests for the instance's home URL and name (#661): the instance file sets them with company/update-company,
the script checks what a guest sees at '/', and the site script refuses the instance's own hostname as a site's
virtual host before it creates anything.
"""

import importlib.util
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "skills/space-site-management/scripts"


def load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


instance_script = load("deploy_instance_settings")
site_script = load("deploy_site")

INSTANCES = "/o/headless-portal-instances/v1.0/portal-instances?pageSize=-1"
INSTANCE_LIST = (200, {"items": [{"companyId": 42, "virtualHost": "acme.demo"}]})


class Fake:
    """Answers GETs and JSON-WS reads from tables and records every write."""

    host = "https://acme.demo"

    def __init__(self, answers=None, jsonws=None):
        self.answers = answers or {}
        self.jsonws_answers = jsonws or {}
        self.writes = []

    def get(self, path, headers=None):
        return self.answers.get(path, (404, {}))

    def request(self, method, path, body=None, form=None, **kwargs):
        if method == "GET":
            return self.get(path)
        self.writes.append((method, path, form or body))
        return 200, {}

    def jsonws(self, method_path, **params):
        if method_path in self.jsonws_answers:
            return self.jsonws_answers[method_path]
        self.writes.append(("JSONWS", method_path, params))
        return 200, {}


# ---- validation -------------------------------------------------------------------------------------------------


def test_home_url_and_name_go_together():
    for data in ({"homeUrl": "/web/acme/home"}, {"name": "Acme Group"}):
        _, problems = instance_script.validate(data)
        assert any("set both or neither" in p for p in problems)


def test_home_url_and_name_become_one_company_update():
    values, problems = instance_script.validate({"homeUrl": "/web/acme/home", "name": "Acme Group"})
    assert problems == []
    assert values == {"company": {"homeURL": "/web/acme/home", "name": "Acme Group"}}


def test_home_url_must_be_a_path_and_name_not_blank():
    _, problems = instance_script.validate({"homeUrl": "https://acme.demo/home", "name": " "})
    assert any(p.startswith("homeUrl:") for p in problems)
    assert any(p.startswith("name:") for p in problems)


def test_empty_home_url_resets_to_liferay_default():
    values, problems = instance_script.validate({"homeUrl": "", "name": "Acme Group"})
    assert problems == []
    assert values["company"]["homeURL"] == ""


# ---- company/update-company -------------------------------------------------------------------------------------


def company_client(sites=None, spaces=None):
    return Fake(
        {
            INSTANCES: INSTANCE_LIST,
            f"{instance_script.SITES}?pageSize=200&page=1": (200, {"items": sites or [], "lastPage": 1}),
            f"{instance_script.SPACES}?pageSize=200&page=1": (200, {"items": spaces or [], "lastPage": 1}),
        },
        {"company/get-company-by-id": (200, {"companyId": "42", "mx": "acme.com"})},
    )


def test_update_company_keeps_host_mail_domain_and_logo_and_clears_legal_details():
    client = company_client(sites=[{"externalReferenceCode": "ACME_SITE", "name": "Acme Industries"}])
    instance_script.update_company(client, 42, {"homeURL": "/web/acme/home", "name": "Acme Group"})
    [(method, path, form)] = client.writes
    assert (method, path) == ("POST", "/api/jsonws/company/update-company")
    assert form["virtualHost"] == "acme.demo"
    assert form["mx"] == "acme.com"
    assert form["homeURL"] == "/web/acme/home"
    assert form["name"] == "Acme Group"
    assert form["hasLogo"] == "true" and form["-logoBytes"] == ""
    for key in ("legalName", "legalId", "legalType", "sicCode", "tickerSymbol", "industry", "type", "size"):
        assert form[key] == ""


@pytest.mark.parametrize(
    ("sites", "spaces", "holder"),
    [
        ([{"externalReferenceCode": "ACME_SITE", "name": "Acme Group"}], [], "site 'ACME_SITE'"),
        ([], [{"externalReferenceCode": "ACME_NEWS", "name": "Acme Group"}], "Space 'ACME_NEWS'"),
    ],
)
def test_update_company_refuses_a_name_a_site_or_space_has(sites, spaces, holder):
    client = company_client(sites, spaces)
    with pytest.raises(SystemExit) as stop:
        instance_script.update_company(client, 42, {"homeURL": "/web/acme/home", "name": "Acme Group"})
    assert "[space-site-management.instance-name-unique]" in str(stop.value)
    assert holder in str(stop.value)
    assert client.writes == []


# ---- what a guest sees at '/' -----------------------------------------------------------------------------------


def home_check(monkeypatch, pages, home="/web/acme/home", name="Acme Group"):
    monkeypatch.setattr(instance_script, "guest_page", lambda liferay, path: pages[path])
    return instance_script.home_problems(Fake(), {"company": {"homeURL": home, "name": name}})


def test_root_showing_the_home_page_with_the_name_matches(monkeypatch):
    title = (200, "Home - Acme Industries - Acme Group")
    assert home_check(monkeypatch, {"/web/acme/home": title, "/": title}) == ([], [])


def test_root_showing_another_page_or_name_is_a_problem(monkeypatch):
    problems, _ = home_check(
        monkeypatch,
        {"/web/acme/home": (200, "Home - Acme Industries - Acme Group"), "/": (200, "Home - Guest - Liferay")},
    )
    assert any(p.startswith("homeUrl:") for p in problems)
    assert any(p.startswith("instance name:") for p in problems)


def test_home_page_not_built_yet_is_only_a_warning(monkeypatch):
    problems, warnings = home_check(monkeypatch, {"/web/acme/home": (404, None), "/": (404, None)})
    assert problems == []
    assert "answers HTTP 404" in warnings[0]


# ---- the instance's own hostname as a site's virtual host -------------------------------------------------------


SITE_FILE = {
    "site": {
        "erc": "ACME_SITE",
        "name": "Acme Industries",
        "friendlyUrl": "/acme",
        "defaultLanguage": "en-US",
        "languages": ["en-US"],
        "virtualHost": "acme.demo",
    }
}


def site_client():
    return Fake({f"{site_script.PORTAL_INSTANCES}?pageSize=-1": INSTANCE_LIST})


@pytest.mark.parametrize("mode", ["deploy", "verify"])
def test_site_refuses_the_instance_hostname_before_writing(mode):
    site_body, spaces, problems = site_script.validate(SITE_FILE)
    assert list(problems) == []
    client = site_client()
    with pytest.raises(SystemExit) as stop:
        getattr(site_script, mode)(client, site_body, spaces)
    assert "[space-site-management.virtual-host]" in str(stop.value)
    assert "homeUrl" in str(stop.value)
    assert client.writes == []


def test_site_accepts_a_second_hostname():
    site_script.refuse_instance_host(site_client(), "acme-partners.demo")


def test_site_skips_the_check_when_the_instances_api_does_not_answer():
    site_script.refuse_instance_host(Fake(), "acme.demo")


def test_rejected_hostname_names_the_instance_as_holder():
    assert site_script.host_holder(site_client(), "acme.demo") == "the instance itself"
    assert site_script.host_holder(site_client(), "other.demo") is None
