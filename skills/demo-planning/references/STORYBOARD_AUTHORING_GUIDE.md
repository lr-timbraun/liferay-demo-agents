# Guide: Presenter Storyboard Authoring

## Overview
The Presenter Storyboard (`DEMO_PLAN.md`) is the definitive, click-by-click script and execution blueprint for a Liferay demo. It serves two equally vital purposes:
1.  **For Human Presenters:** It provides an unambiguous, easy-to-follow click-path with talking points and literal copy-paste values so the presenter can deliver a flawless live presentation.
2.  **For Automated Validation (`browser-use`):** Each scene becomes a scene test file that the headless test runner executes in Phase 3. The drafter takes each step's persona, its inputs, the **bold** UI labels of the click path and the **bold**, *italic* or "quoted" texts of the expected outcome, so write the labels and texts exactly as the UI shows them.

This guide outlines the rules and conventions for authoring `DEMO_PLAN.md` based on `templates/DEMO_PLAN.template.md`.

---

## 1. Document Lifecycle: Draft to Locked

*   **Phase 1A (Active Collaborative Draft):** During initial interviews and storyboarding turns with the User, `DEMO_PLAN.md` is an editable draft (`Status: Draft / In Review`). The AI and the User collaboratively iterate, adjust, reorder, and refine steps.
*   **Transition to Locked:** The storyboard is ONLY marked `Status: Locked & Frozen` when the User explicitly reviews and approves the final draft.
*   **Implementation Gating:** No implementation planning (`IMPLEMENTATION_PLAN.md`) or technical specifications may begin until the storyboard is approved and locked. Once locked, the storyboard remains frozen throughout Phase 2 and Phase 3.

---

## 2. Granular Step-by-Step Breakdown (One Action Per Row)

Every single interactive action taken by the presenter MUST have its own individual row in the storyboard table:
*   **Never Combine Actions:** You are strictly forbidden from grouping multiple sequential actions into a single row (such as combining signing in, navigating to a page, and filling out a form).
*   **Discrete Steps Sequence:** Break down every flow into discrete, individual actions:
    *   Step A: Sign in as Persona
    *   Step B: Click navigation menu link to navigate to target page
    *   Step C: Enter form fields
    *   Step D: Click submit button
    *   Step E: Sign out via site navigation
*   **Granularity Benefit:** Every single click has a distinct expected outcome and a corresponding visual receipt checkpoint image for automated verification.

---

## 3. Literal Copy-Paste Values (Inputs Column)

Whenever a step requires user input, the storyboard MUST give the exact literal value in the step's **Inputs** column. One input per line, separated by `<br>`, each in backticks:
*   `` `Label = value` ``: a field and the exact text to type, e.g. `` `Asset ID = PUMP-704B` ``, `` `Description = Hydraulic pressure loss detected during shift inspection.` ``. The presenter page shows a copy button for it.
*   `` `select: option` ``: a choice in a dropdown, radio group or checkbox, e.g. `` `select: Urgency: High` ``. Shown without a copy button.
*   `` `file: <absolute path>` ``: a file to upload, e.g. `` `file: C:\demo\assets\invoice.pdf` ``. The presenter pastes the path into the file dialog.
*   `None` when the step has no input.
*   **Login Credentials:** always state the exact persona email and password, e.g. `` `Email = alex.morgan@prospectdomain.com`<br>`Password = Acme-Demo-2026` ``. The page built for sharing replaces passwords with "ask the presenter".
*   Write a literal `|` inside a value as `\|`, so it does not end the table cell.
*   **No Vague Placeholders:** Never write generic instructions like "enter customer details", "fill in mock data", or "type notes".
*   **Live Usability:** The human presenter can copy and paste values directly from the storyboard markdown during the live presentation without hesitating or making typos.
*   **No Run-Time Generated Values:** Never name a value that Liferay or a service generates when an entry is created: case and ticket numbers, order numbers, auto-increment or entry ids, generated ERCs, counts that grow as the demo is rehearsed. They change every time the seed data is deployed again, the snapshot is restored or a test run creates entries, and the storyboard breaks. Refer to an entry by a value the seed data sets: its title or name, or an ERC the spec fixes. Write "open the claim *Water damage, Elm Street 12*", not "open claim CLM-00042"; write "the new claim appears at the top of the list", not "the list shows 13 claims". This doesn't conflict with the literal values above: what the presenter types stays literal, because the presenter enters it. Dates relative to the demo day are handled by the demo-day command (see section 7).

