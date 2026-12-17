"""Liferay UI actions for browser sessions (#34): the applications menu, the product menu, the user menu, the
sign-in form, signing out and workflow tasks. Each is an action of the shared vocabulary (lda.browser), so scene
test files and browse.py use them like any other action:

    {"menu": ["Control Panel", "Roles"]}                    applications menu, then each label in turn
    {"product_menu": ["Content & Data", "Web Content"]}     product menu of the current site
    {"user_menu": "My Workflow Tasks"}                      the signed-in user's menu
    {"sign_in": "anna.berger@acme-industries.com"}          fill and send the login form that is on screen
    {"sign_out": true}                                      user menu, Sign Out
    {"workflow_task": {"item": "Water damage", "transition": "Approve", "comment": "OK"}}

and the page editor of a content page (#281):

    {"add_fragment": {"name": "Paragraph", "below": "Spring Campaign"}}     drag from the Components panel
    {"map": {"editable": "Our offers", "type": "T281 Offers", "item": "Winter Service Offer", "field": "Teaser"}}
    {"widget_config": {"widget": "Language Selector", "set": {"Display Template": "Short Text"}}}

Labels are the ones Liferay shows in the user's language. Selectors use Liferay's data-qa-id attributes, which stay
the same across the supported versions (lib/lda/requirements.py SUPPORTED_VERSIONS).
"""

import re
import time

from lda.browser import (
    GUEST,
    LOGIN_BUTTON,
    LOGIN_FIELD,
    PAGE_EDITOR_LAYOUT,
    PASSWORD_FIELD,
    BrowserError,
    credentials,
    origin,
    target_text,
)

APPLICATIONS_MENU = "[data-qa-id=globalMenu]"
PRODUCT_MENU = "[data-qa-id=productMenu]"
USER_MENU = "[data-qa-id=userPersonalMenu]"
PRODUCT_MENU_PANEL = ".lfr-product-menu-panel"
# The CMS application's own product menu: a sidebar, opened and closed by its toggle in the CMS header
CMS_MENU = "nav.sidebar-container"
CMS_MENU_TOGGLE = "button.sidebar-toggle"
# The page editor: a fragment or widget on the page (its "topper", data-name is the fragment's or widget's name), the
# floating bar of the selected one, an editable, the selected item's configuration panel
TOPPER = ".page-editor__topper"
TOPPER_BAR = ".page-editor__topper__bar"
TOPPER_OF = "xpath=ancestor-or-self::*[contains(concat(' ', normalize-space(@class), ' '), ' page-editor__topper ')][1]"
EDITABLE = "[data-lfr-editable-id]"
EDITABLE_OF = "xpath=ancestor-or-self::*[@data-lfr-editable-id][1]"
ITEM_CONFIGURATION = ".page-editor__page-structure__item-configuration"
COMPONENTS_SEARCH = "Search Fragments and Widgets"
PLACES = ("below", "above", "into")
# Liferay bugs (#364): the page editor's drop handler throws the first after every drop, although the fragment is
# added; the card dragged last throws the second when the Components panel's list changes. add_fragment removes
# them from the step's record while it drops and clears the search, so that no_errors still finds real errors
DROP_ERRORS = ("getClientOffset(...)' as it is null", "Cannot read properties of null (reading 'contains')")
CONFIRM = re.compile(r"^(Done|Save|Submit|OK)$")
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
    """Open the product menu (if closed) and click each label in turn (e.g. Content & Data, then Web Content). In
    the CMS application, its sidebar (e.g. Assets, then Contents)."""
    labels = _labels(arg)
    cms = session.page.locator(CMS_MENU)
    if cms.count() and not session.page.locator(PRODUCT_MENU).count():
        if not cms.filter(visible=True).count():
            session.page.locator(CMS_MENU_TOGGLE).filter(visible=True).first.click()
            session.ready(settle_max=3)
        for label in labels:
            _click_label(session, cms.filter(visible=True).first, label, timeout)
        return
    panel = session.page.locator(PRODUCT_MENU_PANEL).first
    toggle = session.page.locator(PRODUCT_MENU).filter(visible=True)
    is_open = panel.count() and "open" in (panel.get_attribute("class") or "").split()
    if not is_open:
        if not toggle.count():
            raise LookupError(
                "no product menu on this page (signed in as a user who may open it? Full-page editors, such as the "
                "CMS editor, have none: leave them first)"
            )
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
    """Act on a workflow task from My Workflow Tasks: find the item's row (searching for it), assign the task to the
    user when it is only assigned to their role, then run the transition (with an optional comment)."""
    item, transition = arg.get("item"), arg.get("transition")
    if not item or not transition:
        raise ValueError("workflow_task needs item and transition")
    user_menu(session, "My Workflow Tasks", timeout)
    for tab in ("Assigned to Me", "Assigned to My Roles"):
        row = _task_row(session, tab, item)
        if row is None:
            continue
        _row_menu(session, row)
        assign = session.page.get_by_role("menuitem", name="Assign to Me").filter(visible=True)
        if tab == "Assigned to My Roles" and assign.count():
            assign.first.click()
            _finish_dialog(session, None, timeout)
            row = _task_row(session, "Assigned to Me", item)
            if row is None:
                raise LookupError(f'the task of "{item}" was assigned, but is not under Assigned to Me')
            _row_menu(session, row)
        option = session.page.get_by_role("menuitem", name=transition).filter(visible=True)
        if not option.count():
            names = [n.strip() for n in session.page.get_by_role("menuitem").filter(visible=True).all_inner_texts()]
            session.page.keyboard.press("Escape")
            raise LookupError(f'the task of "{item}" offers no "{transition}" (it offers: {", ".join(names)})')
        option.first.click()
        _finish_dialog(session, arg.get("comment"), timeout)
        return
    raise LookupError(f'no workflow task for "{item}" in My Workflow Tasks')


