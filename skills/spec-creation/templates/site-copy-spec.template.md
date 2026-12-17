---
id: SPEC-SITE-COPY-[SLUG]
title: [Title]
type: site-copy
status: Planned
last_updated: YYYY-MM-DDTHH:MM:SSZ
---

# Specification: [Scenario Name]

## Build Target
*   **Output:** `liferay/specs/site-copy/[scenario-name]/`
*   **Depends on:** [Deployed items this one uses, by identifier (ERC, key, URL), or `None`]

## 1. Environment & Target Inputs
*   **Source Site URL to Clone:** [URL]
*   **Target Portal Site Name:** [Site Name]
*   **Target Portal Site ERC:** [Site ERC]
*   **Target Asset Space Name (Spaces):** [Space Name]
*   **Target Asset Space ERC (Spaces):** [Space ERC]

## 2. Existing Global Asset Auditing
| Type | Name | Workspace Path | System Location (Container -> Path/Set) | System ERC |
| :--- | :--- | :--- | :--- | :--- |
| `stylebook` | Acme Stylebook | `liferay/stylebooks/my-stylebook/` | `Design Library -> Stylebooks` | `yarefil-stylebook-erc` |
| `global-css` | Theme Overrides | `liferay/client-extensions/my-css/` | `Client Extensions -> globalCSS` | `yarefil-css-erc` |
| `master-page` | Acme Master | `liferay/specs/pages/acme-master.layout.json` | `Acme Design Library -> Master Pages` | `acme-master` |
| `fragment` | Product Card | `liferay/fragments/my-set/my-card/` | `Design Library -> Fragment Sets -> My Set` | `fragment-my-card-erc` |
| `content-structure`| News Article | `liferay/content/ACME_NEWS_ARTICLE/content.json` | `My Space -> News Article` | `ACME_NEWS_ARTICLE` |
| `content-item` | Press Release | `liferay/content/ACME_NEWS_ARTICLE/content.json` | `My Space -> News Article` | `ACME_NEWS_PRESS_RELEASE` |
| `file-media` | Hero Background | `liferay/content/ACME_BANNER_IMAGE/content.json` | `My Space -> Banner Image` | `ACME_BANNER_HERO_BACKGROUND` |

## 3. Copy Scope
| Source URL | Target Page ERC | Page Name (per language) | Target Friendly URL |
| :--- | :--- | :--- | :--- |
| [https://www.example.com/services] | [acme-services] | [en-US: Services] | [/services] |

*   **Languages:** [languages to build; language of the source texts]
*   **Exclusions:** [source areas to leave out, or `None`]

## 4. Naming
*   **Design Library ERC:** [ACME_DESIGN]
*   **Fragment Set:** [set-key] ([Display Name])
*   **Master Page ERC:** [acme-master]
*   **Style Book Key:** [acme-style]
*   **ERC Prefix:** [ACME_]
*   **Spec ID Prefix:** [SPEC-ACME-]

## Demo Requirements
*   [Concrete, verifiable outcome the demo depends on, e.g. "at least 3 entries with status Overdue", or `None`]

## Additional Instructions

## History
| Revision | Date | Author | Description of Changes |
| :--- | :--- | :--- | :--- |
| **v1.0** | YYYY-MM-DDTHH:MM:SSZ | Orchestrator | Initial specification draft |
