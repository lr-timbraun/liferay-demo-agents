---
name: liferay-objects
description: Creates or updates one Liferay object - definition, picklists, relationships, validation rules, workflow link, guest permissions - and its entries (picklist values, parents and links by ERC, attachments, owners, workflow steps) from a definition file and an entries file deployed and verified by scripts.
---

# Skill: Liferay Objects (Sub-Agent Implementation)

## Description
This skill builds one Liferay object from its specification: the object definition with its picklists, relationships, validation rules, workflow link and guest permissions, and the entries the demo needs. Two files describe it, and two scripts deploy them, match everything by external reference code (ERC) and read the result back. Objects hold business records a process creates or changes; content editors publish goes into CMS structures (liferay-content skill).

## Mandatory Reads

Read these before writing a file; never build objects or entries from memory:

- **[DEFINITION_FILE_REFERENCE.md](references/DEFINITION_FILE_REFERENCE.md)**: the definition file, its field types and settings.
- **[ENTRIES_FILE_REFERENCE.md](references/ENTRIES_FILE_REFERENCE.md)**: the entries file and how each field type takes its value.
- **[OBJECT_RECIPES.md](references/OBJECT_RECIPES.md)**: the section your spec calls for (section 5 below).

## 1. Spec Ingestion
- **Read the Spec:** Locate and read the object specification (e.g. `liferay/specs/objects/ACME_TICKET-spec.md`).
- **Analyze Schema:** Identify the definition, fields, picklists, relationships, permissions, workflow and entries the spec defines. The spec is complete: build from it alone.
- **Keep the Names:** Use the spec's object ERC, field names (case-sensitive) and picklist keys exactly. Pages, data sets, fragments and other specs refer to them.

## 2. The Files
Every object has its own folder, `liferay/objects/<object-erc>/`:

```
liferay/objects/ACME_TICKET/
├── definition.json   the object definition (create-object-definition.py)
├── entries.json      the entries (deploy_entries.py)
├── demo-day.json     dates relative to the demo day, when the spec lists Demo-Day Dates (demo_day.py)
└── receipt-001.pdf   files for attachment fields, next to entries.json
```

