"""Unit tests for lib/lda/tls.py and the same decision in index.js: only the local LDM host may use mkcert's
root CA, every other host is verified the normal way (#474).

The handshake tests run a real HTTPS server with a certificate from a throwaway CA (standing in for mkcert's):
https://localhost:<port> plays the LDM host, https://127.0.0.1:<port> another host with an untrusted certificate.
"""

import datetime
import http.server
import ipaddress
import json
import os
import pathlib
import shutil
import ssl
import subprocess
import sys
import threading
import urllib.error
import urllib.request

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))
from lda import tls  # noqa: E402

HAS_NODE = shutil.which("node") is not None


# --- which host is local ---------------------------------------------------------------------------------------


def write_meta(folder, host_name="acme.demo"):
    (folder / "meta").write_text(json.dumps({"host_name": host_name, "ssl": "true"}), encoding="utf-8")


def test_local_hosts_come_from_meta_not_env(tmp_path):
    write_meta(tmp_path)
    (tmp_path / ".env").write_text("LIFERAY_HOST=https://shared.example.com\n", encoding="utf-8")
    assert tls.local_hosts(tmp_path) == {"localhost", "acme.demo"}


def test_local_hosts_found_from_a_subfolder(tmp_path):
    write_meta(tmp_path, "Acme.Demo")
    sub = tmp_path / "liferay" / "specs"
    sub.mkdir(parents=True)
    assert tls.local_hosts(sub) == {"localhost", "acme.demo"}


def test_local_hosts_without_meta_or_with_old_meta(tmp_path):
    assert tls.local_hosts(tmp_path) == {"localhost"}
    (tmp_path / "meta").write_text("host_name=acme.demo\n", encoding="utf-8")
    assert tls.local_hosts(tmp_path) == {"localhost"}


@pytest.mark.parametrize(
    "url, local",
    [
        ("https://acme.demo/o/api", True),
        ("https://ACME.demo:8443/web/guest", True),
        ("https://localhost/o/api", True),
        ("https://app.localhost/", True),
        ("https://other.demo/o/api", False),
        ("https://acme.demo.example.com/", False),
        ("https://www.example.com/", False),
        ("not a url", False),
    ],
)
def test_is_local_host(url, local):
    assert tls.is_local_host(url, {"localhost", "acme.demo"}) is local


# --- where mkcert's CA is --------------------------------------------------------------------------------------


def test_ca_root_candidates_per_platform(tmp_path):
    home = tmp_path
    assert tls.mkcert_ca_root_candidates({"LOCALAPPDATA": "C:/Users/a/AppData/Local"}, "win32", home) == [
        pathlib.Path("C:/Users/a/AppData/Local/mkcert")
    ]
    assert tls.mkcert_ca_root_candidates({}, "darwin", home) == [home / "Library" / "Application Support" / "mkcert"]
    assert tls.mkcert_ca_root_candidates({"XDG_DATA_HOME": "/x"}, "linux", home) == [
        pathlib.Path("/x/mkcert"),
        home / ".local" / "share" / "mkcert",
    ]
    assert tls.mkcert_ca_root_candidates({"CAROOT": "/ca"}, "linux", home)[0] == pathlib.Path("/ca")


# --- contexts --------------------------------------------------------------------------------------------------


def test_other_hosts_are_verified_even_without_a_ca():
    context = tls.context_for("https://www.example.com/", {"localhost"}, ca_file="")
    assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname


def test_local_host_without_ca_is_refused_never_unverified():
    # #625: a missing CA stops the call with the fix, instead of a context that doesn't verify
    with pytest.raises(SystemExit) as stop:
        tls.context_for("https://acme.demo/", {"acme.demo"}, ca_file="")
    message = str(stop.value)
    assert "acme.demo" in message and "mkcert -install" in message and "CAROOT" in message


def test_missing_ca_message_names_the_folders_searched(tmp_path, monkeypatch):
    empty = tmp_path / "no-ca"
    caroot = tmp_path / "mkcert-says"
    monkeypatch.setattr(tls, "mkcert_ca_root_candidates", lambda: [empty])
    monkeypatch.setattr(tls, "_mkcert_caroot", lambda: caroot)
    tls.mkcert_ca_search.cache_clear()
    try:
        with pytest.raises(SystemExit) as stop:
            tls.context_for("https://acme.demo/", {"acme.demo"})
    finally:
        tls.mkcert_ca_search.cache_clear()
    assert f"Searched: {empty}, {caroot}." in str(stop.value)


