# Guide: Storyboard Scene Tests

A demo is tested scene by scene against its storyboard, `liferay/specs/DEMO_PLAN.md`. Each scene becomes a test file once; after that, `run_tests.py` runs the whole storyboard in a few minutes and no agent reads a page again until a step fails.

---

## 1. The Flow
1. **Draft** (once, or after the storyboard changed): `python <skill_dir>/scripts/draft_tests.py` writes `liferay/tests/scene-NN.json` for every scene without a file. It never overwrites a file; `--scene N --force` drafts one again. `--check` lists missing files and files whose storyboard rows changed since they were drafted.
2. **Complete** (a test-agent, one scene per task): run the draft, fix each step until it does what the storyboard says, remove its todos (section 3).
3. **Run** (every Phase 3 run): `python <skill_dir>/scripts/run_tests.py --receipts tests/receipts/<YYYYMMDD_HHMMSS>` runs every scene in order. It refuses files with todos or out of date with the storyboard.

## 2. The Scene File
```json
{
  "scene": 2,
  "title": "Submit a claim",
  "storyboard": "3f2a9c1b07de",
  "start": {"as": "anna.berger@acme-industries.com", "url": "/web/acme"},
  "steps": [
    {
      "step": 4,
      "as": "anna.berger@acme-industries.com",
      "action": "Fill in the form and click **Submit**.",
      "outcome": "The message **Claim submitted** shows.",
      "do": [
        {"fill": {"label": "Asset ID", "value": "PUMP-704B"}},
        {"select": {"label": "Urgency", "option": "High"}},
        {"click": "Submit"}
      ],
      "expect": [{"text": "Claim submitted"}, {"no_errors": true}],
      "checks": ["page"],
      "receipt": "step_04_submitted.png"
    }
  ]
}
```

