# Presenter Storyboard: Acme Industries Claims

---

## 1. Demo Narrative Overview
*   **Target Prospect:** Acme Industries
*   **Industry Context:** Manufacturing
*   **Estimated Duration:** ~10 minutes
*   **Visual Persona / Theme:** Clean Professional
*   **Narrative Focus:** Warranty claims self-service

---

## 2. Personas, User Accounts & Organizations

| Persona / Role | Full Name | Email Address | Organization / Account | Entity Type | Scoped Role(s) (Least Privilege) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Customer Buyer | Anna Berger | anna.berger@acme-industries.com | Acme Industries | Fictitious B2B Customer | Claims Submitter |
| Claims Reviewer | Max Keller | max.keller@prospect.com | Claims Department | Internal / Prospect | Claims Reviewer |

---

## 3. Presenter Storyboard Steps

### Scene 1: Public discovery (~2 min)

| Step | Active Persona | Presenter Click-path / Action | Inputs | Bulleted Talking Points (No Scripts) | Expected Visual Outcome | Visual Receipt Checkpoint |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Step 1** | Guest | Open the start page. | `URL = https://acme.demo/web/acme` | * Branded portal | The home page shows the heading **Welcome to Acme Service**. | `step_01_home.png` |
| **Step 2** | Customer Buyer | Click **Sign In** in the header and enter the sign-in details, then click **Sign In**. | `Email Address = anna.berger@acme-industries.com`<br>`Password = Acme-Demo-2026` | * One login | Anna's avatar shows in the header. | `step_02_signed_in.png` |

### Scene 2: Submit a claim (~5 min)

| Step | Active Persona | Presenter Click-path / Action | Inputs | Bulleted Talking Points (No Scripts) | Expected Visual Outcome | Visual Receipt Checkpoint |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Step 3** | Anna Berger | Click **Claims** in the main navigation, then **New Claim**. | None | * Guided form | The form **New Claim** opens. | `step_03_new_claim.png` |
| **Step 4** | Anna Berger | Fill in the form and click **Submit**. | `Asset ID = PUMP-704B`<br>`select: Urgency: High`<br>`file: C:\demo\assets\invoice.pdf` | * Validation | The message **Claim submitted** shows. | `step_04_submitted.png` |
| **Step 5** | Max Keller | Open **My Workflow Tasks** from the user menu and click **Approve**. | None | * Workflow | The claim *Water damage, Elm Street 12* shows as **Approved**. | `step_05_approved.png` |

---

## 4. Before the Demo
1. Warm up: open the home page once.
2. Browser on the start URL, signed out.

---

## 5. Presenter Notes After Testing

| Step | Note |
| :--- | :--- |
| 4 | Takes 10–30 s: keep talking. |

---
*Status: Locked & Frozen*
