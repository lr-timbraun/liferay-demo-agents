"""Unit tests for the list a data set over CMS content reads (#355)."""

import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location(
    "deploy_data_set", ROOT / "skills" / "data-set-creation" / "scripts" / "deploy_data_set.py"
)
deploy = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(deploy)


def data_set(source, check_as=None):
    data = {
        "erc": "ACME_NEWS",
        "label": "News",
        "source": source,
        "columns": [{"field": "headline", "label": "Headline"}],
    }
    if check_as is not None:
        data["checkAs"] = check_as
    return data


class FakeLiferay:
    def get(self, path):
        return 200, {"restContextPath": "/o/c/acmenewses", "name": "AcmeNews", "scope": "site"}


def endpoint(source):
    return deploy.Deployer(FakeLiferay(), data_set(source)).resolve_source()


def test_cms_content_reads_the_approved_list():
    assert endpoint({"structure": "ACME_NEWS", "space": "ACME_SPACE"}) == (
        "/c/acmenewses",
        "/scopes/ACME_SPACE/approved",
        "AcmeNews",
    )


def test_drafts_read_the_full_list():
    source = {"structure": "ACME_NEWS", "space": "ACME_SPACE", "drafts": True}
    assert endpoint(source)[1] == "/scopes/ACME_SPACE"


def test_drafts_false_reads_the_approved_list():
    source = {"structure": "ACME_NEWS", "space": "ACME_SPACE", "drafts": False}
    assert endpoint(source)[1] == "/scopes/ACME_SPACE/approved"


def test_site_scoped_object_is_unchanged():
    assert endpoint({"object": "ACME_TICKET", "site": "ACME_SITE"})[1] == "/scopes/ACME_SITE"


def test_drafts_with_a_guest_who_sees_rows_is_rejected():
    source = {"structure": "ACME_NEWS", "space": "ACME_SPACE", "drafts": True}
    problems = deploy.validate(data_set(source, [{"user": "guest", "sees": True}]))
    assert any("source.drafts" in p for p in problems)


def test_drafts_with_a_guest_who_must_not_see_rows_is_valid():
    source = {"structure": "ACME_NEWS", "space": "ACME_SPACE", "drafts": True}
    assert deploy.validate(data_set(source, [{"user": "guest", "sees": False}])) == []


def test_drafts_must_be_a_boolean():
    problems = deploy.validate(data_set({"structure": "ACME_NEWS", "space": "ACME_SPACE", "drafts": "yes"}))
    assert any("source.drafts" in p for p in problems)


def test_drafts_is_only_for_cms_content():
    problems = deploy.validate(data_set({"object": "ACME_TICKET", "drafts": True}))
    assert any(p.startswith("source:") for p in problems)