| Key | Meaning |
| :--- | :--- |
| `scene`, `title` | The storyboard scene's number and title. |
| `storyboard` | A hash of the scene's storyboard rows when it was drafted. Never edit it: when the storyboard changes, the scene is drafted again. |
| `start` | Who is signed in and which page is open when the scene begins (`as`: a persona's email, `admin` or `guest`). It lets every scene run on its own. |
| `step` | The storyboard's step number. |
| `as` | The step's persona: `{password}` and `{email}` in values stand for theirs. |
| `action`, `outcome` | The storyboard's click path and expected outcome, for reading only. |
| `do` | The actions, in order ([UI_LIBRARY.md](UI_LIBRARY.md), section 3). |
| `expect` | The expectations that check the outcome ([UI_LIBRARY.md](UI_LIBRARY.md), section 4). Every step needs one besides `no_errors`. |
| `checks` | `["page"]`: run the visual and UX checks on the page the step ends on (once per page and run). |
| `allow` | `{"<check id>": "<reason>"}`: skip a check for a deviation the User accepted. The report lists each one. |
| `timeout` | Seconds each action and expectation may wait (default 15), for slow steps such as a microservice call. |
| `full_page` | `true`: the screenshot shows the whole page. |
| `receipt` | The storyboard's screenshot file name. |
| `todo` | What the drafter guessed. A file with a todo runs only with `--draft`. |

Never write a password into a scene file: a typed password is `{password}`, and `sign_in` needs none.

## 3. Completing a Scene (test-agent)
1. Run the draft: `run_tests.py liferay/tests/scene-NN.json --draft --outline-on-fail`. `--until N` stops after step N while you work on it.
2. For each failing step, read the error line, the screenshot and the outline. Look further with `browse.py` as the step's persona.
3. **Change how, never what.** Fix the targets (the outline's role and name), the order of actions, menu paths and timeouts until the step does what the storyboard's click path says. Turn the storyboard's outcome into expectations that check it. Never weaken or drop an expectation to make a step pass: when the page does not show what the storyboard says, that is a defect of the demo.
4. **Defects stay failing.** A step that fails because the demo differs from the storyboard (a missing button, another text, an error message, a refused token, a visual check finding) keeps its expectations. Remove its todos once its actions are right, and report the defect with the step, what is wrong, the component it points to (from the storyboard step and the error) and the screenshot.
5. Remove each todo when its step is done. The scene is complete when it has no todo left and a run without `--draft` passes, or fails only on reported defects.

What the drafter guesses, and what to check:

| Draft | Check |
| :--- | :--- |
| Clicks from the bold labels of the click path | The right element, and the order; a label may name a page or a section, not a button. |
| `sign_in` for a step with a password input | The site's control that opens the login form comes first (a header button or link). |
| `menu`, `product_menu`, `user_menu` from the words of the click path | The menu path. |
| `add_fragment` for "Drag **Fragment** ... below (above, into) **Target**" | The name in the Components panel, and the target: a text the fragment shows, or its name as the editor labels it. Check the result with a `count` of `.page-editor__topper[data-name='<name>']` or a text the new fragment shows. |
| `map` for "... item **Item** ... field **Field**" | Set `editable` to a text the editable shows (the drafter writes `<a text the editable shows>`); add `type` when the item is not CMS content. |
| `click` for **Submit for Workflow**, **Publish** | Nothing to change for a split button: its main action wins over the options toggle. Page editor changes are drafts that stay: a scene that edits a page needs the snapshot restored before it runs again. |
| `dialog` `accept` before the clicks, for a click path that says to confirm | Keep it when the confirmation is the browser's own dialog: a step that runs without it names the dismissed dialog in its output. When the confirmation is a dialog in the page, remove it and click the dialog's button (`"in": "modal"`). Add a `dialog` expectation or `text` for the question the storyboard names. |
| `upload` without a label | The file field, when the page has more than one. |
| `login` where the persona changes without a sign-in step | Keep it when the storyboard shows no sign-in; it switches users without the UI. |
| Expectations from bold, italic or quoted texts of the outcome | They are what must be visible; add the rest of the outcome (a status, a row, a request). |
| `start.url` | The page the scene begins on. |

## 4. Running the Tests (Conductor)
- `run_tests.py --check` validates every scene file without a browser.
- `run_tests.py --receipts tests/receipts/<timestamp>` prints one line per step: `PASS scene 1 step 3 (0.7 s) step_03_form.png`, or `FAIL ...` with the problems, the screenshot and the URL. After a failed step, the rest of that scene is skipped; the next scene starts from its own start state.
- It writes the screenshots and `results.json` into the receipts folder, and `tests/TEST_REPORT_<timestamp>.md`: every step with its result, time and screenshot, the failures in detail, the steps that took 5 s or more (wait times for the presenter notes) and the accepted deviations.
- Each step in `results.json` lists `api_calls`: the Liferay API calls (under `/o/`) the step made, as evidence of what a custom element or form sent:

  ```json
  {"method": "POST", "path": "/o/c/claims/", "status": 400, "ms": 52, "bytes": 187,
   "request_body": "{\"assetId\": \"PUMP-704B\", ...}", "response_body": "{\"title\": \"Asset ID is invalid\"}"}
  ```

  A call belongs to the step whose request started it, even when the answer arrives during the next step. `ms` is the time until the response arrived, `bytes` the request body's size; `status` is `null` when no answer had arrived by the end of the step, and a request that failed without an answer (connection reset) has `error`. Pages and static files (`/o/frontend-*`, `/o/js/...`, `/o/js_...`, `.js`, `.css`, images, fonts) are left out. No credentials are kept: headers never, query values of `p_auth`, token, password, secret, key and OAuth2 parameters as `***`. Only a call that answered 4xx or 5xx gets `request_body` and `response_body`, the first 300 characters with tokens, passwords, secrets, bearer credentials and JWTs replaced by `***`; an OAuth2 call (`/o/oauth2/...`) never does. `response_body` is empty when the step went on to another page before it ended (the browser no longer has the body). The report lists each failed call under its failing step, and in *Failed API Calls in Passed Steps* the ones of steps that passed anyway.
- Each step in `results.json` also lists `dialogs`: the native browser dialogs it met, with `type`, `message`, `answer` (`accepted` or `dismissed`) and `asked` (whether a `dialog` action answered it). A dialog no action answered is dismissed and named under the step's line (`note: a confirm dialog ... was dismissed`) and in the report.
- Exit code 0 when every step passed.
- A failing step is a defect of a component, or a test step that no longer fits the demo (for example after a fix renamed a button). The test-agent that completed the scene tells which: give it the failing lines.
