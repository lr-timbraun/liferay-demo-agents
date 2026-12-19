"""Unit tests for the Liferay API proxy (index.js) as Claude Code and Gemini CLI run it: a JSON-RPC server on stdio
(#476). Each test starts the real index.js with Node in a workspace whose .env points at a stub HTTP server on
localhost standing in for Liferay, writes protocol messages and reads the answers by id.
"""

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

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed")


# --- a stub Liferay ----------------------------------------------------------------------------------------------


class StubLiferay(http.server.BaseHTTPRequestHandler):
    """/json answers JSON, /text plain text, /fail HTTP 500; every request is recorded."""

    requests = []

    def answer(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length).decode("utf-8") if length else ""
        StubLiferay.requests.append((self.command, self.path, self.headers.get("Authorization"), body))
        if self.path.startswith("/fail"):
            status, kind, data = 500, "application/json", json.dumps({"title": "boom"})
        elif self.path.startswith("/text"):
            status, kind, data = 200, "text/plain", "plain text"
        else:
            status, kind, data = 200, "application/json", json.dumps({"path": self.path, "body": body})
        payload = data.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = answer

    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def liferay():
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), StubLiferay)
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

    def tool(self, id, name, arguments=None):
        return self.call(id, "tools/call", {"name": name, "arguments": arguments or {}})

    def alive(self):
        """True when the process still answers (a crash would end it)."""
        return self.call("alive", "ping") == {"jsonrpc": "2.0", "id": "alive", "result": {}}

    def close(self):
        self.process.stdin.close()
        try:
            self.process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.process.kill()


@pytest.fixture
def proxy(tmp_path, liferay):
    (tmp_path / "meta").write_text(json.dumps({"host_name": "localhost"}), encoding="utf-8")
    (tmp_path / ".env").write_text(
        f"LIFERAY_HOST=http://localhost:{liferay}\nLIFERAY_ADMIN_EMAIL_ADDRESS=agent@example.com\n"
        "LIFERAY_ADMIN_PASSWORD=pa$$=word\n",
        encoding="utf-8",
    )
    StubLiferay.requests.clear()
    running = Proxy(tmp_path)
    yield running
    running.close()


def text_of(answer):
    return answer["result"]["content"][0]["text"]


# --- protocol ----------------------------------------------------------------------------------------------------


def test_initialize_reports_the_plugins_version(proxy):
    answer = proxy.call(1, "initialize", {"protocolVersion": "2024-11-05", "capabilities": {}})
    assert answer["result"]["serverInfo"] == {"name": "liferay-demo-agents-proxy", "version": PLUGIN_VERSION}
    assert answer["result"]["capabilities"] == {"tools": {}}


def test_ping_and_tools_list(proxy):
    assert proxy.call(1, "ping") == {"jsonrpc": "2.0", "id": 1, "result": {}}
    tools = proxy.call(2, "tools/list")["result"]["tools"]
    assert [t["name"] for t in tools] == ["liferay_get_openapis", "liferay_get_openapi", "liferay_call_http_endpoint"]
    call = tools[2]["inputSchema"]
    assert call["properties"]["method"]["enum"] == ["GET", "POST", "PUT", "DELETE", "PATCH"]
    assert call["required"] == ["endpointPath", "method"]


def test_unknown_method(proxy):
    assert proxy.call(1, "resources/list")["error"]["code"] == -32601


def test_parse_error_keeps_the_proxy_running(proxy):
    proxy.write("{not json\n")
    assert proxy.next() == {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
    assert proxy.alive()


@pytest.mark.parametrize("line", ["null", "42", '"text"', "[]", '{"jsonrpc": "2.0", "id": 7}'])
def test_a_message_that_is_not_a_request_is_refused_without_a_crash(proxy, line):
    proxy.write(line + "\n")
    answer = proxy.next()
    assert answer["error"]["code"] == -32600
    assert answer["id"] == (7 if "id" in line else None)
    assert proxy.alive()


@pytest.mark.parametrize("method", ["notifications/initialized", "notifications/cancelled", "anything/else"])
def test_notifications_are_never_answered(proxy, method):
    proxy.send({"jsonrpc": "2.0", "method": method, "params": {}})
    # the next answer belongs to the ping: the notification got none
    assert proxy.call(9, "ping")["id"] == 9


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
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {
                "name": "liferay_call_http_endpoint",
                "arguments": {"endpointPath": "/json", "method": "POST", "payload": {"title": "Grüße"}},
            },
        },
        ensure_ascii=False,
    ).encode("utf-8")
    cut = message.index("ü".encode()) + 1  # inside the two bytes of ü
    proxy.write(message[:cut])
    time.sleep(0.1)
    proxy.write(message[cut:] + b"\n")
    proxy.next()
    assert json.loads(StubLiferay.requests[-1][3]) == {"title": "Grüße"}


