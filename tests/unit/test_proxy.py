"""Unit tests for the Liferay API proxy (index.js) as Claude Code and Gemini CLI run it: a JSON-RPC server on stdio
that forwards every MCP message to Liferay's MCP server at /o/mcp (#476, #492). Each test starts the real index.js
with Node in a workspace whose .env points at a stub MCP server on localhost, writes protocol messages and reads the
answers by id.
"""

import base64
import http.server
import json
import pathlib
import queue
import shutil
import subprocess
import threading
import time

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
PLUGIN_VERSION = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]

EARLIER_TOOLS = ["call-http-endpoint", "get-openapi", "get-openapis"]

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed")


# --- a stub of Liferay's MCP server --------------------------------------------------------------------------------


class StubMCP(http.server.BaseHTTPRequestHandler):
    """POST /o/mcp: answers like Liferay's server. `mode` switches it: json (default), sse, off (404), refuse (401),
    broken (HTTP 500, not JSON), earlier (the 2026.Q1 LTS server: SSE and its three tools). Every request is
    recorded with its headers and parsed body."""

    mode = "json"
    session_id = None
    requests = []

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        message = json.loads(self.rfile.read(length).decode("utf-8"))
        StubMCP.requests.append((self.path, dict(self.headers), message))
        if self.path != "/o/mcp" or StubMCP.mode == "off":
            return self.reply(404, "text/plain", "")
        if StubMCP.mode == "refuse":
            return self.reply(401, "text/plain", "", {"WWW-Authenticate": 'Bearer realm="mcp"'})
        if StubMCP.mode == "broken":
            return self.reply(500, "text/html", "<html>boom</html>")
        if "id" not in message:
            return self.reply(202, "application/json", "")
        answer = {"jsonrpc": "2.0", "id": message["id"], "result": self.result(message)}
        extra = {"Mcp-Session-Id": StubMCP.session_id} if StubMCP.session_id else {}
        if StubMCP.mode in ("sse", "earlier"):
            return self.reply(200, "text/event-stream", f"event: message\ndata: {json.dumps(answer)}\n\n", extra)
        return self.reply(200, "application/json", json.dumps(answer), extra)

    def result(self, message):
        method = message["method"]
        if method == "initialize":
            return {
                "protocolVersion": "2025-06-18",
                "capabilities": {"tools": {"listChanged": True}},
                "serverInfo": {"name": "Java SDK MCP Server", "version": "0.15.0"},
            }
        if method == "tools/list" and StubMCP.mode == "earlier":
            return {"tools": [{"name": name, "inputSchema": {"type": "object"}} for name in EARLIER_TOOLS]}
        if method == "tools/list":
            return {"tools": [{"name": "getToolSetsPage", "inputSchema": {"type": "object"}}]}
        if method == "tools/call":
            return {"content": [{"type": "text", "text": json.dumps(message["params"], ensure_ascii=False)}]}
        return {}

    def reply(self, status, kind, body, headers=None):
        payload = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", kind)
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def liferay():
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), StubMCP)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield httpd.server_address[1]
    httpd.shutdown()


# --- the proxy ---------------------------------------------------------------------------------------------------


class Proxy:
    def __init__(self, workspace):
        self.process = subprocess.Popen(
            ["node", str(ROOT / "index.js")],
            cwd=workspace,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        self.answers = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for line in self.process.stdout:
            self.answers.put(json.loads(line.decode("utf-8")))

    def write(self, data):
        self.process.stdin.write(data if isinstance(data, bytes) else data.encode("utf-8"))
        self.process.stdin.flush()

    def send(self, message):
        self.write(json.dumps(message) + "\n")

    def next(self, timeout=10):
        return self.answers.get(timeout=timeout)

    def call(self, id, method, params=None):
        message = {"jsonrpc": "2.0", "id": id, "method": method}
        if params is not None:
            message["params"] = params
        self.send(message)
        return self.next()

    def alive(self):
        """True when the process still answers (a crash would end it)."""
        return self.call("alive", "ping") == {"jsonrpc": "2.0", "id": "alive", "result": {}}

    def close(self):
        self.process.stdin.close()
        try:
            self.process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.process.kill()


def workspace_for(folder, port, host_name="localhost"):
    (folder / "meta").write_text(json.dumps({"host_name": host_name}), encoding="utf-8")
    (folder / ".env").write_text(
        f"LIFERAY_HOST=http://localhost:{port}\nLIFERAY_ADMIN_EMAIL_ADDRESS=agent@example.com\n"
        "LIFERAY_ADMIN_PASSWORD=pa$$=word\n",
        encoding="utf-8",
    )
    return folder


@pytest.fixture
def proxy(tmp_path, liferay):
    StubMCP.mode, StubMCP.session_id = "json", None
    StubMCP.requests.clear()
    running = Proxy(workspace_for(tmp_path, liferay))
    yield running
    running.close()


INIT = {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "0"}}