def _task_row(session, tab, item):
    """The row of the item's task under a tab of My Workflow Tasks, after searching for the item; None if none."""
    page = session.page
    link = page.get_by_role("link", name=tab, exact=True).filter(visible=True)
    if link.count():
        link.first.click()
        session.ready()
    search = page.get_by_role("searchbox").filter(visible=True)
    if search.count():
        search.first.fill(item)
        search.first.press("Enter")
        session.ready()
    rows = page.get_by_role("row").filter(has_text=item).filter(visible=True)
    return rows.first if rows.count() else None


def _row_menu(session, row):
    button = row.get_by_role("button", name="Open Actions Menu").or_(row.locator("button.dropdown-toggle"))
    button = button.filter(visible=True)
    if not button.count():
        raise LookupError("the task row has no actions menu")
    button.first.click()
    session.ready(settle_max=2)


def _finish_dialog(session, comment, timeout):
    """Fill the comment of the dialog a workflow action opens (it can take a moment) and confirm it."""
    dialog = None
    for _ in range(25):
        try:
            dialog = session.scope("modal")
            break
        except LookupError:
            session.page.wait_for_timeout(200)
    if dialog is None:
        session.ready()
        return
    if comment:
        box = dialog.locator("textarea").filter(visible=True)
        if box.count():
            box.first.fill(comment)
    confirm = dialog.get_by_role("button", name=CONFIRM).filter(visible=True).first
    try:
        confirm.wait_for(state="visible", timeout=timeout * 1000)
    except Exception:
        raise LookupError("the workflow dialog has no Done, Save, Submit or OK button") from None
    confirm.click()
    session.page.locator(".modal.show").last.wait_for(state="hidden", timeout=timeout * 1000)
    session.ready()


# --- the page editor ------------------------------------------------------------------------------------------


