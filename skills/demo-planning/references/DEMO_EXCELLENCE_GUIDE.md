# Guide: Demo Excellence (What Makes a Demo Stand Out)

## Overview
A world-class Liferay demonstration is not a generic feature checklist or a superficial mockup. It is an immersive, high-fidelity narrative that proves to executive stakeholders and technical evaluators alike that Liferay is the ideal platform to power their real-world enterprise operations.

This guide outlines the foundational principles, design heuristics, and presentation standards that transform a standard demo into an exceptional, boardroom-ready experience.

---

## 1. Enterprise Realism: The Lived-In Ecosystem

Prospects immediately discount demos that look like freshly initialized "toy projects". A standout demo must feel established, active, and fully lived-in.

### Entity & Persona Credibility
*   **Prospect Internal Users:** All employee personas MUST use realistic email addresses matching the prospect's actual corporate domain (e.g., `alex.morgan@prospectdomain.com`). Never use `@liferay.com` or placeholder domains like `@test.com`.
*   **Fictitious B2B Customer Organizations:** For client accounts, distributors, or partner companies, always invent credible, fictitious business names that fit the industry (e.g., "Apex Industrial Systems", "Vanguard Logistics"). Never use real third-party brands or existing competitors.
*   **Fictitious Persona Names:** Never use names of real, living people. In particular, never use the names of actual client stakeholders, demo attendees, or colleagues in the room. Use believable, culturally authentic fictional names.
*   **Domain Jargon & Taxonomy:** Reflect the prospect's actual operating language, product taxonomy, and organizational hierarchy. Use terms gathered from their website and materials rather than generic portal terminology.

### Content Density Minimums (Where Applicable)
Every view the presenter visits must show established historical activity relevant to the use case:
*   **Accounts & Users:** Plan 3 to 5 distinct customer accounts with multiple representative users per account, plus internal staff across relevant departments.
*   **Commerce & Catalogs (when applicable):** Catalogs must contain at least 20 products distributed across logical categories, complete with variant SKUs, specifications, and tiered pricing. Pre-populate historical orders so account order histories and dashboards are populated.
*   **CMS & Digital Assets (when applicable):** Populate at least 20 rich articles, news items, or knowledge base entries with realistic imagery, publication dates, and tags. Other content types should have appropriate amounts for their specific use case.
*   **Custom Objects (when applicable, NEVER Empty):** Custom Objects must never be created empty with zero records. Pre-populate 10 to 20 historical baseline entries with varied, realistic contents appropriate to the object's schema (for example, varying statuses like 'Resolved', 'In Progress', 'Pending Triage' where a status field exists, or varying categories, dates, and attributes) so queues and tables look like an active operational system.

---

## 2. Presentation Ergonomics & Flow

A seamless demo presentation eliminates friction, awkward pauses, and cognitive overhead for both the presenter and the audience.

### Unauthenticated Starting State
*   Demos must ALWAYS begin in an unauthenticated guest state.
*   Showcase public-facing marketing, open service catalogs, search, and brand consistency as fitting for the demo in an anonymous state before introducing authenticated capabilities.

### Universal In-UI Navigation (No Manual URL Edits)
*   Manual URL editing in the browser address bar is strictly forbidden during a demo. The sole exception is navigating between completely independent, unrelated sites.
*   All page transitions, dashboard visits, and back-office views must be reachable 100% via interactive clicks on visible elements (header menus, CTA buttons, breadcrumbs, search results, cards, or the Liferay Product Menu).
*   If a page or view is included in the demo, it MUST be integrated into the navigation structure.

---

## 3. The Multi-User End-to-End Narrative Arc

Deals are won by showing how Liferay connects disparate departments, systems, and external customers into a cohesive business process.

### The B2B Narrative Journey
Structure the storyboard around a complete narrative arc:
1.  **Public Discovery (Guest):** The prospect or customer explores the public portal, finding tailored information and products effortlessly.
2.  **Authenticated Engagement (Customer Persona):** The user signs in via site navigation, experiences personalized catalog/pricing, and submits a service request, order, or application.
3.  **Internal Triage & Back-Office View (Specialist Persona):** The presenter signs out and logs in as an internal employee. The audience sees how employees work inside Liferay, triaging custom object entries and managing assets.
4.  **Governance & Enterprise Workflow (Manager Persona):** The manager reviews the item within Kaleo Workflow, inspects the audit trail, and issues an approval or conditional assignment.
5.  **Closed-Loop Transparency (Customer Persona):** The customer returns to their dashboard to see the real-time status update, approved resolution, and generated documentation.

### Scope & Pacing
*   Unless the user explicitly specifies otherwise, assume a baseline of at least 60 minutes of presentation time.
*   Spread the storyline across multiple structured pages and portals rather than cramming unrelated components onto one or two screens.

---

## 4. Back-Office Elegance: Principle of Least Privilege

When demonstrating Liferay's internal administrative and operational capabilities, the interface must look intuitive, clean, and purpose-built for that specific employee.

*   **Avoid Superadmin Clutter:** Never use omniadmin or superadmin accounts for demo personas. An interface crowded with dozens of server administration settings, OSGi configurations, and developer tools overwhelms business stakeholders.
*   **Scoped Roles & Tailored Menus:** Configure role-scoped permissions so that internal specialists and managers only see the tools relevant to their job (such as their department's Object queue, Web Content Space, or assigned workflow tasks).
*   **Visual Simplicity:** A clean Liferay Product Menu and dockbar reinforce that Liferay is modern, user-friendly, and easy for non-technical business users to adopt.

---

## 5. Common Demo Anti-Patterns to Avoid

| Anti-Pattern | Why It Fails | What To Do Instead |
| :--- | :--- | :--- |
| **The "Empty Table" Syndrome** | Opening a list or queue with 0 records breaks suspension of disbelief. | Pre-seed 10-20 historical records with varied statuses and dates. |
| **The "Omniadmin Trap"** | Showing business users an admin panel with dozens of technical menus makes Liferay look complex. | Use scoped roles to show only the least required permissions for a clean UI. |
| **Address Bar Hacking** | Typing URLs directly makes the site feel unfinished or unnavigable. | Ensure all pages and queues are accessible via in-UI navigation clicks. |
| **Generic Dummy Data** | Using "Lorem Ipsum", "Test Account", or `@liferay.com` feels disconnected from the client. | Use authentic prospect industry jargon, real email domains, and credible fictitious businesses. |
| **The "Single Page Cram"** | Forcing all features onto 1-2 pages makes the layout dense, unrealistic, and chaotic. | Build a natural multi-page journey across an ecosystem of dedicated pages. |
