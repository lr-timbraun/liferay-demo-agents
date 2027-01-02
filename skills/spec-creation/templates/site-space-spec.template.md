---
id: SPEC-SITE-[SLUG]
title: [Site Name] Site and Spaces
type: site-space
status: Planned
last_updated: YYYY-MM-DDTHH:MM:SSZ
---

# Specification: [Site Name] Site and Spaces

## Build Target
*   **Output:** `liferay/sites/[site-slug]/`
*   **Depends on:** [Spaces connected but not created here (ERC); in every site spec but the main one also the main site spec; or `None`]

## 1. Site Identity
*   **Site Name:** [en-US: Acme Industries; de-DE: ...]
*   **Site ERC:** [ACME_SITE]
*   **Friendly URL:** [/acme] (pages open at `/web/[acme]/[page]`)
*   **Description:** [en-US: ...; de-DE: ...]
*   **Membership Type:** [private | restricted | open]
*   **Virtual Host:** [None | a second domain such as acme-partners.demo, never the instance's own hostname]

## 2. Languages
*   **Default Language:** [en-US]
*   **Available Languages:** [en-US, de-DE]

## 3. Spaces
### [SPACE_ERC]: [Space Name]
*   **Space Name:** [en-US: Acme Newsroom; de-DE: ...]
*   **Space ERC:** [SPACE_ERC]
*   **Type:** Space
*   **Friendly URL:** [/acme-newsroom] (items open at `/web/[site]/[structure URL separator]/[acme-newsroom]/[item URL title]`)
*   **Description:** [en-US: ...; de-DE: ...]
*   **Languages:** [default en-US; available en-US, de-DE]
*   **Created Here:** [yes | connect only]
*   **Public:** [yes: guests see all its content, including content created during the demo | no | - for a connect only Space]
*   **Signed-in Users:** [all: every signed-in user sees its content | roles only: only Space members and roles with the Space's scope | - for a connect only Space]

| Connected Site ERC | Searchable |
| :--- | :--- |
| [ACME_SITE] | [yes] |

[Content review for the Space: not here. Plan it in a workflow spec whose Applies To lists the Space's structures with this Space ERC.]

## 4. Design Libraries
### [DESIGN_LIBRARY_ERC]: [Design Library Name]
*   **Design Library Name:** [en-US: Acme Design; de-DE: ...]
*   **Design Library ERC:** [DESIGN_LIBRARY_ERC]
*   **Created Here:** [yes | connect only]
*   **Connected Sites:** [ACME_SITE]

## 5. Instance Settings
[Main site spec only; `None` in every other site spec.]
*   **Default Language:** [de-DE]
*   **Languages:** [de-DE, nl-NL, pl-PL]
*   **Instance Name:** [Acme Group]
*   **Home URL:** [/web/acme/home]
*   **Landing Page:** [/web/acme/dashboard]
*   **Logout Page:** [/web/acme/home]

## Demo Requirements
*   [Concrete, verifiable outcome the demo depends on, e.g. "`/web/acme/home` opens for a visitor who is not signed in", or `None`]

---

## Additional Instructions

## History

### v1.0 (YYYY-MM-DD, Orchestrator)
Initial specification.
