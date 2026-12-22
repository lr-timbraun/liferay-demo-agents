"""Browser sessions for LDA scripts (#34): Chromium through Playwright, signed in as a demo persona, the admin or a
guest, with waits that never rely on network idle, screenshots and a record of what each step did.

    from lda.browser import Browser

    with Browser() as browser:
        session = browser.open("anna.berger@acme-industries.com")   # or "guest", or "admin"
        session.goto("/web/acme/claims")
        session.run([{"click": "New Claim"}, {"fill": {"label": "Asset ID", "value": "PUMP-704B"}}])
        problems = session.expect([{"text": "Claim submitted"}, {"no_errors": True}])
        session.screenshot("tests/receipts/run/step_04_submitted.png")

Run it from the workspace root: the host comes from .env (lda.env), persona passwords from liferay/users/*/users.json
(lda.personas), and the admin's from .env. Each persona signs in once through Liferay's login form; the session is
kept in tests/.sessions/ (the workspace root is not versioned) and used again until Liferay asks to sign in again.

Actions and expectations are plain JSON (references/UI_LIBRARY.md in the browser-use skill), so scene test files
(lda.scene) and agents exploring a page (browse.py) use the same vocabulary.
"""

import json
import re
import sys
import time
import urllib.parse
from pathlib import Path

from lda import env, personas

SESSIONS = Path("tests/.sessions")
SESSION_MAX_AGE = 20 * 60  # seconds; Liferay ends an idle session after 30 minutes by default
VIEWPORT = {"width": 1440, "height": 900}
TIMEOUT = 15.0  # seconds an action or expectation waits for its element
NAV_TIMEOUT = 60.0  # seconds a page load may take
QUIET = 0.5  # seconds without DOM changes that count as settled
SETTLE_MAX = 10.0  # seconds ready() waits for a settled page before it carries on anyway
ADMIN = "admin"
GUEST = personas.GUEST
LOGIN_FIELD = "#_com_liferay_login_web_portlet_LoginPortlet_login"
PASSWORD_FIELD = "#_com_liferay_login_web_portlet_LoginPortlet_password"
# The login portlet's own button: a bare button[type=submit] is the search bar's, and the login never happens
LOGIN_BUTTON = 'button[id*="LoginPortlet_"][type="submit"]'
# Liferay's and Clay's loading indicators; ready() waits until none is visible
BUSY = ".loading-animation, .spinner-border, .lfr-spinner, .loading-icon"
# Error messages Liferay shows in a page (expect no_errors)
ERROR_SELECTORS = (
    ".alert-danger, .portlet-msg-error, .lfr-alert-container .alert-danger, .has-error .form-feedback-item"
)
UNAVAILABLE = re.compile(r"is temporarily unavailable|An unexpected error occurred", re.I)
# Pages Liferay sends a new user to after the first sign-in, instead of the page they asked for
FIRST_LOGIN_PAGES = {
    "update_terms_of_use": "accept the terms of use",
    "update_password": "set a new password (passwordReset)",
    "update_reminder_query": "answer a password reminder question",
}
# The page editor (a content page with ?p_l_mode=edit): the page being edited, and what outline() shows of the editor
PAGE_EDITOR_LAYOUT = ".page-editor__layout-viewport"
PAGE_EDITOR_PARTS = (
    ("page editor toolbar", ".page-editor__toolbar"),
    ("page being edited", PAGE_EDITOR_LAYOUT),
    ("selected item", ".page-editor__page-structure__item-configuration, .page-editor__item-configuration-sidebar"),
)
# A split button's options toggle, or any button that only opens a menu: a name that matches both a split button's
# main action and its toggle ("Submit for Workflow", "Submit for Workflow Options") means the main action
NOT_MENU_TOGGLE = (
    "xpath=self::*[not(@aria-haspopup='true' or @aria-haspopup='menu' "
    "or contains(concat(' ', normalize-space(@class), ' '), ' dropdown-toggle '))]"
)
TOKEN_HINT = (
    "the OAuth2 token request was refused (invalid_grant): a demo user who is not an administrator needs VIEW and "
    "CREATE_TOKEN on com.liferay.oauth2.provider.model.OAuth2Application in one of their roles "
    "(user-permission-management skill)"
)

SETTLE_JS = """([busy, quiet, max]) => new Promise(resolve => {
  const start = performance.now();
  let last = start;
  // Only elements added or removed count as change (content rendering); text updates (clocks, counters) and
  // attribute changes (animations, carousels) do not, or a page with a clock would never settle
  const observer = new MutationObserver(list => {
    if (list.some(m => [...m.addedNodes, ...m.removedNodes].some(n => n.nodeType === 1))) last = performance.now();
  });
  observer.observe(document, {subtree: true, childList: true});
  const visible = el => el.getClientRects().length && getComputedStyle(el).visibility !== 'hidden';
  const tick = () => {
    const now = performance.now();
    const settled = document.readyState === 'complete'
      && ![...document.querySelectorAll(busy)].some(visible) && now - last >= quiet;
    if (settled || now - start >= max) { observer.disconnect(); resolve(settled); }
    else setTimeout(tick, 100);
  };
  tick();
})"""


# Liferay navigates between its pages without loading a new document (its single-page navigation): a click only
# starts a fetch of the next page, and the URL and the content change when it has arrived. Until then the old page
# stays still, so a settled DOM says nothing about whether the click is done (#548). This script, run in every
# document before its own scripts, notes each such navigation from Liferay's own events, and ready() waits for it.
NAVIGATION_HOOK_JS = """(() => {
  window.__ldaNavigating = false;
  let tries = 0;
  const hook = () => {
    if (!window.Liferay || typeof window.Liferay.on !== 'function') {
      if (tries++ < 400) setTimeout(hook, 50);  // Liferay is defined by the page's scripts; not every page has it
      return;
    }
    Liferay.on('beforeNavigate', () => { window.__ldaNavigating = true; });
    Liferay.on('startNavigate', () => { window.__ldaNavigating = true; });
    Liferay.on('endNavigate', () => { window.__ldaNavigating = false; });
    Liferay.on('navigationError', () => { window.__ldaNavigating = false; });
  };
  hook();
})();"""