def test_ca_search_finds_the_ca_mkcert_names(tmp_path, monkeypatch):
    caroot = tmp_path / "mkcert-says"
    caroot.mkdir()
    (caroot / "rootCA.pem").write_text("pem", encoding="utf-8")
    monkeypatch.setattr(tls, "mkcert_ca_root_candidates", lambda: [tmp_path / "no-ca"])
    monkeypatch.setattr(tls, "_mkcert_caroot", lambda: caroot)
    tls.mkcert_ca_search.cache_clear()
    try:
        assert tls.mkcert_ca_search() == (caroot / "rootCA.pem", (tmp_path / "no-ca", caroot))
    finally:
        tls.mkcert_ca_search.cache_clear()


# --- real handshakes -------------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def certificates(tmp_path_factory):
    """A throwaway CA (as mkcert's) and a server certificate for localhost and 127.0.0.1 signed by it."""
    x509 = pytest.importorskip("cryptography.x509")
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    folder = tmp_path_factory.mktemp("ca")
    now = datetime.datetime.now(datetime.timezone.utc)

    def name(text):
        return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, text)])

    ca_key = ec.generate_private_key(ec.SECP256R1())
    ca = (
        x509.CertificateBuilder()
        .subject_name(name("test CA"))
        .issuer_name(name("test CA"))
        .public_key(ca_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=1))
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(x509.KeyUsage(False, False, False, False, False, True, True, False, False), critical=True)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()), critical=False)
        .sign(ca_key, hashes.SHA256())
    )
    key = ec.generate_private_key(ec.SECP256R1())
    cert = (
        x509.CertificateBuilder()
        .subject_name(name("localhost"))
        .issuer_name(ca.subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=1))
        .add_extension(
            x509.SubjectAlternativeName([x509.DNSName("localhost"), x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]),
            critical=False,
        )
        .add_extension(x509.ExtendedKeyUsage([x509.oid.ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()),
            critical=False,
        )
        .sign(ca_key, hashes.SHA256())
    )
    pem = serialization.Encoding.PEM
    (folder / "rootCA.pem").write_bytes(ca.public_bytes(pem))
    (folder / "server.pem").write_bytes(cert.public_bytes(pem))
    (folder / "server-key.pem").write_bytes(
        key.private_bytes(pem, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    )
    return folder


SERVED = []  # the paths the test server answered, to show that a refused call sent nothing


@pytest.fixture(scope="module")
def server(certificates):
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            SERVED.append(self.path)
            body = b'{"ok": true}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2  # no TLS 1.0 or 1.1, not even for a test server (#626)
    context.load_cert_chain(certificates / "server.pem", certificates / "server-key.pem")
    httpd.socket = context.wrap_socket(httpd.socket, server_side=True)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield httpd.server_address[1]
    httpd.shutdown()


def get(url, context):
    with urllib.request.urlopen(url, context=context, timeout=10) as response:
        return response.status


def test_local_host_is_verified_against_the_ca(certificates, server):
    url = f"https://localhost:{server}/"
    assert get(url, tls.context_for(url, {"localhost"}, ca_file=certificates / "rootCA.pem")) == 200


def test_other_host_with_an_untrusted_certificate_is_refused(certificates, server):
    url = f"https://127.0.0.1:{server}/"
    with pytest.raises(urllib.error.URLError) as error:
        get(url, tls.context_for(url, {"localhost"}, ca_file=certificates / "rootCA.pem"))
    assert isinstance(error.value.reason, ssl.SSLCertVerificationError)
    assert "could not be verified" in tls.certificate_error(url, error.value.reason)


# --- the same decisions in index.js ----------------------------------------------------------------------------

NODE_CALL = """
const proxy = require(process.argv[1]);
const config = { host: process.argv[2], email: 'a@example.com', password: 'x', allowRemoteHost: true };  // past the host guard (#475) to the TLS check
proxy.makeHttpRequest(config, '/', 'GET')
    .then((res) => console.log(JSON.stringify({ ok: res.ok })))
    .catch((e) => console.log(JSON.stringify({ error: e.message })));
"""


def node_get(workspace, certificates, host):
    env = {**os.environ, "CAROOT": str(certificates)}
    env.pop("NODE_TLS_REJECT_UNAUTHORIZED", None)
    result = subprocess.run(
        ["node", "-e", NODE_CALL, str(ROOT / "index.js"), host],
        cwd=workspace,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


@pytest.mark.skipif(not HAS_NODE, reason="Node is not installed")
def test_proxy_verifies_the_local_host_against_the_ca(tmp_path, certificates, server):
    write_meta(tmp_path, "localhost")
    assert node_get(tmp_path, certificates, f"https://localhost:{server}") == {"ok": True}


NODE_CALL_WITHOUT_MKCERT = (
    "require('child_process').execFileSync = () => { throw new Error('mkcert is not on the PATH'); };\n" + NODE_CALL
)


@pytest.mark.skipif(not HAS_NODE, reason="Node is not installed")
def test_proxy_refuses_the_local_host_without_a_ca_and_sends_nothing(tmp_path, server):
    # #625: no mkcert CA anywhere: the call fails with the fix, and no request reaches the server
    write_meta(tmp_path, "localhost")
    empty = tmp_path / "no-ca"
    empty.mkdir()
    env = {**os.environ, "CAROOT": str(empty), "LOCALAPPDATA": str(empty), "XDG_DATA_HOME": str(empty)}
    env.update({"HOME": str(empty), "USERPROFILE": str(empty)})
    env.pop("NODE_TLS_REJECT_UNAUTHORIZED", None)
    served = len(SERVED)
    result = subprocess.run(
        ["node", "-e", NODE_CALL_WITHOUT_MKCERT, str(ROOT / "index.js"), f"https://localhost:{server}"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    error = json.loads(result.stdout)["error"]
    assert "mkcert's root CA (rootCA.pem) was not found" in error
    assert str(empty) in error and "mkcert -install" in error and "CAROOT" in error
    assert len(SERVED) == served


@pytest.mark.skipif(not HAS_NODE, reason="Node is not installed")
def test_proxy_refuses_another_host_with_an_untrusted_certificate(tmp_path, certificates, server):
    write_meta(tmp_path, "acme.demo")
    answer = node_get(tmp_path, certificates, f"https://127.0.0.1:{server}")
    assert "could not be verified" in answer["error"]


@pytest.mark.skipif(not HAS_NODE, reason="Node is not installed")
def test_proxy_tls_options(tmp_path):
    script = """
const p = require(process.argv[1]);
const hosts = new Set(['localhost', 'acme.demo']);
console.log(JSON.stringify({
    other: p.tlsOptions('www.example.com', { hosts, caFile: null }),
    fallback: (() => { try { return p.tlsOptions('acme.demo', { hosts, caFile: null }); } catch (e) { return 'error'; } })(),
    subdomain: p.isLocalHost('app.localhost', hosts),
    lookalike: p.isLocalHost('acme.demo.example.com', hosts),
}));
"""
    result = subprocess.run(
        ["node", "-e", script, str(ROOT / "index.js")], cwd=tmp_path, capture_output=True, text=True, timeout=30
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {
        "other": {},
        "fallback": "error",
        "subdomain": True,
        "lookalike": False,
    }


# --- the host guard in index.js (#475) -------------------------------------------------------------------------

GUARD_CALL = """
const proxy = require(process.argv[1]);
const config = { host: process.argv[2], email: 'a@example.com', password: 'x', allowRemoteHost: process.argv[3] === 'allow' };
proxy.makeHttpRequest(config, '/', 'GET')
    .then(() => console.log(JSON.stringify({ sent: true })))
    .catch((e) => console.log(JSON.stringify({ error: e.message })));
"""


def node_guard(workspace, host, allow=False):
    result = subprocess.run(
        ["node", "-e", GUARD_CALL, str(ROOT / "index.js"), host, "allow" if allow else "no"],
        cwd=workspace,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


@pytest.mark.skipif(not HAS_NODE, reason="Node is not installed")
def test_proxy_refuses_another_host_before_sending(tmp_path):
    write_meta(tmp_path, "acme.demo")
    answer = node_guard(tmp_path, "https://shared.example.com")
    assert "not this LDM project's host (acme.demo)" in answer["error"]
    assert "LDA_ALLOW_REMOTE_HOST=true" in answer["error"]


@pytest.mark.skipif(not HAS_NODE, reason="Node is not installed")
def test_proxy_host_guard_decisions(tmp_path):
    script = """
const p = require(process.argv[1]);
const hosts = new Set(['localhost', 'acme.demo']);
console.log(JSON.stringify({
    project: p.hostProblem('https://acme.demo', false, hosts),
    port: p.hostProblem('https://localhost:8443', false, hosts),
    other: p.hostProblem('https://other.demo', false, hosts) !== '',
    optIn: p.hostProblem('https://shared.example.com', true, hosts),
    invalid: p.hostProblem('not a url', false, hosts) !== '',
}));
"""
    result = subprocess.run(
        ["node", "-e", script, str(ROOT / "index.js")], cwd=tmp_path, capture_output=True, text=True, timeout=30
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {"project": "", "port": "", "other": True, "optIn": "", "invalid": True}


@pytest.mark.skipif(not HAS_NODE, reason="Node is not installed")
def test_proxy_reads_the_opt_in_from_env(tmp_path):
    write_meta(tmp_path, "acme.demo")
    (tmp_path / ".env").write_text(
        "LIFERAY_HOST=https://shared.example.com\nLDA_ALLOW_REMOTE_HOST=True\n", encoding="utf-8"
    )
    script = "console.log(JSON.stringify(require(process.argv[1]).getLiferayConfig().allowRemoteHost));"
    result = subprocess.run(
        ["node", "-e", script, str(ROOT / "index.js")], cwd=tmp_path, capture_output=True, text=True, timeout=30
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) is True
