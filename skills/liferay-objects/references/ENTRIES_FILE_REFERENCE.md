# Entries File Reference

An entries file lists the entries of one object. `scripts/deploy_entries.py` checks it against the object's definition file next to it (`--check`), saves every entry by its ERC and reads every entry back. Write it to `liferay/objects/<object-erc>/entries.json`, with files for attachment fields in the same folder. Deploy the definition file first: before it sends anything, the script also checks every field the entries set against the object stored in Liferay, and stops naming each entry and field the stored object lacks (a definition that was not deployed, or whose change Liferay refused). Verified on 2026.Q4.3.

```json
{
  "object": "ACME_TICKET",
  "entries": [
    {
      "erc": "ACME_TICKET_0042",
      "values": {"subject": "Conveyor belt in hall 3 stops at full load", "stage": "inReview", "dueDate": "2027-03-15"},
      "parents": {"customerTickets": "ACME_CUSTOMER_NORDWERK"},
      "owner": "anna.berger@acme-industries.com"
    }
  ]
}
```

## Top level

| Property | Required | Description |
| --- | --- | --- |
| `object` | yes | The object's ERC, as in `definition.json`. |
| `site` | for a site-scoped object | The ERC of the site the entries belong to. |
| `entries` | yes | The entries (below). |

## Entries

| Property | Required | Description |
| --- | --- | --- |
| `erc` | yes | The entry's ERC: the spec's entry ERC for explicit entries, a derived one for generated entries (`ACME_TICKET_GEN_001`). Letters, digits, `_`, `.` and `-`. |
| `values` | yes | Field name to value (below). Required fields must be present. |
| `parents` | no | Relationship name to the parent entry's ERC, for each one-to-many relationship this object is the child of: `{"customerTickets": "ACME_CUSTOMER_NORDWERK"}`. The parent may also be an account (`L_ACCOUNT`), by the account's ERC. |
| `links` | no | Relationship name to a list of ERCs, for many-to-many relationships this object's file declares: `{"ticketWatchers": ["ACME_USER_ANNA", "ACME_USER_BEN"]}`. Links are only added, never removed. |
| `owner` | no | The email address of the demo user the entry belongs to (OBJECT_RECIPES.md, "Permissions and Owners"). Set only when the entry is created. |
| `transitions` | no | Workflow steps the admin takes on the entry after it is saved, e.g. `["approve"]` (OBJECT_RECIPES.md, "Workflow"). Needs `workflow` in the definition file. |
| `status` | no | The workflow status the entry must end in, checked after deploying: `approved`, `pending` or `denied`. Without a workflow, entries are `approved`; with one and no `transitions`, `pending`. |

## Values

| Field type | Value |
| --- | --- |
| Text, LongText, RichText | A string (RichText: HTML). Text holds at most 280 characters. A `localized` field takes a map per language: `{"en_US": "Cooling unit fails", "de_DE": "Kühlaggregat fällt aus"}`. |
| Integer, LongInteger | A whole number. |
| Decimal, PrecisionDecimal | A number. |
| Date | `"2027-03-15"`. |
| DateTime | A UTC date and time: `"2027-03-15T09:30:00Z"`. |
| Boolean | `true` or `false`. |
| Picklist | The item's key: `"inReview"`. |
| MultiselectPicklist | A list of keys: `["phone", "email"]`. |
| Attachment | A file name next to the entries file: `"receipt-0042.pdf"`, with an extension the field accepts. |
| EmailAddress | An email address. |
| PhoneNumber | E.164, as Liferay stores it: `"+49401234567"`. |
| AutoIncrement | Leave it out: Liferay numbers the entries. <!-- skill-rule liferay-objects.no-autoincrement-values --> |

Fields a value is not given for stay empty; Liferay shows `0` for empty number fields.

## What the script does

- **Saves by ERC:** a new entry is created, an existing one is updated, so a second run gives the same data and an interrupted run continues.
- **Skips unchanged entries:** an entry whose stored values, parents and attachment files match the file is not written again. Every update of an entry restarts its workflow, so only changed entries are written; their `transitions` are then taken again. To patch entries, change the values in the file and run it again.
- **Uploads files once:** Liferay stores a new document for every upload (a second `receipt.pdf` becomes `receipt (1).pdf`), so a file is uploaded again only when its content differs from the stored one.
- **Owners:** Liferay ignores `creator` in an entry; an entry belongs to whoever creates it. The script creates an entry with `owner` signed in as that user, with the password from the workspace's users files, so the user must be deployed and their role must allow adding entries. Updates are made by the admin and keep the owner.
- **Demo-day dates:** date fields that `demo-day.json` next to the entries file moves are set only when an entry is created; afterwards `demo_day.py` owns them.
- **Reads back:** every entry's values, parents, links, owner and workflow status. `--verify` does only that, writes nothing, and names each difference with the expected and the found value.

## When it stops

The script ends with an error naming what to do, and keeps the entries it saved:
- the object, a relationship or a related entry does not exist yet: deploy it, then run the file again;
- an owner is not in a users file, or their role may not add entries: deploy the users and role files, then run it again;
- a workflow step is refused or the entry has no task: check the `workflow` in the definition file and the transition names of the workflow.
