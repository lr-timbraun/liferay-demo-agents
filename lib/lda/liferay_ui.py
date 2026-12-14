"""Liferay UI actions for browser sessions (#34): the applications menu, the product menu, the user menu, the
sign-in form, signing out and workflow tasks. Each is an action of the shared vocabulary (lda.browser), so scene
test files and browse.py use them like any other action:

    {"menu": ["Control Panel", "Roles"]}                    applications menu, then each label in turn
    {"product_menu": ["Content & Data", "Web Content"]}     product menu of the current site
    {"user_menu": "My Workflow Tasks"}                      the signed-in user's menu
    {"sign_in": "anna.berger@acme-industries.com"}          fill and send the login form that is on screen
    {"sign_out": true}                                      user menu, Sign Out
    {"workflow_task": {"item": "Water damage", "transition": "Approve", "comment": "OK"}}

Labels are the ones Liferay shows in the user's language. Selectors use Liferay's data-qa-id attributes, which stay
the same across the supported versions (lib/lda/requirements.py SUPPORTED_VERSIONS).
"""

from lda.browser import GUEST, LOGIN_BUTTON, LOGIN_FIELD, PASSWORD_FIELD, BrowserError, credentials, origin

APPLICATIONS_MENU = "[data-qa-id=globalMenu]"
PRODUCT_MENU = "[data-qa-id=productMenu]"
USER_MENU = "[data-qa-id=userPersonalMenu]"
PRODUCT_MENU_PANEL = ".lfr-product-menu-panel"
MENU_ROLES = ("menuitem", "tab", "link", "button", "treeitem")


def _labels(arg):
    labels = [arg] if isinstance(arg, str) else list(arg or [])
    if not labels or not all(isinstance(x, str) and x for x in labels):
        raise ValueError("needs a label or a list of labels")
    return labels


def _click_label(session, root, label, timeout):
    """Click the first visible menu item, tab, link or button named label inside root (exact name first)."""
    for exact in (True, False):
        found = None
        for role in MENU_ROLES:
            by_role = root.get_by_role(role, name=label, exact=exact)
            found = by_role if found is None else found.or_(by_role)
        found = found.filter(visible=True)
        try:
            found.first.wait_for(state="visible", timeout=(timeout if not exact else min(timeout, 3)) * 1000)
        except Exception:
            continue
        found.first.click()
        session.ready(settle_max=3)
        return
    raise LookupError(f'menu entry "{label}" not found')


def menu(session, arg, timeout):
    """Open the applications menu and click each label in turn (e.g. Control Panel, then Roles)."""
    labels = _labels(arg)
    toggle = session.page.locator(APPLICATIONS_MENU).filter(visible=True)
    if not toggle.count():
        raise LookupError("no applications menu on this page (signed in as a user who may open it?)")
    toggle.first.click()
    session.ready(settle_max=3)
    for label in labels:
        _click_label(session, session.page, label, timeout)


def product_menu(session, arg, timeout):
    """Open the product menu (if closed) and click each label in turn (e.g. Content & Data, then Web Content)."""
    labels = _labels(arg)
    panel = session.page.locator(PRODUCT_MENU_PANEL).first
    toggle = session.page.locator(PRODUCT_MENU).filter(visible=True)
    is_open = panel.count() and "open" in (panel.get_attribute("class") or "").split()
    if not is_open:
        if not toggle.count():
            raise LookupError("no product menu on this page (signed in as a user who may open it?)")
        toggle.first.click()
        session.ready(settle_max=3)
    root = session.page.locator(PRODUCT_MENU_PANEL).filter(visible=True)
    root = root.first if root.count() else session.page
    for label in labels:
        _click_label(session, root, label, timeout)


def user_menu(session, arg, timeout):
    """Open the signed-in user's menu and click an entry (e.g. My Workflow Tasks)."""
    labels = _labels(arg)
    toggle = session.page.locator(USER_MENU).filter(visible=True)
    if not toggle.count():
        raise LookupError("no user menu on this page (is anyone signed in?)")
    toggle.first.click()
    session.ready(settle_max=2)
    for label in labels:
        _click_label(session, session.page, label, timeout)


