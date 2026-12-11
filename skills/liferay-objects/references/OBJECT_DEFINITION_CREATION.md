# Reference: Liferay Object Definition Schema

This document provides the mandatory field requirements and schema logic for constructing Liferay Object Definition payloads. Use this as a reference when preparing the JSON payload for the `create-object-definition.py` script.

## Required Root Properties
- **`name`**: The internal system name (CamelCase, e.g., `SupportTicket`).
- **`label`**: A dictionary containing the display name: `{"en_US": "Support Ticket"}`.
- **`pluralLabel`**: A dictionary for the plural display name.
- **`scope`**: As the spec states: `company` (the default, one set of entries for the whole instance) or `site`.
- **`active`**: MUST be `true`.
- **`externalReferenceCode`**: The object ERC from the spec, unchanged. Pages, data sets and other specs refer to the object by it.
- **`panelCategoryKey`**: The menu category from the spec's Menu Placement (e.g. `control_panel.users`).
- **`friendlyURLSeparator`**: The spec's URL Separator (e.g. `tickets`), when it names one; leave it out for `None`. Set it in the creation payload: Liferay lowercases it silently, and changing it later breaks existing entry URLs without a redirect.
- **`guestView`** (optional, LDA only, not sent to Liferay): `true` when the spec's Permissions give Guest view, i.e. visitors who are not signed in must see the entries (data sets, Collection Displays or display pages on public pages). After publishing, the script grants Guest view on the object's entries (company-scoped objects), keeps every other Guest permission, reads the grant back and lists the entries as a guest. Liferay does not grant it by default: without it, guests get an empty list.
- **`guestAdd`** (optional, LDA only, not sent to Liferay): `true` when the spec's Permissions give Guest add, i.e. visitors who are not signed in submit a page's form that creates entries of this object. Liferay shows a form only to users who may add entries, and signed-in users hold the Guest role's permissions too, so everyone then sees the form. After publishing, the script grants Guest add-entry permission, keeps every other Guest permission and reads the grant back.

## Object Field Requirements
Every field in the `objectFields` array must define the following:
- **`name`**: internal name (e.g., `ticketStatus`).
- **`label`**: localized display name.
- **`DBType`**: The database storage type.
- **`businessType`**: The UI presentation type.
- **`indexed`**: Set to `true` ONLY if it makes sense for the field to be searchable or filterable. For internal IDs or large HTML content that does not need to be indexed, set to `false`.
- **`required`**: As defined in the Orchestrator's spec.

## Field Type Mapping Reference
| Field Goal | DBType | businessType |
| :--- | :--- | :--- |
| Short Text | `String` | `Text` |
| Long Text / HTML | `String` | `LongText` |
| Whole Number | `Integer` | `Integer` |
| Decimal | `BigDecimal` | `Decimal` |
| Date Only | `Date` | `Date` |
| Date & Time | `DateTime` | `DateTime` |
| True/False | `Boolean` | `Boolean` |
| Attachment | `Long` | `Attachment` |

## Defining Relationships
Liferay Objects support connections to other entities via the `objectRelationships` array in the root payload.

### Core Properties:
- **`name`**: The internal name of the relationship (e.g., `ticketsToUsers`).
- **`type`**: `oneToMany` or `manyToMany`.
- **`deletionType`**: Use `cascade` to ensure demo data remains clean when parents are deleted.
- **`objectDefinitionExternalReferenceCode2`**: The ERC of the target Object (or System entity).

### Usage in Entries:
To link an entry during population, the sub-agent MUST use the following naming convention for the relationship field:
`r_{relationshipName}_{relatedObject}Id` (e.g., `r_ticketsToUsers_userId`).

## Implementation Workflow
1.  Analyze the Orchestrator's spec for the required schema.
2.  Construct a JSON payload following this schema and the `templates/object-definition.json` structure.
3.  Execute the payload using: `python <skill_dir>/scripts/create-object-definition.py <path_to_json>` (`<skill_dir>` is the `liferay-objects` skill directory)
