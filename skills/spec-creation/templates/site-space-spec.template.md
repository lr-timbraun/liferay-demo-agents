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
*   **Depends on:** [Spaces connected but not created here (ERC), users or user groups added to a Space (email or ERC), or `None`]

## 1. Site Identity
*   **Site Name:** [en-US: Acme Industries; de-DE: ...]
*   **Site ERC:** [ACME_SITE]
*   **Friendly URL:** [/acme] (pages open at `/web/[acme]/[page]`)
*   **Description:** [en-US: ...; de-DE: ...]
*   **Membership Type:** [private | restricted | open]

## 2. Languages
*   **Default Language:** [en-US]
*   **Available Languages:** [en-US, de-DE]

## 3. Site Settings
*   **Guest Access:** [yes | no]
*   **Other Settings:** [setting: value, or `None`]

## 4. Spaces
### [SPACE_ERC]: [Space Name]
*   **Space Name:** [en-US: Acme Newsroom; de-DE: ...]
*   **Space ERC:** [SPACE_ERC]
*   **Type:** Space
*   **Friendly URL:** [/acme-newsroom] (items open at `/web/[site]/[structure URL separator]/[acme-newsroom]/[item URL title]`)
*   **Description:** [en-US: ...; de-DE: ...]
*   **Languages:** [default en-US; available en-US, de-DE]
*   **Created Here:** [yes | connect only]

| Connected Site ERC | Searchable |
| :--- | :--- |
| [ACME_SITE] | [yes] |

## 5. Space Members
| Space ERC | User Email / User Group ERC | Space Role |
| :--- | :--- | :--- |
| [SPACE_ERC] | [user@domain] | [Space Member] |

## Demo Requirements
*   [Concrete, verifiable outcome the demo depends on, e.g. "`/web/acme/home` opens for a visitor who is not signed in", or `None`]

---

## Additional Instructions

## History
| Revision | Date | Author | Description of Changes |
| :--- | :--- | :--- | :--- |
| **v1.0** | YYYY-MM-DDTHH:MM:SSZ | Orchestrator | Initial specification draft |