def sign_in(session, user, timeout):
    """Fill the Liferay login form that is on screen (a page, or a dialog the site's Sign In button opened) with
    the persona's credentials and send it. The session then belongs to that persona."""
    email, password = credentials(user, session.browser.root)
    root = session.page
    for frame in session.page.frames:
        if frame.locator(LOGIN_FIELD).filter(visible=True).count():
            root = frame
            break
    field = root.locator(LOGIN_FIELD).filter(visible=True)
    try:
        field.first.wait_for(state="visible", timeout=timeout * 1000)
    except Exception:
        raise LookupError("no login form on screen; click the site's Sign In control first") from None
    field.first.fill(email)
    root.locator(PASSWORD_FIELD).filter(visible=True).first.fill(password)
    root.locator(LOGIN_BUTTON).filter(visible=True).first.click()
    deadline = timeout * 4
    waited = 0.0
    while waited < deadline:
        session.ready(settle_max=2)
        if session.signed_in():
            session.user = user
            session._signed_in_origins.add(origin(session.page.url))
            session.save()
            return
        alert = root.locator(".alert-danger").filter(visible=True)
        if alert.count():
            raise BrowserError(f"{email} cannot sign in: {alert.first.inner_text().strip()}")
        session.page.wait_for_timeout(500)
        waited += 0.5
    raise BrowserError(f"{email} is not signed in after sending the login form")


def sign_out(session, arg, timeout):
    """Sign out through the user menu; the session then continues as a guest."""
    user_menu(session, "Sign Out", timeout)
    session.page.wait_for_load_state("domcontentloaded")
    session.ready()
    if session.signed_in():
        raise BrowserError("still signed in after Sign Out")
    session.user = GUEST
    session._signed_in_origins = set()


def workflow_task(session, arg, timeout):
    """Act on a workflow task from My Workflow Tasks: find the row of the item, assign the task to the user when
    it is only assigned to their role, then run the transition (with an optional comment)."""
    item, transition = arg.get("item"), arg.get("transition")
    if not item or not transition:
        raise ValueError("workflow_task needs item and transition")
    user_menu(session, "My Workflow Tasks", timeout)
    for tab in ("Assigned to Me", "Assigned to My Roles"):
        tab_link = session.page.get_by_role("link", name=tab).or_(session.page.get_by_role("tab", name=tab))
        tab_link = tab_link.filter(visible=True)
        if tab_link.count():
            tab_link.first.click()
            session.ready()
        row = session.page.locator("tr, li.list-group-item, .card").filter(has_text=item).filter(visible=True)
        if not row.count():
            continue
        row = row.first
        _open_row_actions(session, row)
        assign = session.page.get_by_role("menuitem", name="Assign to Me").filter(visible=True)
        if assign.count():
            assign.first.click()
            _finish_dialog(session, None, timeout)
            return workflow_task(session, arg, timeout) if tab == "Assigned to My Roles" else None
        option = session.page.get_by_role("menuitem", name=transition).filter(visible=True)
        if not option.count():
            names = session.page.get_by_role("menuitem").filter(visible=True).all_inner_texts()
            raise LookupError(f'task of "{item}" has no transition "{transition}" (it offers: {", ".join(names)})')
        option.first.click()
        _finish_dialog(session, arg.get("comment"), timeout)
        return None
    raise LookupError(f'no workflow task for "{item}" in My Workflow Tasks')


def _open_row_actions(session, row):
    kebab = row.locator("button.dropdown-toggle, button[aria-haspopup], [data-qa-id*=ction] button").filter(
        visible=True
    )
    if not kebab.count():
        raise LookupError("the task row has no actions menu")
    kebab.last.click()
    session.ready(settle_max=2)


def _finish_dialog(session, comment, timeout):
    """Fill the comment of a workflow dialog (when one opens) and confirm it."""
    try:
        dialog = session.scope("modal")
    except LookupError:
        session.ready()
        return
    if comment:
        box = dialog.locator("textarea").filter(visible=True)
        if box.count():
            box.first.fill(comment)
    for name in ("Done", "Save", "Submit", "OK"):
        button = dialog.get_by_role("button", name=name, exact=True).filter(visible=True)
        if button.count():
            button.first.click()
            break
    session.ready()


def _expect_signed_in(session, e, since, timeout):
    want = e["signed_in"]
    signed_in = session.signed_in()
    if bool(want) == signed_in:
        return None
    return "not signed in" if want else "still signed in"


ACTIONS = {
    "menu": menu,
    "product_menu": product_menu,
    "user_menu": user_menu,
    "sign_in": sign_in,
    "sign_out": sign_out,
    "workflow_task": workflow_task,
}

EXPECTATIONS = {
    "signed_in": _expect_signed_in,
}
