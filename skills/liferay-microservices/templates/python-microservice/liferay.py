"""Liferay plumbing for a microservice client extension. Keep this file as it is.

- config(): reads what Liferay publishes in the routes trees (main domain, OAuth2 data). It is read on
  every call, because Liferay rewrites the tree when the extension is redeployed.
- verify(request): checks that a call comes from Liferay for this extension's OAuth2 application
  and returns the caller's token, its claims, and a Liferay client acting as the triggering user.
- Liferay(...).request() calls only this extension's Liferay: an absolute URL to any other origin (for example
  a transitionURL in a forged payload) is refused before the caller's token is sent.
- cors(request, call_next): lets custom elements on the instance's own domains call this service from the browser
  (as Liferay's Spring Boot library does); every other origin gets no CORS headers.
"""

import logging
import os
import pathlib
import urllib.parse

import jwt
import requests
from fastapi import HTTPException, Request, Response

log = logging.getLogger("liferay")
# The OAuth2 application (oAuthApplicationUserAgent) this service belongs to, from LCP.json.
APPLICATION_ERC = os.environ["LIFERAY_OAUTH_APPLICATION_EXTERNAL_REFERENCE_CODES"].split(",")[0]
# Local LDM instances use self-signed certificates.
TLS_VERIFY = os.environ.get("LIFERAY_TLS_VERIFY", "false").lower() == "true"
if not TLS_VERIFY:
    requests.packages.urllib3.disable_warnings()


def config():
    values = {}
    for variable in ("LIFERAY_ROUTES_CLIENT_EXTENSION", "LIFERAY_ROUTES_DXP"):
        root = pathlib.Path(os.environ.get(variable, ""))
        if root.is_dir():
            for file in root.rglob("*"):
                if file.is_file():
                    values[file.name] = file.read_text().strip()
    return values


def portal_url(values=None):
    values = values or config()
    return f"{values.get('com.liferay.lxc.dxp.server.protocol', 'https')}://{values['com.liferay.lxc.dxp.mainDomain']}"


def allowed_origin(origin, values=None):
    """The origin if its host is one of the instance's domains (com.liferay.lxc.dxp.domains), else None.

    Only the host name is compared: the routes can carry Liferay's internal port (LDM publishes test.demo:8080)
    while browsers see the public one (https://test.demo).
    """
    scheme, host, _ = _origin(origin or "") or ("", "", None)
    if scheme not in ("http", "https") or not host:
        return None
    values = values if values is not None else config()
    hosts = {urllib.parse.urlsplit(f"//{d}").hostname for d in values.get("com.liferay.lxc.dxp.domains", "").split()}
    return origin if host in hosts else None


CORS_HEADERS = {
    "Access-Control-Allow-Headers": "Authorization, Content-Type",
    "Access-Control-Allow-Methods": "DELETE, GET, HEAD, OPTIONS, PATCH, POST, PUT",
    "Access-Control-Max-Age": "600",
    "Vary": "Origin",
}


async def cors(request: Request, call_next):
    """HTTP middleware: answers preflights and adds CORS headers for the instance's own domains."""
    origin = allowed_origin(request.headers.get("origin"))
    if request.method == "OPTIONS" and "access-control-request-method" in request.headers:
        response = Response(status_code=204 if origin else 403)
    else:
        response = await call_next(request)
    if origin:
        response.headers.update({"Access-Control-Allow-Origin": origin, **CORS_HEADERS})
    return response


def _origin(url):
    parts = urllib.parse.urlsplit(url)
    scheme = parts.scheme.lower()
    try:
        port = parts.port
    except ValueError:
        return None
    return scheme, (parts.hostname or "").lower(), port or {"http": 80, "https": 443}.get(scheme)


def resolve(base, path):
    """Returns the URL for path on the Liferay at base; refuses anything that would leave that Liferay.

    The result always starts with base: only the path, query and fragment are taken from the given value.
    """
    parts = urllib.parse.urlsplit(path)
    if path.startswith("/") and not path.startswith("//"):
        return base + path
    if parts.hostname and _origin(path) == _origin(base):
        return base + urllib.parse.urlunsplit(("", "", parts.path or "/", parts.query, parts.fragment))
    host = parts.netloc or path[:80]
    raise ValueError(f"refusing to call {host}: not this microservice's Liferay ({base})")


class Liferay:
    """Calls Liferay's REST APIs as the user who triggered the action (with the caller's token)."""

    def __init__(self, url, token):
        self.url = url
        self.headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}

    def request(self, method, path, body=None):
        target = resolve(self.url, path)
        response = requests.request(method, target, json=body, headers=self.headers, verify=TLS_VERIFY, timeout=30)
        log.info("%s %s -> %s", method, path, response.status_code)
        if response.status_code == 403:
            # Never treat this as "no permission, skip": it is usually a missing OAuth scope grant (Liferay can drop
            # grants when it starts), and swallowing it silently breaks the demo. Fail the action instead.
            log.error(
                "%s %s -> 403: missing OAuth scope grant or role permission; run deploy_microservice.py --verify",
                method,
                path,
            )
        if response.status_code >= 400:
            raise RuntimeError(f"{method} {path} failed with HTTP {response.status_code}: {response.text[:300]}")
        return response.json() if response.content else None

    def get(self, path):
        return self.request("GET", path)

    def post(self, path, body):
        return self.request("POST", path, body)

    def patch(self, path, body):
        return self.request("PATCH", path, body)


def verify(request: Request):
    header = request.headers.get("authorization", "")
    if not header.startswith("Bearer "):
        raise HTTPException(401, "missing bearer token")
    token = header.split(" ", 1)[1]
    values = config()
    url = portal_url(values)
    try:
        jwks_path = values.get(f"{APPLICATION_ERC}.oauth2.jwks.uri", "/o/oauth2/jwks")
        jwks = requests.get(
            url + jwks_path if jwks_path.startswith("/") else jwks_path, verify=TLS_VERIFY, timeout=10
        ).json()
        header_kid = jwt.get_unverified_header(token).get("kid")
        key = next((k for k in jwks["keys"] if k.get("kid") == header_kid), jwks["keys"][0])
        claims = jwt.decode(token, jwt.PyJWK(key).key, algorithms=["RS256"], options={"verify_aud": False})
        application = requests.get(
            f"{url}/o/oauth2/application?externalReferenceCode={APPLICATION_ERC}", verify=TLS_VERIFY, timeout=10
        ).json()
    except Exception as error:
        log.warning("token verification failed: %s", error)
        raise HTTPException(401, "invalid token") from error
    if claims.get("client_id") != application.get("client_id"):
        raise HTTPException(401, "token was not issued for this application")
    return token, claims, Liferay(url, token)
