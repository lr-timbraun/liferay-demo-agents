"""Scene test files (#36): one storyboard scene as data, drafted from DEMO_PLAN.md, completed once by an agent, and
then run by a script in every Phase 3 run without an agent.

A scene file, liferay/tests/scene-NN.json:

    {
      "scene": 2,
      "title": "Submit a claim",
      "storyboard": "3f2a9c1b07de",                          hash of the scene's storyboard rows when drafted
      "start": {"as": "anna.berger@acme-industries.com", "url": "/web/acme"},
      "steps": [
        {
          "step": 4,
          "as": "anna.berger@acme-industries.com",
          "action": "Fill in the form and click **Submit**.",  the storyboard's click path, for reading only
          "outcome": "The message **Claim submitted** shows.",  the storyboard's expected outcome, for reading only
          "do": [{"fill": {"label": "Asset ID", "value": "PUMP-704B"}}, {"click": "Submit"}],
          "expect": [{"text": "Claim submitted"}, {"no_errors": true}],
          "checks": ["page"],
          "allow": {"contrast": "the User accepted the brand's light grey captions"},
          "timeout": 30,
          "receipt": "step_04_submitted.png",
          "todo": ["..."]
        }
      ]
    }

"start" puts the browser in the scene's starting state (signed in as a persona, on a page) so each scene runs on its
own. "{password}" and "{email}" in a value stand for the step persona's password and email address, so no password
is written into a scene file. "todo" lists what the drafter guessed; a scene with a todo runs only with --draft.
"""

import hashlib
import json
import re
import time
from pathlib import Path

from lda import browser as lb
from lda import liferay_ui, storyboard, ux_checks

TESTS_DIR = Path("liferay/tests")
STEP_KEYS = {
    "step",
    "as",
    "action",
    "outcome",
    "do",
    "expect",
    "checks",
    "allow",
    "timeout",
    "receipt",
    "todo",
    "full_page",
}
SCENE_KEYS = {"scene", "title", "storyboard", "start", "steps"}
SLOW = 5.0  # seconds: steps at least this slow are listed as wait times for the presenter notes
SECRET = re.compile(r"pass(word|wort)?|kennwort|\bpin\b|mot de passe|contrase", re.I)
DRAFT_TODO = "run the step and confirm what it does matches the storyboard, then remove this todo"


def scene_path(number):
    return TESTS_DIR / f"scene-{int(number):02d}.json"


