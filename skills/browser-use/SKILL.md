---
name: browser-use
description: Uses the Liferay UI in a headless browser as a demo persona, a guest or the admin with prepared scripts (open pages, click, fill forms, menus, workflow tasks, the page editor, screenshots, visual and UX checks), drafts and runs storyboard scene tests that need no agent once written, and reads pages rendered by JavaScript and PDFs for research.
---

# Skill: Browser Use (Liferay UI, Scene Tests, Research)

## Description
This skill drives Liferay in a headless Chromium (Playwright) through prepared scripts, so agents never write browser code. Every script runs from the workspace root, reads the host from `.env` and persona passwords from `liferay/users/*/users.json`, signs a persona in once and keeps the session in `tests/.sessions/`. Steps are plain JSON actions and expectations, the same for exploring a page and for a scene test file.

## Mandatory Reads
- **[references/UI_LIBRARY.md](references/UI_LIBRARY.md)**, before any browser task: targets, actions, expectations, Liferay UI actions (menus, sign-in, workflow tasks, the page editor) and the visual and UX checks.
- **[references/SCENE_TESTS.md](references/SCENE_TESTS.md)**, when you draft, complete or run storyboard scene tests (Phase 3).
- **[references/RESEARCH.md](references/RESEARCH.md)**, when you read a web page or a PDF for research or to copy a site.

## 1. Look at and Use a Page
`browse.py` opens a page as a persona, runs actions, checks expectations and prints an outline of the page (its header, main content and any open dialog or menu, by role and name; in the page editor its toolbar, page and configuration panel) with a screenshot path. Read the outline, not the DOM: it names elements the way targets do.

```bash
python <skill_dir>/scripts/browse.py /web/acme --as anna.berger@acme-industries.com
python <skill_dir>/scripts/browse.py /web/acme/claims --as anna.berger@acme-industries.com \
  --do '[{"click": "New Claim"}, {"fill": {"label": "Asset ID", "value": "PUMP-704B"}}]' \
  --expect '[{"text": "New Claim"}, {"no_errors": true}]'
python <skill_dir>/scripts/browse.py / --as admin --do '{"menu": ["Control Panel", "Roles"]}'
```

`--as` takes a persona's email address, `admin` or `guest` (the default). When an action fails, the script says which target it did not find and still prints the outline, so you see what the page offers instead. Exit code 0 when every action ran and every expectation held. `--in <css>` outlines only the part a CSS selector matches (such as `#main-content`), not a role from the outline: `--in main` matches nothing on a Liferay page.

In Git Bash on Windows, `export MSYS_NO_PATHCONV=1` first, or pass a full URL: Git Bash rewrites an argument that starts with `/` into a path under its install folder. The scripts recover the page path and print a note.

## 2. Check a Page
`check_page.py <url> --as <user>` runs the visual and UX checks (one H1, no repeated heading, WCAG AA contrast, equal card heights, gaps, alignment) and reports the page's errors (error messages, failed API calls, script errors, refused OAuth2 tokens). Its screenshot outlines every element found. `--allow h1,contrast` skips checks for a deviation the User accepted.

## 3. Storyboard Scene Tests
A storyboard scene becomes a test file `liferay/tests/scene-NN.json` once; from then on a script runs it without an agent:
1. `draft_tests.py` drafts a file per scene from `liferay/specs/DEMO_PLAN.md`, with a todo for every guess.
2. A test-agent completes one scene per task: `run_tests.py <scene file> --draft --outline-on-fail`, fix the steps, remove the todos.
3. `run_tests.py` runs all scenes: one line per step, the screenshots and `results.json` in the receipts folder, and `tests/TEST_REPORT_<run>.md`.

Details, the file format and the rules for completing a scene: [references/SCENE_TESTS.md](references/SCENE_TESTS.md).

## 4. Research
`read_page.py <url>` returns the text of a page rendered by JavaScript, `--html` its rendered HTML; for a PDF (URL or file) it returns the text, read with pypdf. Use it whenever a web fetch returns an almost empty page or binary data: [references/RESEARCH.md](references/RESEARCH.md).

## 5. Rules
- **No browser code:** never write Playwright or Selenium code, scrape the DOM yourself, or log in by hand. When the scripts lack something, write a feedback file (`knowledge-gap` or `manual-work`) and say so in your report.
- **No passwords in files:** passwords come from the users files; in a scene file, a typed password is `{password}`.
- **No fixes in the UI:** the browser shows the demo; it never changes a component. A defect goes back to the component's agent.
- **Liferay not answering** (connection refused, HTTP 5xx, the login form missing) is a stack problem, not a test failure: report it.
- **Requirements:** Python 3.10+, `python -m pip install playwright pypdf` and `python -m playwright install chromium`. A script that misses one of them says which command to run.

## Available Resources
- `scripts/browse.py`: open a page as a persona, run actions and expectations, print its outline and a screenshot.
- `scripts/check_page.py`: visual and UX checks and page errors of one page.
- `scripts/draft_tests.py`: draft the scene test files from `DEMO_PLAN.md`; `--check` lists missing and out-of-date files.
- `scripts/run_tests.py`: run scene test files and write the screenshots and the test report; `--check` validates them.
- `scripts/read_page.py`: rendered text or HTML of a web page, text of a PDF.
- `references/UI_LIBRARY.md`, `references/SCENE_TESTS.md`, `references/RESEARCH.md`.
