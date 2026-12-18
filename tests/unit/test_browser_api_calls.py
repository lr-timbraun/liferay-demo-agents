"""Unit tests for the API calls a scene test step records (#282): which responses count as API calls, how query
values and bodies are redacted, and how failed calls reach results.json and the test report."""

import json
import pathlib
import sys
import types

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))
from lda import browser as lb  # noqa: E402
from lda import scene as sc  # noqa: E402

HOST = "https://acme.demo"
JWT = "eyJhbGciOiJSUzI1NiJ9.eyJzdWIiOiIyMDEyMyJ9.c2lnbmF0dXJl"


class FakeResponse:
    def __init__(self, url, status, method="GET", body=None, resource="fetch", reply=b"", start=42.4):
        self.url = url
        self.status = status
        self._reply = reply
        self.request = types.SimpleNamespace(
            url=url, method=method, resource_type=resource, post_data_buffer=body, timing={"responseStart": start}
        )

    def body(self):
        if isinstance(self._reply, Exception):
            raise self._reply
        return self._reply


def session_with(*responses):
    session = lb.Session(types.SimpleNamespace(timeout=15))
    for response in responses:
        session._request(response.request)
        session._response(response)
    return session


@pytest.mark.parametrize(
    "path, resource",
    [
        ("/o/frontend-js-web/__liferay__/index.js", "script"),
        ("/o/js_resolve_modules", "fetch"),
        ("/o/js/resolved-module/@liferay/frontend-js-react-web", "fetch"),
        ("/o/classic-theme/css/main.css", "stylesheet"),
        ("/o/my-custom-element/static/js/main.4f2a.js", "fetch"),
        ("/o/classic-theme/images/clay/icons.svg", "fetch"),
        ("/o/headless-delivery/v1.0/documents/12/content", "image"),
    ],
)
def test_static_assets_are_no_api_calls(path, resource):
    assert lb.is_static(path, resource)
    assert lb.api_call({"method": "GET", "url": HOST + path, "status": 200, "resource": resource}) is None


def test_api_calls_leave_out_pages_and_static_assets():
    session = session_with(
        FakeResponse(HOST + "/web/acme/claims", 200, resource="document"),
        FakeResponse(HOST + "/o/frontend-js-web/loader.js", 200, resource="script"),
        FakeResponse(HOST + "/o/c/claims/?pageSize=20", 200),
        FakeResponse(HOST + "/o/c/claims/", 201, method="POST", body=b'{"assetId":"PUMP-704B"}'),
    )
    assert session.api_calls() == [
        {"method": "GET", "path": "/o/c/claims/?pageSize=20", "status": 200, "ms": 42, "bytes": 0},
        {"method": "POST", "path": "/o/c/claims/", "status": 201, "ms": 42, "bytes": 23},
    ]


def test_api_calls_since_a_mark():
    session = session_with(FakeResponse(HOST + "/o/c/claims/", 200))
    mark = session.mark()
    later = FakeResponse(HOST + "/o/c/assets/", 200)
    session._request(later.request)
    session._response(later)
    assert [c["path"] for c in session.api_calls(mark)] == ["/o/c/assets/"]


def test_a_call_belongs_to_the_step_that_made_it():
    """A slow answer that arrives during the next step still counts for the step whose request it was."""
    session = lb.Session(types.SimpleNamespace(timeout=15))
    slow = FakeResponse(HOST + "/o/c/claims/", 201, method="POST", body=b"{}")
    step_one = session.mark()
    session._request(slow.request)
    assert session.api_calls(step_one)[0]["status"] is None  # no answer yet when step one ends
    step_two = session.mark()
    session._response(slow)
    assert session.api_calls(step_one)[0]["status"] == 201
    assert session.api_calls(step_two) == []


def test_a_request_that_failed_without_an_answer():
    session = lb.Session(types.SimpleNamespace(timeout=15))
    broken = FakeResponse(HOST + "/o/c/claims/", 0)
    broken.request.failure = "net::ERR_CONNECTION_RESET"
    session._request(broken.request)
    session._request_failed(broken.request)
    (call,) = session.api_calls()
    assert call["error"] == "net::ERR_CONNECTION_RESET" and lb.failed_call(call)
    assert lb.describe_call(call) == "GET /o/c/claims/ failed: net::ERR_CONNECTION_RESET"


def test_query_values_that_carry_secrets_are_replaced():
    path = lb.api_path(HOST + "/o/c/claims/?p_auth=Xk2dE9aq&pageSize=20&access_token=abc&code=4711&search=pump+704")
    assert path == "/o/c/claims/?p_auth=***&pageSize=20&access_token=***&code=***&search=pump%20704"


