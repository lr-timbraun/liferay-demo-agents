"""Unit tests for the Python microservice template's token check (liferay.check_token, #144).

Tokens are signed locally with throwaway keys. FastAPI and requests are stubbed; PyJWT with its crypto extra is needed
(the template's requirements.txt pins it), so the tests skip without it.
"""

import importlib.util
import json
import os
import pathlib
import re
import sys
import time
import types

import pytest

jwt = pytest.importorskip("jwt")
rsa = pytest.importorskip("cryptography.hazmat.primitives.asymmetric.rsa")

TEMPLATE = pathlib.Path(__file__).resolve().parents[2] / "skills/liferay-microservices/templates/python-microservice"
APP = "acme-claims-actions-oaua"
CLIENT_ID = "id-1234"
VALUES = {
    "com.liferay.lxc.dxp.mainDomain": "test.demo",
    "com.liferay.lxc.dxp.server.protocol": "https",
    f"{APP}.oauth2.user.agent.client.id": CLIENT_ID,
}


def _load_template():
    fastapi = types.ModuleType("fastapi")
    fastapi.HTTPException = type("HTTPException", (Exception,), {})
    fastapi.Request = object
    fastapi.Response = object
    requests = types.ModuleType("requests")
    requests.packages = types.SimpleNamespace(urllib3=types.SimpleNamespace(disable_warnings=lambda: None))
    stubs = {"fastapi": fastapi, "requests": requests}
    saved = {name: sys.modules.get(name) for name in stubs}
    sys.modules.update(stubs)
    previous = os.environ.get("LIFERAY_OAUTH_APPLICATION_EXTERNAL_REFERENCE_CODES")
    os.environ["LIFERAY_OAUTH_APPLICATION_EXTERNAL_REFERENCE_CODES"] = APP
    try:
        spec = importlib.util.spec_from_file_location("template_liferay_tokens", TEMPLATE / "liferay.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        for name, value in saved.items():
            if value is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = value
        if previous is None:
            os.environ.pop("LIFERAY_OAUTH_APPLICATION_EXTERNAL_REFERENCE_CODES", None)
        else:
            os.environ["LIFERAY_OAUTH_APPLICATION_EXTERNAL_REFERENCE_CODES"] = previous


liferay = _load_template()
LIFERAY_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
FORGED_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class FakeKeys:
    """Liferay's JWKS with one key, 'k1'."""

    def __init__(self):
        jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(LIFERAY_KEY.public_key()))
        self.keys = {"k1": jwt.PyJWK(jwk).key}

    def get(self, kid, url, values):
        return self.keys.get(kid)


def token(key=LIFERAY_KEY, kid="k1", typ="at+jwt", **claims):
    body = {"client_id": CLIENT_ID, "sub": "38283", "exp": int(time.time()) + 300, "iat": int(time.time()), **claims}
    headers = {"kid": kid, "typ": typ} if typ else {"kid": kid}
    return jwt.encode(body, key, algorithm="RS256", headers=headers)


def test_accepts_a_token_liferay_issued_to_this_application():
    claims = liferay.check_token(token(), VALUES, FakeKeys())
    assert claims["client_id"] == CLIENT_ID and claims["sub"] == "38283"


@pytest.mark.parametrize(
    ("kwargs", "reason"),
    [
        ({"key": FORGED_KEY}, "Signature verification failed"),
        ({"kid": "k2"}, "not one of Liferay's keys"),
        ({"typ": "JWT"}, "is not at+jwt"),
        ({"typ": None}, "is not at+jwt"),
        ({"client_id": "someone-else"}, "not to acme-claims-actions-oaua"),
        ({"exp": int(time.time()) - 60}, "expired"),
    ],
)
def test_rejects(kwargs, reason):
    with pytest.raises(Exception, match=re.escape(reason)):
        liferay.check_token(token(**kwargs), VALUES, FakeKeys())


def test_none_algorithm_is_rejected():
    unsigned = jwt.encode(
        {"client_id": CLIENT_ID, "exp": int(time.time()) + 300},
        None,
        algorithm="none",
        headers={"kid": "k1", "typ": "at+jwt"},
    )
    with pytest.raises(Exception, match="alg value is not allowed"):
        liferay.check_token(unsigned, VALUES, FakeKeys())


def test_unknown_key_id_refetches_at_most_every_interval(monkeypatch):
    calls = []
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(LIFERAY_KEY.public_key()))
    jwk["kid"] = "k1"

    def fake_get(url, **kwargs):
        calls.append(url)
        return types.SimpleNamespace(json=lambda: {"keys": [jwk]})

    monkeypatch.setattr(liferay.requests, "get", fake_get, raising=False)
    keys = liferay.Keys()
    assert keys.get("k1", "https://test.demo", VALUES) is not None
    assert calls == ["https://test.demo/o/oauth2/jwks"]
    assert keys.get("k1", "https://test.demo", VALUES) is not None
    assert keys.get("forged", "https://test.demo", VALUES) is None
    assert keys.get("forged", "https://test.demo", VALUES) is None
    assert len(calls) == 1  # unknown key ids do not refetch within JWKS_REFRESH_SECONDS


def test_route_problem():
    assert liferay.route_problem(VALUES) is None
    assert "no Liferay routes" in liferay.route_problem({})
    assert "mainDomain" in liferay.route_problem({"com.liferay.lxc.dxp.domains": "test.demo"})
