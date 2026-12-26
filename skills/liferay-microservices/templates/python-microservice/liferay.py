"""Liferay plumbing for a microservice client extension. Keep this file as it is.

- config(): reads what Liferay publishes in the routes trees (main domain, OAuth2 data). It is read on
  every call, because Liferay rewrites the tree when the extension is redeployed.
- verify(request): checks that a call comes from Liferay for this extension's OAuth2 application (signature with a
  known key of Liferay's, type at+jwt, not expired, issued to this application's client id) and returns the caller's
  token, its claims, and a Liferay client acting as the token's user (see MICROSERVICE_GUIDE.md, "Whose token it is").
- Liferay(...).request() calls only this extension's Liferay: an absolute URL to any other origin (for example
  a transitionURL in a forged payload) is refused before the caller's token is sent.
- cors(request, call_next): lets custom elements on the instance's own domains call this service from the browser
  (as Liferay's Spring Boot library does); every other origin gets no CORS headers.
- Callback rules (MICROSERVICE_GUIDE.md, "Callback rules"): run_later() hands an action's work to a worker pool so
  Liferay's request never waits for this service's calls back; own_update() and changes() keep a handler from
  triggering itself again; calls back to Liferay wait up to LIFERAY_READ_TIMEOUT seconds.
- Privileged steps (MICROSERVICE_GUIDE.md, "Whose token for which step"): caller_roles(portal) reads the caller's roles
  with the caller's token; service_client() returns a client with the service's own token, from the headless server
  application listed after the user agent application in LIFERAY_OAUTH_APPLICATION_EXTERNAL_REFERENCE_CODES.
"""

import logging
import os
import pathlib
import re
import threading
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

import jwt
import requests
from fastapi import HTTPException, Request, Response

log = logging.getLogger("liferay")
# The OAuth2 application (oAuthApplicationUserAgent) this service belongs to, from LCP.json; a headless server
# application for privileged steps, if the project declares one, comes after it.
_ERCS = [e.strip() for e in os.environ["LIFERAY_OAUTH_APPLICATION_EXTERNAL_REFERENCE_CODES"].split(",") if e.strip()]
APPLICATION_ERC = _ERCS[0]
SERVICE_ERCS = _ERCS[1:]
# Local LDM instances use self-signed certificates.
TLS_VERIFY = os.environ.get("LIFERAY_TLS_VERIFY", "false").lower() == "true"
if not TLS_VERIFY:
    requests.packages.urllib3.disable_warnings()
ROUTE_VARIABLES = ("LIFERAY_ROUTES_CLIENT_EXTENSION", "LIFERAY_ROUTES_DXP")
MAIN_DOMAIN = "com.liferay.lxc.dxp.mainDomain"
JWKS_REFRESH_SECONDS = 30  # an unknown key id refetches Liferay's keys at most this often
# A write to an entry can make Liferay run its workflow, validation rules and actions before it answers: wait for that.
READ_TIMEOUT = float(os.environ.get("LIFERAY_READ_TIMEOUT", "120"))
# Object and workflow actions run here, off Liferay's request (run_later).
WORKERS = ThreadPoolExecutor(max_workers=int(os.environ.get("LIFERAY_WORKERS", "8")), thread_name_prefix="action")


def run_later(what, function, *args):
    """Runs an action's work on the worker pool, so the route can answer Liferay at once: Liferay does not use the
    answer of an object or workflow action, and a call back to Liferay that makes Liferay call this service again
    (a validation rule, a new workflow run) must not wait for the request that started it. Failures are logged."""

    def work():
        try:
            function(*args)
        except Exception:
            log.exception("%s failed", what)

    WORKERS.submit(work)


def _value(value):
    """A field value as written back: a picklist value's key, else the value itself."""
    return value.get("key") if isinstance(value, dict) and "key" in value else value


def changed_fields(payload):
    """The fields an onAfterUpdate changed (objectEntry against originalObjectEntry); None without the original."""
    original = (payload.get("originalObjectEntry") or {}).get("values")
    if original is None:
        return None
    values = (payload.get("objectEntry") or {}).get("values") or {}
    return {k for k in set(values) | set(original) if _value(values.get(k)) != _value(original.get(k))}


def own_update(payload, written):
    """Loop guard: True for an onAfterUpdate that changed nothing but the fields this handler writes itself (the
    update its own write caused). A user's edit of any other field runs the handler again."""
    if payload.get("objectActionTriggerKey") != "onAfterUpdate":
        return False
    changed = changed_fields(payload)
    return changed is not None and changed <= set(written)