def _editor(session):
    """The page being edited; LookupError when the page editor is not open."""
    layout = session.page.locator(PAGE_EDITOR_LAYOUT).filter(visible=True)
    if not layout.count():
        raise LookupError(
            "the page editor is not open (click the page's Edit control, or open the page with ?p_l_mode=edit)"
        )
    return layout.first


def _topper(session, target, timeout):
    """The innermost fragment or widget on the page that a target names: a text it shows, its name (e.g.
    "Heading", "Language Selector"), or a target object; "nth" counts the matches from 0."""
    layout = _editor(session)
    if isinstance(target, dict):
        return session.find(target, timeout).locator(TOPPER_OF)
    nth = 0
    deadline = time.time() + timeout
    while True:
        shown = layout.get_by_text(target, exact=False).filter(visible=True)
        if shown.count() > nth:
            return shown.nth(nth).locator(TOPPER_OF)
        named = layout.locator(f"{TOPPER}[data-name={_css_string(target)}]").filter(visible=True)
        if named.count() > nth:
            return named.nth(nth)
        if time.time() >= deadline:
            raise LookupError(f'no fragment or widget on the page shows or is named "{target}"')
        time.sleep(0.2)


def _css_string(text):
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _topper_ids(session):
    """The structure item id of every fragment and widget on the page, in page order."""
    return session.page.evaluate(
        """() => [...document.querySelectorAll('.page-editor__topper')].map(e =>
             [...e.classList].find(c => c.startsWith('lfr-layout-structure-item-topper-')))"""
    )


def _components_panel(session, timeout):
    """The Components panel's search box, after opening the panel when it is closed."""
    page = session.page
    search = page.get_by_role("textbox", name=COMPONENTS_SEARCH).filter(visible=True)
    if not search.count():
        button = page.get_by_role("tab", name="Components").or_(page.get_by_role("button", name="Components"))
        button = button.filter(visible=True)
        if not button.count():
            raise LookupError("the page editor shows no Components panel button (Page Design edit mode needed)")
        button.first.click()
        session.ready(settle_max=3)
    search.first.wait_for(state="visible", timeout=timeout * 1000)
    return search.first


def _drag(session, source, target, where):
    """Drag source onto target with small mouse steps (the editor's drag layer follows the mouse, not jumps) and
    release it: near the bottom edge for below, near the top edge for above, in the middle for into."""
    page = session.page
    target.scroll_into_view_if_needed()
    source.scroll_into_view_if_needed()
    start, box = source.bounding_box(), target.bounding_box()
    if not start or not box:
        raise LookupError("the fragment or the drop target is not on screen")
    x = box["x"] + box["width"] / 2
    edge = min(4.0, box["height"] / 4)
    y = {
        "below": box["y"] + box["height"] - edge,
        "above": box["y"] + edge,
        "into": box["y"] + box["height"] / 2,
    }[where]
    sx, sy = start["x"] + min(30, start["width"] / 3), start["y"] + start["height"] / 2
    page.mouse.move(sx, sy)
    page.mouse.down()
    page.mouse.move(sx + 5, sy + 5, steps=5)  # the drag starts in the card, as a person's does
    page.wait_for_timeout(100)
    page.mouse.move(x, box["y"] + box["height"] / 2, steps=20)
    page.wait_for_timeout(200)
    page.mouse.move(x, y, steps=10)
    page.wait_for_timeout(300)
    page.mouse.up()


def _forget_drop_errors(session, mark):
    """Remove the page editor's known drag and drop errors (DROP_ERRORS) recorded since mark."""
    session.events[mark:] = [
        e for e in session.events[mark:] if not (e[0] == "pageerror" and any(d in e[1] for d in DROP_ERRORS))
    ]


