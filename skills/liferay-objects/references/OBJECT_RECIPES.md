# Object Recipes

Tested files for what object specs often ask. Read the section your spec calls for; SKILL.md, "Recipes", says when. Every example was deployed with the skill's scripts and read back on 2026.Q4.3; snippets show only the keys that matter, inside a definition file (`definition.json`) or an entries file (`entries.json`).

## Picklists
A Picklist field holds one key, a MultiselectPicklist field several. The picklist goes into the definition file's `picklists`; the field names it by ERC.

```json
"picklists": [
  {"externalReferenceCode": "ACME_CASE_STAGE", "name_i18n": {"en_US": "Case Stage"},
   "listTypeEntries": [
     {"key": "open", "name_i18n": {"en_US": "Open", "de_DE": "Offen"}},
     {"key": "inReview", "name_i18n": {"en_US": "In Review", "de_DE": "In Prüfung"}},
     {"key": "closed", "name_i18n": {"en_US": "Closed", "de_DE": "Geschlossen"}}]},
  {"externalReferenceCode": "ACME_CASE_CHANNEL", "name_i18n": {"en_US": "Case Channel"},
   "listTypeEntries": [
     {"key": "phone", "name_i18n": {"en_US": "Phone"}},
     {"key": "email", "name_i18n": {"en_US": "Email"}},
     {"key": "portal", "name_i18n": {"en_US": "Portal"}}]}
],
"objectFields": [
  {"name": "stage", "label": {"en_US": "Stage"}, "businessType": "Picklist", "indexed": true,
   "listTypeDefinitionExternalReferenceCode": "ACME_CASE_STAGE", "defaultValue": "open"},
  {"name": "channels", "label": {"en_US": "Channels"}, "businessType": "MultiselectPicklist",
   "listTypeDefinitionExternalReferenceCode": "ACME_CASE_CHANNEL"}
]
```

Entries give keys: `"stage": "inReview", "channels": ["phone", "email"]`. Keys are letters and digits only (`inReview`, never `in_review`: Liferay answers HTTP 500). The API returns `{"key": "inReview", "name": "In Review"}`; fragments and filters compare the key.

## Relationships
**One-to-many** (each case belongs to one customer). Declare it in the child's file with the parent as side 1; the parent's file may stay unaware of it:

```json
"objectRelationships": [
  {"name": "customerCases", "label": {"en_US": "Cases"}, "type": "oneToMany", "deletionType": "cascade",
   "objectDefinitionExternalReferenceCode1": "ACME_CUSTOMER", "objectDefinitionExternalReferenceCode2": "ACME_CASE"}
]
```

The case gets the field `r_customerCases_c_acmeCustomerId`. Entries name their parent by ERC: `"parents": {"customerCases": "ACME_CUSTOMER_NORDWERK"}`. If the customer object is not deployed yet, the case's definition deploys without the relationship and names it as waiting; the entries script stops at the missing relationship. Deploy the customer (definition and entries), then run the case's two files again.

**Many-to-many** (users who watch a case). Side 1 is this object:

```json
{"name": "caseWatchers", "label": {"en_US": "Watchers"}, "type": "manyToMany", "deletionType": "disassociate",
 "objectDefinitionExternalReferenceCode2": "L_USER"}
```

Entries list the related ERCs: `"links": {"caseWatchers": ["ACME_USER_ANNA"]}` (users by their ERC from the users file). Name relationships after this object: `L_USER` holds every relationship to users, so a second `watchers` on any object is refused.

## Attachments
One file per field. Files are stored in Documents and Media of the object's scope.

```json
{"name": "receipt", "label": {"en_US": "Receipt"}, "businessType": "Attachment", "indexed": false,
 "objectFieldSettings": [
   {"name": "acceptedFileExtensions", "value": "pdf, png"},
   {"name": "maximumFileSize", "value": "10"},
   {"name": "fileSource", "value": "userComputerToDocumentsAndMedia"},
   {"name": "showFilesInLibrary", "value": "false"}]}
```

