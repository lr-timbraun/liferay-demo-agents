# Guide: The Browser Action Library

`browse.py` and scene test files use the same JSON actions and expectations. The library behind them (`lib/lda/browser.py`, `lib/lda/liferay_ui.py`, `lib/lda/ux_checks.py`) signs personas in, waits for pages and records what each step did; you only write the JSON.

---

## 1. Users and Sessions
- A user is a persona's email address (password from `liferay/users/*/users.json`), `admin` (from `.env`) or `guest`.
- Each persona signs in once through Liferay's login form. The session is kept in `tests/.sessions/` and used again until Liferay asks to sign in again; then the script signs in again by itself. Sites on their own virtual host get their own sign-in.
- A user that Liferay sends to a first-login page (terms of use, new password, reminder question) is reported with the fix: the users file must turn these off.

## 2. Targets
A target names one element on the page, the way a person would:

| Target | Finds |
| :--- | :--- |
| `"Save"` | A button, link, menu item, tab or option named exactly `Save`; only if none shows within a third of the wait, one whose name contains `Save`; then the text `Save`. |
| `{"role": "button", "name": "Save"}` | An element with that ARIA role and name (`button`, `link`, `textbox`, `combobox`, `checkbox`, `radio`, `menuitem`, `tab`, `heading`, `row`, `dialog`, ...). Names come from the outline. |
| `{"label": "Asset ID"}` | A form field by its label (or its placeholder). |
| `{"text": "Claim submitted"}` | An element showing that text. |
| `{"placeholder": "Search..."}` | A field by its placeholder. |
| `{"selector": ".card-title"}` | A CSS selector. Use it only when no role, label or text fits. |
| `{"testid": "userPersonalMenu"}` | Liferay's `data-qa-id` (or `data-testid`). |

A name that matches both a split button's main action and its options toggle (`Submit for Workflow`, `Submit for Workflow Options`) means the main action; name the toggle by its whole name to open it. The text a button shows counts as its name too: in the CMS editor, `{"role": "button", "name": "Submit for Workflow"}` finds the button whose accessible name is `Submit Offer for Workflow Ctrl + Alt + Enter`.

Add to any target: `"in": "modal"` (inside the open dialog, also when the dialog shows a page in an iframe) or `"in": "<css>"` (inside that part of the page); `"exact": true` (whole name, case-sensitive; `false` for part of a name); `"nth": 1` (the second visible match, counted from 0). Only visible elements count.

## 3. Actions
Each action is an object with one key. After every action the library waits until the page is ready: a page Liferay is still navigating to has arrived (a link between Liferay pages loads the next page without a new document, and the old one stays still meanwhile), loaded, no loading indicator visible, and no element added or removed for half a second. It never waits for network idle, so pages that keep polling work; a page that keeps adding elements is accepted after 10 s.

