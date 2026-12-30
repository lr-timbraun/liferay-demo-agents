# Data Set File Reference

A data set file describes one Liferay Data Set: an interactive table, list or card view over a REST collection, with its columns, filters, sorts and actions. `scripts/deploy_data_set.py` creates or updates it by external reference code (columns, views, filters, sorts and actions included; children the file no longer lists are deleted) and checks that its data source answers; `--check` validates the file offline and `--verify` compares Liferay with the file without writing. Write the file to `liferay/data-sets/<slug>/data-set.json`; the example is `templates/data-set.json`. A page shows the data set with a `{"dataSet": "<ERC>"}` element (page-creation skill).

Child labels are a plain string in the default language or a map per language: `{"en-US": "Title", "de-DE": "Titel"}`. Every filter, sort and action needs a label: without one, Liferay hides the filter or breaks the whole data set.

## Properties

| Property | Required | Description |
| --- | --- | --- |
| `erc` | yes | Data set ERC, e.g. `ACME_OPEN_TICKETS`. Pages place it by this code. It uses only uppercase letters, digits and `_`. | <!-- skill-rule data-set-creation.erc-format -->
| `label` | yes | Name in the data set admin: a plain string (Liferay stores no translations for it). | <!-- skill-rule data-set-creation.name-one-language -->
| `description` | no | One sentence. |
| `source` | yes | `{"object": "<object ERC>"}` (add `"site": "<site ERC>"` for a site-scoped object), `{"structure": "<CMS structure ERC>", "space": "<Space ERC>"}` (add `"drafts": true` only for a data set editors use to see drafts, below), or a headless endpoint `{"restApplication": "/headless-admin-user", "restEndpoint": "/v1.0/accounts", "restSchema": "Account"}`. The script builds the REST path from the object definition. |
| `defaultView` | no | `table`, `list` or `cards`; default: the first one defined. |
| `itemsPerPage`, `itemsPerPageOptions` | no | Default `20` of `[10, 20, 50]`. |
| `search`, `searchAsYouType` | no | Show the search box (default `true`); search while typing (default `false`). |
| `hideManagementBarWhenEmpty` | no | Hide search, filters and sorting when there are no items. |
| `fixedFilter` | no | Parameters always added to the request, e.g. `filter=status eq 'open'`. Tokens `{siteId}`, `{scopeKey}`, `{userId}` and `{userExternalReferenceCode}` are replaced per request. |
| `checkAs` | no | Who must and must not see the rows, checked after the deploy: `[{"user": "<email>", "sees": true}, {"user": "guest", "sees": false}]`. A user is a demo user from `liferay/users/*/users.json` (the script reads the password there); `guest` is a visitor who is not signed in. The deploy fails when someone sees rows they must not see, or none they must (seeing means at least one row). |

## Views

- `columns` (table view), in display order: `field` (case-sensitive; `<picklist>.name` / `.key`, `<relationship>.<field>` for related entries), `label`, `renderer` (`default`, `label`, `date`, `dateTime`, `boolean`, `status`, `link`, `image`, `actionLink`, `quantitySelector`, or `LXC:<cell renderer client extension>`), `sortable` (direct fields only). One column per field. <!-- skill-rule data-set-creation.renderers --> <!-- skill-rule data-set-creation.sortable-direct-only --> <!-- skill-rule data-set-creation.one-column-per-field -->
- `list` and `cards`: `{"title": "<field>", "description": "<field>", "image": "<field>", "symbol": "<field>"}`, slots you do not need left out.
- Slots show the field's REST value as it is: Liferay applies no renderer to list and card slots. Put text, long text and number fields there, a picklist's label as `<field>.name`, a related entry's field as `<relationship>.<field>`, `status.label` or `creator.name`. Never a Date or DateTime field (`dueDate`, `dateCreated`, `dateModified`: they show as `2027-01-15T00:00:00.000Z`), a Boolean (it shows nothing) or a picklist, `status` or `creator` itself (its value is an object, and the whole data set then shows nothing). For a date or a yes/no on a card, give the object a text field that the entries fill with the formatted value (`Due 15 Jan 2027`), or show the field in a table column with a renderer. `deploy_data_set.py` refuses such a slot, by the source's definition, before it sends anything; `--check` does not see field types. <!-- skill-rule data-set-creation.slot-field-types -->

## Filters

- Selection over a picklist: `{"type": "selection", "field": "status", "label": "Status", "picklist": "<picklist ERC>", "multiple": true}`.
- Selection over related entries: `{"type": "selection", "field": "r_<relationship>_c_<object>ERC", "label": "Customer", "object": {"erc": "<related object ERC>", "labelField": "<field>"}}`.
- Date range: `{"type": "date", "field": "dueDate", "label": "Due"}`, or `"dateTime"` for date-time fields.

One filter per field. Visitors can switch a selection to exclude. <!-- skill-rule data-set-creation.one-filter-per-field -->

## Sorts

`{"field": "dateCreated", "label": "Newest first", "direction": "desc", "default": true}`. At most one default; it sorts the first request.

## Actions

- `actions` (per item) and `creationActions` (buttons in the management bar): `label`, `url`, `target` (`link`, `modal`, `sidePanel`; default `link`), `icon` (Lexicon name), `permission` (the item action the user must have: `get`, `update`, `delete`; `create` for creation actions; leave out to always show), `confirmation` (a question shown before the action), optional `key` (keeps the action's ERC stable when its label changes). <!-- skill-rule data-set-creation.action-targets -->
- `url` replaces `{id}`, `{friendlyUrlPath}`, `{externalReferenceCode}` and other top-level fields of the item. Open an item's display page with `/web/<site>/<URL separator>/{friendlyUrlPath}` (CMS content: `/web/<site>/<URL separator>/<space friendly URL>/{friendlyUrlPath}`). <!-- skill-rule data-set-creation.action-url-top-level-fields -->

## Behavior

- Running the same file again updates in place. Children removed from the file are deleted, so the data set always matches the file.
- Visitors only see rows the source returns for them: for public pages, Guest needs view permission on the entries (nothing on the data set itself; for objects, `guestView` in the object file). <!-- skill-rule data-set-creation.rows-per-viewer -->
- A data set over CMS content reads the Space's approved items (`/o/c/<plural>/scopes/<Space ERC>/approved`): the approved version of every item the viewer may view, never drafts. Guests can read it for guest-visible content (`guestView` in the content file; the content deploy opens the list to guests), so the data set works on public pages, and signed-in users see the approved items they may view.
- `"drafts": true` makes the data set read the Space's full list instead, drafts included, for a data set of editors on a page only they see. Liferay refuses that list to guests (403), so the script rejects `drafts` together with a `checkAs` row that says a guest sees the rows. One data set reads one list: when guests need the approved items and editors their drafts, build two data sets. <!-- skill-rule data-set-creation.drafts-signed-in-only -->
- Success ends with `deployed and verified`. Any other outcome is a failure: report the script's message.