def add_fragment(session, arg, timeout):
    """Add a fragment or widget from the Components panel below, above or into a fragment on the page, the way a
    person drags it, and check that it landed there."""
    _raise(check_add_fragment(arg))
    name = arg["name"]
    where = next(p for p in PLACES if p in arg)
    page = session.page
    _editor(session)
    target = _topper(session, arg[where], timeout)
    search = _components_panel(session, timeout)
    mark = session.mark()
    search.fill(name)
    session.ready(settle_max=3)
    _forget_drop_errors(session, mark)
    panel = page.get_by_role("tabpanel", name="Components Panel").filter(visible=True)
    root = panel.first if panel.count() else page
    add = root.get_by_role("button", name=f"Add {name}", exact=True).filter(visible=True)
    try:
        add.first.wait_for(state="visible", timeout=timeout * 1000)
    except Exception:
        offered = [
            t.removeprefix("Add ")
            for t in root.locator("button[aria-label^='Add ']")
            .filter(visible=True)
            .evaluate_all("l => l.map(e => e.getAttribute('aria-label'))")
        ]
        raise LookupError(
            f'the Components panel has no fragment or widget "{name}"'
            + (f" (searching it shows: {', '.join(offered)})" if offered else "")
            + "; a widget that may be on a page once is not offered when the page has it"
        ) from None
    card = add.first.locator("xpath=ancestor::*[@role='menuitem'][1]")
    before = set(_topper_ids(session))
    mark = session.mark()
    _drag(session, card, target, where)
    session.ready()
    # Clearing the search removes the dragged card, whose listener throws once it is gone (#364): here, not in a
    # later step
    clear = root.get_by_role("button", name="Clear Search").filter(visible=True)
    if clear.count():
        clear.first.click()
        session.ready(settle_max=3)
    _forget_drop_errors(session, mark)
    added = None
    deadline = time.time() + timeout
    while added is None and time.time() < deadline:
        new = [i for i in _topper_ids(session) if i and i not in before]
        added = new[0] if new else None
        if added is None:
            time.sleep(0.25)
    if added is None:
        raise LookupError(f'"{name}" was dropped {where} {target_text(arg[where])}, but the page has no new fragment')
    new_box = page.locator(f".{added}").first.bounding_box()
    box = target.bounding_box()
    if new_box and box:
        landed = {
            "below": new_box["y"] >= box["y"] + box["height"] - 2,
            "above": new_box["y"] + new_box["height"] <= box["y"] + 2,
            "into": box["y"] - 1 <= new_box["y"] and new_box["y"] + new_box["height"] <= box["y"] + box["height"] + 1,
        }[where]
        if not landed:
            raise LookupError(f'"{name}" was added, but not {where} {target_text(arg[where])}')


def _select_editable(session, target, timeout):
    """Select an editable and return the configuration panel that shows its mapping."""
    layout = _editor(session)
    if isinstance(target, dict):
        editable = session.find(target, timeout).locator(EDITABLE_OF)
    else:
        editable = layout.locator(EDITABLE).filter(has_text=target).filter(visible=True)
        try:
            editable.last.wait_for(state="visible", timeout=timeout * 1000)
        except Exception:
            raise LookupError(f'no editable on the page shows "{target}"') from None
        editable = editable.last  # the innermost: an editable inside a fragment's text block
    panel = session.page.locator(ITEM_CONFIGURATION).filter(visible=True)
    mapping = panel.get_by_role("tab", name="Mapping")
    # The first click selects the fragment, the second its editable (a click on an active editable edits it)
    for _ in range(2):
        if "page-editor__editable--active" in (editable.get_attribute("class") or "") and mapping.count():
            break
        editable.click()
        session.ready(settle_max=3)
    if not mapping.count():
        raise LookupError(f"{target_text(target)} was selected, but the editor shows no Mapping for it")
    if mapping.first.get_attribute("aria-selected") != "true":
        mapping.first.click()
        session.ready(settle_max=2)
    return panel.first