| Action | Example | Does |
| :--- | :--- | :--- |
| `goto` | `{"goto": "/web/acme/claims"}` | Opens a path on the Liferay host, or an absolute URL. |
| `click` | `{"click": "New Claim"}` | Clicks the target. |
| `fill` | `{"fill": {"label": "Asset ID", "value": "PUMP-704B"}}` | Types into a field (text, number, date as the field shows it, text area). |
| `select` | `{"select": {"label": "Urgency", "option": "High"}}` | Picks an option: a native select, a Clay or ARIA dropdown, or the radio button or checkbox of a group named by the label. Without a label, `{"select": {"option": "Remember me"}}` ticks the checkbox or radio button with that label. |
| `check`, `uncheck` | `{"check": {"label": "Urgent"}}` | Ticks or clears a checkbox. |
| `upload` | `{"upload": {"label": "Invoice", "file": "C:/demo/invoice.pdf"}}` | Sets the file of a file field, or of the file dialog the target opens. Without a target, the page's file input. |
| `press` | `{"press": "Enter"}`, `{"press": {"label": "Search", "key": "Enter"}}` | Presses a key, on the page or in a field. |
| `hover`, `scroll` | `{"hover": "Products"}` | Hovers over, or scrolls to, the target. |
| `wait` | `{"wait": {"text": "Ready"}}`, `{"wait": {"gone": {"text": "Loading"}}}`, `{"wait": 2}` | Waits for a target, for a target to go away, or a number of seconds (last resort). Add `"timeout": 60` for slow steps. |
| `login` | `{"login": "max.keller@prospect.com"}` | Continues as another user at the same URL, without the UI (a scene's start, a persona change the storyboard shows no sign-in for). |
| `dialog` | `{"dialog": "accept"}`, `{"dialog": {"accept": true, "text": "Archive this ticket?"}}` | Says how the next native browser dialog (`confirm`, `alert`, `prompt`) is answered: `"accept"`, `"dismiss"`, or an object with `accept`, optionally `text` (part of the message, checked) and `value` (what a prompt gets). Put it **before** the action that opens the dialog. The step fails when no native dialog appears, or when its message lacks `text`; then the dialog is dismissed, so an unexpected question is never confirmed. |

**Native dialogs.** Some Liferay actions ask with the browser's own dialog, not a dialog in the page: for example a data set action with a confirmation. The outline cannot show such a dialog, and a target cannot click it. Without a `dialog` action the library dismisses it, which cancels the action that opened it. The step's output names it (`a confirm dialog "Archive this ticket?" was dismissed`), the outline lists it under `## native dialogs`, and the test report lists it under *Dismissed Browser Dialogs*. A dialog in the page (`.modal`, `role=dialog`) is clicked like any other element (`"in": "modal"`).

### Liferay UI Actions
| Action | Example | Does |
| :--- | :--- | :--- |
| `menu` | `{"menu": ["Control Panel", "Roles"]}` | Opens the applications menu and clicks each label in turn (`Applications`, `Commerce`, `CMS`, `Control Panel`, then the app). |
| `product_menu` | `{"product_menu": ["Content & Data", "Web Content"]}` | Opens the product menu of the current site and clicks each label in turn. In the CMS application, its sidebar (`["Assets", "Contents"]`). Full-page editors, such as the CMS editor and its **Back** button, have no product menu. |
| `user_menu` | `{"user_menu": "My Workflow Tasks"}` | Opens the signed-in user's menu and clicks an entry. |
| `sign_in` | `{"sign_in": "anna.berger@acme-industries.com"}` | Fills and sends the Liferay login form on screen (a page, or the dialog the site's Sign In button opened) with the persona's credentials. Click the site's sign-in control first. |
| `sign_out` | `{"sign_out": true}` | Signs out through the user menu; the session continues as a guest. |
| `workflow_task` | `{"workflow_task": {"item": "Water damage, Elm Street 12", "transition": "Approve", "comment": "Checked."}}` | In My Workflow Tasks: searches for the item, assigns its task to the user when it is only assigned to their role, runs the transition and confirms its dialog. When the transition does not exist, the error lists the ones the task offers. |

Labels are the ones Liferay shows in the user's language.

### Page Editor Actions
These act in the page editor of a content page: open it first (the page's **Edit** control, or the page URL with `?p_l_mode=edit`). A fragment on the page is named by a text it shows (`"Spring Campaign"`), by its name as the editor labels it (`"Heading"`, `"Language Selector"`, `"Container"`), or by any target; the innermost fragment around the match counts.

| Action | Example | Does |
| :--- | :--- | :--- |
| `add_fragment` | `{"add_fragment": {"name": "Paragraph", "below": "Spring Campaign"}}` | Searches the Components panel for the fragment or widget, drags its card onto the page and releases it `below`, `above` or `into` (a container or drop zone) the named fragment, the way a person drags it. Fails when the page has no new fragment or it landed elsewhere. A widget that may be on a page once is not offered while the page has it. |
| `map` | `{"map": {"editable": "A paragraph is", "item": "Winter Service Offer", "field": "Teaser"}}` | Selects the editable (by a text it shows, or a target), opens its Mapping, chooses the item in the item selector and then the field, and checks that the panel shows both. Without `type`, the item is looked for in every CMS content type; add `"type": "Offers"` (the type as the selector lists it, `(CMS)` may be left out) for other items or to make it faster. |
| `widget_config` | `{"widget_config": {"widget": "Language Selector", "set": {"Display Template": "Short Text", "Display Current Locale": false}}}` | Selects the widget, opens **Configuration** from its options menu, sets each field by its label (a select or dropdown by its option, a checkbox with `true` or `false`, a text), saves and closes the dialog. `"save": false` closes it without saving. |

Changes in the page editor are saved as a draft at once and stay after the run: restore the workspace snapshot before running a scene again. The editor's own drag and drop errors (Liferay, [#364](https://github.com/lr-timbraun/liferay-demo-agents/issues/364)) are not reported by `no_errors`.

## 4. Expectations
Each expectation waits up to the step's timeout (15 s by default) and fails with a message naming what is missing.

| Expectation | Example | Holds when |
| :--- | :--- | :--- |
| `text` | `{"text": "Claim submitted"}` | The text is visible on the page or in a dialog (part of a text; `"exact": true` for all of it). |
| `no_text` | `{"no_text": "Error"}` | The text is not visible. |
| `visible`, `hidden` | `{"visible": {"role": "button", "name": "Approve"}}` | The target is visible, or not. |
| `count` | `{"count": {"selector": ".card"}, "equals": 6}` | The number of visible matches is `equals`, or between `min` and `max`. |
| `url` | `{"url": "/web/acme/claims"}` | The URL contains the text. |
| `title` | `{"title": "Claims"}` | The page title contains the text. |
| `value` | `{"value": {"label": "Asset ID"}, "equals": "PUMP-704B"}` | The field holds the value. |
| `dialog` | `{"dialog": "Archive this ticket?"}` | A native browser dialog whose message contains the text appeared after the step began. |
| `request` | `{"request": "/o/c/claims", "method": "POST", "status": 200}` | A request whose URL contains the text was answered with the status (any 2xx when left out) after the step began. Use it for what a custom element or form sends. |
| `signed_in` | `{"signed_in": true}` | Someone is signed in (or, with false, nobody). |
| `no_errors` | `{"no_errors": true}`, `{"no_errors": {"ignore": ["/o/analytics"]}}` | No error message is visible, no portlet failed, no script error was thrown and no Liferay API call (`/o/`) failed since the step began. |

A refused OAuth2 token request (a custom element calling a microservice as a persona without `VIEW` and `CREATE_TOKEN` on `OAuth2Application`) fails `no_errors` and `request` with that cause named.

## 5. Visual and UX Checks
`check_page.py`, `browse.py --checks` and a scene step with `"checks": ["page"]` run these on the page's own content (not Liferay's control and product menus):

| Check | Finds |
| :--- | :--- |
| `h1` | Not exactly one visible H1 in the main content (the theme header's site name does not count). |
| `headings` | The same heading text (H1 to H3) more than once. |
| `contrast` | Text below WCAG AA contrast: 4.5:1, or 3:1 for large text (24 px, or 18.66 px bold). Text on images or gradients and disabled controls are not checked. |
| `heights` | Cards side by side in a row with different heights. |
| `gaps` | Cards in a row or grid that touch or overlap, across or down. |
| `alignment` | A block aligned differently from its siblings (left-aligned among centred ones, or the other way round). |

A finding names the check, the element (CSS selector) and what is wrong; the screenshot outlines each element found in magenta. A finding is a defect of the component that renders the element: a fragment, the Style Book, a page layout.

## 6. Screenshots and Outlines
- Screenshots show the viewport (1440 x 900), what the audience sees; `--full-page` (or `"full_page": true` in a step) the whole page.
- In the page editor, the outline shows the editor's toolbar, the page being edited and the selected item's configuration panel.
- The outline lists roles and names, such as `button "Send request"`, `textbox "Asset ID"`, `menuitem "Request"`: use them as targets. `--full-outline` adds Liferay's control and product menus, `--in <css>` outlines one part, `--urls` adds link URLs.
