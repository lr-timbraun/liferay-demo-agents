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
