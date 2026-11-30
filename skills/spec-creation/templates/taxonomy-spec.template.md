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
*   **Depends on:** [Site or Space ERCs the vocabulary or tags live in or are limited to, or `None`]

## 1. Vocabulary
*   **Name:** [en-US: Industry; de-DE: Branche]
*   **ERC:** [VOCABULARY_ERC]
*   **Description:** [en-US: ...; de-DE: ...]
*   **Location:** [Global | SITE_ERC]
*   **Spaces:** [All Spaces | SPACE_ERC, SPACE_ERC]
*   **Visibility:** [public | internal]
*   **Facet Reference:** [L_GLOBAL&&VOCABULARY_ERC]

## 2. Usage
*   **Multiple Categories:** [yes | no]

| Content Type ERC | Kind | Required |
| :--- | :--- | :--- |
| [STRUCTURE_OR_OBJECT_ERC, or All content types] | [CMS structure | object | file] | [no] |

## 3. Categories
| Category ERC | Parent Category ERC | Name (per language) | Description (per language) |
| :--- | :--- | :--- | :--- |
| [CATEGORY_ERC] | [-] | [en-US: ...; de-DE: ...] | [-] |
| [CHILD_CATEGORY_ERC] | [CATEGORY_ERC] | [en-US: ...; de-DE: ...] | [-] |

## 4. Tags
*   **Location:** [SPACE_ERC | SITE_ERC, or `None`]

| Tag ERC | Name |
| :--- | :--- |
| [TAG_ERC] | [lowercase name] |

## Demo Requirements
*   [Concrete, verifiable outcome the demo depends on, e.g. "the Category Facet on `/web/acme/news` lists Automotive, Energy and Logistics", or `None`]

---

## Additional Instructions

## History
| Revision | Date | Author | Description of Changes |
| :--- | :--- | :--- | :--- |
| **v1.0** | YYYY-MM-DDTHH:MM:SSZ | Orchestrator | Initial specification draft |