def text_of(answer):
    return answer["result"]["content"][0]["text"]


# --- forwarding ----------------------------------------------------------------------------------------------------


def test_initialize_is_forwarded_and_names_the_proxy(proxy):
    answer = proxy.call(1, "initialize", INIT)
    assert answer["result"]["serverInfo"] == {
        "name": "liferay-demo-agents-proxy",
        "version": f"{PLUGIN_VERSION} (Java SDK MCP Server 0.15.0)",
    }
    assert answer["result"]["capabilities"] == {"tools": {"listChanged": True}}
    path, headers, message = StubMCP.requests[-1]
    assert path == "/o/mcp" and message == {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": INIT}
    assert headers["Authorization"] == "Basic " + base64.b64encode(b"agent@example.com:pa$$=word").decode()
    assert "text/event-stream" in headers["Accept"]


def test_later_requests_carry_the_protocol_version_and_session(proxy):
    StubMCP.session_id = "s-123"
    proxy.call(1, "initialize", INIT)
    assert "MCP-Protocol-Version" not in StubMCP.requests[-1][1]
    proxy.call(2, "tools/list")
    headers = StubMCP.requests[-1][1]
    assert headers["MCP-Protocol-Version"] == "2025-06-18" and headers["Mcp-Session-Id"] == "s-123"


def test_tools_come_from_liferay(proxy):
    tools = proxy.call(1, "tools/list")["result"]["tools"]
    assert [t["name"] for t in tools] == ["getToolSetsPage"]


def test_a_tool_call_is_forwarded_unchanged(proxy):
    params = {"name": "postToolSetToolSetNameToolInvoke", "arguments": {"toolSetName": "x", "body": {"title": "ü"}}}
    answer = proxy.call(1, "tools/call", params)
    assert json.loads(text_of(answer)) == params


def test_an_sse_answer_is_unwrapped(proxy):
    StubMCP.mode = "sse"
    assert proxy.call(1, "ping") == {"jsonrpc": "2.0", "id": 1, "result": {}}


@pytest.mark.parametrize("method", ["notifications/initialized", "notifications/cancelled"])
def test_notifications_are_forwarded_and_never_answered(proxy, method):
    proxy.send({"jsonrpc": "2.0", "method": method, "params": {}})
    assert proxy.call(9, "ping")["id"] == 9  # the notification got no answer
    # The proxy forwards both at once: the notification may still be on its way, and in either order
    deadline = time.monotonic() + 5
    while len(StubMCP.requests) < 2 and time.monotonic() < deadline:
        time.sleep(0.02)
    assert sorted(m["method"] for _, _, m in StubMCP.requests) == sorted([method, "ping"])


# --- the earlier server of the 2026.Q1 LTS ---------------------------------------------------------------------------


def test_a_server_that_also_has_other_tools_keeps_them(proxy):
    """Only the earlier server's own tools are dropped: the check is by tool, not by release."""
    StubMCP.mode = "json"
    assert [t["name"] for t in proxy.call(1, "tools/list")["result"]["tools"]] == ["getToolSetsPage"]


def test_the_earlier_server_gets_no_tools(proxy):
    """Its tools call Liferay through the public host name, which an LDM container cannot reach (#492)."""
    StubMCP.mode = "earlier"
    assert proxy.call(1, "tools/list")["result"]["tools"] == []


@pytest.mark.parametrize("name", EARLIER_TOOLS)
def test_a_call_to_an_earlier_server_tool_is_refused_without_sending_it(proxy, name):
    StubMCP.mode = "earlier"
    answer = proxy.call(1, "tools/call", {"name": name, "arguments": {}})
    assert answer["result"]["isError"] is True
    assert "(2026.Q1 LTS) has the earlier MCP server" in text_of(answer) and "skill scripts" in text_of(answer)
    assert StubMCP.requests == []


# --- when Liferay's server cannot answer ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "mode, expected",
    [
        ("off", "switched off. Run the preflight"),
        ("refuse", "refused the login in .env (HTTP 401)"),
        ("broken", "answered HTTP 500"),
    ],
)
def test_a_server_problem_is_a_tool_error_for_tool_calls_and_an_error_otherwise(proxy, mode, expected):
    StubMCP.mode = mode
    tool = proxy.call(1, "tools/call", {"name": "getToolSetsPage", "arguments": {}})
    assert tool["result"]["isError"] is True and expected in text_of(tool)
    other = proxy.call(2, "tools/list")
    assert other["error"]["code"] == -32603 and expected in other["error"]["message"]
    proxy.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
    StubMCP.mode = "json"
    assert proxy.alive()  # and the notification got no answer