# --- tools/call ---------------------------------------------------------------------------------------------------


def test_tools_call_without_params_is_refused_without_a_crash(proxy):
    answer = proxy.call(1, "tools/call")
    assert answer["error"]["code"] == -32602
    assert proxy.alive()


def test_an_unknown_tool(proxy):
    answer = proxy.tool(1, "liferay_delete_everything")
    assert answer["error"] == {"code": -32602, "message": "Unknown tool: liferay_delete_everything"}


@pytest.mark.parametrize(
    "name, arguments, named",
    [
        ("liferay_get_openapi", None, "'endpointPath'"),
        ("liferay_call_http_endpoint", {"method": "GET"}, "'endpointPath'"),
        ("liferay_call_http_endpoint", {"endpointPath": "/json"}, "'method'"),
        ("liferay_call_http_endpoint", {"endpointPath": "/json", "method": "TRACE"}, "'method'"),
    ],
)
def test_missing_or_wrong_arguments_name_the_argument(proxy, name, arguments, named):
    answer = proxy.call(1, "tools/call", {"name": name, **({"arguments": arguments} if arguments else {})})
    assert answer["result"]["isError"] is True
    assert named in text_of(answer)
    assert StubLiferay.requests == []


def test_a_call_reaches_liferay_with_the_admin_login(proxy):
    answer = proxy.tool(
        1, "liferay_call_http_endpoint", {"endpointPath": "json/items", "method": "put", "payload": {"a": 1}}
    )
    assert json.loads(text_of(answer)) == {"path": "/json/items", "body": '{"a":1}'}
    method, path, auth, _ = StubLiferay.requests[-1]
    assert (method, path) == ("PUT", "/json/items")
    import base64

    assert auth == "Basic " + base64.b64encode(b"agent@example.com:pa$$=word").decode()


def test_get_openapis_and_get_openapi(proxy):
    assert json.loads(text_of(proxy.tool(1, "liferay_get_openapis")))["path"] == "/o/api"
    answer = proxy.tool(2, "liferay_get_openapi", {"endpointPath": "/o/headless-delivery/v1.0/openapi.json"})
    assert json.loads(text_of(answer))["path"] == "/o/headless-delivery/v1.0/openapi.json"


def test_a_non_json_answer(proxy):
    answer = proxy.tool(1, "liferay_call_http_endpoint", {"endpointPath": "/text", "method": "GET"})
    assert json.loads(text_of(answer)) == {"rawText": "plain text", "message": "Response was not JSON"}


def test_an_http_error_is_a_tool_error(proxy):
    answer = proxy.tool(1, "liferay_call_http_endpoint", {"endpointPath": "/fail", "method": "DELETE"})
    assert answer["result"]["isError"] is True
    assert "HTTP 500" in text_of(answer) and "boom" in text_of(answer)


def test_without_env_the_tool_says_to_initialize(tmp_path):
    running = Proxy(tmp_path)
    try:
        answer = running.tool(1, "liferay_get_openapis")
        assert answer["result"]["isError"] is True and "/lda:init" in text_of(answer)
    finally:
        running.close()


def test_plugin_version_falls_back_to_the_gemini_manifest(tmp_path):
    (tmp_path / "gemini-extension.json").write_text('{"version": "9.9.9"}', encoding="utf-8")
    script = "const p = require(process.argv[1]); console.log(p.pluginVersion(process.argv[2]));"
    result = subprocess.run(
        ["node", "-e", script, str(ROOT / "index.js"), str(tmp_path)], capture_output=True, text=True, timeout=30
    )
    assert result.stdout.strip() == "9.9.9"
    result = subprocess.run(
        ["node", "-e", script, str(ROOT / "index.js"), str(tmp_path / "nothing")],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.stdout.strip() == "unknown"
