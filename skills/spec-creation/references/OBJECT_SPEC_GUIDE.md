# Specification Guide: Objects (`liferay/specs/objects/`)

An Object specification describes one custom object: its definition, its picklists, relationships and validation rules, who may use it, its workflow, and the entries the object-agent loads. Use objects for business records that a process creates or changes (requests, tickets, applications, orders). For anything editors publish, write a CMS Content specification instead.

Name the file after the object: `liferay/specs/objects/<object-erc>-spec.md`. The object-agent builds everything from this file alone, so write every value out. It writes a definition file and an entries file and deploys them with the liferay-objects skill's scripts; only what those can build belongs in the spec.

---

## Mandatory Markdown Structure

### Build Target
*   **Output:** `liferay/objects/<object-erc>/`: `definition.json`, `entries.json`, and `demo-day.json` when there are Demo-Day Dates.
*   **Depends on:** what must be deployed before the entries: objects this one relates to (by ERC), the workflow (by name), the users who own entries and the role that lets them add entries, and the accounts entries belong to. The object-agent deploys what it can and runs again once these exist.

### 1. Definition
*   **Name:** CamelCase system name without prefix, e.g. `SupportTicket`. Liferay derives the table and the REST path from it. Fixed once the object is published. <!-- covers liferay-objects.object-name --> <!-- covers liferay-objects.fixed-after-publishing -->
*   **ERC:** stable External Reference Code (uppercase letters, digits, `_`), e.g. `ACME_SUPPORT_TICKET`. Pages, data sets and other specs refer to the object by this code. <!-- covers liferay-objects.erc-format -->
*   **Label / Plural Label:** per language the demo uses, e.g. `Support Ticket` / `Support Tickets`.
*   **REST Path:** the plural path the API serves, e.g. `/o/c/supporttickets`.
*   **Scope:** `company` (one set of entries for the whole instance) or `site` (entries per site; name the site). Fixed once the object is published.
*   **URL Separator:** when entries are shown on a display page template, the path segment in their URL, set as the object's `friendlyURLSeparator` when it is created. Entries open at `/web/<site>/<separator>/<entry URL title>` for both scopes (company-scoped entries on every site that has a display page template for the object), e.g. `tickets` gives `/web/acme/tickets/broken-conveyor-belt`. Use a short, readable word in the demo's language: lowercase letters, digits and `-`. It must be unique among all objects and content structures: Liferay accepts a duplicate without an error. Without it, Liferay generates `c_<objectname>`. Set it at creation: changing it later breaks every existing entry URL, without a redirect. `None` when entries have no display page. <!-- covers liferay-objects.url-separator-format --> <!-- covers liferay-objects.url-separator-fixed -->
*   **Account Restricted:** `no`, or `yes` when each entry belongs to an account and only its members see it (B2B). It needs a one-to-many relationship from Account in section 4, and cannot be added once the object exists. <!-- covers liferay-objects.account-restriction-relationship -->
*   **Menu Placement:** the Control Panel or Applications menu category, or `hidden`.
*   **Title Field:** the field shown as the entry's title.
*   **Features:** which of comments, categorization, translated entry texts and entry history are enabled.
*   **Workflow:** the name of the workflow entries go through (`Single Approver`, or the workflow spec's name), or `None`.

### 2. Fields
One row per field: field name, label per language, type, required, searchable (indexed), translated, and the default value if any. A field's type and its required setting are fixed once the object is published: a later revision adds a new field under a new name instead.
*   **Field names:** camelCase, letters and digits only, starting with a lowercase letter (pages, fragments and data sets refer to them, case-sensitive). Liferay reserves names such as `status`, `id`, `creator`, `createDate`, `keywords`, `userName` and `uuid`: call a stage field `stage` or `ticketStatus`. <!-- covers liferay-objects.field-name-format --> <!-- covers liferay-objects.reserved-field-names -->
*   **Types:** Text (up to 280 characters), LongText, RichText, Integer, LongInteger, Decimal, PrecisionDecimal (money), Date, DateTime, Boolean, Picklist, MultiselectPicklist, Attachment, AutoIncrement (a number Liferay assigns, e.g. `SC-1000`; give the start value and prefix), EmailAddress, PhoneNumber. For a Picklist or MultiselectPicklist field, name the picklist ERC; for an Attachment field, the accepted file extensions, the maximum size in MB, and whether visitors upload through a page form; for a PhoneNumber field, whether users pick the country or the fixed country (e.g. `DE`); for a DateTime field, the time storage: shown in the viewer's time zone (`convertToUTC`) or as entered (`useInputAsEntered`). Formula, Aggregation, Encrypted, Assignee and Location fields cannot be built: compute such a value in a backend action, or leave it out. <!-- covers liferay-objects.text-max-length --> <!-- covers liferay-objects.autoincrement-initial-value --> <!-- covers liferay-objects.attachment-settings --> <!-- covers liferay-objects.phone-country-source --> <!-- covers liferay-objects.datetime-time-storage --> <!-- covers liferay-objects.unbuilt-field-types -->
*   **Required:** Boolean and AutoIncrement fields are never required. <!-- covers liferay-objects.boolean-not-required --> <!-- covers liferay-objects.autoincrement-not-required -->
*   **Searchable:** Attachment fields are never searchable. A field a Collection filters or sorts by must be searchable. <!-- covers liferay-objects.attachment-not-searchable -->
*   **Translated:** only Text, LongText and RichText fields, and only with translated entry texts enabled (section 1, Features). <!-- covers liferay-objects.translated-text-fields -->
*   **Default:** only a Picklist field has a default value, one of its picklist's keys; `-` for every other type. <!-- covers liferay-objects.picklist-default -->

### 3. Picklists
One block per picklist the fields use: picklist ERC (uppercase letters, digits, `_`, e.g. `ACME_TICKET_STATUS`), name, and every item as `key` + label per language. Keys are ASCII letters and digits only (`inReview`, never `in_review` or `in-review`); they are what entries store and what filters and fragments compare against. <!-- covers liferay-objects.picklist-keys -->

### 4. Relationships
One row per relationship: name, type (one-to-many or many-to-many), the parent and the child (object ERCs, or Account or User), and deletion behavior (cascade, disassociate, prevent). Name it after this object and unique on both sides, e.g. `customerTickets`, `ticketWatchers`: User and Account hold every relationship to them. List a relationship in the spec of the object the demo describes as the child ("each ticket belongs to a customer"); the other object's spec does not repeat it. <!-- covers liferay-objects.relationship-names -->

### 5. Validation Rules
Conditions every entry must meet, one row each: name, the condition over the fields (e.g. `amount <= 10000`, `length(title) >= 5`), and the error message per language. `None` when there are none. Checks that call other systems are backend actions. <!-- covers liferay-objects.validation-rules-no-external-calls -->

### 6. Permissions
Which roles may view, add, update and delete entries, and, for an object with attachment fields, download its files (e.g. Guest: view; Customer Service Agent: view, update, download files). State it even when the defaults apply, so the demo users can do what the demo shows. Guest view and Guest add are set on the object (Guest add when visitors who are not signed in submit a page's form for this object; signed-in users then can too), and either one also lets guests read every picklist the object's fields use, so a public form or widget can list their options. Everything a guest reads comes from these two settings: the entries (Guest view), the form (Guest add) and the picklists (either). Every other role's permissions go into its role spec, and the users script checks them as each demo user. A user who owns entries (section 7) needs add permission through a role. <!-- covers liferay-objects.other-roles-in-role-spec --> <!-- covers liferay-objects.owner-needs-add-permission -->

### 7. Entries
*   **Explicit entries:** one row per entry the demo depends on: entry ERC (letters, digits, `_`, `.`, `-`, e.g. `ACME_TICKET_0001`), the value of every field (picklist keys, ISO 8601 dates, file names for attachments; never an AutoIncrement value: Liferay numbers entries in creation order, and the counter never goes back), the parent entries by ERC (and the account by ERC for an account-restricted object), related entries of many-to-many relationships by ERC, and the owner (the user's email address) when the entry must belong to a specific user. For an object with a workflow, the entry's **Workflow** column: the transitions taken on it (e.g. `approve`) and the status it ends in (`approved`, `pending`); empty means it waits for review. In Single Approver, `reject` sends the entry back to its submitter and it stays `pending`. <!-- covers liferay-objects.no-autoincrement-values --> <!-- covers liferay-objects.single-approver-reject-pending -->
*   **Generated entries:** when the demo needs volume, the number of further entries and the rules that shape them: value distribution per field (e.g. stage: 60% `resolved`, 30% `open`, 10% `overdue`), date ranges, and which users or accounts they belong to. Generated entries must stay industry-realistic: real names and texts, never "test" or "lorem ipsum". <!-- covers liferay-objects.realistic-entries -->
*   **Demo-Day Dates:** the entries whose dates the storyboard shows relative to the demo day ("decided today", "due tomorrow", "in the last 7 days"). One row per entry and field: the entry ERC, the Date or DateTime field, and the value as `today`, `today+N` or `today-N` (days), optionally with a local time `HH:MM` for DateTime fields. The object-agent writes them to the object's demo-day file; the presenter runs one command before the demo to move them to that day. `None` when no date depends on the demo day. Only explicit entries can be listed, because they have fixed ERCs. <!-- covers liferay-objects.demo-day-values -->

### Demo Requirements
Concrete outcomes the demo relies on, e.g. "the user `anna.berger@acme.com` owns exactly 3 open tickets", "at least one ticket per stage", "two tickets wait for review", "the newest ticket was created within the last 2 days".