Entries give a file next to `entries.json`: `"receipt": "receipt-001.pdf"`. `fileSource` decides where editors pick files from: `userComputerToDocumentsAndMedia` (upload; the only source that lets visitors upload through a page form), `documentsAndMedia` (select from Documents and Media) or `userComputerToCMSBasicDocument` (upload into a CMS Space). Who may download the files is a role permission (user-permission-management skill).

## Translations
Labels and picklist names are maps per language. Entry texts in several languages need `"enableLocalization": true` on the object and `"localized": true` on each Text, LongText or RichText field that is translated:

```json
"enableLocalization": true,
"objectFields": [{"name": "subject", "label": {"en_US": "Subject", "de_DE": "Betreff"}, "businessType": "Text",
                  "required": true, "indexed": true, "localized": true}]
```

Entries: `"subject": {"en_US": "Cooling unit fails at night", "de_DE": "Kühlaggregat fällt nachts aus"}`.

## Validation Rules
Conditions every entry must meet, written in Liferay's expression language (engine `ddm`). Liferay refuses an entry that breaks one, with the rule's message, in forms and in the API.

```json
"objectValidationRules": [
  {"name": {"en_US": "Amount limit"}, "engine": "ddm", "script": "amount <= 10000", "active": true,
   "outputType": "fullValidation", "errorLabel": {"en_US": "Amounts above 10,000 need a purchase order."}},
  {"name": {"en_US": "Title length"}, "engine": "ddm", "script": "length(title) >= 5", "active": true,
   "outputType": "fullValidation", "errorLabel": {"en_US": "Describe the request in at least five characters."}},
  {"name": {"en_US": "Order number format"}, "engine": "ddm", "script": "match(orderNumber, \"^PO-[0-9]{6}$\")",
   "active": true, "outputType": "fullValidation", "errorLabel": {"en_US": "Enter the order number as PO-123456."}}
]
```

A regular expression is checked with `match(field, "regex")`; Liferay answers "Syntax Error" to `matches(...)`, and `--check` refuses it. In JSON, a backslash in the expression is written twice (`"match(code, \"^\\d{4}$\")"`). <!-- skill-rule liferay-objects.ddm-regex-match -->

The script adds rules that are new in the file on a re-run (matched by name); it does not change existing ones. Checks that call other systems belong in a backend action (liferay-microservices skill). <!-- skill-rule liferay-objects.validation-rules-no-external-calls -->

## Account Restriction
Entries that belong to an account and are visible only to its members (B2B portals). The object is the child of a one-to-many relationship with `L_ACCOUNT`:

```json
"accountEntryRestricted": true,
"objectRelationships": [
  {"name": "accountPurchaseRequests", "label": {"en_US": "Purchase Requests"}, "type": "oneToMany",
   "deletionType": "cascade", "objectDefinitionExternalReferenceCode1": "L_ACCOUNT",
   "objectDefinitionExternalReferenceCode2": "ACME_PURCHASE_REQUEST"}
]
```

Liferay allows the restriction only before the object is published; the script creates the relationship on the draft, restricts the object through its field (`r_accountPurchaseRequests_accountEntryId`) and then publishes. An object published without it cannot be restricted later. Entries name their account by ERC: `"parents": {"accountPurchaseRequests": "ACME_ACCOUNT_NORDWERK"}`; the accounts come from a users file, deployed before the entries.

## Permissions and Owners
- **Guest view:** `"guestView": true` when visitors who are not signed in see entries (public pages, data sets, display pages). The script grants it and reads the entries as a guest.
- **Guest add:** `"guestAdd": true` when visitors submit a page's form for this object. Signed-in users then see the form too.
- **Guest picklists:** with either, guests can also read the picklists of the object's fields through the API (custom elements, fragments with `restClient`); DEFINITION_FILE_REFERENCE.md, "Guests and picklists".
- **Every other role** (view, add, update, delete, download files) goes into its role file (user-permission-management skill); the users script checks the permissions as each demo user. <!-- skill-rule liferay-objects.other-roles-in-role-spec -->
- **Owners:** an entry with `"owner": "rita.request@acme.example"` is created signed in as that user, because Liferay ignores `creator` in an entry. "My requests" lists and permissions that apply to the owner then work. The user must be deployed (users file) and their role must allow adding entries of the object; otherwise the script stops at that entry. Admin updates later keep the owner. <!-- skill-rule liferay-objects.owner-needs-add-permission -->

