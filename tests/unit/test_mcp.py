"""Unit tests for lib/lda/mcp.py: the preflight's check of Liferay's MCP server (#492)."""

import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "lib"))
from lda import mcp  # noqa: E402

RESULT = {"protocolVersion": "2025-06-18", "serverInfo": {"name": "Java SDK MCP Server", "version": "0.15.0"}}


def test_result_from_a_json_body():
    assert mcp._result('{"jsonrpc":"2.0","id":1,"result":{"a":1}}') == {"a": 1}


def test_result_from_an_sse_body():
    assert mcp._result('event: message\ndata: {"jsonrpc":"2.0","id":1,"result":{"a":1}}\n\n') == {"a": 1}


def test_no_result_in_an_error_or_html():
    assert mcp._result('{"jsonrpc":"2.0","id":1,"error":{"code":-1}}') is None
    assert mcp._result("<html>boom</html>") is None


@pytest.mark.parametrize(
    "answer, state, words",
    [
        ((200, RESULT, ""), "ok", "Java SDK MCP Server 0.15.0, protocol 2025-06-18"),
        ((404, None, ""), "problem", "switched off"),
        ((401, None, ""), "problem", "refused the agent admin's login (HTTP 401)"),
        ((500, None, "boom"), "problem", "answered HTTP 500: boom"),
        ((200, None, "not json"), "problem", "answered HTTP 200"),
    ],
)
def test_check(monkeypatch, answer, state, words):
    monkeypatch.setattr(mcp, "initialize", lambda host=None: answer)
    monkeypatch.setattr(mcp, "tool_names", lambda host=None: ["getToolSetsPage", "postToolSetToolSetNameToolInvoke"])
    found, message = mcp.check("https://acme.demo")
    assert found == state and words in message


def test_check_when_nothing_answers(monkeypatch):
    def fail(host=None):
        raise OSError("connection refused")

    monkeypatch.setattr(mcp, "initialize", fail)
    assert mcp.check("https://acme.demo") == (
        "problem",
        "Liferay's MCP server (/o/mcp) did not answer: connection refused",
    )


def test_check_names_the_earlier_server(monkeypatch):
    """The 2026.Q1 LTS server: its tools cannot reach Liferay from an LDM container; agents do without it."""
    monkeypatch.setattr(mcp, "initialize", lambda host=None: (200, RESULT, ""))
    monkeypatch.setattr(mcp, "tool_names", lambda host=None: ["call-http-endpoint", "get-openapi", "get-openapis"])
    state, message = mcp.check("https://acme.demo")
    assert state == "earlier" and "2026.Q1 LTS" in message and "skill scripts" in message


def test_check_is_ok_when_the_tool_list_fails(monkeypatch):
    def fail(host=None):
        raise OSError("reset")

    monkeypatch.setattr(mcp, "initialize", lambda host=None: (200, RESULT, ""))
    monkeypatch.setattr(mcp, "tool_names", fail)
    assert mcp.check("https://acme.demo")[0] == "ok"


def test_tool_names_keeps_the_session(monkeypatch):
    """The earlier server opens a session and answers in SSE: tools/list must carry its id."""
    sent = []

    def post(host, body, session_id=None, timeout=60):
        sent.append((body.get("method"), session_id))
        if body["method"] == "initialize":
            return 200, {"Mcp-Session-Id": "s-1"}, '{"jsonrpc":"2.0","id":1,"result":{}}'
        if body["method"] == "tools/list":
            return (
                200,
                {},
                'event: message\ndata: {"jsonrpc":"2.0","id":2,"result":{"tools":[{"name":"get-openapis"}]}}\n\n',
            )
        return 202, {}, ""

    monkeypatch.setattr(mcp, "_post", post)
    assert mcp.tool_names("https://acme.demo") == ["get-openapis"]
    assert sent == [("initialize", None), ("notifications/initialized", "s-1"), ("tools/list", "s-1")]


def test_tool_names_none_when_initialize_fails(monkeypatch):
    monkeypatch.setattr(mcp, "_post", lambda host, body, session_id=None, timeout=60: (401, {}, ""))
    assert mcp.tool_names("https://acme.demo") is None