Start a new object from the minimal template, from the workspace root (`<skill_dir>` is this skill's own directory, the directory this `SKILL.md` was loaded from):

```bash
python <skill_dir>/scripts/create-object-definition.py --new --name AcmeTicket --erc ACME_TICKET
```

It writes `definition.json` (one required Text field) and `entries.json` (one entry). Both deploy as they are; then write the spec's fields and entries into them. Write every file as UTF-8 with your file-writing tool.

Never call the object, picklist, workflow or entry APIs yourself, and never write population code: the scripts handle what Liferay accepts without an error and then gets wrong (below).

## 3. Rules Every Object Follows
These are checked by `--check`, which names the problem. Verified on 2026.Q4.3:
- **Names:** object `name` is CamelCase (`AcmeTicket`); the ERC is uppercase letters, digits and `_`. Field names start with a lowercase letter and contain only letters and digits. <!-- skill-rule liferay-objects.object-name --> <!-- skill-rule liferay-objects.erc-format --> <!-- skill-rule liferay-objects.field-name-format -->
- **Reserved field names:** `id`, `status`, `creator`, `createDate`, `modifiedDate`, `dateCreated`, `dateModified`, `displayDate`, `keywords`, `externalReferenceCode`, `userId`, `userName`, `groupId`, `companyId`, `uuid` and the others in DEFINITION_FILE_REFERENCE.md. Name a workflow-like field `stage` or `ticketStatus`, never `status`. <!-- skill-rule liferay-objects.reserved-field-names -->
- **No `DBType`:** Liferay derives the database type from `businessType` and ignores a `DBType` that is sent.
- **DateTime** fields need the setting `timeStorage` (`convertToUTC` or `useInputAsEntered`); without it Liferay answers HTTP 400. <!-- skill-rule liferay-objects.datetime-time-storage -->
- **AutoIncrement** fields are never required (Liferay answers HTTP 500) and need `initialValue`. Liferay numbers the entries; the counter never goes back, so do not create test entries. <!-- skill-rule liferay-objects.autoincrement-not-required --> <!-- skill-rule liferay-objects.autoincrement-initial-value -->
- **Boolean** fields are never required: a required Boolean refuses every entry with `false`. <!-- skill-rule liferay-objects.boolean-not-required -->
- **Picklist keys** are ASCII letters and digits only, at most 75 characters (`inReview`, not `in_review`): `_`, `-` and `.` make Liferay answer HTTP 500. A picklist field's picklist must be in the file's `picklists` or exist already; Liferay accepts a field with a missing picklist and leaves it without values. <!-- skill-rule liferay-objects.picklist-keys -->
- **Attachment** fields need `fileSource` (`documentsAndMedia`, `userComputerToDocumentsAndMedia` or `userComputerToCMSBasicDocument`; `userComputer` is refused), `acceptedFileExtensions` and `maximumFileSize`; `showFilesInDocumentsAndMedia` is now `showFilesInLibrary`. Only `userComputerToDocumentsAndMedia` lets visitors upload through a page form. <!-- skill-rule liferay-objects.attachment-settings -->
- **Text** values hold at most 280 characters; longer text goes into LongText. <!-- skill-rule liferay-objects.text-max-length -->
- **Fixed after publishing:** name, scope, account restriction, a field's type and its required setting. The script refuses to change them; use a new field name instead. <!-- skill-rule liferay-objects.fixed-after-publishing -->

## 4. Deploy and Verify
Run from the workspace root, for your own object's folder:

```bash
python <skill_dir>/scripts/create-object-definition.py liferay/objects/<object-erc>/definition.json --check   # offline
python <skill_dir>/scripts/create-object-definition.py liferay/objects/<object-erc>/definition.json
python <skill_dir>/scripts/deploy_entries.py liferay/objects/<object-erc>/entries.json --check            # offline
python <skill_dir>/scripts/deploy_entries.py liferay/objects/<object-erc>/entries.json
```

- **Definition:** the script saves the picklists, creates the object or adds the fields new in the file, creates the relationships, restricts it to accounts, publishes it, sets its feature switches (comments, categorization, entry history, and the object's widget, which stays off unless the spec asks for it), adds validation rules, links the workflow and grants guest permissions, then reads everything back. Success ends with `deployed and verified`.
- **Entries:** the script checks the entries against `definition.json`, saves each entry by its ERC, and reads every entry back (values, parents, links, owner, workflow status). Success ends with `deployed and verified (N created, N updated, N unchanged)`.
- **Running again:** both scripts are safe to run again. An entry that already holds the file's values is left alone, because every update of an entry restarts its workflow. To change entries, edit the file and run it again; an interrupted run continues where it stopped.
- **Waiting for other tasks:** a relationship to an object that does not exist yet, a workflow that is not deployed yet, an owner who is not a user yet: the script deploys everything else and ends with an error naming what it waits for. Run the same command again once that is deployed. The orchestrator plans these second runs.
- **Read-only check:** `--verify` on either script (and on `demo_day.py`) compares Liferay with the file, writes nothing, prints every difference and exits 1 if there is one.

Any outcome other than `deployed and verified` is a failure: fix the file and run it again, or report the script's message.

## 5. Recipes
[OBJECT_RECIPES.md](references/OBJECT_RECIPES.md) has tested files for what specs often ask. Read the section your spec calls for:
- **Picklists:** fields that hold one or several values from a list.
- **Relationships:** parent and child objects, links to users, accounts or other objects.
- **Attachments:** files on entries, and visitors uploading files through a page form.
- **Translations:** labels and entry texts in several languages.
- **Validation rules:** conditions entries must meet.
- **Account restriction:** entries only members of their account see.
- **Permissions and owners:** guest view and add, roles, entries that belong to a demo user.
- **Workflow:** entries that go through approval, seeded as approved, rejected or waiting for review.
- **Demo-day dates:** dates the storyboard shows relative to the demo day.

## 6. Generated Entries
When the spec asks for volume ("40 further tickets, 60% resolved"), write those entries into `entries.json` too, with ERCs derived from the object's (`ACME_TICKET_GEN_001`). You may produce the JSON with a small generator script of your own, kept in the object's folder; only `deploy_entries.py` talks to Liferay. Entries are industry-realistic: real names and texts from the prospect's world, never "test", "lorem ipsum" or "123". Check the spec's Demo Requirements against the result. <!-- skill-rule liferay-objects.realistic-entries -->

## Available Resources
- Scripts: `scripts/create-object-definition.py`, `scripts/deploy_entries.py`, `scripts/demo_day.py`
- Templates: `templates/definition.json`, `templates/entries.json`
- Liferay Learn, Objects: https://learn.liferay.com/w/dxp/low-code/objects