def _dialog(session, timeout):
    """The dialog that is opening (its iframe when it has one), waiting for it up to timeout."""
    deadline = time.time() + timeout
    while True:
        try:
            return session.scope("modal")
        except LookupError:
            if time.time() >= deadline:
                raise
            time.sleep(0.2)


def _pick_item(session, frame, item, item_type, timeout):
    """In the item selector dialog, choose the item: in its type's list when type is given, else in each CMS
    content type in turn; clicking an item selects it and closes the dialog."""
    types = frame.get_by_role("menuitem")
    try:
        types.first.wait_for(state="visible", timeout=timeout * 1000)
    except Exception:
        raise LookupError("the item selector shows no item types") from None
    names = [n.strip() for n in types.all_inner_texts()]
    if item_type:
        wanted = [n for n in names if n in (item_type, f"{item_type} (CMS)")]
        if not wanted:
            raise LookupError(f'the item selector has no type "{item_type}" (it has: {", ".join(names)})')
    else:
        wanted = [n for n in names if n.endswith("(CMS)")]
    for name in wanted:
        frame.get_by_role("menuitem", name=name, exact=True).first.click()
        session.ready(settle_max=3)
        search = frame.get_by_role("searchbox")
        if search.count():
            search.first.fill(item)
            search.first.press("Enter")
            session.ready(settle_max=3)
        found = frame.get_by_text(item, exact=True)
        try:
            found.first.wait_for(state="visible", timeout=3000)
        except Exception:
            continue
        found.first.click()
        return
    where = f'type "{item_type}"' if item_type else "any CMS content type (add 'type' for other items)"
    raise LookupError(f'the item selector shows no item "{item}" in {where}')


def map_editable(session, arg, timeout):
    """Map an editable of a fragment to a field of an item: select the editable, choose the item in the item
    selector (CMS content by its title), then the field; checks that the panel shows the mapping."""
    _raise(check_map(arg))
    panel = _select_editable(session, arg["editable"], timeout)
    button = panel.get_by_role("button", name=re.compile(r"^(Select|Change) Item$")).filter(visible=True)
    if not button.count():
        raise LookupError("the Mapping panel has no Select Item button")
    button.first.click()
    session.ready(settle_max=3)
    # Once items were mapped, the button opens a menu of recent items first; its last entry opens the selector
    more = session.page.get_by_role("menuitem", name=re.compile(r"^Select Item(\.\.\.|…)?$")).filter(visible=True)
    if more.count():
        more.first.click()
        session.ready(settle_max=3)
    frame = _dialog(session, timeout)
    _pick_item(session, frame, arg["item"], arg.get("type"), timeout)
    session.page.locator(".modal.show").last.wait_for(state="hidden", timeout=timeout * 1000)
    session.ready(settle_max=3)
    item_box = panel.get_by_role("textbox", name="Item")
    if item_box.count() and arg["item"] not in (item_box.first.input_value() or ""):
        raise LookupError(f'the Mapping panel does not show "{arg["item"]}" as the item')
    field = panel.get_by_label("Field", exact=True)
    deadline = time.time() + timeout
    labels = []
    while time.time() < deadline:
        labels = [s.strip() for s in field.first.evaluate("e => [...e.options].map(o => o.label)")]
        if arg["field"] in labels:
            break
        time.sleep(0.25)
    if arg["field"] not in labels:
        raise LookupError(f'"{arg["item"]}" has no field "{arg["field"]}" (it has: {", ".join(labels[1:])})')
    field.first.select_option(label=arg["field"])
    session.ready(settle_max=3)
    chosen = field.first.evaluate("e => e.options[e.selectedIndex].label").strip()
    if chosen != arg["field"]:
        raise LookupError(f'the Field shows "{chosen}" after choosing "{arg["field"]}"')


