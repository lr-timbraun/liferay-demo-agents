# Definition File Reference

A definition file describes one object: Liferay's object definition payload, plus LDA's own keys for what Liferay keeps elsewhere (picklists, the workflow link, guest permissions). `scripts/create-object-definition.py` validates it (`--check`), creates or extends the object, publishes it and reads it back. Write it to `liferay/objects/<object-erc>/definition.json`; `--new` creates it from `templates/definition.json`. Verified on 2026.Q4.3.

Labels are maps per language id with an underscore: `{"en_US": "Support Ticket", "de_DE": "Supportticket"}`.

## Top level

| Property | Required | Description |
| --- | --- | --- |
| `externalReferenceCode` | yes | The object's ERC from the spec, e.g. `ACME_TICKET`: uppercase letters, digits and `_` (`L_` is Liferay's). Everything refers to the object by it. |
| `name` | yes | CamelCase, e.g. `AcmeTicket`. Liferay derives the REST path from it (`/o/c/acmetickets`). Fixed after publishing. |
| `label`, `pluralLabel` | yes | Labels per language. |
| `scope` | no | `company` (default: one set of entries for the whole instance) or `site` (entries per site, under `/o/c/<plural>/scopes/<site ERC>`). Fixed after publishing. |
| `panelCategoryKey` | no | Where the object's entries appear in the menus, e.g. `control_panel.object` (Control Panel > Object). Leave it out to hide them. |
| `titleObjectFieldName` | no | The field shown as the entry's title (in lists, workflow tasks, display pages). |
| `friendlyURLSeparator` | no | Leave it out when the spec's URL Separator is `None`. Path segment of entry URLs on display pages, e.g. `tickets`: lowercase letters, digits and `-`, unique among objects and structures. Set it at creation: changing it breaks every entry URL, so the script refuses to. <!-- skill-rule liferay-objects.url-separator-format --> <!-- skill-rule liferay-objects.url-separator-fixed --> |
| `enableLocalization` | no | `true` when fields are `localized` (entry texts per language). |
| `enableCategorization`, `enableComments`, `enableObjectEntryHistory` | no | `true` for each feature the spec's Features line turns on; leave out the others. Liferay's create call drops some of them, so the script sets each one the file gives after creating the object, and `--verify` compares them. |
| `portlet` | no | Liferay's "Show widget in page builder": `true` gives the object its own widget, a table of its entries with search, an add button and actions (page-creation skill, `objectWidget`). Leave it out (the script sets `false`) unless the spec asks for the object's widget by name: its UI is not good enough for a demo. Pages show entries with a data set (table, list, cards), a Form Container (entry forms), a Collection Display or display page template (cards and detail pages), or a custom element. <!-- skill-rule liferay-objects.object-widget-on-request --> |
| `objectFields` | yes | The fields (below). |
| `picklists` | no | LDA: the picklists the fields use (below). |
| `objectRelationships` | no | Relationships (below). |
| `objectValidationRules` | no | Conditions entries must meet (OBJECT_RECIPES.md, "Validation Rules"). |
| `accountEntryRestricted` | no | `true`: each entry belongs to an account and only its members see it (OBJECT_RECIPES.md, "Account Restriction"). Needs a relationship from `L_ACCOUNT`. Fixed after publishing. <!-- skill-rule liferay-objects.account-restriction-relationship --> |
| `workflow` | no | LDA: the name of the workflow definition entries go through, e.g. `Single Approver` (OBJECT_RECIPES.md, "Workflow"). |
| `workflowSites` | for a site-scoped object with a workflow | LDA: the site ERCs to link the workflow in. |
| `guestView` | no | LDA: `true` lets visitors who are not signed in view the entries (public pages, data sets). Liferay does not grant it by default. It is a rule on the object, Guest `VIEW` on its class name with company scope: Liferay checks it whenever an entry is read, so it covers entries that forms, users or microservices create later, and LDA grants Guest nothing on single entries. Guests can then also read the object's picklists (below). |
| `guestAdd` | no | LDA: `true` lets visitors submit a page's form that creates entries. Signed-in users hold the Guest role's permissions too, so everyone then sees the form. A company-scope rule too (`ADD_OBJECT_ENTRY` on `com.liferay.object#<id>`). Guests can then also read the object's picklists (below). |

