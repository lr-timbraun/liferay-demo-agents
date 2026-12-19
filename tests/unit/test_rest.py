"""Unit tests for lib/lda/rest.py: the Liferay REST client, with urlopen replaced so that nothing is sent (#71)."""

import base64
import io
import json
import pathlib
import sys
import urllib.error

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "lib"))
from lda import rest  # noqa: E402


class FakeResponse:
    def __init__(self, status, raw):
        self.status = status
        self._raw = raw

    def read(self):
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


@pytest.fixture
def liferay(monkeypatch):
    """A client for https://test.demo/ as admin@example.com; .sent lists the requests, .reply sets the answer."""
    monkeypatch.setattr(rest.env, "get_host", lambda: "https://test.demo/")
    monkeypatch.setattr(rest.env, "get_admin_email", lambda: "admin@example.com")
    monkeypatch.setattr(rest.env, "get_admin_password", lambda: "secret")
    sent = []
    reply = {"value": (200, b'{"id": 1}')}

    def urlopen(request, context=None, timeout=None):
        sent.append(request)
        answer = reply["value"]
        if isinstance(answer, Exception):
            raise answer
        return FakeResponse(*answer)

    monkeypatch.setattr(rest.urllib.request, "urlopen", urlopen)
    client = rest.Liferay()
    client.sent = sent
    client.reply = lambda value: reply.update(value=value)
    return client


def auth_of(request):
    header = request.get_header("Authorization")
    return header and base64.b64decode(header[len("Basic ") :]).decode()


def test_a_get_sends_admin_basic_auth_to_the_host(liferay):
    assert liferay.get("/o/headless-admin-user/v1.0/my-user-account") == (200, {"id": 1})
    request = liferay.sent[0]
    assert request.full_url == "https://test.demo/o/headless-admin-user/v1.0/my-user-account"
    assert request.get_method() == "GET"
    assert request.data is None
    assert request.get_header("Accept") == "application/json"
    assert auth_of(request) == "admin@example.com:secret"


def test_a_json_body_is_sent_as_json(liferay):
    liferay.request("POST", "/o/x", body={"name": "Ä"})
    request = liferay.sent[0]
    assert request.get_header("Content-type") == "application/json"
    assert json.loads(request.data) == {"name": "Ä"}


def test_a_form_is_sent_url_encoded(liferay):
    liferay.jsonws("group/get-group", groupId=20121, site=True)
    request = liferay.sent[0]
    assert request.full_url == "https://test.demo/api/jsonws/group/get-group"
    assert request.get_method() == "POST"
    assert request.get_header("Content-type") == "application/x-www-form-urlencoded"
    assert request.data == b"groupId=20121&site=True"


def test_files_are_sent_as_multipart(liferay):
    liferay.request("POST", "/o/upload", files={"file": ("hero.jpg", b"\xff\xd8JPEG", "image/jpeg")})
    request = liferay.sent[0]
    content_type = request.get_header("Content-type")
    assert content_type.startswith("multipart/form-data; boundary=")
    boundary = content_type.split("boundary=")[1]
    assert request.data == (
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="hero.jpg"\r\n'
        "Content-Type: image/jpeg\r\n\r\n".encode()
        + b"\xff\xd8JPEG\r\n"
        + f"--{boundary}--\r\n".encode()
    )


def test_other_users_and_guests(liferay):
    liferay.as_user("demo@example.com", "pw").get("/o/a")
    liferay.as_guest().get("/o/b")
    assert auth_of(liferay.sent[0]) == "demo@example.com:pw"
    assert liferay.sent[1].get_header("Authorization") is None


@pytest.mark.parametrize(
    "raw, expected",
    [(b"", None), (b'{"items": []}', {"items": []}), (b"<html>OK</html>", "<html>OK</html>"), (b"\xff", "\ufffd")],
)
def test_responses_are_parsed_as_json_or_text(liferay, raw, expected):
    liferay.reply((200, raw))
    assert liferay.get("/o/x") == (200, expected)


def test_an_http_error_returns_its_status_and_body(liferay):
    body = io.BytesIO(b'{"status": "NOT_FOUND", "title": "No Site exists"}')
    liferay.reply(urllib.error.HTTPError("https://test.demo/o/x", 404, "Not Found", {}, body))
    assert liferay.get("/o/x") == (404, {"status": "NOT_FOUND", "title": "No Site exists"})


def test_an_unreachable_host_stops_the_script(liferay):
    liferay.reply(urllib.error.URLError("connection refused"))
    with pytest.raises(SystemExit) as stop:
        liferay.get("/o/x")
    assert "cannot reach Liferay at https://test.demo" in str(stop.value)


def test_quote_escapes_everything():
    assert rest.quote("a/b c&d") == "a%2Fb%20c%26d"
    assert rest.quote(42) == "42"


@pytest.mark.parametrize(
    "data, expected",
    [
        ({"title": "Bad request", "detail": "Field x is required"}, "Bad request: Field x is required"),
        ({"title": "Same", "detail": "Same"}, "Same"),
        ({"title": " ", "detail": "Only the detail"}, "Only the detail"),
        ({"status": "BAD_REQUEST"}, '{"status": "BAD_REQUEST"}'),
        (None, "(empty response)"),
        ("", "(empty response)"),
        ("x" * 400, "x" * 300),
    ],
)
def test_error_text(data, expected):
    assert rest.error_text(data) == expected