def changes(values, wanted):
    """The fields of wanted whose value differs from the entry's values: write only those, and nothing when empty.
    Every write to an entry under a workflow starts a new workflow run, and every update fires onAfterUpdate."""
    return {k: v for k, v in wanted.items() if _value(values.get(k)) != v}


def config():
    """The values of the routes trees, by file name. Liferay deletes and rewrites the files when it registers a
    redeployed extension: a file or folder that disappears between listing and reading is skipped (os.walk skips a
    folder that vanishes), never an error, as this runs at import and on every call."""
    values = {}
    for variable in ROUTE_VARIABLES:
        folder = os.environ.get(variable)
        root = pathlib.Path(folder) if folder else None  # an unset variable must not read the working directory
        if root and root.is_dir():
            for directory, _, files in os.walk(root):
                for name in files:
                    try:
                        values[name] = (pathlib.Path(directory) / name).read_text(encoding="utf-8").strip()
                    except (FileNotFoundError, IsADirectoryError, NotADirectoryError, PermissionError):
                        continue
    return values


INTERNAL_PORT = re.compile(r":(?:8080|443)(?=\s|$)")


def portal_url(values=None):
    """Liferay's address for calls back (the token check's signing keys, the API). Workaround for a Liferay defect
    (LDA #158, #554, #558): Liferay appends a request's local port to the domains in the routes, its internal 8080
    (host:8080 under https, which this container cannot reach) or the proxy's 443, and writes them again every two
    minutes; either port is dropped from an https domain here, on every call."""
    values = values or config()
    protocol = values.get("com.liferay.lxc.dxp.server.protocol", "https")
    domain = values["com.liferay.lxc.dxp.mainDomain"]
    if protocol.lower() == "https":
        domain = INTERNAL_PORT.sub("", domain)
    return f"{protocol}://{domain}"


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
        response = requests.request(
            method, target, json=body, headers=self.headers, verify=TLS_VERIFY, timeout=(10, READ_TIMEOUT)
        )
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


def caller_roles(portal):
    """The names of the calling user's roles, read with the caller's own token. Check them before a privileged step
    (service_client). Needs the scope Liferay.Headless.Admin.User.everything.read on the user agent application."""
    account = portal.get("/o/headless-admin-user/v1.0/my-user-account?fields=roleBriefs")
    return {role.get("name") for role in (account or {}).get("roleBriefs") or []}


class ServiceToken:
    """The service's own access token: the client credentials grant of its headless server application, whose user
    is the application's userAccountScreenName (MICROSERVICE_GUIDE.md, "Whose token for which step"). Cached until a
    minute before it expires, and fetched again when Liferay registered the application again (new client id)."""

    def __init__(self):
        self.lock = threading.Lock()
        self.cached = None  # (client id, token, expires at)

    def get(self, erc, values):
        client = values.get(f"{erc}.oauth2.headless.server.client.id")
        secret = values.get(f"{erc}.oauth2.headless.server.client.secret")
        if not client or not secret:
            raise RuntimeError(
                f"no client id or secret for the headless server application {erc} in the routes: is it declared in "
                "client-extension.yaml and deployed?"
            )
        with self.lock:
            if self.cached and self.cached[0] == client and self.cached[2] - 60 > time.monotonic():
                return self.cached[1]
            url = portal_url(values)
            token_uri = resolve(url, values.get(f"{erc}.oauth2.token.uri", "/o/oauth2/token"))
            response = requests.post(
                token_uri,
                data={"grant_type": "client_credentials", "client_id": client, "client_secret": secret},
                verify=TLS_VERIFY,
                timeout=10,
            )
            if response.status_code != 200:
                raise RuntimeError(
                    f"token request for {erc} failed with HTTP {response.status_code}: {response.text[:200]}"
                )
            answer = response.json()
            self.cached = (client, answer["access_token"], time.monotonic() + float(answer.get("expires_in", 600)))
            return self.cached[1]


SERVICE_TOKEN = ServiceToken()


def service_client():
    """A Liferay client with the service's own token, for privileged steps that the caller may trigger but not do
    (MICROSERVICE_GUIDE.md, "Whose token for which step"). Check that the caller may trigger the step first, for
    example with caller_roles(portal). Needs an oAuthApplicationHeadlessServer listed after the user agent
    application in LIFERAY_OAUTH_APPLICATION_EXTERNAL_REFERENCE_CODES."""
    if not SERVICE_ERCS:
        raise RuntimeError("this project declares no headless server application (oAuthApplicationHeadlessServer)")
    values = config()
    return Liferay(portal_url(values), SERVICE_TOKEN.get(SERVICE_ERCS[0], values))


