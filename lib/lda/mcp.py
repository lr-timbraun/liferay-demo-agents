"""Liferay's MCP server (/o/mcp), which the Liferay API proxy (index.js) forwards the agents' MCP calls to (#492).

check() asks it to initialize as the workspace's agent admin, the way the proxy does, so the preflight can say
whether agents will reach it.
"""

import json
import urllib.error
import urllib.request

from lda import env, tls

PATH = "/o/mcp"
PROTOCOL_VERSION = "2025-06-18"

# The MCP server of the 2026.Q1 LTS (before the current server of 2026.Q3) offers exactly these tools. They call
# Liferay's REST API through the public host name, which an LDM container resolves to itself: every call fails
# (verified on 2026.Q1.15). It is recognized by these tool names, not by the release, so a later LTS with the current
# server is not affected. The proxy offers no tools there (index.js, EARLIER_SERVER_TOOLS) and agents use the skill
# scripts (#492).
EARLIER_SERVER_TOOLS = frozenset({"get-openapis", "get-openapi", "call-http-endpoint"})


def _post(host, body, session_id=None, timeout=60):
    """(HTTP status, headers, body text) of one JSON-RPC message POSTed as the agent admin."""
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        **env.get_auth_headers(),
    }
    if session_id:
        headers["Mcp-Session-Id"] = session_id
        headers["MCP-Protocol-Version"] = PROTOCOL_VERSION
    request = urllib.request.Request(host + PATH, data=json.dumps(body).encode(), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, context=tls.context_for(host), timeout=timeout) as response:
            return response.status, response.headers, response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        return error.code, error.headers, error.read().decode("utf-8", "replace")


def initialize(host=None, timeout=60):
    """(HTTP status, the initialize result or None, the raw body) of an initialize request as the agent admin."""
    status, _, text = _initialize(host, timeout)
    return status, _result(text) if status == 200 else None, text


def _initialize(host=None, timeout=60):
    host = (host or env.get_host()).rstrip("/")
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": {"name": "lda", "version": "0"},
        },
    }
    return _post(host, body, timeout=timeout)


def tool_names(host=None, timeout=60):
    """The names of the tools the MCP server offers the agent admin, after an initialize (a session if it opens one)."""
    host = (host or env.get_host()).rstrip("/")
    status, headers, text = _initialize(host, timeout)
    if status != 200:
        return None
    session_id = headers.get("Mcp-Session-Id") if headers else None
    _post(host, {"jsonrpc": "2.0", "method": "notifications/initialized"}, session_id, timeout)
    status, _, text = _post(host, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, session_id, timeout)
    result = _result(text) if status == 200 else None
    if result is None:
        return None
    return [tool.get("name") for tool in result.get("tools") or [] if isinstance(tool, dict)]


def _result(text):
    """The JSON-RPC result in a JSON or SSE body, or None."""
    for chunk in [text] + [line[5:].strip() for line in text.splitlines() if line.startswith("data:")]:
        try:
            message = json.loads(chunk)
        except ValueError:
            continue
        if isinstance(message, dict) and isinstance(message.get("result"), dict):
            return message["result"]
    return None


def check(host=None):
    """("ok" | "earlier" | "problem", message) for the preflight; "earlier" is the 2026.Q1 LTS server, which agents do
    without."""
    try:
        status, result, text = initialize(host)
    except (urllib.error.URLError, OSError) as error:
        return "problem", f"Liferay's MCP server ({PATH}) did not answer: {error}"
    if status == 200 and result:
        info = result.get("serverInfo") or {}
        try:
            names = tool_names(host)
        except (urllib.error.URLError, OSError):
            names = None
        if names and EARLIER_SERVER_TOOLS & set(names):
            return (
                "earlier",
                f"MCP server {PATH} is the earlier one of the 2026.Q1 LTS: its tools cannot reach Liferay from inside "
                "the LDM container, so the Liferay API proxy offers none here and agents use the skill scripts",
            )
        return (
            "ok",
            f"MCP server {PATH} ({info.get('name', '?')} {info.get('version', '')}, protocol {result.get('protocolVersion')})",
        )
    if status == 404:
        return (
            "problem",
            f"Liferay's MCP server ({PATH}) answers 404: it is switched off. Run the scaffold (/lda:resume), which writes "
            "its configuration to osgi/configs/; the flag LPD-63311 must be active too",
        )
    if status in (401, 403):
        return (
            "problem",
            f"Liferay's MCP server ({PATH}) refused the agent admin's login (HTTP {status}): /lda:resume refreshes it",
        )
    return "problem", f"Liferay's MCP server ({PATH}) answered HTTP {status}: {text[:200]}"
