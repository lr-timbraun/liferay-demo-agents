"""Unit tests for lib/lda/microservices.py's wire_addresses (#142): public address for browsers, internal for Liferay."""

import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "lib"))
from lda.microservices import wire_addresses  # noqa: E402

PID = "com.liferay.client.extension.type.configuration.CETConfiguration"


def config():
    return {
        f"{PID}~acme-oaua": {
            "type": "oAuthApplicationUserAgent",
            ".serviceAddress": "localhost:8000",
            ".serviceScheme": "http",
            "homePageURL": "$[conf:.serviceScheme]://$[conf:.serviceAddress]",
        },
        f"{PID}~acme-triage": {
            "type": "objectAction",
            "oAuth2ApplicationExternalReferenceCode": "acme-oaua",
            "resourcePath": "/claims/triage",
        },
        f"{PID}~acme-approve": {
            "type": "workflowAction",
            "oAuth2ApplicationExternalReferenceCode": "acme-oaua",
            "resourcePath": "https://elsewhere.example/approve",
        },
        f"{PID}~acme-css": {"type": "globalCSS", "url": "global.css"},
    }


def test_wire_addresses():
    wired = config()
    changed = wire_addresses(wired, "acme.test.demo", "demo-acme:8000")
    assert changed == ["acme-triage"]
    app = wired[f"{PID}~acme-oaua"]
    assert (app[".serviceAddress"], app[".serviceScheme"]) == ("acme.test.demo", "https")
    assert wired[f"{PID}~acme-triage"]["resourcePath"] == "http://demo-acme:8000/claims/triage"
    assert wired[f"{PID}~acme-approve"]["resourcePath"] == "https://elsewhere.example/approve"
    assert wired[f"{PID}~acme-css"] == config()[f"{PID}~acme-css"]


def test_wire_addresses_is_idempotent():
    wired = config()
    wire_addresses(wired, "acme.test.demo", "demo-acme:8000")
    again = {k: dict(v) for k, v in wired.items()}
    assert wire_addresses(again, "acme.test.demo", "demo-acme:8000") == []
    assert again == wired


def test_wire_addresses_gives_a_payment_integration_the_container_address():
    wired = {
        f"{PID}~pay-oaua": {
            "type": "oAuthApplicationUserAgent",
            ".serviceAddress": "localhost:8000",
            ".serviceScheme": "http",
        },
        f"{PID}~pay-provider": {
            "type": "commercePaymentIntegration",
            "key": "pay-provider",
            "oAuth2ApplicationExternalReferenceCode": "pay-oaua",
            "paymentIntegrationType": 3,
        },
    }
    assert wire_addresses(wired, "pay.test.demo", "demo-pay:8000") == []
    app = wired[f"{PID}~pay-oaua"]
    assert (app[".serviceAddress"], app[".serviceScheme"]) == ("demo-pay:8000", "http")
    assert "resourcePath" not in wired[f"{PID}~pay-provider"]


DESCRIPTOR = """acme-oaua:
    name: ACME
    type: oAuthApplicationUserAgent
acme-amount-limit:
    allowedObjectDefinitionNames:
        -   C_Claim
    name: ACME Amount Limit
    oAuth2ApplicationExternalReferenceCode: acme-oaua
    resourcePath: /claims/validate
    type: objectValidationRule
"""
RULE = {
    "object": "ACME_CLAIM",
    "externalReferenceCode": "ACME_CLAIM_AMOUNT_LIMIT",
    "label": {"en-US": "Claim amount limit"},
    "rule": "acme-amount-limit",
    "errorMessage": {"en-US": "Too high."},
}


def test_validation_rules_pass():
    from lda.microservices import validation_rule_problems

    assert validation_rule_problems([RULE], DESCRIPTOR) == []


@pytest.mark.parametrize(
    ("rules", "expected"),
    [
        ([{**RULE, "rule": "acme-oaua"}], "is not an objectValidationRule"),
        ([{**RULE, "object": "acme_claim"}], "the object ERC is required"),
        ([{k: v for k, v in RULE.items() if k != "errorMessage"}], "Liferay shows it when the service answers false"),
        ([RULE, RULE], "is used twice"),
        ([{**RULE, "message": "x"}], "unknown keys ['message']"),
        ({}, "must be a list"),
    ],
)
def test_validation_rule_problems(rules, expected):
    from lda.microservices import validation_rule_problems

    assert any(expected in p for p in validation_rule_problems(rules, DESCRIPTOR))


def test_validation_rule_body():
    from lda.microservices import validation_rule_body

    body = validation_rule_body(RULE)
    assert body["engine"] == "function#acme-amount-limit"
    assert body["errorLabel"] == {"en_US": "Too high."} and body["name"] == {"en_US": "Claim amount limit"}
    assert body["outputType"] == "fullValidation" and body["externalReferenceCode"] == "ACME_CLAIM_AMOUNT_LIMIT"