def route_problem(values=None):
    """Why the routes Liferay publishes are unusable, or None. Liferay's address and this application's client id
    come from them; without them no call can be verified."""
    values = values if values is not None else config()
    if not values:
        folders = ", ".join(f"{v}={os.environ.get(v, '(unset)')}" for v in ROUTE_VARIABLES)
        return f"no Liferay routes found ({folders})"
    if not values.get(MAIN_DOMAIN):
        return f"the routes have no {MAIN_DOMAIN}"
    return None


class Keys:
    """Liferay's RS256 token signing keys. Liferay signs its tokens without a key id (kid), so a token without one is
    checked against each published key, as Liferay's own Spring Boot library does; a token with a kid must match that
    key. The keys are fetched once, and again only when no key fits (Liferay rotated them), at most every
    JWKS_REFRESH_SECONDS, so forged tokens cannot make the service hammer Liferay."""

    def __init__(self):
        self.keys = {}  # kid -> key
        self.fetched = 0.0
        self.lock = threading.Lock()

    def _fetch(self, url, values):
        path = values.get(f"{APPLICATION_ERC}.oauth2.jwks.uri", "/o/oauth2/jwks")
        jwks = requests.get(url + path if path.startswith("/") else path, verify=TLS_VERIFY, timeout=10).json()
        self.keys = {
            k.get("kid", str(index)): jwt.PyJWK(k).key
            for index, k in enumerate(jwks.get("keys", []))
            if k.get("kty") == "RSA" and k.get("alg", "RS256") == "RS256"
        }
        self.fetched = time.monotonic()

    def candidates(self, kid, url, values, refresh=False):
        """The keys that may have signed a token with this kid (None: every key)."""
        with self.lock:
            stale = time.monotonic() - self.fetched >= JWKS_REFRESH_SECONDS
            if (not self.keys or refresh or (kid is not None and kid not in self.keys)) and stale:
                self._fetch(url, values)
            if kid is None:
                return list(self.keys.values())
            return [self.keys[kid]] if kid in self.keys else []


KEYS = Keys()
_client_ids = {}  # Liferay URL -> this application's client id, when the routes do not carry it


def client_id(url, values):
    """This application's client id: from the routes, else looked up once in Liferay."""
    published = values.get(f"{APPLICATION_ERC}.oauth2.user.agent.client.id")
    if published:
        return published
    if url not in _client_ids:
        application = requests.get(
            f"{url}/o/oauth2/application?externalReferenceCode={APPLICATION_ERC}", verify=TLS_VERIFY, timeout=10
        ).json()
        _client_ids[url] = application.get("client_id")
    return _client_ids[url]


def _decode(token, keys):
    """The claims of the token signed by one of keys; raises the last error when none verifies it."""
    error = ValueError("no signing key")
    for key in keys:
        try:
            # Liferay sets no audience; exp and iat are checked
            return jwt.decode(token, key, algorithms=["RS256"], options={"verify_aud": False, "require": ["exp"]})
        except jwt.InvalidSignatureError as invalid:
            error = invalid
    raise error


def check_token(token, values, keys=KEYS):
    """The claims of a token Liferay issued to this application; raises ValueError with the reason otherwise."""
    url = portal_url(values)
    header = jwt.get_unverified_header(token)
    if str(header.get("typ", "")).lower() != "at+jwt":
        raise ValueError(f"token type {header.get('typ')!r} is not at+jwt")
    kid = header.get("kid")
    candidates = keys.candidates(kid, url, values)
    if not candidates:
        raise ValueError(f"key id {kid!r} is not one of Liferay's keys")
    try:
        claims = _decode(token, candidates)
    except jwt.InvalidSignatureError:
        # Liferay may have rotated its keys: fetch them again (rate-limited) and retry once
        claims = _decode(token, keys.candidates(kid, url, values, refresh=True))
    expected = client_id(url, values)
    if not expected or claims.get("client_id") != expected:
        raise ValueError(f"token was issued to client {claims.get('client_id')!r}, not to {APPLICATION_ERC}")
    return claims


def verify(request: Request):
    header = request.headers.get("authorization", "")
    if not header.startswith("Bearer "):
        raise HTTPException(401, "missing bearer token")
    token = header.split(" ", 1)[1]
    values = config()
    problem = route_problem(values)
    if problem:
        log.error("cannot verify calls: %s", problem)
        raise HTTPException(503, problem)
    try:
        claims = check_token(token, values)
    except Exception as error:
        log.warning("token rejected: %s", error)
        raise HTTPException(401, "invalid token") from error
    return token, claims, Liferay(portal_url(values), token)


_startup_problem = route_problem()
if _startup_problem:
    # Not fatal: LDM can publish the routes after the container starts, and config() is read per call
    log.error("Liferay routes missing at startup: %s; every call fails with 503 until they appear", _startup_problem)
