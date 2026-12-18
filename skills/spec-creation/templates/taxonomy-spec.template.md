---
id: SPEC-TAXONOMY-[SLUG]
title: [Vocabulary Name] Vocabulary
type: taxonomy
status: Planned
last_updated: YYYY-MM-DDTHH:MM:SSZ
---

# Specification: [Vocabulary Name] Vocabulary

## Build Target
*   **Output:** `liferay/taxonomy/[vocabulary-slug]/`
*   **Depends on:** [the Space ERCs it is limited to, and the structure ERCs it is limited to]

## 1. Vocabulary
*   **Spaces:** [SPACE_ERC, SPACE_ERC | All Spaces]
*   **Name:** [en-US: Industry; de-DE: Branche]
*   **ERC:** [VOCABULARY_ERC]
*   **Description:** [en-US: ...; de-DE: ...]
*   **Visibility:** [public | internal]
*   **Facet Reference:** [L_CMS&&VOCABULARY_ERC]

## 2. Usage
*   **Multiple Categories:** [yes | no]

| Content Structure ERC | Required |
| :--- | :--- |
| [STRUCTURE_ERC, or All content types] | [no] |

## 3. Categories
| Category ERC | Parent Category ERC | Name (per language) | Description (per language) |
| :--- | :--- | :--- | :--- |
| [CATEGORY_ERC] | [-] | [en-US: ...; de-DE: ...] | [-] |
| [CHILD_CATEGORY_ERC] | [CATEGORY_ERC] | [en-US: ...; de-DE: ...] | [-] |

## 4. Tags
| Tag Name |
| :--- |
| [lowercase name] |

## Demo Requirements
*   [Concrete, verifiable outcome the demo depends on, e.g. "the Category Facet on `/web/acme/news` lists Automotive, Energy and Logistics", or `None`]

---

## Additional Instructions

## History
| Revision | Date | Author | Description of Changes |
| :--- | :--- | :--- | :--- |
| **v1.0** | YYYY-MM-DDTHH:MM:SSZ | Orchestrator | Initial specification draft |