## Workflow
`"workflow": "Single Approver"` in the definition file makes new and changed entries go through that workflow. The script links it at instance level with the object's own class name (for a site-scoped object, in each site of `workflowSites`) and checks the link.

Liferay accepts two wrong links without an error, and entries then skip the workflow: a link made with the object's numeric id (`ObjectDefinition#47423`) instead of its class name (`ObjectDefinition#W6A6`), and a link in a site for a company-scoped object. After such a site link the definition cannot be updated any more ("can only be linked to a workflow definition within the same scope"). Changing `workflow` in the file switches the object to the other workflow: Liferay has no API to delete a link and keeps a link's old version number when it is switched, so the script detaches the old link (an empty workflow name on a class name that is no object) and creates a new one, `<OBJECT>_WORKFLOW_2` and so on when the first ERC is taken. It does the same with the wrong links above. `--verify` reports any link of the object other than the workflow at its current version. A workflow from a workflow spec must be deployed before the link; until then the definition script names it as waiting.

Seeding entries in different stages:

```json
{"erc": "ACME_CASE_001", "values": {"subject": "Cooling unit fails at night"}, "transitions": ["approve"], "status": "approved"},
{"erc": "ACME_CASE_002", "values": {"subject": "Duplicate invoice for October"}, "transitions": ["reject"], "status": "pending"},
{"erc": "ACME_CASE_003", "values": {"subject": "Forklift battery replacement"}}
```

- An entry without `transitions` stays `pending` with a task for the workflow's reviewers ("Assigned to My Roles" in My Workflow Tasks).
- `transitions` are taken by the admin, one after the other, from the entry's open task: names as the workflow defines them (`approve`, `reject` in Single Approver; the workflow spec's names otherwise).
- In Single Approver, `reject` is not final: the entry goes back to its submitter (task "update") and stays `pending`. Entries that end `denied` need a workflow whose rejected state is final. <!-- skill-rule liferay-objects.single-approver-reject-pending -->
- Parallel review: list the transition of each branch (`["legal-approve", "finance-approve"]`); the script takes each from the open task that offers it.
- A workflow whose backend action decides: no `transitions`, and `status` is what the service sets (`approved`); the script waits for it.
- Every update of an entry, also by `demo_day.py`, restarts its workflow; both scripts take the entry's `transitions` again afterwards.

## Demo-Day Dates
When the spec lists **Demo-Day Dates**, write them to `demo-day.json` next to the entries file:

```json
{"object": "ACME_CASE", "entries": [{"erc": "ACME_CASE_001", "dates": {"dueDate": "today+1", "closedAt": "today-2 14:30"}}]}
```

A value is `today`, `today+N` or `today-N` (days), with an optional local time `HH:MM` for DateTime fields. Run, from the workspace root: <!-- skill-rule liferay-objects.demo-day-values -->

```bash
python <skill_dir>/scripts/demo_day.py liferay/objects/<object-erc>/demo-day.json --check
python <skill_dir>/scripts/demo_day.py liferay/objects/<object-erc>/demo-day.json
```

Success ends with `Demo day ready`. The script changes only the listed date fields and reads them back. When the update changed an entry's workflow status (an approved entry is `pending` again), it takes the entry's `transitions` from `entries.json` again; an approved entry without `transitions` fails with a message. Entries that wait for review stay `pending` and pass. The presenter runs `demo_day.py` without a file before every demo, for all objects; `--verify` checks the dates without changing them. The entries script leaves these date fields alone after an entry was created.
