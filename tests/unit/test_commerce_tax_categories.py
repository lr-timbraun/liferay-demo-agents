"""Unit tests for tax categories where the headless API is read-only (#566): 2026.Q3 and the 2026.Q1 LTS write them
through JSON-WS, found by ERC first because adding an ERC that exists fails."""

import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))

from lda import commerce  # noqa: E402

COMPANY = 20097


def openapi(post):
    operations = {"get": {}, "post": {}} if post else {"get": {}}
    return 200, {"paths": {"/v1.0/tax-categories": operations, "/v1.0/tax-categories/{id}": {"get": {}}}}


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        (openapi(True), True),
        (openapi(False), False),
        ((404, None), True),  # unreadable: keep the usual path, which reports the real error
        ((200, "not json"), True),
    ],
)
def test_tax_categories_writable(answer, expected):
    assert commerce.tax_categories_writable(lambda path: answer) is expected


class JsonwsTaxCategories:
    """The CPTaxCategory JSON-WS service as 2026.Q1.16 LTS answers it."""

    def __init__(self, stored=()):
        self.stored, self.calls = list(stored), []

    def jsonws(self, method, **params):
        action = method.rsplit("/", 1)[1]
        self.calls.append(action)
        if action == "get-cp-tax-categories":
            assert params == {"companyId": COMPANY}
            return 200, self.stored
        if action == "add-cp-tax-category":
            if any(t["externalReferenceCode"] == params["externalReferenceCode"] for t in self.stored):
                return 500, {}
            row = {"CPTaxCategoryId": str(100 + len(self.stored)), "externalReferenceCode": params["externalReferenceCode"],
                   "name": json.loads(params["nameMap"])}  # fmt: skip
            self.stored.append(row)
            return 200, row
        if action == "update-cp-tax-category":
            row = next(t for t in self.stored if t["CPTaxCategoryId"] == str(params["cpTaxCategoryId"]))
            row["name"] = json.loads(params["nameMap"])
            return 200, row
        raise AssertionError(action)


def test_creates_a_new_tax_category():
    api = JsonwsTaxCategories()
    tax_id, verb = commerce.save_tax_category(api, COMPANY, "ACME_TAX_STANDARD", {"en_US": "Standard"}, None)
    assert (tax_id, verb) == (100, "created")
    assert api.calls == ["get-cp-tax-categories", "add-cp-tax-category"]


def test_second_run_updates_instead_of_adding():
    api = JsonwsTaxCategories()
    commerce.save_tax_category(api, COMPANY, "ACME_TAX_STANDARD", {"en_US": "Standard"}, None)
    api.calls.clear()
    tax_id, verb = commerce.save_tax_category(api, COMPANY, "ACME_TAX_STANDARD", {"en_US": "Standard rate"}, None)
    assert (tax_id, verb) == (100, "updated")
    assert api.calls == ["get-cp-tax-categories", "update-cp-tax-category"]
    assert api.stored[0]["name"] == {"en_US": "Standard rate"}


def test_finds_by_erc_only():
    api = JsonwsTaxCategories([{"CPTaxCategoryId": "7", "externalReferenceCode": "OTHER", "name": {}}])
    assert commerce.tax_category_by_erc(api, COMPANY, "ACME_TAX_STANDARD") is None
    assert commerce.tax_category_by_erc(api, COMPANY, "OTHER")["CPTaxCategoryId"] == "7"


def test_unreadable_list_fails():
    class Broken:
        def jsonws(self, method, **params):
            return 403, {"exception": "No permission"}

    with pytest.raises(commerce.CommerceError, match="reading the tax categories failed"):
        commerce.save_tax_category(Broken(), COMPANY, "ACME_TAX_STANDARD", {"en_US": "Standard"}, None)