---

## 4. Interactive In-UI Navigation Rules

*   **Universal Prohibition on Direct URL Typing:** It should never be necessary to manually change or type URLs in the browser address bar during a demo. The sole exception is when switching between completely independent, unrelated sites.
*   **100% In-UI Exploration:** All page transitions, catalog navigation, form visits, and back-office views must be reachable by clicking visible elements (header menus, buttons, links, breadcrumbs, search, or the Liferay Product Menu).
*   **No Auth URLs:** Never navigate to `/c/portal/login`, `/c/portal/logout`, `/c/login`, or `/c/logout`. Describe the specific UI button or control clicked on the site to sign in or sign out.
*   **Environment-Adaptive Controls:** While the specific authentication controls depend on the demo environment (such as a header button, dropdown modal, standard login form, or SSO/OIDC button), the authored storyboard MUST state the exact UI controls clicked for the target demo.

---

## 5. Personas, Accounts & Organizations Section

Before the steps table, `DEMO_PLAN.md` must define all participating actors in a clear table:
*   **Persona / Role:** Clear role title (e.g., Customer Buyer, Service Reviewer, Department Approver).
*   **Full Name:** Fictional, culturally appropriate persona names (never real living people or meeting attendees).
*   **Email Address:** Internal staff must use the prospect's real corporate domain (e.g., `user@prospectdomain.com`, never `@liferay.com`). Customer users use the fictitious company domain.
*   **Organization / Account:** Division name for internal staff, or realistic fictitious company name for B2B customers.
*   **Scoped Roles:** Scoped roles providing least required permissions for internal users to maintain a clean, uncluttered Liferay back-office UI.

---

## 6. Scenes and Table Columns

Section 3 is split into scenes: each starts with a heading `### Scene N: <title> (~N min)` followed by its own steps table. Step numbers run on across scenes (Scene 2 starts where Scene 1 ended).

| Column | Description | Requirement |
| :--- | :--- | :--- |
| **Step** | Sequential number (`Step 1`, `Step 2`, ...) | Exactly one action per row |
| **Active Persona** | The active user identity: `Guest`, or the persona's role or full name from section 2 | Explicit persona indicated on every row |
| **Presenter Click-path / Action** | Exact physical action taken (clicks, menu selections); UI labels in `**bold**` | Concrete, in-UI click path |
| **Inputs** | Every value typed, chosen or uploaded in this step (see section 3) | `Label = value`, `select: option`, `file: <path>` or `None` |
| **Bulleted Talking Points (No Scripts)** | High-signal bulleted points explaining the business value and Liferay features | Bulleted points only; no verbatim scripts |
| **Expected Visual Outcome** | Specific visual state that should appear on screen | Clear, verifiable outcome description |
| **Visual Receipt Checkpoint** | Standardized filename (`step_01_description.png`) | Unique timestamped receipt filename |

---

## 7. Before the Demo and Presenter Notes

*   **Section 4, Before the Demo:** a numbered list of what the presenter does before starting: warm-up visits, the start URL, signed out. When steps show object entries relative to the demo day ("decided today", "due tomorrow"), the first item is the demo-day command in backticks, with the plugin's absolute path: `python <plugin path>/skills/liferay-objects/scripts/demo_day.py`. The page gives it a copy button. The entries and their relative dates go into the Object specs as **Demo-Day Dates**.
*   **Section 5, Presenter Notes After Testing:** filled in after Phase 3, while the steps themselves stay locked: one row per step that needs a note, such as a wait time ("Takes 10–30 s: keep talking") or a deviation from the storyboard that the User accepted ("Opens in a new tab"). The page shows each note on its step.

---

## 8. The Presenter Page

`scripts/build_storyboard_page.py` turns `DEMO_PLAN.md` into `liferay/specs/DEMO_STORYBOARD.html`: one card per step with copy buttons for every input, the personas with their logins, the current step remembered, in the demo's brand colour. It also writes `DEMO_STORYBOARD.share.html`, the same page without passwords, for sharing. The script reports every place where `DEMO_PLAN.md` departs from this guide's structure; fix the storyboard, never the page.