def widget_config(session, arg, timeout):
    """Open a widget's Configuration from its options in the page editor, set each field by its label, save and
    close the dialog."""
    _raise(check_widget_config(arg))
    page = session.page
    widget = _topper(session, arg["widget"], timeout)
    name = widget.get_attribute("data-name") or ""
    bar = page.locator(TOPPER_BAR).filter(visible=True).filter(has_text=name) if name else None
    widget.scroll_into_view_if_needed()
    if bar is None or not bar.count():
        widget.click(position={"x": 4, "y": 4})  # a corner: the widget's own links and buttons stay unclicked
        session.ready(settle_max=3)
        bar = page.locator(TOPPER_BAR).filter(visible=True)
    options = bar.first.get_by_role("button", name="Options")
    if not options.count():
        raise LookupError(f"{target_text(arg['widget'])} was selected, but shows no Options menu")
    options.first.click()
    session.ready(settle_max=2)
    configuration = page.get_by_role("menuitem", name="Configuration", exact=True).filter(visible=True)
    if not configuration.count():
        page.keyboard.press("Escape")
        raise LookupError(f"{target_text(arg['widget'])} has no Configuration (is it a widget, not a fragment?)")
    configuration.first.click()
    session.ready()
    frame = _dialog(session, timeout)
    for label, value in arg["set"].items():
        _set_field(session, frame, label, value, timeout)
    if arg.get("save", True):
        frame.get_by_role("button", name="Save", exact=True).filter(visible=True).first.click()
        session.ready()
        frame = session.scope("modal")
        error = frame.locator(".alert-danger").filter(visible=True)
        if error.count():
            raise BrowserError(f"the configuration was not saved: {error.first.inner_text().strip()}")
    dialog = page.locator(".modal.show").filter(visible=True).last
    dialog.get_by_role("button", name="Close").first.click()
    dialog.wait_for(state="hidden", timeout=timeout * 1000)
    session.ready()


def _set_field(session, frame, label, value, timeout):
    """Set one field of a dialog by its label: a select, a checkbox (true/false), a radio button group or text."""
    field = frame.get_by_label(label, exact=True).filter(visible=True)
    if not field.count():
        # Collapsed panels (Clay panels in widget configurations) hide their fields: open them and look again
        closed = frame.locator("[aria-expanded='false'].panel-header, button[aria-expanded='false'][data-toggle]")
        for i in range(closed.count()):
            closed.nth(i).click()
        session.ready(settle_max=2)
    group = frame.get_by_role("radiogroup", name=label).filter(visible=True)
    if group.count():
        group.first.get_by_role("radio", name=str(value)).first.check()
        return
    try:
        field.first.wait_for(state="visible", timeout=timeout * 1000)
    except Exception:
        raise LookupError(f'the configuration has no field "{label}"') from None
    kind = field.first.evaluate(
        """e => e.tagName === 'SELECT' ? 'select'
             : ['INPUT', 'TEXTAREA'].includes(e.tagName) || e.isContentEditable ? (e.type || 'text').toLowerCase()
             : 'dropdown'"""
    )
    if kind == "select":
        field.first.select_option(label=str(value))
    elif kind in ("checkbox", "radio"):
        field.first.set_checked(value is True or str(value).lower() in ("true", "yes", "1"))
    elif kind == "dropdown":
        # A Clay select: a button that opens a list of options
        field.first.click()
        session.ready(settle_max=2)
        option = frame.get_by_role("option", name=str(value), exact=True).filter(visible=True)
        if not option.count():
            offered = [t.strip() for t in frame.get_by_role("option").filter(visible=True).all_inner_texts()]
            raise LookupError(f'"{label}" has no option "{value}" (it has: {", ".join(offered)})')
        option.first.click()
    else:
        field.first.fill(str(value))


# --- argument checks: each returns the problems of an action's argument ------------------------------------


def _raise(problems):
    if problems:
        raise ValueError("; ".join(problems))


