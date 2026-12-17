---
id: SPEC-DATASET-[SLUG]
title: [Title]
type: data-set
status: Planned
last_updated: YYYY-MM-DDTHH:MM:SSZ
---

# Specification: [Data Set Name]

## Build Target
*   **Output:** `liferay/data-sets/[slug]/`
*   **Depends on:** [Object ERC / content structure ERC and Space ERC / headless endpoint; display page template ERCs; client extension ids; or `None`]

## 1. Data Set Identity
*   **Name:** [Name]
*   **ERC:** [DATA_SET_ERC]
*   **Description:** [One sentence]

## 2. REST Source
*   **Source:** [object OBJECT_ERC (site SITE_ERC if site-scoped) | structure STRUCTURE_ERC in SPACE_ERC (approved items; add `drafts` for an editors-only data set) | headless: /headless-admin-user, /v1.0/accounts, Account]
*   **Fixed Query Parameters:** [filter=... | None]

## 3. Visualization Modes
| Mode | Offered | Default | title | description | image | symbol |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| table | [yes] | [yes] | (columns in section 4) | | | |
| list | [no] | [no] | [fieldName] | [fieldName] | [fieldName or -] | [fieldName or -] |
| cards | [no] | [no] | [fieldName] | [fieldName] | [fieldName or -] | [fieldName or -] |

## 4. Table Columns
| # | Field Name | Label (per language) | Renderer | Sortable |
| :--- | :--- | :--- | :--- | :--- |
| 1 | [fieldName] | [Label] | [default] | [yes] |

## 5. Filters
| # | Type | Field Name | Label (per language) | Values | Multiple |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | [selection] | [fieldName] | [Label] | [picklist PICKLIST_ERC / object OBJECT_ERC, label field] | [yes] |
| 2 | [date / date-time] | [fieldName] | [Label] | - | - |

## 6. Sorting, Search and Paging
### Sort Options
| Field Name | Label (per language) | Direction | Default |
| :--- | :--- | :--- | :--- |
| [fieldName] | [Label] | [asc] | [yes] |

*   **Search:** [shown: yes | no; search as you type: yes | no]
*   **Page Size:** [20] of [10, 20, 50]
*   **Empty State:** [management bar visible: yes | no]

## 7. Actions
### Item Actions
| # | Label (per language) | Icon | Type | URL | Permission Key | Confirmation |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | [View] | [view] | [link | modal | sidePanel] | [/web/site/separator/{friendlyUrlPath}; CMS: /web/site/separator/space-url/{friendlyUrlPath}] | [get, update, delete or -] | [-] |

### Creation Actions
| Label (per language) | Icon | Type | URL | Permission Key |
| :--- | :--- | :--- | :--- | :--- |
| [Add Ticket] | [plus] | [link] | [/web/site/new-ticket] | [create] |

## 8. Audience
*   **Shown To:** [Users or roles; page ERC where it is placed]
*   **Visible Items:** [Expected items per user, e.g. "anna.berger@acme.com sees her 3 open tickets"]
*   **Check As:** [email: sees | guest: does not see]

## Demo Requirements
*   [Concrete, verifiable outcome the demo depends on, e.g. "filtering Status = Overdue leaves exactly 2 rows", or `None`]

---

## Additional Instructions

## History
| Revision | Date | Author | Description of Changes |
| :--- | :--- | :--- | :--- |
| **v1.0** | YYYY-MM-DDTHH:MM:SSZ | Orchestrator | Initial specification draft |