def fingerprint(scene):
    """A short hash of a storyboard scene's rows: a scene file drafted from other rows is out of date."""
    rows = [{k: s.get(k) for k in ("n", "who", "act", "ins", "exp", "receipt")} for s in scene["steps"]]
    return hashlib.sha1(json.dumps(rows, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12]


# --- validation --------------------------------------------------------------------------------------------------


def actions_known():
    return set(lb.ACTIONS) | set(liferay_ui.ACTIONS)


def expectations_known():
    return set(lb.EXPECTATIONS) | set(liferay_ui.EXPECTATIONS)


def validate(data, where="scene"):
    """Problems in a scene file's data (an empty list when it is valid). Todos are not problems; see todos()."""
    problems = []
    if not isinstance(data, dict):
        return [f"{where}: must be a JSON object"]
    for key in sorted(set(data) - SCENE_KEYS):
        problems.append(f"{where}: unknown key '{key}'")
    if not isinstance(data.get("scene"), int):
        problems.append(f"{where}: 'scene' must be the scene number")
    if not isinstance(data.get("title"), str) or not data.get("title"):
        problems.append(f"{where}: 'title' is missing")
    start = data.get("start")
    if start is not None:
        if not isinstance(start, dict) or set(start) - {"as", "url"} or not start.get("as"):
            problems.append(f"{where}: 'start' must be {{'as': '<persona email|admin|guest>', 'url': '<path>'}}")
    steps = data.get("steps")
    if not isinstance(steps, list) or not steps:
        return problems + [f"{where}: 'steps' must be a non-empty list"]
    known_actions, known_expectations = actions_known(), expectations_known()
    for index, step in enumerate(steps):
        here = f"{where}, step {step.get('step', index + 1) if isinstance(step, dict) else index + 1}"
        if not isinstance(step, dict):
            problems.append(f"{here}: must be an object")
            continue
        for key in sorted(set(step) - STEP_KEYS):
            problems.append(f"{here}: unknown key '{key}'")
        if not isinstance(step.get("step"), int):
            problems.append(f"{here}: 'step' must be the storyboard's step number")
        if not isinstance(step.get("as"), str) or not step.get("as"):
            problems.append(f"{here}: 'as' must be the persona's email address, admin or guest")
        receipt = step.get("receipt")
        if not isinstance(receipt, str) or not receipt.lower().endswith(".png") or "/" in receipt or "\\" in receipt:
            problems.append(f"{here}: 'receipt' must be the storyboard's screenshot file name (*.png)")
        actions = step.get("do", [])
        if not isinstance(actions, list):
            problems.append(f"{here}: 'do' must be a list of actions")
            actions = []
        for i, action in enumerate(actions):
            if not isinstance(action, dict) or len(action) != 1:
                problems.append(f"{here}, action {i + 1}: must be an object with one key, e.g. {{'click': 'Save'}}")
            elif next(iter(action)) not in known_actions:
                problems.append(f"{here}, action {i + 1}: unknown action '{next(iter(action))}'")
            else:
                ((name, arg),) = action.items()
                check = lb.ARG_CHECKS.get(name) or liferay_ui.ARG_CHECKS.get(name)
                problems += [f"{here}, action {i + 1}: {problem}" for problem in (check(arg) if check else [])]
        expectations = step.get("expect", [])
        if not isinstance(expectations, list):
            problems.append(f"{here}: 'expect' must be a list of expectations")
            expectations = []
        for i, expectation in enumerate(expectations):
            if not isinstance(expectation, dict) or not expectation:
                problems.append(f"{here}, expectation {i + 1}: must be an object, e.g. {{'text': 'Saved'}}")
            elif next(iter(expectation)) not in known_expectations:
                problems.append(f"{here}, expectation {i + 1}: unknown expectation '{next(iter(expectation))}'")
        if not actions and not expectations:
            problems.append(f"{here}: has neither actions ('do') nor expectations ('expect')")
        outcome_checked = [e for e in expectations if isinstance(e, dict) and next(iter(e), None) != "no_errors"]
        if not outcome_checked and not step.get("todo"):
            problems.append(f"{here}: needs at least one expectation that checks the storyboard's outcome")
        checks = step.get("checks", [])
        if not isinstance(checks, list) or set(checks) - {"page"}:
            problems.append(f"{here}: 'checks' may only be [\"page\"]")
        allow = step.get("allow", {})
        if not isinstance(allow, dict) or set(allow) - set(ux_checks.CHECKS):
            problems.append(f"{here}: 'allow' maps check ids ({', '.join(ux_checks.CHECKS)}) to the reason")
        elif any(not isinstance(v, str) or not v.strip() for v in allow.values()):
            problems.append(f"{here}: every 'allow' entry needs its reason")
        if "timeout" in step and (not isinstance(step["timeout"], (int, float)) or step["timeout"] <= 0):
            problems.append(f"{here}: 'timeout' must be a number of seconds")
        if "todo" in step and not isinstance(step["todo"], list):
            problems.append(f"{here}: 'todo' must be a list")
        for action in actions:
            fill = action.get("fill") if isinstance(action, dict) else None
            if (
                isinstance(fill, dict)
                and SECRET.search(str(fill.get("label", "")))
                and fill.get("value") != "{password}"
            ):
                problems.append(f"{here}: write '{{password}}' as the value, never the password itself")
    receipts = [s.get("receipt") for s in steps if isinstance(s, dict)]
    for name in sorted({r for r in receipts if r and receipts.count(r) > 1}):
        problems.append(f"{where}: receipt {name} is used twice")
    return problems


def todos(data):
    """(step number, todo) for every open todo of a scene file."""
    return [(s.get("step"), t) for s in data.get("steps", []) if isinstance(s, dict) for t in s.get("todo", [])]


def load(path):
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError:
        return None, [f"{path.as_posix()}: cannot be read"]
    except ValueError as error:
        return None, [f"{path.as_posix()}: not valid JSON ({error})"]
    return data, validate(data, path.as_posix())


# --- drafting from the storyboard -------------------------------------------------------------------------------

BOLD = re.compile(r"\*\*(.+?)\*\*")
EMPHASIS = re.compile(r"(?<!\*)\*(?!\*)([^*]+?)\*(?!\*)|\"([^\"]{2,})\"|“([^”]{2,})”")


def draft_scene(data, scene):
    """A scene file's data for one storyboard scene, with every guess marked as a todo."""
    steps = []
    first_user = current = None
    for row in scene["steps"]:
        user = storyboard.persona_user(data, row["who"])
        step_todos = [DRAFT_TODO]
        if user is None:
            step_todos.insert(0, f"'{row['who']}' is not in the storyboard's persona table: set 'as'")
            user = "guest"
        first_user = first_user or user
        actions, guessed = draft_actions(row, user)
        step_todos[:0] = guessed
        kinds = {next(iter(a)) for a in actions}
        if current is not None and user != current and not kinds & {"sign_in", "sign_out", "login"}:
            # The persona changes without a sign-in step: switch without the UI
            actions.insert(0, {"login": user})
            step_todos.insert(0, f"the persona changes to {user} without a sign-in step; 'login' switches directly")
        current = "guest" if "sign_out" in kinds else user
        expect = [{"text": t} for t in outcome_texts(row["exp"])]
        if "sign_in" in kinds:
            expect.insert(0, {"signed_in": True})
        elif "sign_out" in kinds:
            expect.insert(0, {"signed_in": False})
        if not [e for e in expect if "text" in e or "signed_in" in e]:
            step_todos.insert(0, "add an expectation that shows the outcome: " + row["exp"])
        expect.append({"no_errors": True})
        steps.append(
            {
                "step": row["n"],
                "as": user,
                "action": row["act"],
                "outcome": row["exp"],
                "do": actions,
                "expect": expect,
                "checks": ["page"],
                "receipt": row.get("receipt") or f"step_{row['n']:02d}.png",
                "todo": step_todos,
            }
        )
    start_url = next((a["goto"] for s in steps for a in s["do"] if "goto" in a), None)
    result = {
        "scene": scene["number"],
        "title": scene["name"],
        "storyboard": fingerprint(scene),
        "start": {"as": first_user or "guest", "url": start_url or "/"},
        "steps": steps,
    }
    if not start_url:
        steps[0]["todo"].insert(0, "set start.url to the page the scene starts on")
    return result


def draft_actions(row, user):
    """The actions a storyboard row suggests, and todos for what was guessed."""
    text, inputs = row["act"], row["ins"]
    labels = BOLD.findall(text)
    lower = text.lower()
    actions, guessed = [], []
    goto = [i["value"] for i in inputs if i.get("label", "").lower() in ("url", "address", "link")]
    fields = [i for i in inputs if i.get("label", "").lower() not in ("url", "address", "link")]
    for address in goto:
        actions.append({"goto": address})
    secret = any(SECRET.search(i.get("label", "")) for i in fields)
    if secret and user not in ("guest", None):
        if labels:
            actions.append({"click": labels[0]})
        actions.append({"sign_in": user})
        guessed.append("sign-in: check the control that opens the login form, if any")
        return actions, guessed
    if "sign out" in lower or "log out" in lower:
        actions.append({"sign_out": True})
        return actions, guessed
    page_editor = draft_page_editor(text, labels)
    if page_editor:
        return actions + [page_editor[0]], guessed + [page_editor[1]]
    menu_kind = next((k for k, words in MENU_WORDS.items() if any(w in lower for w in words)), None)
    if menu_kind and labels:
        actions.append({menu_kind: labels if menu_kind != "user_menu" else labels[0]})
        labels = labels[1:] if menu_kind == "user_menu" else []
        guessed.append(f"{menu_kind}: check the menu path")
    fill_actions = []
    for item in fields:
        if "value" in item:
            fill_actions.append({"fill": {"label": item["label"], "value": item["value"]}})
        elif "select" in item:
            choice = item["select"]
            if ":" in choice:
                label, option = (x.strip() for x in choice.split(":", 1))
                fill_actions.append({"select": {"label": label, "option": option}})
            else:
                fill_actions.append({"select": {"option": choice}})
        elif "file" in item:
            fill_actions.append({"upload": {"file": item["file"]}})
            guessed.append("upload: name the file field (label) if the page has more than one")
    # With a URL to open, the bold labels name the page, not something to click
    clicks = [] if goto else [{"click": label} for label in labels]
    if CONFIRM_WORDS.search(text):
        # "Click **Archive** and confirm": the answer to a browser's own confirm comes before the click (#527)
        actions.append({"dialog": "accept"})
        guessed.append(
            "dialog: keep it when the confirmation is the browser's own dialog (the outline lists it under native "
            "dialogs); when it is a dialog in the page, click its button instead and remove this action"
        )
    if fill_actions:
        # "Fill in the form and click **Submit**": the fields first, then the buttons
        actions.extend(fill_actions + clicks)
    else:
        actions.extend(clicks)
    if clicks:
        guessed.append("clicks were guessed from the bold labels of the click path: check each target")
    if not actions:
        guessed.append("no action found in the click path: add the actions")
    return actions, guessed


ITEM_FIELD = re.compile(r"\bitem \*\*(.+?)\*\*.*?\bfield \*\*(.+?)\*\*", re.I)
EDITABLE_PLACEHOLDER = "<a text the editable shows>"


def draft_page_editor(text, labels):
    """(action, todo) for a page editor click path: dragging a fragment next to another, or mapping an editable
    to an item's field; None for anything else."""
    lower = text.lower()
    if re.search(r"\bdrag\b", lower) and len(labels) >= 2:
        place = "below"
        if re.search(r"\b(above|before)\b", lower):
            place = "above"
        elif re.search(r"\b(into|inside)\b", lower):
            place = "into"
        return (
            {"add_fragment": {"name": labels[0], place: labels[1]}},
            f"add_fragment: check the name in the Components panel and the fragment it goes {place} (a text it shows "
            "or its name)",
        )
    mapping = ITEM_FIELD.search(text)
    if mapping:
        return (
            {"map": {"editable": EDITABLE_PLACEHOLDER, "item": mapping.group(1), "field": mapping.group(2)}},
            "map: set 'editable' to a text the editable shows; add 'type' (the item selector's type) when the item "
            "is not CMS content",
        )
    return None


CONFIRM_WORDS = re.compile(r"\bconfirm(s|ed|ing|ation)?\b", re.I)

MENU_WORDS = {
    "user_menu": ("user menu", "personal menu", "avatar"),
    "product_menu": ("product menu",),
    "menu": ("applications menu", "global menu", "control panel"),
}


def outcome_texts(outcome):
    """Texts the expected outcome names in bold, italics or quotes."""
    found = []
    for match in BOLD.finditer(outcome or ""):
        found.append(match.group(1))
    for match in EMPHASIS.finditer(BOLD.sub("", outcome or "")):
        found.append(next(g for g in match.groups() if g))
    return [t.strip() for t in found if t.strip()]


# --- running -----------------------------------------------------------------------------------------------------


def substitute(value, user, root):
    """Replace {password} and {email} with the step persona's values."""
    if isinstance(value, dict):
        return {k: substitute(v, user, root) for k, v in value.items()}
    if isinstance(value, list):
        return [substitute(v, user, root) for v in value]
    if isinstance(value, str) and ("{password}" in value or "{email}" in value):
        email, password = lb.credentials(user, root)
        return value.replace("{password}", password).replace("{email}", email)
    return value


class Runner:
    """Runs scene files in one browser, like a presenter: each scene starts from its start state, steps run in
    order, and after a failed step the rest of its scene is skipped."""

    def __init__(self, browser, receipts, until=None, outline_on_fail=False, out=print):
        self.browser = browser
        self.receipts = Path(receipts)
        self.until = until
        self.outline_on_fail = outline_on_fail
        self.out = out
        self.session = None
        self.checked = set()
        self.results = []

    def run(self, data):
        start = data.get("start")
        if self.session is None:
            self.session = self.browser.open((start or {}).get("as", lb.GUEST))
        if start:
            try:
                if self.session.user != start["as"]:
                    self.session.switch(start["as"])
                if start.get("url"):
                    self.session.goto(start["url"])
            except (lb.BrowserError, LookupError) as error:
                return self._skip_all(data, f"scene start failed: {error}")
        failed = None
        for step in data["steps"]:
            if self.until is not None and step["step"] > self.until:
                break
            if failed is not None:
                self._record(data, step, "skipped", 0, [f"step {failed} failed"], None)
                continue
            if not self._step(data, step):
                failed = step["step"]
        return failed is None

    def _skip_all(self, data, reason):
        self.out(f"FAIL scene {data['scene']}: {reason}")
        for step in data["steps"]:
            self._record(data, step, "skipped", 0, [reason], None)
        return False

    def _step(self, data, step):
        session = self.session
        root = self.browser.root
        timeout = float(step.get("timeout", session.timeout))
        mark = session.mark()
        began = time.time()
        problems = []
        try:
            session.run(substitute(step.get("do", []), step["as"], root), timeout=timeout)
        except (LookupError, ValueError, lb.BrowserError) as error:
            problems.append(str(error))
        if not problems:
            problems += session.expect(step.get("expect", []), since=mark, timeout=timeout)
        seconds = round(time.time() - began, 1)
        findings = []
        if not problems and "page" in step.get("checks", []):
            page = session.page.url.split("?")[0].split("#")[0]
            if page not in self.checked:
                self.checked.add(page)
                findings = ux_checks.run(session, list(step.get("allow", {})))
                problems += [f"check {f['check']}: {f['message']} (at {f['selector']})" for f in findings]
        shot = self.receipts / step["receipt"]
        try:
            if findings:
                ux_checks.highlight(session, shot)
            else:
                session.screenshot(shot, full_page=step.get("full_page", False))
        except Exception as error:
            problems.append(f"no screenshot: {error}")
        status = "failed" if problems else "passed"
        dialogs = session.dialogs(mark)
        self._record(data, step, status, seconds, problems, shot.as_posix(), session.api_calls(mark), dialogs)
        if problems:
            self.out(f"FAIL scene {data['scene']} step {step['step']} ({seconds} s): " + " | ".join(problems))
            self.out(f"     screenshot {shot.as_posix()}, URL {session.page.url}")
            if self.outline_on_fail:
                self.out(session.outline())
        else:
            self.out(f"PASS scene {data['scene']} step {step['step']} ({seconds} s) {step['receipt']}")
        for note in session.dialog_notes(mark):
            self.out(f"     note: {note}")
        return not problems

    def _record(self, data, step, status, seconds, problems, shot, api_calls=(), dialogs=()):
        self.results.append(
            {
                "scene": data["scene"],
                "title": data["title"],
                "step": step["step"],
                "as": step["as"],
                "status": status,
                "seconds": seconds,
                "problems": problems,
                "screenshot": shot,
                "allowed": step.get("allow", {}),
                "api_calls": list(api_calls),
                "dialogs": list(dialogs),
            }
        )

    def close(self):
        if self.session:
            self.session.close()


def write_results(results, receipts, started, host):
    receipts = Path(receipts)
    receipts.mkdir(parents=True, exist_ok=True)
    payload = {"started": started, "host": host, "results": results}
    path = receipts / "results.json"
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def report(results, receipts, started, host):
    """The test report as Markdown: totals, one row per step, failures in detail, wait times, accepted
    deviations."""
    receipts = Path(receipts)
    count = {s: sum(1 for r in results if r["status"] == s) for s in ("passed", "failed", "skipped")}
    verdict = "PASSED" if results and not count["failed"] and not count["skipped"] else "FAILED"
    lines = [
        f"# Test Report {receipts.name}",
        "",
        f"- **Result:** {verdict}: {count['passed']} passed, {count['failed']} failed, {count['skipped']} skipped "
        f"({len(results)} steps)",
        f"- **Started:** {started}",
        f"- **Liferay:** {host}",
        f"- **Screenshots:** `{receipts.as_posix()}/`",
        "",
        "## Steps",
        "",
        "| Scene | Step | Persona | Result | Time | Screenshot |",
        "| :--- | :--- | :--- | :--- | :--- | :--- |",
    ]
    for r in results:
        shot = f"[{Path(r['screenshot']).name}]({_relative(r['screenshot'])})" if r["screenshot"] else ""
        lines.append(
            f"| {r['scene']}. {r['title']} | {r['step']} | {r['as']} | {r['status']} | {r['seconds']} s | {shot} |"
        )
    failures = [r for r in results if r["status"] == "failed"]
    if failures:
        lines += ["", "## Failures", ""]
        for r in failures:
            lines.append(f"- **Step {r['step']}** (scene {r['scene']}, {r['as']}):")
            lines += [f"  - {p}" for p in r["problems"]]
            lines += [f"  - API call: {lb.describe_call(c)}" for c in failed_calls(r)]
    quiet = [(r["step"], c) for r in results if r["status"] == "passed" for c in failed_calls(r)]
    if quiet:
        lines += ["", "## Failed API Calls in Passed Steps", ""]
        lines.append("Calls that answered 4xx or 5xx, or failed, while the step's expectations still passed:")
        lines.append("")
        lines += [f"- Step {step}: {lb.describe_call(c)}" for step, c in quiet]
    dismissed = [(r["step"], d) for r in results for d in r.get("dialogs", []) if not d.get("asked")]
    if dismissed:
        lines += ["", "## Dismissed Browser Dialogs", ""]
        lines.append("Native dialogs no `dialog` action answered; each was dismissed, which cancels what opened it:")
        lines.append("")
        lines += [f'- Step {step}: {d["type"]} "{d["message"]}"' for step, d in dismissed]
    slow = [r for r in results if r["status"] == "passed" and r["seconds"] >= SLOW]
    lines += ["", "## Wait Times", ""]
    if slow:
        lines.append("Steps that took at least 5 s, for section 5 of DEMO_PLAN.md (Presenter Notes After Testing):")
        lines.append("")
        lines += [f"- Step {r['step']}: {r['seconds']} s" for r in slow]
    else:
        lines.append("No step took 5 s or longer.")
    allowed = [(r["step"], c, why) for r in results for c, why in r["allowed"].items()]
    if allowed:
        lines += ["", "## Accepted Deviations", ""]
        lines += [f"- Step {step}: check `{check}` skipped: {why}" for step, check, why in allowed]
    return "\n".join(lines) + "\n"


def failed_calls(result):
    """A step result's API calls that answered 4xx or 5xx, or failed without an answer."""
    return [c for c in result.get("api_calls", []) if lb.failed_call(c)]


def _relative(path):
    """A screenshot path as the report (in tests/) links it."""
    posix = Path(path).as_posix()
    return posix[len("tests/") :] if posix.startswith("tests/") else posix
