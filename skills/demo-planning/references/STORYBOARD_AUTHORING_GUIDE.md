# Guide: Presenter Storyboard Authoring

## Overview
The Presenter Storyboard (`DEMO_PLAN.md`) is the definitive, click-by-click script and execution blueprint for a Liferay demo. It serves two equally vital purposes:
1.  **For Human Presenters:** It provides an unambiguous, easy-to-follow click-path with talking points and literal copy-paste values so the presenter can deliver a flawless live presentation.
2.  **For Automated Validation (`browser-use`):** It defines the exact interactive steps and expected visual outcomes that the headless test runner executes and verifies to capture visual receipts.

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

## 3. Literal Copy-Paste Values

Whenever a step requires user input, the storyboard MUST provide the exact literal text in backticks:
*   **Field-Value Precision:** Clearly list each field name and its exact string value:
    *   `Field 'Asset ID': PUMP-704B`
    *   `Field 'Urgency': High`
    *   `Field 'Description': Hydraulic pressure loss detected during shift inspection.`
*   **Login Credentials:** Always state the exact persona email and password:
    *   `Email: alex.morgan@prospectdomain.com`
    *   `Password: test`
*   **No Vague Placeholders:** Never write generic instructions like "enter customer details", "fill in mock data", or "type notes".
*   **Live Usability:** The human presenter can copy and paste values directly from the storyboard markdown during the live presentation without hesitating or making typos.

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

## 6. Table Columns Definition

| Column | Description | Requirement |
| :--- | :--- | :--- |
| **Step** | Sequential number (`Step 1`, `Step 2`, ...) | Exactly one action per row |
| **Active Persona** | The active user identity (`Guest`, `Customer Buyer`, `Internal Reviewer`) | Explicit persona indicated on every row |
| **Presenter Click-path / Action** | Exact physical action taken (clicks, menu selections, literal text inputs in backticks) | Concrete, in-UI click path; literal copy-paste strings |
| **Bulleted Talking Points (No Scripts)** | High-signal bulleted points explaining the business value and Liferay features | Bulleted points only; no verbatim scripts |
| **Expected Visual Outcome** | Specific visual state that should appear on screen | Clear, verifiable outcome description |
| **Visual Receipt Checkpoint** | Standardized filename (`step_01_description.png`) | Unique timestamped receipt filename |