## `objectFields`

| Property | Required | Description |
| --- | --- | --- |
| `name` | yes | camelCase, letters and digits, not reserved (below). Pages, fragments and data sets refer to it. Fixed after publishing. |
| `label` | yes | Label per language. A re-run changes it in Liferay. |
| `businessType` | yes | The field type (below). Never send `DBType`: Liferay derives it and ignores the one sent. |
| `required` | no | `true` makes the field mandatory. Fixed after publishing. |
| `indexed` | no | `true` for fields that are searched, filtered or sorted (data set filters, collection filters). |
| `indexedAsKeyword` | no | `true` to filter on the exact value of a Text field. |
| `localized` | no | `true` for Text, LongText and RichText fields with a text per language (needs `enableLocalization`). <!-- skill-rule liferay-objects.translated-text-fields --> |
| `defaultValue` | no | For a Picklist field, the key new entries get. <!-- skill-rule liferay-objects.picklist-default --> |
| `listTypeDefinitionExternalReferenceCode` | for picklist fields | The picklist's ERC. |
| `objectFieldSettings` | depends on the type | `[{"name": "<setting>", "value": "<value>"}]`, see the types. |

### Field types

| `businessType` | Holds | Settings |
| --- | --- | --- |
| `Text` | Up to 280 characters | `uniqueValues` (`true`) optional |
| `LongText` | Up to 65,000 characters | |
| `RichText` | HTML | |
| `Integer` | Whole numbers up to 2,147,483,647 | `uniqueValues` optional |
| `LongInteger` | Whole numbers up to 16 digits | |
| `Decimal` | Numbers with up to 16 digits | |
| `PrecisionDecimal` | Exact decimal numbers (money) | |
| `Date` | A date | |
| `DateTime` | A date and time | `timeStorage` required: `convertToUTC` (shown in the viewer's time zone) or `useInputAsEntered` |
| `Boolean` | Yes or no | Never `required` |
| `Picklist` | One picklist key | `listTypeDefinitionExternalReferenceCode` |
| `MultiselectPicklist` | Several picklist keys | `listTypeDefinitionExternalReferenceCode` |
| `Attachment` | One file | `fileSource`, `acceptedFileExtensions` (e.g. `pdf, png`), `maximumFileSize` (MB) required; `showFilesInLibrary` optional. `indexed` must be false. OBJECT_RECIPES.md, "Attachments". <!-- skill-rule liferay-objects.attachment-not-searchable --> |
| `AutoIncrement` | A number Liferay assigns, e.g. `SC-1000` | `initialValue` required; `prefix`, `suffix` optional. Never `required`. |
| `EmailAddress` | An email address (stored in lowercase) | |
| `PhoneNumber` | A phone number (stored in E.164, `+49401234567`) | `countrySource` required: `definedByUser`, or `fixed` with `country` (e.g. `DE`) <!-- skill-rule liferay-objects.phone-country-source --> |

LDA does not build `Encrypted` (it needs an encryption key in the server's portal properties), `Formula`, `Aggregation`, `Assignee` and `Location` fields. Relationship fields come from `objectRelationships`. <!-- skill-rule liferay-objects.unbuilt-field-types -->

### Reserved names
Liferay refuses these field names, or reserves them in its documentation: `actions`, `companyId`, `createDate`, `creator`, `dateCreated`, `dateModified`, `displayDate`, `expirationDate`, `externalReferenceCode`, `groupId`, `id`, `keywords`, `lastPublishDate`, `modifiedDate`, `mvccVersion`, `objectDefinitionId`, `objectEntryId`, `reviewDate`, `status`, `statusByUserId`, `statusByUserName`, `statusDate`, `taxonomyCategoryIds`, `userEmailAddress`, `userFirstName`, `userId`, `userLastName`, `userName`, `uuid`.

## `picklists`

One entry per picklist the fields use. The script saves it by ERC before the object, keeps the items the file no longer lists (entries may still store their keys) and changes item names.

```json
{"externalReferenceCode": "ACME_TICKET_STAGE", "name_i18n": {"en_US": "Ticket Stage"},
 "listTypeEntries": [{"key": "open", "name_i18n": {"en_US": "Open", "de_DE": "Offen"}},
                     {"key": "inReview", "name_i18n": {"en_US": "In Review", "de_DE": "In Prüfung"}}]}
```

Keys are ASCII letters and digits, at most 75 characters. They are what entries store and what filters and fragments compare against. A picklist another object's file already deploys is referred to by its ERC without repeating it.

**Guests and picklists.** With `guestView` or `guestAdd` and at least one picklist field, the script lets visitors who are not signed in read picklists through `/o/headless-admin-list-type/v1.0/list-type-definitions/...`, as custom elements and fragments with `restClient` do. Guests need two things, both rules that also cover picklists created later: Guest `VIEW` on `com.liferay.list.type.model.ListTypeDefinition` with company scope (every picklist of the instance), and the default Service Access Policy entry `LDA_GUEST_PICKLISTS` for the picklist read methods: without it Liferay answers 403 to every visitor, whatever the permissions. A page's form lists picklist options without either, because Liferay renders them on the server. Signed-in users need `VIEW` on the same resource through a role (role file); they need no policy entry. `--verify` compares the permission and the policy entry and reads each picklist as a guest.

## `objectRelationships`

| Property | Required | Description |
| --- | --- | --- |
| `name` | yes | camelCase, unique on both objects, e.g. `customerTickets`. System objects such as `L_USER` hold every relationship to them, so name it after this object (`ticketWatchers`, not `watchers`). <!-- skill-rule liferay-objects.relationship-names --> |
| `label` | yes | Label per language. |
| `type` | yes | `oneToMany` (the parent has many children; each child has one parent) or `manyToMany`. |
| `deletionType` | no | `cascade` (default: deleting the parent deletes its children), `disassociate` or `prevent`. |
| `objectDefinitionExternalReferenceCode1` | no | The parent's ERC; default this object. A system object such as `L_ACCOUNT` or `L_USER` may be the parent. |
| `objectDefinitionExternalReferenceCode2` | yes | The child's ERC (`L_USER` for links to users). |

One side must be this object; either object's file may declare the relationship, usually the one the spec describes as the child ("each ticket belongs to a customer"). The script creates it on the parent: in a creation payload Liferay makes the new object the parent, whatever side 1 says. When the other object does not exist yet, the script deploys everything else and names the relationship as waiting; run the file again after the other object is deployed.

On the child, Liferay adds the relationship field `r_<name>_c_<parentName>Id` (custom parent) or `r_<name>_<parent>Id` (system parent, e.g. `r_accountTickets_accountEntryId`). Entries set it by the parent's ERC (ENTRIES_FILE_REFERENCE.md, `parents`).

## Running the file again
The script adds fields, relationships and validation rules that are new in the file, changes labels, the title field, the menu placement and the feature switches (`enableCategorization`, `enableComments`, `enableObjectEntryHistory`, `portlet`), and saves the picklists. It refuses to change a name, scope, field type, required setting or URL separator, and names the change. Fields removed from the file stay in Liferay.

`--verify` compares the object, its feature switches (`portlet` always, the others when the file sets them), fields (type, required, picklist, labels, settings), picklists, relationships, validation rules (by name), account restriction, workflow link and guest permissions (picklist read included) with the file and writes nothing. It also reports other workflow links of the object: Liferay accepts links that entries then ignore (OBJECT_RECIPES.md, "Workflow").
