"""Unit tests for lib/lda/microservices.py's wire_addresses, address_problems and home_page_problems (#142, #402,
#398): public address for browsers, internal for Liferay."""

import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "lib"))
from lda.microservices import address_problems, home_page_problems, wire_addresses  # noqa: E402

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


def ldm_deployed():
    """A zip as `ldm deploy` writes it (LDM 2.27.6): public host for the user agent application, container for the
    headless server application and for the user agent application's actions."""
    wired = config()
    wired[f"{PID}~acme-oaua"].update({".serviceAddress": "acme.test.demo", ".serviceScheme": "https"})
    wired[f"{PID}~acme-triage"]["resourcePath"] = "http://demo-acme:8000/claims/triage"
    wired[f"{PID}~acme-oahs"] = {
        "type": "oAuthApplicationHeadlessServer",
        ".serviceAddress": "demo-acme:8000",
        ".serviceScheme": "http",
    }
    wired[f"{PID}~acme-validate"] = {
        "type": "objectValidationRule",
        "oAuth2ApplicationExternalReferenceCode": "acme-oahs",
        "resourcePath": "/claims/validate",
    }
    return wired


def test_address_problems_accepts_what_ldm_writes():
    assert address_problems(ldm_deployed(), "acme.test.demo", "demo-acme:8000") == []


def test_address_problems_accepts_what_wire_addresses_writes():
    wired = config()
    wire_addresses(wired, "acme.test.demo", "demo-acme:8000")
    assert address_problems(wired, "acme.test.demo", "demo-acme:8000") == []


def test_address_problems_finds_an_unwired_zip():
    problems = address_problems(config(), "acme.test.demo", "demo-acme:8000")
    assert any("acme-oaua has the address localhost:8000" in p for p in problems)
    assert any("acme-triage has the relative resourcePath /claims/triage" in p for p in problems)


def test_address_problems_finds_a_payment_application_on_the_public_host():
    deployed = {
        f"{PID}~pay-oaua": {"type": "oAuthApplicationUserAgent", ".serviceAddress": "pay.test.demo"},
        f"{PID}~pay-provider": {
            "type": "commercePaymentIntegration",
            "oAuth2ApplicationExternalReferenceCode": "pay-oaua",
        },
    }
    assert address_problems(deployed, "pay.test.demo", "demo-pay:8000") == [
        "OAuth application pay-oaua has the address pay.test.demo, not demo-pay:8000"
    ]
    deployed[f"{PID}~pay-oaua"].update({".serviceAddress": "demo-pay:8000", ".serviceScheme": "https"})
    assert "uses https" in address_problems(deployed, "pay.test.demo", "demo-pay:8000")[0]


def test_wire_addresses_gives_a_headless_server_application_the_container_address():
    wired = ldm_deployed()
    wired[f"{PID}~acme-oahs"].update({".serviceAddress": "localhost:8000", ".serviceScheme": "http"})
    wire_addresses(wired, "acme.test.demo", "demo-acme:8000")
    app = wired[f"{PID}~acme-oahs"]
    assert (app[".serviceAddress"], app[".serviceScheme"]) == ("demo-acme:8000", "http")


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


def payment_config():
    return {
        f"{PID}~pay-oaua": {"type": "oAuthApplicationUserAgent"},
        f"{PID}~pay-provider": {
            "type": "commercePaymentIntegration",
            "oAuth2ApplicationExternalReferenceCode": "pay-oaua",
        },
    }


def test_home_page_problems_accepts_the_container_over_http(tmp_path):
    (tmp_path / "pay-oaua.oauth2.home.page.uri").write_text("http://demo-pay:8000/\n", encoding="utf-8")
    assert home_page_problems(tmp_path, payment_config(), "demo-pay:8000") == []


def test_home_page_problems_finds_https(tmp_path):
    # A zip built before #394 gave the application https: `demo-pay:8000` is still part of the URL (#398).
    (tmp_path / "pay-oaua.oauth2.home.page.uri").write_text("https://demo-pay:8000", encoding="utf-8")
    assert home_page_problems(tmp_path, payment_config(), "demo-pay:8000") == [
        "Liferay calls the payment integration of OAuth application pay-oaua at https://demo-pay:8000, not "
        "http://demo-pay:8000"
    ]


def test_home_page_problems_finds_a_missing_home_page(tmp_path):
    assert "no home page URL" in home_page_problems(tmp_path, payment_config(), "demo-pay:8000")[0]


def test_home_page_problems_ignores_an_extension_without_a_payment_integration(tmp_path):
    assert home_page_problems(tmp_path, config(), "demo-acme:8000") == []