def _target_problem(target, what):
    if isinstance(target, str):
        return None if target.strip() else f"{what} must not be empty"
    if isinstance(target, dict):
        if set(target) & {"role", "label", "text", "placeholder", "selector", "testid", "name"}:
            return None
        return f"{what} needs role, label, text, placeholder, selector, testid or name"
    return f"{what} must be a text or a target object"


def _keys_problems(arg, action, required, optional=()):
    if not isinstance(arg, dict):
        return [f"{action} needs an object: {{{', '.join(repr(k) for k in required)}}}"]
    problems = [f"{action}: unknown key '{k}'" for k in sorted(set(arg) - set(required) - set(optional))]
    problems += [f"{action} needs '{k}'" for k in required if k not in arg]
    return problems


def check_labels(arg, action="menu"):
    try:
        _labels(arg)
    except ValueError:
        return [f"{action} needs a label or a list of labels"]
    return []


def check_sign_in(arg):
    return [] if isinstance(arg, str) and arg.strip() else ["sign_in needs the persona's email address or admin"]


def check_workflow_task(arg):
    problems = _keys_problems(arg, "workflow_task", ("item", "transition"), ("comment",))
    if isinstance(arg, dict):
        for key in ("item", "transition", "comment"):
            if key in arg and (not isinstance(arg[key], str) or not arg[key].strip()):
                problems.append(f"workflow_task: '{key}' must be a text")
    return problems


def check_add_fragment(arg):
    problems = _keys_problems(arg, "add_fragment", ("name",), PLACES)
    if not isinstance(arg, dict):
        return problems
    if "name" in arg and (not isinstance(arg["name"], str) or not arg["name"].strip()):
        problems.append("add_fragment: 'name' must be the fragment's or widget's name in the Components panel")
    places = [p for p in PLACES if p in arg]
    if len(places) != 1:
        problems.append("add_fragment needs exactly one of 'below', 'above' or 'into': the fragment it goes next to")
    for place in places:
        problem = _target_problem(arg[place], f"add_fragment: '{place}'")
        if problem:
            problems.append(problem)
    return problems


def check_map(arg):
    problems = _keys_problems(arg, "map", ("editable", "item", "field"), ("type",))
    if not isinstance(arg, dict):
        return problems
    if "editable" in arg:
        problem = _target_problem(arg["editable"], "map: 'editable'")
        if problem:
            problems.append(problem)
    for key in ("item", "field", "type"):
        if key in arg and (not isinstance(arg[key], str) or not arg[key].strip()):
            problems.append(f"map: '{key}' must be a text")
    return problems


def check_widget_config(arg):
    problems = _keys_problems(arg, "widget_config", ("widget", "set"), ("save",))
    if not isinstance(arg, dict):
        return problems
    if "widget" in arg:
        problem = _target_problem(arg["widget"], "widget_config: 'widget'")
        if problem:
            problems.append(problem)
    values = arg.get("set")
    if "set" in arg and (
        not isinstance(values, dict)
        or not values
        or not all(isinstance(k, str) and k and isinstance(v, (str, int, float, bool)) for k, v in values.items())
    ):
        problems.append('widget_config: \'set\' maps field labels to values: {"Display Template": "Short Text"}')
    if "save" in arg and not isinstance(arg["save"], bool):
        problems.append("widget_config: 'save' must be true or false")
    return problems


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
    "add_fragment": add_fragment,
    "map": map_editable,
    "widget_config": widget_config,
}

# What each action's argument must look like; scene files are checked with these before a browser starts
ARG_CHECKS = {
    "menu": lambda arg: check_labels(arg, "menu"),
    "product_menu": lambda arg: check_labels(arg, "product_menu"),
    "user_menu": lambda arg: check_labels(arg, "user_menu"),
    "sign_in": check_sign_in,
    "workflow_task": check_workflow_task,
    "add_fragment": check_add_fragment,
    "map": check_map,
    "widget_config": check_widget_config,
}

EXPECTATIONS = {
    "signed_in": _expect_signed_in,
}