NAVIGATION_WAIT_JS = """(max) => new Promise(resolve => {
  const start = performance.now();
  const tick = () => {
    if (!window.__ldaNavigating) resolve(true);
    else if (performance.now() - start >= max) resolve(false);
    else setTimeout(tick, 50);
  };
  tick();
})"""


class BrowserError(Exception):
    """A problem that stops a browser script: Playwright missing, Liferay unreachable, a login that fails."""


def setup_problems():
    """What the browser scripts miss on this machine, each as (what, the command that installs it)."""
    problems = []
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return [
            ("the Playwright package", "python -m pip install playwright"),
            ("Chromium for Playwright", "python -m playwright install chromium"),
        ] + _pypdf_problem()
    try:
        with sync_playwright() as playwright:
            if not Path(playwright.chromium.executable_path).exists():
                problems.append(("Chromium for Playwright", "python -m playwright install chromium"))
    except Exception:
        problems.append(("Chromium for Playwright", "python -m playwright install chromium"))
    return problems + _pypdf_problem()


def _pypdf_problem():
    try:
        import pypdf  # noqa: F401
    except ImportError:
        return [("the pypdf package (reads PDFs)", "python -m pip install pypdf")]
    return []


# Git Bash on Windows turns an argument that starts with / into a path under its install folder unless
# MSYS_NO_PATHCONV=1 is set: /web/acme/claims arrives as C:/Program Files/Git/web/acme/claims (#434)
_GIT_BASH_PATH = re.compile(r"^[A-Za-z]:/(?:[^/]+/)*?(?:Git|PortableGit)(?:/|$)(?P<rest>.*)$", re.I)


def unmangle(path):
    """The page path Git Bash was given, for one it rewrote into a Windows path through its install folder; None for
    any other path."""
    match = _GIT_BASH_PATH.match(str(path).strip().replace("\\", "/"))
    return "/" + match.group("rest") if match else None


def url(path, host=None):
    """An absolute URL for a path on the Liferay host (from .env), with forward slashes on every OS. Absolute URLs
    are returned as they are; a path Git Bash rewrote is recovered first, with a note."""
    path = str(path).strip()
    if re.match(r"^https?://", path, re.I):
        return path
    original = unmangle(path)
    if original is not None:
        print(
            f"Note: Git Bash rewrote the page path to '{path}'; using '{original}'. "
            "Set MSYS_NO_PATHCONV=1 or pass a full URL to avoid this.",
            file=sys.stderr,
        )
        path = original
    host = (host or env.get_host()).rstrip("/")
    return host + "/" + path.replace("\\", "/").lstrip("/")


def origin(address):
    """scheme://host[:port] of a URL; the .env host for anything else (about:blank)."""
    split = urllib.parse.urlsplit(address or "")
    return f"{split.scheme}://{split.netloc}" if split.scheme in ("http", "https") else env.get_host().rstrip("/")


def slug(user):
    return re.sub(r"[^a-z0-9.@_-]+", "_", user.lower())


def credentials(user, root="."):
    """(email, password) for a persona's email address or 'admin'."""
    if user == ADMIN:
        return env.get_admin_email(), env.get_admin_password()
    try:
        return user, personas.password(user, root)
    except personas.PersonaError as error:
        # The admin's own email address works as well as 'admin'
        if env.get_env_path() and user.lower() == env.get_admin_email().lower():
            return env.get_admin_email(), env.get_admin_password()
        raise BrowserError(str(error)) from None


def target_text(target):
    """A short description of a target for messages: 'button "Submit"', 'label "Asset ID"'."""
    if isinstance(target, str):
        return f'"{target}"'
    for key in ("role", "label", "text", "placeholder", "selector", "testid"):
        if key in target:
            value = target[key]
            if key == "role":
                return f'{value} "{target.get("name", "")}"'
            return f'{key} "{value}"'
    return json.dumps(target)