def test_a_failed_call_gets_redacted_bodies():
    request = json.dumps({"assetId": "PUMP-704B", "password": "Acme-Demo-2026", "apiKey": 12345}).encode()
    reply = json.dumps({"status": "BAD_REQUEST", "title": "Asset ID is invalid", "token": JWT}).encode()
    session = session_with(FakeResponse(HOST + "/o/c/claims/", 400, method="POST", body=request, reply=reply))
    (call,) = session.api_calls()
    assert call["status"] == 400 and call["bytes"] == len(request)
    assert call["request_body"] == '{"assetId": "PUMP-704B", "password": "***", "apiKey": "***"}'
    assert '"title": "Asset ID is invalid"' in call["response_body"]
    assert "Acme-Demo-2026" not in json.dumps(call) and JWT not in json.dumps(call)


def test_a_passed_call_gets_no_bodies():
    session = session_with(FakeResponse(HOST + "/o/c/claims/", 200, method="POST", body=b'{"a":1}', reply=b"{}"))
    assert "request_body" not in session.api_calls()[0]


def test_an_oauth2_call_never_gets_bodies():
    session = session_with(
        FakeResponse(
            HOST + "/o/oauth2/token", 400, method="POST", body=b"grant_type=x&client_secret=s3cr3t", reply=b"x"
        )
    )
    (call,) = session.api_calls()
    assert call == {"method": "POST", "path": "/o/oauth2/token", "status": 400, "ms": 42, "bytes": 33}


def test_a_body_that_is_gone_is_left_empty():
    session = session_with(FakeResponse(HOST + "/o/c/claims/", 500, reply=RuntimeError("No resource")))
    assert session.api_calls()[0]["response_body"] == ""


@pytest.mark.parametrize(
    "text, expected",
    [
        ("grant_type=password&username=anna&password=Acme-1&client_secret=xyz", "grant_type=password&username=anna&password=***&client_secret=***"),
        ('{"refresh_token": "abc", "expires_in": 600}', '{"refresh_token": "***", "expires_in": 600}'),
        ("Authorization: Bearer abc.def-ghi", "Authorization: Bearer ***"),
        (f"the token {JWT} expired", "the token *** expired"),
        ('{"p_auth":"Xk2dE9aq","zipcode":"80331"}', '{"p_auth":"***","zipcode":"80331"}'),
    ],
)  # fmt: skip
def test_redact(text, expected):
    assert lb.redact(text) == expected


def test_excerpt_is_short_and_on_one_line():
    text = lb.excerpt(b"line one\n  line two " + b"x" * 400)
    assert text.startswith("line one line two x") and text.endswith("...") and len(text) == lb.EXCERPT + 3


def test_a_pending_call_is_not_failed():
    call = {"method": "GET", "path": "/o/c/claims/", "status": None, "ms": None, "bytes": 0}
    assert not lb.failed_call(call)
    assert lb.describe_call(call) == "GET /o/c/claims/ had no answer when the step ended"


def test_describe_call():
    call = {"method": "POST", "path": "/o/c/claims/", "status": 400, "ms": 52, "bytes": 9, "response_body": "bad"}
    assert lb.describe_call(call) == "POST /o/c/claims/ answered 400 in 52 ms; response: bad"


def result(step, status, calls):
    return {
        "scene": 1,
        "title": "A",
        "step": step,
        "as": "guest",
        "status": status,
        "seconds": 1.0,
        "problems": ["errors: x"] if status == "failed" else [],
        "screenshot": None,
        "allowed": {},
        "api_calls": calls,
    }


def test_report_shows_failed_calls():
    bad = {"method": "POST", "path": "/o/c/claims/", "status": 400, "ms": 52, "bytes": 9}
    ignored = {"method": "GET", "path": "/o/c/assets/7", "status": 404, "ms": 8, "bytes": 0}
    good = {"method": "GET", "path": "/o/c/claims/", "status": 200, "ms": 30, "bytes": 0}
    results = [result(1, "passed", [good, ignored]), result(2, "failed", [good, bad])]
    text = sc.report(results, "tests/receipts/r", "2026-12-18 10:00:00", HOST)
    assert "  - API call: POST /o/c/claims/ answered 400 in 52 ms" in text
    assert "## Failed API Calls in Passed Steps" in text
    assert "- Step 1: GET /o/c/assets/7 answered 404 in 8 ms" in text
    assert "/o/c/claims/ answered 200" not in text


def test_report_reads_results_without_api_calls():
    old = result(1, "passed", [])
    del old["api_calls"]
    assert "Failed API Calls" not in sc.report([old], "tests/receipts/r", "2026-12-18 10:00:00", HOST)
