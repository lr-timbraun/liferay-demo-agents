# Specification Guide: Objects (`liferay/specs/objects/`)

An Object specification describes one custom object: its definition, its picklists and relationships, who may use it, and the entries the object-agent loads. Use objects for business records that a process creates or changes (requests, tickets, applications, orders). For anything editors publish, write a CMS Content specification instead.

Name the file after the object: `liferay/specs/objects/<object-erc>-spec.md`. The object-agent builds everything from this file alone, so write every value out.

---

## Mandatory Markdown Structure

### Build Target
*   **Output:** `liferay/objects/<object-erc>/`, where the object-agent keeps the definition payload and its re-runnable population script.
*   **Depends on:** objects this one relates to (by ERC), and accounts, users or roles the entries or permissions refer to.

### 1. Definition
*   **Name:** CamelCase system name without prefix, e.g. `SupportTicket`. Liferay derives the table and the REST path from it.
*   **ERC:** stable External Reference Code (uppercase letters, digits, `_`), e.g. `ACME_SUPPORT_TICKET`. Pages, data sets and other specs refer to the object by this code.
*   **Label / Plural Label:** per language the demo uses, e.g. `Support Ticket` / `Support Tickets`.
*   **REST Path:** the plural path the API serves, e.g. `/o/c/supporttickets`.
*   **Scope:** `company` (one set of entries for the whole instance) or `site`.
*   **URL Separator:** when entries are shown on a display page template, the path segment in their URL, set as the object's `friendlyURLSeparator` when it is created. Entries open at `/web/<site>/<separator>/<entry URL title>` for both scopes (company-scoped entries on every site that has a display page template for the object), e.g. `tickets` gives `/web/acme/tickets/broken-conveyor-belt`. Use a short, readable word in the demo's language: lowercase letters, digits and `-`. It must be unique among all objects and content structures: Liferay accepts a duplicate without an error. Without it, Liferay generates `c_<objectname>`. Set it at creation: changing it later breaks every existing entry URL, without a redirect. `None` when entries have no display page.
*   **Account Restricted:** `no`, or the relationship field that ties each entry to an account (entries are then visible only to members of that account).
*   **Menu Placement:** the Control Panel or Applications menu category, or `hidden`.
*   **Title Field:** the field shown as the entry's title.
*   **Features:** which of comments, categorization, localized fields, entry history and drafts are enabled.

### 2. Fields
One row per field: field name (camelCase; pages, fragments and data sets refer to it, case-sensitive), label per language, type (Text, LongText, RichText, Integer, Decimal, Date, DateTime, Boolean, Picklist, Attachment), required, searchable (indexed), localized, and the default value if any. For a Picklist field, name the picklist ERC.

### 3. Picklists
One block per picklist the fields use: picklist ERC, name, and every item as `key` + label per language. Keys are what entries store and what filters and fragments compare against.

### 4. Relationships
One row per relationship: name, type (one-to-many or many-to-many), the related object ERC or system entity (User, Account, Organization), which side is the parent, deletion behavior, and the relationship field the entries fill.

### 5. Permissions
Which roles may view, add, update and delete entries, and, for an object with attachment fields, download its files (e.g. Guest: view; Customer Service Agent: view, update, download files). State it even when the defaults apply, so the demo users can do what the demo shows. Guest view and Guest add are set on the object (Guest add when visitors who are not signed in submit a page's form for this object; signed-in users then can too); every other role's permissions go into its role spec, and the users script checks them as each demo user.

### 6. Entries
*   **Explicit entries:** one row per entry the demo depends on: entry ERC, the value of every field (picklist keys, ISO 8601 dates), related entries by their ERC, and the owner (the user's email address) when the entry must belong to a specific user.
*   **Generated entries:** when the demo needs volume, the number of further entries and the rules that shape them: value distribution per field (e.g. status: 60% `resolved`, 30% `open`, 10% `overdue`), date ranges, and which users or accounts they belong to. Generated entries must stay industry-realistic: real names and texts, never "test" or "lorem ipsum".
*   **Demo-Day Dates:** the entries whose dates the storyboard shows relative to the demo day ("decided today", "due tomorrow", "in the last 7 days"). One row per entry and field: the entry ERC, the Date or DateTime field, and the value as `today`, `today+N` or `today-N` (days), optionally with a local time `HH:MM` for DateTime fields. The object-agent writes them to the object's demo-day file; the presenter runs one command before the demo to move them to that day. `None` when no date depends on the demo day. Only explicit entries can be listed, because they have fixed ERCs.

### Demo Requirements
Concrete outcomes the demo relies on, e.g. "the user `anna.berger@acme.com` owns exactly 3 open tickets", "at least one ticket per status", "the newest ticket was created within the last 2 days".
