"""Checks as a demo persona or as a guest (#4).

Deploy scripts verify their result as the admin. A file's optional "checkAs" list also checks it as the people
the demo shows it to, because a missing permission is invisible to the admin:

    "checkAs": [{"user": "anna.berger@acme-industries.com", "sees": true}, {"user": "guest", "sees": false}]

"user" is a persona's email address (its password comes from the workspace's users files,
liferay/users/<slug>/users.json) or "guest" for a visitor who is not signed in. "sees" says whether that person
must see the deployed thing. Each script supplies the probe that decides what "sees" means for it; run() calls it
as every listed person and returns one problem per mismatch. A probe is probe(client, user) -> (seen, detail).

A probe raises PersonaError when Liferay answers with a server error (5xx): the check could not run, which is
never reported as "does not see", since no permission fixes a Liferay error.

Calls go through the headless APIs with Basic auth. Portal pages and /documents downloads ignore Basic auth, so
a probe that needs them works as a guest only (no credentials needed).
"""

import json
import urllib.error
import urllib.request
from pathlib import Path

from lda import tls

GUEST = "guest"
USERS_FILES = "liferay/users/*/users.json"


class PersonaError(Exception):
    pass


def validate(check_as, where="checkAs"):
    """Problems in a checkAs value (an empty list when it is valid or absent)."""
    if check_as is None:
        return []
    if not isinstance(check_as, list) or not check_as:
        return [f"{where}: must be a non-empty list of {{'user': '<email or guest>', 'sees': true|false}}"]
    problems = []
    for index, entry in enumerate(check_as):
        here = f"{where}[{index}]"
        if not isinstance(entry, dict) or set(entry) != {"user", "sees"}:
            problems.append(f"{here}: needs exactly 'user' and 'sees'")
            continue
        user = entry["user"]
        if not isinstance(user, str) or not (user == GUEST or "@" in user):
            problems.append(f"{here}: 'user' must be a persona's email address or 'guest'")
        if not isinstance(entry["sees"], bool):
            problems.append(f"{here}: 'sees' must be true or false")
    return problems


def password(email, root="."):
    """The demo password of a persona: the password of the users file that lists the user."""
    for path in sorted(Path(root).glob(USERS_FILES)):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            continue
        users = data.get("users") or []
        if any(isinstance(u, dict) and str(u.get("email", "")).lower() == email.lower() for u in users):
            if not data.get("password"):
                raise PersonaError(f"{path.as_posix()} lists {email} but has no password")
            return data["password"]
    raise PersonaError(f"no users file in liferay/users/ lists {email}; deploy the persona first")


def client(liferay, user, root="."):
    """A client that calls Liferay as the persona, or as a guest."""
    if user == GUEST:
        return liferay.as_guest()
    return liferay.as_user(user, password(user, root))


def run(liferay, check_as, probe, what, root="."):
    """Calls probe(client, user) -> (seen, detail) as each person in check_as; returns one problem per mismatch."""
    problems = []
    for entry in check_as or []:
        user = entry["user"]
        who = "a guest" if user == GUEST else user
        try:
            seen, detail = probe(client(liferay, user, root), user)
        except PersonaError as error:
            problems.append(f"cannot check as {who}: {error}")
            continue
        if seen != entry["sees"]:
            verb = "does not see" if entry["sees"] else "sees"
            problems.append(f"{who} {verb} {what} ({detail})")
    return problems


def server_error(status, data, path):
    """Raises PersonaError for a server error (5xx), with Liferay's problem detail: the check could not run."""
    if isinstance(status, int) and status >= 500:
        detail = ""
        if isinstance(data, dict):
            detail = data.get("detail") or data.get("title") or ""
        raise PersonaError(  # builder-only
            f"Liferay answered HTTP {status} for {path}{': ' + str(detail) if detail else ''}; "
            "this is a Liferay error, not a permission problem"
        )


def report(check_as):
    """One line naming who the checks ran as, for the script's success message."""
    names = ["guest" if e["user"] == GUEST else e["user"] for e in check_as or []]
    return f"checked as {', '.join(names)}" if names else ""


def rows(path):
    """A probe for a collection endpoint: seen when it answers 200 with at least one item."""

    def probe(client, user):
        status, data = client.get(path + ("&" if "?" in path else "?") + "pageSize=1")
        server_error(status, data, path)
        if status != 200:
            return False, f"HTTP {status}"
        count = data.get("totalCount", 0) if isinstance(data, dict) else 0
        return count > 0, f"{count} item(s) from {path}"

    return probe


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def page(api_path, page_path):
    """A probe for a content page. A persona reads it through the site pages API (api_path); a guest opens the
    page itself (page_path, e.g. /web/acme/partners), since the API refuses guests even on public pages. A guest
    who may not see a page is redirected to sign in, so only a 200 without a redirect counts.

    The persona read leaves out the page definition (restrictFields=pageDefinition): converting it fails with
    HTTP 500 for every page whose Style Book is in a design library (Liferay bug, #303; seen on 2026.Q4.3), while
    the read without it still answers 404 to a user without VIEW (verified live, #304)."""

    def probe(client, user):
        if user != GUEST:
            path = api_path + ("&" if "?" in api_path else "?") + "restrictFields=pageDefinition"
            status, data = client.get(path)
            server_error(status, data, api_path)
            return status == 200, f"HTTP {status} from {api_path}"
        opener = urllib.request.build_opener(
            _NoRedirect, urllib.request.HTTPSHandler(context=tls.context_for(client.host))
        )
        try:
            with opener.open(urllib.request.Request(client.host + page_path), timeout=120) as response:
                status = response.status
        except urllib.error.HTTPError as error:
            status = error.code
        server_error(status, None, page_path)
        return status == 200, f"HTTP {status} for {page_path}" + (
            " (redirected to sign in)" if 300 <= status < 400 else ""
        )

    return probe