def test_without_env_the_proxy_says_to_initialize(tmp_path):
    running = Proxy(tmp_path)
    try:
        answer = running.call(1, "tools/call", {"name": "getToolSetsPage", "arguments": {}})
        assert answer["result"]["isError"] is True and "/lda:init" in text_of(answer)
    finally:
        running.close()


def test_the_host_guard_applies_before_anything_is_sent(tmp_path, liferay):
    StubMCP.requests.clear()
    running = Proxy(workspace_for(tmp_path, liferay, host_name="acme.demo"))
    try:
        (tmp_path / ".env").write_text(
            "LIFERAY_HOST=https://shared.example.com\nLIFERAY_ADMIN_EMAIL_ADDRESS=a@b.c\nLIFERAY_ADMIN_PASSWORD=x\n",
            encoding="utf-8",
        )
        answer = running.call(1, "initialize", INIT)
        assert "not this LDM project's host (acme.demo)" in answer["error"]["message"]
        assert StubMCP.requests == []
    finally:
        running.close()


# --- protocol robustness (#476) -------------------------------------------------------------------------------------


def test_parse_error_keeps_the_proxy_running(proxy):
    proxy.write("{not json\n")
    assert proxy.next() == {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
    assert proxy.alive()


@pytest.mark.parametrize("line", ["null", "42", '"text"', "[]", '{"jsonrpc": "2.0", "id": 7}'])
def test_a_message_that_is_not_a_request_is_refused_locally(proxy, line):
    proxy.write(line + "\n")
    answer = proxy.next()
    assert answer["error"]["code"] == -32600
    assert answer["id"] == (7 if "id" in line else None)
    assert StubMCP.requests == []
    assert proxy.alive()


def test_two_messages_in_one_chunk_and_one_message_in_pieces(proxy):
    proxy.write('{"jsonrpc":"2.0","id":1,"method":"ping"}\n{"jsonrpc":"2.0","id":2,"method":"ping"}\n')
    assert {proxy.next()["id"], proxy.next()["id"]} == {1, 2}
    message = json.dumps({"jsonrpc": "2.0", "id": 3, "method": "ping"}).encode("utf-8") + b"\n"
    for piece in (message[:10], message[10:25], message[25:]):
        proxy.write(piece)
        time.sleep(0.05)
    assert proxy.next()["id"] == 3


def test_a_character_split_between_chunks_survives(proxy):
    message = json.dumps(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "t", "arguments": {"title": "Grüße"}}},
        ensure_ascii=False,
    ).encode("utf-8")
    cut = message.index("ü".encode()) + 1  # inside the two bytes of ü
    proxy.write(message[:cut])
    time.sleep(0.1)
    proxy.write(message[cut:] + b"\n")
    proxy.next()
    assert StubMCP.requests[-1][2]["params"]["arguments"]["title"] == "Grüße"


# --- helpers ------------------------------------------------------------------------------------------------------


def node(script, *args, cwd=None):
    result = subprocess.run(
        ["node", "-e", script, str(ROOT / "index.js"), *args], cwd=cwd, capture_output=True, text=True, timeout=30
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


def test_sse_messages_are_parsed():
    script = """
const p = require(process.argv[1]);
const body = 'event: message\\ndata: {"jsonrpc":"2.0","id":1,"result":{}}\\n\\nid: 2\\ndata: {"jsonrpc":"2.0",\\ndata: "id":2,"result":{}}\\n\\n';
console.log(JSON.stringify(p.messagesOf({ headers: { 'content-type': 'text/event-stream' }, body })));
"""
    assert json.loads(node(script)) == [
        {"jsonrpc": "2.0", "id": 1, "result": {}},
        {"jsonrpc": "2.0", "id": 2, "result": {}},
    ]


def test_plugin_version_falls_back_to_the_gemini_manifest(tmp_path):
    (tmp_path / "gemini-extension.json").write_text('{"version": "9.9.9"}', encoding="utf-8")
    script = "const p = require(process.argv[1]); console.log(p.pluginVersion(process.argv[2]));"
    assert node(script, str(tmp_path)) == "9.9.9"
    assert node(script, str(tmp_path / "nothing")) == "unknown"