class Browser:
    """A headless Chromium; open() gives a Session per persona. Use it as a context manager."""

    def __init__(self, root=".", headless=True, timeout=TIMEOUT):
        self.root = Path(root)
        self.headless = headless
        self.timeout = timeout
        self._playwright = None
        self._browser = None

    def __enter__(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise BrowserError(
                "Playwright is not installed: python -m pip install playwright, then python -m playwright install "
                "chromium"
            ) from None
        self._playwright = sync_playwright().start()
        try:
            self._browser = self._playwright.chromium.launch(headless=self.headless)
        except Exception as error:
            self._playwright.stop()
            if "Executable doesn't exist" in str(error) or "playwright install" in str(error):
                raise BrowserError(
                    "Chromium for Playwright is missing: python -m playwright install chromium"
                ) from None
            raise
        return self

    def __exit__(self, *exc):
        if self._browser:
            self._browser.close()
        if self._playwright:
            self._playwright.stop()

    def open(self, user=GUEST):
        """A new session (its own cookies, like a separate browser window) for a persona, 'admin' or 'guest'."""
        session = Session(self, user)
        session.start()
        return session


class Session:
    """One browser window signed in as one user. Records console errors, uncaught page errors and the responses
    of Liferay's APIs, so a step can check what happened while it ran."""

    def __init__(self, browser, user=GUEST):
        self.browser = browser
        self.user = user
        self.timeout = browser.timeout
        self.context = None
        self.page = None
        self.events = []  # (kind, detail): console, pageerror, response, token, call, dialog
        self.dialog_answers = []  # how the next native dialogs are answered ({"dialog": ...} actions), in order
        self._calls = {}  # id(request) -> (request, its "call" detail), until the answer arrives
        self._signed_in_origins = set()

    # --- lifecycle -----------------------------------------------------------------------------------------

    def state_file(self, user=None):
        return self.browser.root / SESSIONS / f"{slug(user or self.user)}.json"

    def start(self):
        state = self.state_file()
        use_state = self.user != GUEST and state.exists() and time.time() - state.stat().st_mtime < SESSION_MAX_AGE
        self.context = self.browser._browser.new_context(
            # Playwright cannot be given mkcert's root CA (see lda.tls), and Chromium on Linux trusts it only when
            # mkcert could install it in NSS. The browser drives the local demo, and its cookies are bound to the
            # origin, so a skipped check for another host cannot expose Liferay's session (#474).
            ignore_https_errors=True,
            viewport=VIEWPORT,
            storage_state=str(state) if use_state else None,
        )
        self.context.set_default_timeout(self.timeout * 1000)
        self.context.set_default_navigation_timeout(NAV_TIMEOUT * 1000)
        self.context.route("**/o/oauth2/token*", self._token_route)
        self.context.add_init_script(NAVIGATION_HOOK_JS)
        self.page = self.context.new_page()
        self._listen(self.page)
        self.context.on("page", self._listen)

    def close(self):
        if self.user != GUEST and self.signed_in():
            self.save()  # keeps the session fresh for the next script
        self.context.close()

    def save(self):
        path = self.state_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        self.context.storage_state(path=str(path))

    def switch(self, user):
        """Continue as another user, at the same URL (a new window with that user's cookies)."""
        where = self.page.url if self.page and self.page.url.startswith("http") else None
        self.close()
        self.user = user
        self._signed_in_origins = set()
        self.start()  # events go on in the same record, so marks taken before the switch stay valid
        if where:
            self.goto(where)

    def _listen(self, page):
        page.on("dialog", self._dialog)
        page.on("console", lambda m: m.type == "error" and self.events.append(("console", m.text[:300])))
        page.on("pageerror", lambda e: self.events.append(("pageerror", str(e)[:300])))
        page.on("request", self._request)
        page.on("response", self._response)
        page.on("requestfailed", self._request_failed)

    def _dialog(self, dialog):
        """Answers a native dialog (alert, confirm, prompt, beforeunload) and records it (#527). The next answer a
        {"dialog": ...} action set applies; without one the dialog is dismissed, as Playwright does by itself, but
        the record names it. A message that does not contain the answer's text is dismissed: an unexpected question
        is never confirmed."""
        try:
            message = dialog.message or ""
            answer = self.dialog_answers.pop(0) if self.dialog_answers else None
            accept = bool(answer and answer["accept"])
            mismatch = bool(answer and answer.get("text") and answer["text"].lower() not in message.lower())
            if mismatch:
                accept = False
            detail = {
                "type": dialog.type,
                "message": message[:300],
                "answer": "accepted" if accept else "dismissed",
                "asked": answer is not None,
            }
            if mismatch:
                detail["expected"] = answer["text"]
            self.events.append(("dialog", detail))
            if accept:
                value = answer.get("value")
                dialog.accept(str(value)) if value is not None and dialog.type == "prompt" else dialog.accept()
            else:
                dialog.dismiss()
        except Exception:
            pass  # a dialog of a closed page

    def dialogs(self, mark=0):
        """The native dialogs since the mark: type, message, answer ('accepted' or 'dismissed'), asked (a dialog
        action said how to answer it) and, when its message did not match, the text the action expected."""
        return self.events_since(mark, "dialog")

    def dialog_notes(self, mark=0):
        """One line per native dialog that was dismissed although no action asked for that: they used to pass
        silently, and the step's action was cancelled without a trace."""
        return [
            f'a {d["type"]} dialog "{d["message"]}" was dismissed (add {{"dialog": "accept"}} before the action '
            "that opens it)"
            for d in self.dialogs(mark)
            if not d["asked"]
        ]

    def _request(self, request):
        """An API call is recorded when its request starts, so it belongs to the step that made it even when its
        answer arrives during the next one."""
        try:
            path = urllib.parse.urlsplit(request.url).path
            if "/o/" not in path or is_static(path, request.resource_type):
                return
            body = request.post_data_buffer
            detail = {"method": request.method, "url": request.url, "status": None, "ms": None}
            detail["bytes"] = len(body) if body else 0
            self._calls[id(request)] = (request, detail)  # the request is kept, so its id is not reused
            self.events.append(("call", detail))
        except Exception:
            pass  # a request of a closed page

    def _response(self, response):
        try:
            request = response.request
            path = urllib.parse.urlsplit(response.url).path
            self._answer(request, path, response)
            if "/o/" not in path and request.resource_type != "document":
                return
            self.events.append(("response", {"method": request.method, "url": response.url, "status": response.status}))
        except Exception:
            pass  # a response of a closed page

    def _answer(self, request, path, response):
        request, detail = self._calls.pop(id(request), (request, None))
        if detail is None:
            return
        detail["status"] = response.status
        start = (request.timing or {}).get("responseStart", -1)
        detail["ms"] = round(start) if start is not None and start >= 0 else None
        if response.status >= 400 and not is_token_endpoint(path):
            # Kept for api_calls(): a response's body can't be read inside an event handler
            detail["request_body"] = request.post_data_buffer
            detail["_response"] = response

    def _request_failed(self, request):
        _, detail = self._calls.pop(id(request), (request, None))
        if detail is not None:
            detail["error"] = str(request.failure or "failed")[:200]

    def api_calls(self, mark=0):
        """The Liferay API calls a step made (#282), in the order their requests started: method, path (query
        values that may carry secrets replaced), status (None while no answer has arrived), ms until the response
        arrived and the request body's size. Static assets and pages are left out. A failed call (4xx/5xx) also
        gets the start of its request and response bodies, redacted; an OAuth2 endpoint never does. Headers are
        never recorded."""
        calls = []
        for detail in self.events_since(mark, "call"):
            call = api_call(detail)
            if call is None:
                continue
            if "error" in detail:
                call["error"] = detail["error"]
            if "_response" in detail:
                call["request_body"] = excerpt(detail.get("request_body"))
                try:
                    call["response_body"] = excerpt(detail["_response"].body())
                except Exception:
                    call["response_body"] = ""  # gone after the page navigated away
            calls.append(call)
        return calls

    def mark(self):
        """A position in the event record; events_since(mark) is what happened after it."""
        return len(self.events)

    def events_since(self, mark, kind=None):
        return [detail for k, detail in self.events[mark:] if kind is None or k == kind]

    def token_hints(self, mark=0):
        """One hint per refused OAuth2 token request (a custom element calling a microservice as the user)."""
        hints = []
        for hint in self.events_since(mark, "token"):
            if hint not in hints:
                hints.append(hint)
        return hints

    def _token_route(self, route):
        """Token requests pass through here, so a refusal's reason can be read (a response's body can't be read
        from an event handler)."""
        try:
            response = route.fetch()
        except Exception:
            route.continue_()
            return
        if response.status == 400:
            try:
                body = response.text()
            except Exception:
                body = ""
            self.events.append(
                (
                    "token",
                    TOKEN_HINT if "invalid_grant" in body else f"the OAuth2 token request answered 400: {body[:200]}",
                )
            )
        route.fulfill(response=response)

    # --- navigation and waiting ----------------------------------------------------------------------------

    def goto(self, path):
        """Open a page and wait until it is ready. A persona whose session ended signs in again first."""
        target = url(path)
        self.page.goto(target, wait_until="domcontentloaded")
        if self.user != GUEST and not self.signed_in():
            self.login()
            self.page.goto(target, wait_until="domcontentloaded")
        self.ready()
        return self.page

    def signed_in(self):
        try:
            return bool(
                self.page.evaluate(
                    "() => !!(window.Liferay && Liferay.ThemeDisplay && Liferay.ThemeDisplay.isSignedIn())"
                )
            )
        except Exception:
            return False

    def ready(self, settle_max=SETTLE_MAX):
        """Wait until the page has loaded, no loading indicator shows and no element has been added or removed for
        a moment. Never waits for network idle: pages that poll would never reach it. A page that keeps adding
        elements is accepted after settle_max seconds. Returns True when the page settled.

        A navigation Liferay started without a new document (a link in its pages) is waited for first: the page it
        leaves stays still while the next one loads (#548)."""
        try:
            self.page.evaluate(NAVIGATION_WAIT_JS, NAV_TIMEOUT * 1000)
        except Exception:
            pass  # a new document replaced the page: the waits below are for it
        try:
            self.page.wait_for_load_state("load", timeout=NAV_TIMEOUT * 1000)
        except Exception:
            pass  # a slow third-party resource must not fail the step; the DOM check below decides
        try:
            return bool(self.page.evaluate(SETTLE_JS, [BUSY, QUIET * 1000, settle_max * 1000]))
        except Exception:
            # The page navigated while we waited (a click that loads a new page): wait for the new one
            try:
                self.page.wait_for_load_state("domcontentloaded", timeout=NAV_TIMEOUT * 1000)
                return bool(self.page.evaluate(SETTLE_JS, [BUSY, QUIET * 1000, settle_max * 1000]))
            except Exception:
                return False

    def login(self, user=None):
        """Sign in through Liferay's login form on the current page's host and keep the session."""
        email, password = credentials(user or self.user, self.browser.root)
        host = origin(self.page.url)
        self.page.goto(url("/c/portal/login", host), wait_until="domcontentloaded")
        try:
            self.page.locator(LOGIN_FIELD).fill(email)
        except Exception:
            raise BrowserError(f"{host} shows no Liferay login form (is Liferay running?)") from None
        self.page.locator(PASSWORD_FIELD).fill(password)
        self.page.locator(LOGIN_BUTTON).first.click()
        deadline = time.time() + NAV_TIMEOUT
        while time.time() < deadline:
            for marker, need in FIRST_LOGIN_PAGES.items():
                if marker in self.page.url:
                    raise BrowserError(
                        f"{email} signed in, but Liferay asks them to {need}: fix the user in its users file and "
                        "deploy it again"
                    )
            if self.signed_in():
                self._signed_in_origins.add(host)
                self.save()
                return
            alert = self.page.locator(".alert-danger").filter(visible=True)
            if alert.count():
                raise BrowserError(f"{email} cannot sign in: {alert.first.inner_text().strip()}")
            self.page.wait_for_timeout(250)
        raise BrowserError(f"{email} did not get signed in within {NAV_TIMEOUT:.0f} s")

    # --- finding elements ----------------------------------------------------------------------------------

    def scope(self, where=None):
        """The page, or a part of it: 'modal' (the open dialog; its iframe when it has one) or a CSS selector."""
        page = self.page
        if not where:
            return page
        if where == "modal":
            dialog = page.locator(".modal.show, .modal[style*='display: block'], [role=dialog]").filter(visible=True)
            if dialog.count() == 0:
                raise LookupError("no dialog is open")
            dialog = dialog.last
            if dialog.locator("iframe").count():
                return dialog.frame_locator("iframe").first
            return dialog
        return page.locator(where).filter(visible=True).first

    def locate(self, target):
        """A Playwright locator for a target's first visible match (or its nth, counted from 0): a string (a
        button, link, menu item, tab or option with that name, else that text) or an object with role+name, label,
        text, placeholder, selector or testid, plus optional in ('modal' or a CSS selector), exact and nth."""
        found = self.prefer_main(self.matches(target))
        return found.nth(target["nth"]) if isinstance(target, dict) and "nth" in target else found.first

    def prefer_main(self, found):
        """The matches without menu toggles when there are any: a split button's main action wins over its toggle,
        whose name often contains the main action's ("Submit for Workflow Options")."""
        try:
            main = found.locator(NOT_MENU_TOGGLE)  # self:: keeps it in the matches' frame (dialogs in iframes)
            return main if main.count() else found
        except Exception:
            return found

    def matches(self, target, default_roles=("button", "link", "menuitem", "tab", "option")):
        """All visible matches of a target (see locate)."""
        if isinstance(target, str):
            target = {"name": target}
        root = self.scope(target.get("in"))
        exact = target.get("exact", False)
        if "role" in target:
            found = root.get_by_role(target["role"], name=target.get("name"), exact=exact)
            if target.get("name"):
                # The text a person sees counts as the name too: Liferay gives some buttons a longer accessible
                # name ("Submit T281 Offer for Workflow Ctrl + Alt + Enter" shows "Submit for Workflow")
                shown = re.compile(rf"^\s*{re.escape(target['name'])}\s*$") if exact else target["name"]
                found = found.or_(root.get_by_role(target["role"]).filter(has_text=shown))
        elif "label" in target:
            found = root.get_by_label(target["label"], exact=exact)
            found = found.or_(root.get_by_placeholder(target["label"], exact=exact))
        elif "placeholder" in target:
            found = root.get_by_placeholder(target["placeholder"], exact=exact)
        elif "selector" in target:
            found = root.locator(target["selector"])
        elif "testid" in target:
            found = root.locator(f"[data-qa-id='{target['testid']}'], [data-testid='{target['testid']}']")
        elif "text" in target:
            found = root.get_by_text(target["text"], exact=exact)
        elif "name" in target:
            name = target["name"]
            found = None
            for role in default_roles:
                by_role = root.get_by_role(role, name=name, exact=exact)
                found = by_role if found is None else found.or_(by_role)
            found = found.or_(root.get_by_text(name, exact=True))
        else:
            raise ValueError(f"target {json.dumps(target)} needs role, label, text, placeholder, selector or name")
        return found.filter(visible=True)

    def find(self, target, timeout=None):
        """The visible element for a target; LookupError naming the target when none appears in time."""
        limit = timeout or self.timeout
        if isinstance(target, str) or ("name" in target and "role" not in target and "exact" not in target):
            # A bare name: an element with exactly that name wins ("Request" is not "Rita Request User Profile");
            # a name that merely contains it counts only when no exact match shows within a third of the time
            spec = {"name": target} if isinstance(target, str) else dict(target)
            nth = spec.pop("nth", 0)
            exact, loose = self.matches({**spec, "exact": True}), self.matches({**spec, "exact": False})
            deadline = time.time() + limit
            while True:
                if exact.count() > nth:
                    return self.prefer_main(exact).nth(nth)
                if time.time() >= deadline - limit * 2 / 3 and loose.count() > nth:
                    return self.prefer_main(loose).nth(nth)
                if time.time() >= deadline:
                    raise LookupError(f"{target_text(target)} not found on {self.page.url}")
                time.sleep(0.2)
        try:
            self.locate(target).wait_for(state="visible", timeout=limit * 1000)
        except Exception:
            raise LookupError(f"{target_text(target)} not found on {self.page.url}") from None
        return self.locate(target)  # again: a split button's toggle may have shown before its main action

    # --- actions -------------------------------------------------------------------------------------------

    def run(self, actions, timeout=None):
        """Run actions in order; raises LookupError or BrowserError at the first that fails."""
        from lda import liferay_ui

        mark = None  # set at the first action that runs: a bad argument is refused before the page is touched
        for index, action in enumerate(actions):
            if not isinstance(action, dict) or len(action) != 1:
                raise ValueError(f"action {index + 1}: must be an object with one key, e.g. {{'click': 'Save'}}")
            ((name, arg),) = action.items()
            handler = ACTIONS.get(name) or liferay_ui.ACTIONS.get(name)
            if handler is None:
                raise ValueError(f"action {index + 1}: unknown action '{name}'")
            problems = (ARG_CHECKS.get(name) or liferay_ui.ARG_CHECKS.get(name, lambda arg: []))(arg)
            if problems:
                raise ValueError(f"action {index + 1} ({name}): {'; '.join(problems)}")
            if mark is None:
                mark = self.mark()
                self.dialog_answers = []
            try:
                handler(self, arg, timeout or self.timeout)
            except (LookupError, BrowserError) as error:
                raise type(error)(f"action {index + 1} ({name}): {error}") from None
            except Exception as error:  # Playwright errors: keep the first line, it says what went wrong
                first = str(error).strip().splitlines()[0] if str(error).strip() else type(error).__name__
                raise LookupError(f"action {index + 1} ({name}): {first}") from None
            self.ready()
        if mark is not None:
            self._check_dialogs(actions, mark, timeout or self.timeout)

    def _check_dialogs(self, actions, mark, timeout):
        """After a run: every dialog an action asked for appeared and matched its text."""
        index = next((i for i, a in enumerate(actions) if isinstance(a, dict) and "dialog" in a), None)
        if index is None:
            return
        _poll(lambda: not self.dialog_answers, min(timeout, 5))
        where = f"action {index + 1} (dialog)"
        for d in self.dialogs(mark):
            if d.get("expected"):
                raise LookupError(  # builder-only
                    f'{where}: a {d["type"]} dialog said "{d["message"]}", not "{d["expected"]}"; it was dismissed'
                )
        if self.dialog_answers:
            self.dialog_answers = []
            raise LookupError(f"{where}: no native dialog appeared after it")  # builder-only

    # --- expectations --------------------------------------------------------------------------------------

    def expect(self, expectations, since=0, timeout=None):
        """Check expectations; returns the problems (an empty list when all hold). Each waits up to timeout."""
        from lda import liferay_ui

        problems = []
        for index, expectation in enumerate(expectations or []):
            if not isinstance(expectation, dict) or not expectation:
                problems.append(f"expectation {index + 1}: must be an object, e.g. {{'text': 'Saved'}}")
                continue
            name = next(iter(expectation))
            handler = EXPECTATIONS.get(name) or liferay_ui.EXPECTATIONS.get(name)
            if handler is None:
                problems.append(f"expectation {index + 1}: unknown expectation '{name}'")
                continue
            try:
                problem = handler(self, expectation, since, timeout or self.timeout)
            except Exception as error:
                first = str(error).strip().splitlines()[0] if str(error).strip() else type(error).__name__
                problem = first
            if problem:
                problems.append(problem)
        return problems

    # --- output --------------------------------------------------------------------------------------------

    def screenshot(self, path, full_page=False):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.page.screenshot(path=str(path), full_page=full_page)
        return path.as_posix()

    def outline(self, full=False, urls=False, max_lines=200):
        """The page as a short accessibility outline (roles and names, as targets use them): the page's own
        content (the site's header and the main content) and any open dialog or menu. full=True outlines the whole
        page, Liferay's control and product menus included, without a line limit."""
        page = self.page
        parts = []
        main = page.locator("#main-content")
        editor = page.locator(PAGE_EDITOR_LAYOUT).filter(visible=True)
        if not full and editor.count():
            # The page editor: its toolbar, the page being edited and the selected item's configuration
            for title, selector in PAGE_EDITOR_PARTS:
                part = page.locator(selector).filter(visible=True)
                if part.count():
                    parts.append((title, part.first))
        elif full or not main.count():
            parts.append(("page", page.locator("body")))
            max_lines = None if full else max_lines
        else:
            header = page.locator("#wrapper [role=banner], #wrapper header").filter(visible=True)
            if header.count():
                parts.append(("header", header.first))
            parts.append(("main content", main.first))
        overlays = page.locator(
            ".modal.show, [role=dialog], .dropdown-menu.show, [role=listbox], "
            # Menus that are part of the page, not opened by a click: navigation, the page editor's sidebars
            "[role=menu]:not(nav [role=menu]):not([role=menu] [role=menu]):not(.page-editor__sidebar [role=menu])"
        ).filter(visible=True)
        for i in range(min(overlays.count(), 3)):
            overlay = overlays.nth(i)
            if overlay.locator("iframe").count():
                parts.append(("dialog (iframe)", overlay.frame_locator("iframe").first.locator("body")))
            else:
                parts.append(("open " + (overlay.get_attribute("role") or "dialog"), overlay))
        lines, shown = [], set()
        for title, locator in parts:
            try:
                snapshot = locator.aria_snapshot()
            except Exception:
                continue
            body = snapshot.split("\n", 1)[-1]
            if body in shown:
                continue  # the same menu matched as dialog and as menu
            shown.add(body)
            lines.append(f"## {title}")
            kept = [line for line in snapshot.splitlines() if urls or not line.strip().startswith("- /url:")]
            for i, line in enumerate(kept):
                indent = len(line) - len(line.lstrip())
                following = kept[i + 1] if i + 1 < len(kept) else ""
                if line.endswith(":") and len(following) - len(following.lstrip()) <= indent:
                    line = line[:-1]  # its only children were URLs
                lines.append(line if len(line) <= 160 else line[:157] + "...")
        if max_lines and len(lines) > max_lines:
            hidden = len(lines) - max_lines
            lines = lines[:max_lines] + [f"... {hidden} more lines (--full-outline to see all, --in to narrow)"]
        seen = self.dialogs()
        if seen:
            lines.append("## native dialogs")
            lines += [f'- {d["type"]} "{d["message"]}": {d["answer"]}' for d in seen[-5:]]
        who = self.user if self.signed_in() or self.user == GUEST else f"{self.user} (NOT signed in)"
        head = [f"URL: {page.url}", f"Title: {page.title()}", f"User: {who}"]
        return "\n".join(head + lines)


# --- actions: handler(session, argument, timeout) ------------------------------------------------------------


def _goto(session, path, timeout):
    session.goto(path)


def _click(session, target, timeout):
    element = session.find(target, timeout)
    element.click()


def _fill(session, arg, timeout):
    if "value" not in arg:
        raise ValueError("fill needs a value")
    element = session.find({k: v for k, v in arg.items() if k != "value"}, timeout)
    element.fill(str(arg["value"]))


def _select(session, arg, timeout):
    """A choice: a native select, a Clay or ARIA dropdown (open it, pick the option), or a radio button or
    checkbox labelled with the option when no label is given."""
    option = str(arg.get("option", ""))
    if not option:
        raise ValueError("select needs an option")
    field = {k: v for k, v in arg.items() if k != "option"}
    if not field:
        choice = session.locate({"label": option, "exact": arg.get("exact", False)})
        if choice.count() and choice.evaluate("e => e.type === 'radio' || e.type === 'checkbox'"):
            choice.check()
            return
        session.find(option, timeout).click()
        return
    if "label" in field:
        # A radio group or checkbox group named by the label: pick its option
        root = session.scope(field.get("in"))
        groups = root.get_by_role("radiogroup", name=field["label"]).or_(root.get_by_role("group", name=field["label"]))
        groups = groups.filter(visible=True)
        plain = session.locate(field)
        deadline = time.time() + timeout
        while time.time() < deadline and not groups.count() and not plain.count():
            time.sleep(0.2)
        if groups.count():
            group = groups.first
            choice = group.get_by_role("radio", name=option).or_(group.get_by_role("checkbox", name=option))
            if not choice.count():
                raise LookupError(f'{target_text(field)} has no option "{option}"')
            choice.first.check()
            return
    element = session.find(field, timeout)
    tag = element.evaluate("e => e.tagName.toLowerCase()")
    if tag == "select":
        element.select_option(label=option)
        return
    element.click()
    session.ready(settle_max=2)
    for role in ("option", "menuitem", "menuitemradio"):
        candidate = session.page.get_by_role(role, name=option).filter(visible=True)
        if candidate.count():
            candidate.first.click()
            return
    session.find({"text": option, "exact": True}, timeout).click()


def _check(session, target, timeout):
    session.find(target, timeout).check()


def _uncheck(session, target, timeout):
    session.find(target, timeout).uncheck()


def _upload(session, arg, timeout):
    file = Path(str(arg.get("file", "")).strip())
    if not file.is_file():
        raise BrowserError(f"file to upload not found: {file.as_posix()}")
    target = {k: v for k, v in arg.items() if k != "file"} or {"selector": "input[type=file]"}
    locator = session.locate(target)
    if locator.count() and locator.evaluate("e => e.tagName === 'INPUT' && e.type === 'file'"):
        locator.set_input_files(str(file))
        return
    element = session.find(target, timeout)
    with session.page.expect_file_chooser(timeout=timeout * 1000) as chooser:
        element.click()
    chooser.value.set_files(str(file))


def _press(session, arg, timeout):
    if isinstance(arg, str):
        session.page.keyboard.press(arg)
    else:
        session.find({k: v for k, v in arg.items() if k != "key"}, timeout).press(arg["key"])


def _hover(session, target, timeout):
    session.find(target, timeout).hover()


def _scroll(session, target, timeout):
    session.find(target, timeout).scroll_into_view_if_needed()


def _wait(session, arg, timeout):
    """Wait for text, an element, or an element to go away; or a number of seconds."""
    if isinstance(arg, (int, float)):
        session.page.wait_for_timeout(float(arg) * 1000)
        return
    limit = float(arg.get("timeout", timeout))
    if "gone" in arg:
        try:
            session.locate(arg["gone"]).wait_for(state="hidden", timeout=limit * 1000)
        except Exception:
            raise LookupError(f"{target_text(arg['gone'])} is still there after {limit:.0f} s") from None
        return
    session.find({k: v for k, v in arg.items() if k != "timeout"}, limit)


def dialog_answer(arg):
    """{"accept": bool, "text": str or None, "value": str or None} for a dialog action's argument."""
    if arg in ("accept", "dismiss"):
        return {"accept": arg == "accept", "text": None, "value": None}
    return {"accept": bool(arg["accept"]), "text": arg.get("text"), "value": arg.get("value")}


def check_dialog(arg):
    """Problems with a dialog action's argument (scene files are checked before a browser starts)."""
    if arg in ("accept", "dismiss"):
        return []
    if not isinstance(arg, dict) or not isinstance(arg.get("accept"), bool) or set(arg) - {"accept", "text", "value"}:
        return ['dialog takes "accept", "dismiss" or {"accept": true|false, "text": "...", "value": "..."}']
    if "text" in arg and (not isinstance(arg["text"], str) or not arg["text"].strip()):
        return ["dialog: 'text' must be part of the dialog's message"]
    if "value" in arg and not isinstance(arg["value"], (str, int, float)):
        return ["dialog: 'value' is the text a prompt gets"]
    return []


def _dialog_action(session, arg, timeout):
    """How the next native dialog (confirm, alert, prompt) is answered; put it before the action that opens it."""
    session.dialog_answers.append(dialog_answer(arg))


def _login(session, user, timeout):
    """Continue as another user without the UI (scene start states, switching personas between steps)."""
    session.switch(user)


ACTIONS = {
    "goto": _goto,
    "click": _click,
    "fill": _fill,
    "select": _select,
    "check": _check,
    "uncheck": _uncheck,
    "upload": _upload,
    "press": _press,
    "hover": _hover,
    "scroll": _scroll,
    "wait": _wait,
    "login": _login,
    "dialog": _dialog_action,
}

# What a core action's argument must look like (liferay_ui.ARG_CHECKS has the Liferay UI actions')
ARG_CHECKS = {
    "dialog": check_dialog,
}


# --- expectations: handler(session, expectation, since, timeout) -> problem or None -------------------------


def _poll(check, timeout):
    """Call check() until it returns a true value or the time is up; return its last value."""
    deadline = time.time() + timeout
    while True:
        value = check()
        if value or time.time() >= deadline:
            return value
        time.sleep(0.25)


def _frames_text(session, text, exact=False):
    """True when the text is visible in the page or in one of its frames (dialogs load pages in iframes)."""
    for frame in session.page.frames:
        try:
            if frame.get_by_text(text, exact=exact).filter(visible=True).count():
                return True
        except Exception:
            continue
    return False


def _expect_text(session, e, since, timeout):
    text, exact = str(e["text"]), e.get("exact", False)
    if _poll(lambda: _frames_text(session, text, exact), timeout):
        return None
    return f'text "{text}" not visible on {session.page.url}'


def _expect_no_text(session, e, since, timeout):
    text = str(e["no_text"])
    return f'text "{text}" is visible on {session.page.url}' if _frames_text(session, text) else None


def _expect_visible(session, e, since, timeout):
    try:
        session.find(e["visible"], timeout)
        return None
    except LookupError as error:
        return str(error)


def _expect_hidden(session, e, since, timeout):
    locator = session.locate(e["hidden"])
    try:
        locator.wait_for(state="hidden", timeout=timeout * 1000)
        return None
    except Exception:
        return f"{target_text(e['hidden'])} is visible"


def _expect_count(session, e, since, timeout):
    target = e["count"]
    low = e.get("min", e.get("equals", 0))
    high = e.get("max", e.get("equals"))

    def within():
        n = session.matches(target).count()
        return n >= low and (high is None or n <= high)

    if _poll(within, timeout):
        return None
    want = f"exactly {low}" if "equals" in e else f"{low} to {high if high is not None else 'any number'}"
    return f"{target_text(target)}: {session.matches(target).count()} visible, expected {want}"


def _expect_url(session, e, since, timeout):
    want = str(e["url"])
    if _poll(lambda: want in urllib.parse.unquote(session.page.url), timeout):
        return None
    return f'URL {session.page.url} does not contain "{want}"'


def _expect_title(session, e, since, timeout):
    want = str(e["title"])
    if _poll(lambda: want.lower() in session.page.title().lower(), timeout):
        return None
    return f'page title "{session.page.title()}" does not contain "{want}"'


def _expect_value(session, e, since, timeout):
    element = session.find(e["value"], timeout)
    want = str(e.get("equals", ""))
    if _poll(lambda: element.input_value() == want, timeout):
        return None
    return f'{target_text(e["value"])} has "{element.input_value()}", expected "{want}"'


def _expect_request(session, e, since, timeout):
    """A response to a request whose URL contains the given text answered with the expected status (default:
    any 2xx) after the step started."""
    part, method = str(e["request"]), e.get("method")
    status = e.get("status")

    def matches():
        return [
            r
            for r in session.events_since(since, "response")
            if part in r["url"] and (method is None or r["method"].upper() == str(method).upper())
        ]

    def good():
        return any((r["status"] == status) if status else 200 <= r["status"] < 300 for r in matches())

    if _poll(good, timeout):
        return None
    seen = matches()
    want = status or "2xx"
    hint = "".join(f"; {h}" for h in session.token_hints(since))
    if not seen:
        return f'no request to "{part}" was made (expected {want}){hint}'
    statuses = ", ".join(f"{r['method']} {r['status']}" for r in seen[-3:])
    return f'request to "{part}" answered {statuses}, expected {want}{hint}'


# --- API calls of a step (#282) -----------------------------------------------------------------------------------

# Liferay's own JS and CSS module loading under /o/ (one page load makes about 80 such requests)
STATIC_PREFIXES = ("/o/frontend-", "/o/js/", "/o/js_")
STATIC_SUFFIXES = (
    ".js", ".mjs", ".css", ".map", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".ico",
    ".woff", ".woff2", ".ttf", ".eot",
)  # fmt: skip
STATIC_RESOURCES = {"script", "stylesheet", "image", "font", "media", "manifest"}
# Names of parameters and fields whose values are secrets (tokens, passwords, Liferay's p_auth)
SECRET_NAME = (
    r"[\w.-]*(?:token|passw|secret|p_auth|authorization|cookie|session|csrf|api[_-]?key|passcode|credential)[\w.-]*"
)
SECRET_PARAMS = {"code", "state", "key", "code_verifier"}  # OAuth2 and API key parameters with short names
SECRET_JSON = re.compile(r'("' + SECRET_NAME + r'"\s*:\s*)("(?:[^"\\]|\\.)*"|[^\s,}\]]+)', re.I)
SECRET_FORM = re.compile(r"(?<![\w.-])(" + SECRET_NAME + r"|code|state|code_verifier)=[^&\s\"']*", re.I)
SECRET_AUTH = re.compile(r"\b(Bearer|Basic)\s+[\w.~+/=-]+", re.I)
JWT = re.compile(r"\beyJ[\w-]+\.[\w-]+\.[\w-]*")
EXCERPT = 300  # characters of a failed call's request and response bodies


def is_token_endpoint(path):
    """OAuth2 endpoints: their bodies carry tokens and client secrets, so nothing but method, path and status is
    recorded."""
    return "/o/oauth2/" in path


def is_static(path, resource_type=None):
    """A JS, CSS, image or font file, or Liferay's module loader: no API call."""
    lower = path.lower()
    return resource_type in STATIC_RESOURCES or lower.startswith(STATIC_PREFIXES) or lower.endswith(STATIC_SUFFIXES)


def api_path(address):
    """A URL's path and query, with the values of parameters that may carry secrets replaced by ***."""
    parts = urllib.parse.urlsplit(address)
    if not parts.query:
        return parts.path
    query = []
    for name, value in urllib.parse.parse_qsl(parts.query, keep_blank_values=True):
        secret = name.lower() in SECRET_PARAMS or re.fullmatch(SECRET_NAME, name, re.I)
        query.append(f"{name}={'***' if secret and value else urllib.parse.quote(value, safe='/,:')}")
    return parts.path + "?" + "&".join(query)


def redact(text):
    """A body with token, password and secret values, bearer and basic credentials and JWTs replaced by ***."""
    text = SECRET_JSON.sub(lambda m: m.group(1) + '"***"', text)
    text = SECRET_FORM.sub(lambda m: m.group(1) + "=***", text)
    text = SECRET_AUTH.sub(lambda m: m.group(1) + " ***", text)
    return JWT.sub("***", text)


def excerpt(body, limit=EXCERPT):
    """The redacted start of a request or response body (bytes or text)."""
    if not body:
        return ""
    if isinstance(body, bytes):
        body = body[: limit * 4].decode("utf-8", errors="replace")
    text = redact(" ".join(body.split()))
    return text if len(text) <= limit else text[:limit] + "..."


def api_call(detail):
    """One recorded response as an API call of a step's result, or None for a page or a static asset."""
    path = urllib.parse.urlsplit(detail["url"]).path
    if "/o/" not in path or is_static(path, detail.get("resource")):
        return None
    return {
        "method": detail["method"],
        "path": api_path(detail["url"]),
        "status": detail["status"],
        "ms": detail.get("ms"),
        "bytes": detail.get("bytes", 0),
    }


def failed_call(call):
    """A call that answered 4xx or 5xx or got no answer because the request failed."""
    return bool(call.get("error")) or (call["status"] or 0) >= 400


def describe_call(call):
    """One line for a report: POST /o/c/claims answered 400 in 52 ms."""
    if call.get("error"):
        line = f"{call['method']} {call['path']} failed: {call['error']}"
    elif call["status"] is None:
        line = f"{call['method']} {call['path']} had no answer when the step ended"
    else:
        line = f"{call['method']} {call['path']} answered {call['status']}"
    if call.get("ms") is not None:
        line += f" in {call['ms']} ms"
    for key, label in (("request_body", "sent"), ("response_body", "response")):
        if call.get(key):
            line += f"; {label}: {call[key]}"
    return line


def errors_on_page(session, since=0, ignore=()):
    """Errors a viewer would notice or that break the page: visible error messages, portlets that failed,
    uncaught script errors, Liferay API calls that failed (4xx/5xx) and refused OAuth2 tokens."""
    found = []
    for frame in session.page.frames:
        try:
            alerts = frame.locator(ERROR_SELECTORS).filter(visible=True)
            for i in range(min(alerts.count(), 3)):
                text = alerts.nth(i).inner_text().strip().replace("\n", " ")
                if text:
                    found.append(f'error message "{text[:200]}"')
            body = frame.locator("body").inner_text(timeout=2000)
            match = UNAVAILABLE.search(body or "")
            if match:
                found.append(f'page says "{match.group(0)}"')
        except Exception:
            continue
    for error in session.events_since(since, "pageerror"):
        found.append(f"script error: {error}")
    for response in session.events_since(since, "response"):
        if response["status"] >= 400 and "/o/" in response["url"] and not any(i in response["url"] for i in ignore):
            found.append(f"{response['method']} {api_path(response['url'])} answered {response['status']}")
    found.extend(session.token_hints(since))
    unique = []
    for item in found:
        if item not in unique:
            unique.append(item)
    return unique


def _expect_no_errors(session, e, since, timeout):
    options = e["no_errors"] if isinstance(e["no_errors"], dict) else {}
    found = errors_on_page(session, since, options.get("ignore", ()))
    return "errors: " + "; ".join(found[:5]) if found else None


def _expect_dialog(session, e, since, timeout):
    """A native dialog whose message contains the text appeared after the step began."""
    want = str(e["dialog"])
    if _poll(lambda: any(want.lower() in d["message"].lower() for d in session.dialogs(since)), timeout):
        return None
    seen = session.dialogs(since)
    if not seen:
        return f'no native dialog appeared (expected one saying "{want}")'
    said = ", ".join(f'"{d["message"]}"' for d in seen[-3:])
    return f'no native dialog said "{want}"; seen: {said}'


EXPECTATIONS = {
    "dialog": _expect_dialog,
    "text": _expect_text,
    "no_text": _expect_no_text,
    "visible": _expect_visible,
    "hidden": _expect_hidden,
    "count": _expect_count,
    "url": _expect_url,
    "title": _expect_title,
    "value": _expect_value,
    "request": _expect_request,
    "no_errors": _expect_no_errors,
}
