"""Unit tests for lib/lda/commerce.py's restore_payment_methods (#24, #393): Liferay deletes a payment integration's
payment method from every channel on each shutdown and redeploy; the catalog file puts it back."""

import json
import pathlib
import sys
import urllib.parse

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "lib"))
from lda import commerce  # noqa: E402

GROUP = 500
CHANNEL_ID = 400


class FakeLiferay:
    """Answers the calls restore_payment_methods makes, with the channel's payment methods kept in memory."""

    def __init__(self, methods, channels=("NW_CHANNEL",)):
        self.methods = dict(methods)
        self.channels = set(channels)
        self.added = []

    def get(self, path):
        return self.request("GET", path)

    def jsonws(self, method_path, **params):
        return self.request("POST", f"/api/jsonws/{method_path}", form=params)

    def request(self, method, path, body=None, form=None):
        if "/channels/by-externalReferenceCode/" in path:
            erc = urllib.parse.unquote(path.rsplit("/", 1)[1])
            return (200, {"id": CHANNEL_ID}) if erc in self.channels else (404, {})
        if "get-commerce-channel" in path:
            return 200, {"companyId": 1}
        if path.endswith("group/get-group"):
            return 200, {"groupId": GROUP}
        if path.endswith("get-commerce-payment-method-group-rels"):
            return 200, [{"paymentIntegrationKey": k, **v} for k, v in self.methods.items()]
        if path.endswith("add-commerce-payment-method-group-rel"):
            self.added.append(form)
            self.methods[form["paymentIntegrationKey"]] = {"commercePaymentMethodGroupRelId": len(self.methods) + 1}
            return 200, {"commercePaymentMethodGroupRelId": len(self.methods)}
        raise AssertionError(f"unexpected call {method} {path}")


def workspace(tmp_path, methods, erc="NW_CHANNEL"):
    folder = tmp_path / "liferay" / "commerce" / "northwind"
    folder.mkdir(parents=True)
    catalog = {"catalog": {"defaultLanguage": "de-DE"}, "channel": {"erc": erc, "paymentMethods": methods}}
    (folder / "catalog.json").write_text(json.dumps(catalog), encoding="utf-8")
    return tmp_path


PROVIDER = {"engine": "nw-pay", "name": "Northwind Pay", "priority": 2}
INVOICE = {"engine": "money-order", "name": "Invoice"}


def test_restores_a_deleted_payment_integration_from_the_catalog_file(tmp_path):
    liferay = FakeLiferay({"money-order": {"commercePaymentMethodGroupRelId": 1}})
    restored, skipped = commerce.restore_payment_methods(liferay, workspace(tmp_path, [INVOICE, PROVIDER]), {"nw-pay"})
    assert restored == ["payment method 'nw-pay' on channel 'NW_CHANNEL'"]
    assert skipped == []
    [form] = liferay.added
    assert form["paymentIntegrationKey"] == "nw-pay"
    assert form["groupId"] == GROUP
    assert json.loads(form["nameMap"]) == {"de_DE": "Northwind Pay"}
    assert form["priority"] == "2"
    assert form["active"] == "true"


def test_leaves_a_present_payment_method_alone(tmp_path):
    liferay = FakeLiferay({"nw-pay": {"commercePaymentMethodGroupRelId": 7}})
    restored, skipped = commerce.restore_payment_methods(liferay, workspace(tmp_path, [PROVIDER]), {"nw-pay"})
    assert (restored, skipped, liferay.added) == ([], [], [])


def test_skips_a_channel_that_is_not_deployed_yet(tmp_path):
    liferay = FakeLiferay({}, channels=())
    restored, skipped = commerce.restore_payment_methods(liferay, workspace(tmp_path, [PROVIDER]), {"nw-pay"})
    assert restored == []
    assert skipped == ["channel 'NW_CHANNEL' (northwind/catalog.json) is not deployed yet"]
    assert liferay.added == []


def test_ignores_catalogs_without_the_integration(tmp_path):
    liferay = FakeLiferay({})
    restored, skipped = commerce.restore_payment_methods(liferay, workspace(tmp_path, [INVOICE]), {"nw-pay"})
    assert (restored, skipped, liferay.added) == ([], [], [])


def test_fails_when_liferay_does_not_keep_the_method(tmp_path):
    class Forgetful(FakeLiferay):
        def request(self, method, path, body=None, form=None):
            status, data = super().request(method, path, body, form)
            if path.endswith("add-commerce-payment-method-group-rel"):
                self.methods.pop(form["paymentIntegrationKey"])
            return status, data

    with pytest.raises(commerce.CommerceError, match="still missing"):
        commerce.restore_payment_methods(Forgetful({}), workspace(tmp_path, [PROVIDER]), {"nw-pay"})
