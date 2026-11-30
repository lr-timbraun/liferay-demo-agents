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
*   **Name:** [en-US: Name; de-DE: ...]
*   **ERC:** [DATA_SET_ERC]
*   **Description:** [One sentence]

## 2. REST Source
*   **Source Type:** [object | CMS content | headless endpoint]
*   **Source:** [OBJECT_ERC | STRUCTURE_ERC in SPACE_ERC | headless API name]
*   **REST Application:** [/c/pluralname | /headless-admin-user]
*   **REST Endpoint:** [/ | /scopes/SPACE_ERC | /v1.0/accounts]
*   **REST Schema:** [SchemaName]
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
| # | Type | Field Name | Label (per language) | Values / Range | Multiple | Include / Exclude | Preselected |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | [selection] | [fieldName] | [Label] | [picklist PICKLIST_ERC] | [yes] | [include] | [key, key or -] |
| 2 | [date range] | [fieldName] | [Label] | [from YYYY-MM-DD to YYYY-MM-DD or -] | - | - | - |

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
| # | Label (per language) | Icon | Type | URL | Permission Key | Messages |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | [View] | [view] | [link] | [/web/site/separator/{friendlyUrlPath}] | [get] | [-] |
| 2 | [Delete] | [trash] | [async, DELETE] | [/o/c/pluralname/{id}] | [delete] | [confirmation (warning): ...; success: ...; error: ...] |

### Creation Actions
| Label (per language) | Icon | Type | URL | Permission Key |
| :--- | :--- | :--- | :--- | :--- |
| [Add Ticket] | [plus] | [link] | [/web/site/new-ticket] | [create] |

## 8. Audience
*   **Shown To:** [Users or roles; page ERC where it is placed]
*   **Visible Items:** [Expected items per user, e.g. "anna.berger@acme.com sees her 3 open tickets"]

## Demo Requirements
*   [Concrete, verifiable outcome the demo depends on, e.g. "filtering Status = Overdue leaves exactly 2 rows", or `None`]

---

## Additional Instructions

## History
| Revision | Date | Author | Description of Changes |
| :--- | :--- | :--- | :--- |
| **v1.0** | YYYY-MM-DDTHH:MM:SSZ | Orchestrator | Initial specification draft |
