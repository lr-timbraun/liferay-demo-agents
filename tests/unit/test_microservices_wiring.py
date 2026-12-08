"""Unit tests for lib/lda/microservices.py's wire_addresses (#142): public address for browsers, internal for Liferay."""

import pathlib
import sys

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
