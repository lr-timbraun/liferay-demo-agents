# Presenter Storyboard: [Scenario / Prospect Name]

This document is the click-by-click presenter storyboard. During Phase 1 planning it is a working draft. Once the User reviews and approves it, it is locked for Phase 2 construction and Phase 3 verification. `scripts/build_storyboard_page.py` turns it into the presenter page `liferay/specs/DEMO_STORYBOARD.html`, so keep the structure below exactly.

---

## 1. Demo Narrative Overview
*   **Target Prospect:** [Customer Name]
*   **Industry Context:** [e.g. B2B Manufacturing, Healthcare, FinTech]
*   **Estimated Duration:** [e.g. ~60 minutes]
*   **Visual Persona / Theme:** [e.g. Clean Professional, Modern Tech, Warm Corporate]
*   **Narrative Focus:** [e.g. Self-service procurement, automated case resolution]

---

## 2. Personas, User Accounts & Organizations

| Persona / Role | Full Name | Email Address | Organization / Account | Entity Type | Scoped Role(s) (Least Privilege) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| [e.g. Customer Buyer] | [Fictional Name] | [name]@[fictitious-company.com] | [Fictitious Customer Company] | Fictitious B2B Customer | [Scoped Role(s)] |
| [e.g. Internal Specialist] | [Fictional Name] | [name]@[prospect-domain.com] | [Prospect Department] | Internal / Prospect | [Scoped Role(s)] |

---

## 3. Presenter Storyboard Steps

### Scene 1: [Scene title, e.g. Public discovery] (~[2] min)

| Step | Active Persona | Presenter Click-path / Action | Inputs | Bulleted Talking Points (No Scripts) | Expected Visual Outcome | Visual Receipt Checkpoint |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Step 1** | [Guest] | [Exact in-UI click path, e.g. Click the tile **Moving**.] | [`URL = https://acme.demo` or `None`] | * [Key talking point]<br>* [Liferay platform capability] | [Specific visual state rendered on screen] | `step_01_description.png` |
| **Step 2** | [Customer Buyer] | [Enter the sign-in details.] | `Email = [name]@[fictitious-company.com]`<br>`Password = [demo password]`<br>`select: Remember me` | * [Talking point] | [Visual state] | `step_02_description.png` |

### Scene 2: [Scene title] (~[5] min)

| Step | Active Persona | Presenter Click-path / Action | Inputs | Bulleted Talking Points (No Scripts) | Expected Visual Outcome | Visual Receipt Checkpoint |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Step 3** | [Persona] | [Action] | `file: [absolute path of the file to upload]` | * [Talking point] | [Visual state] | `step_03_description.png` |

---

## 4. Before the Demo
1. [Each preparation step the presenter does before starting, e.g. Warm up: open the home page once.]
2. [A command to run goes in backticks: the presenter page gives it a copy button. For entries relative to the demo day: the demo-day command, see the authoring guide.]
3. Browser on the start URL, signed out.

---

## 5. Presenter Notes After Testing

| Step | Note |
| :--- | :--- |
| [Step number, e.g. 13] | [Timing or accepted deviation found in Phase 3, e.g. Takes 10–30 s: keep talking.] |

---
*Status: Draft / In Review (Collaborative Phase 1). Shifts to 'Locked & Frozen' upon User approval prior to Phase 2.*
