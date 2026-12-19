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


def initialize(host=None, timeout=60):
    """(HTTP status, the initialize result or None, the raw body) of an initialize request as the agent admin."""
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
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        **env.get_auth_headers(),
    }
    request = urllib.request.Request(host + PATH, data=json.dumps(body).encode(), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, context=tls.context_for(host), timeout=timeout) as response:
            status, text = response.status, response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        return error.code, None, error.read().decode("utf-8", "replace")
    return status, _result(text), text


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
    """("ok" | "problem", message) for the preflight."""
    try:
        status, result, text = initialize(host)
    except (urllib.error.URLError, OSError) as error:
        return "problem", f"Liferay's MCP server ({PATH}) did not answer: {error}"
    if status == 200 and result:
        info = result.get("serverInfo") or {}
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
