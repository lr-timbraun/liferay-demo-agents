# Role File Reference

A role file describes one role and every permission it grants. `scripts/deploy_role.py` creates or updates the role by external reference code, makes its company-, site- and own-scoped permissions match the file exactly (it removes those Liferay still holds beyond the file; permissions on single items are listed, see [Behavior](#behavior)), and verifies them. Write the file to `liferay/roles/<slug>/role.json`; examples are `templates/role.json` (regular) and `templates/site-role.json`.

## Properties

| Property | Required | Description |
| --- | --- | --- |
| `erc` | yes | Role ERC: uppercase letters, digits, `_`. Never `L_...` (Liferay's built-in roles). | <!-- skill-rule user-permission-management.role-erc -->
| `type` | yes | `regular` (instance-wide), `site`, `organization`, `account` (shared by all accounts) or `space`. A role's type cannot change once it exists. | <!-- skill-rule user-permission-management.role-types --> <!-- skill-rule user-permission-management.role-type-fixed -->
| `name` | yes | Unique system name, e.g. `Claims Reviewer`. | <!-- skill-rule user-permission-management.role-name-unique -->
| `title` | yes | Display name per language: `{"en-US": "Claims Reviewer", "de-DE": "Schadenprüfer"}`. |
| `description` | no | One sentence per language. |
| `permissions` | no | List of permission rows (below). Leave out what every signed-in user already has (User, Site Member). | <!-- skill-rule user-permission-management.only-added-permissions -->

## Permission rows

| Property | Description |
| --- | --- |
| `resource` | The resource name, e.g. `90` (Control Panel / Applications menu access), or `object:<object ERC>` for a custom object or CMS content structure. The script turns `object:` into Liferay's two resources: entry actions (`VIEW`, `UPDATE`, `DELETE`, `PERMISSIONS`, `ADD_DISCUSSION`) go to the definition's class name, `ADD_OBJECT_ENTRY` goes to the add-entry resource. A row with `VIEW` or `ADD_OBJECT_ENTRY` on an object with picklist fields also lets holders read picklists (below). `widget:<client extension ERC>` names a custom element's widget (see below). |
| `actions` | Action ids, e.g. `["VIEW", "UPDATE", "ADD_OBJECT_ENTRY"]`, or `["VIEW_CONTROL_PANEL"]` for resource `90`. |
| `scope` | Regular roles: `company` (default; everywhere), `site:<site ERC>` or `space:<space ERC>` (one row per site or Space). Site, organization, account and Space roles: `own` (default; the permission applies where the user holds the role). | <!-- skill-rule user-permission-management.role-scope -->

- **Pages:** a row that grants `VIEW` on `com.liferay.portal.kernel.model.Layout` (in any scope) makes every page visible to the role's users, restricted pages included; a page's layout `permissions` cannot take that away. Leave page access to the page's layout file. <!-- skill-rule user-permission-management.no-page-access-in-role -->

Sites, Spaces and objects named in the file must be deployed first; the script stops with a message otherwise. <!-- skill-rule user-permission-management.role-dependencies-first -->

## Access to content comes from rules, never from grants on single items

A role's access to CMS content, object entries and documents comes from rows in its role file: `object:<structure or object ERC>` (documents: `com.liferay.document.library.kernel.model.DLFileEntry`) with `space:<Space ERC>`, `site:<site ERC>` or `company` scope. Liferay checks these when an item is read, so they also cover items created after the deploy, and the role file withdraws them in one place. Never give a custom role access by granting it permissions on single items (through the API, the item's Permissions dialog or a Space's default permissions): no file owns those grants, they miss new items, and they stay when the role file shrinks. <!-- skill-rule user-permission-management.content-access-rules -->

Example: a role that edits the news of one Space, and nothing in other Spaces.

```json
{
  "erc": "ROLE_NEWS_EDITOR",
  "type": "regular",
  "name": "News Editor",
  "title": {"en-US": "News Editor"},
  "permissions": [
    {"resource": "object:NEWS_ARTICLE", "actions": ["VIEW", "UPDATE"], "scope": "space:NEWSROOM"}
  ]
}
```

Verified on 2026.Q4.3: its holder (no Space membership) viewed and updated the Space's existing items and an item created after the deploy, and got 403 (update) and, without the User role's default `VIEW` on that item, 404 (view) on an item of the same structure in another Space. The role held no grant on any item. Items still carry the Space's default grants for built-in roles; a new Space gives the role User `VIEW` on each item, so every signed-in user views them unless the site file closes the Space (`signedInView: false`, space-site-management): then only Space members and roles like this one see its items.

## Permissions demo users often need

Admins have these; every other user needs them from a role, or the demo works for the admin only. Verified on 2026.Q4.2.

| The user | Row | Without it |
| --- | --- | --- |
| Uses a custom element that calls a microservice | `{"resource": "com.liferay.oauth2.provider.model.OAuth2Application", "actions": ["VIEW", "CREATE_TOKEN"], "scope": "company"}` in a **regular** role | The browser gets no token for the microservice's user agent application: HTTP 400 (`invalid_grant`). | <!-- skill-rule user-permission-management.oauth-token-row -->
| Views or adds entries of an object with picklist fields | none: the script adds `VIEW` on `com.liferay.list.type.model.ListTypeDefinition` (company scope) to a regular role with such an `object:` row | Custom elements and fragments that read the options (`/o/headless-admin-list-type/...`) get HTTP 404, and forms built on them offer nothing to pick. |
| Downloads an object's attachments | `{"resource": "object:<object ERC>", "actions": ["VIEW", "DOWNLOAD_FILE"]}` | The entry's file link (`file.link.href`) is empty, and the file URL answers 401. | <!-- skill-rule user-permission-management.attachments-download-file -->

- **Token:** Liferay checks it without a site, so a site, organization, account or Space role does not work. Company scope covers every OAuth2 application of the instance; a grant for one application would need its id, which changes when the client extension is deployed again. Object actions and workflow actions need no such row: Liferay creates their token on the server for the user who triggered them.
- **Picklists:** reading a picklist needs `VIEW` on `com.liferay.list.type.model.ListTypeDefinition`. Liferay honors it at company scope (every picklist of the instance, also later ones) or on one definition, never as a site, organization, account or Space role's `own` scope, because picklists belong to no site (verified on 2026.Q4.3). Reading the options is part of using an object, so the script derives the row from the `object:` row, as it derives the add-entry resource, and the role still holds exactly what the file means; a picklist reveals only its options. A site, organization, account or Space role with such a row deploys with a warning: give its holders a regular role with `{"resource": "com.liferay.list.type.model.ListTypeDefinition", "actions": ["VIEW"]}`. A page's form needs none of this (Liferay renders its options on the server). Signed-in users also hold the Guest role's permissions: once an object with `guestView` or `guestAdd` and a picklist field is deployed, Guest holds this permission and every user reads every picklist, so a check that a persona *cannot* read one only means something without that Guest grant. <!-- skill-rule user-permission-management.picklists-regular-role -->
- **Attachments:** `DOWNLOAD_FILE` is one action for every attachment field of the object. The files themselves need no row: Liferay's built-in roles already let users view and download them.

## Client extension widgets need no row

A custom element's widget is open to everyone by default: guests and site members see it on every page that places it (VIEW, granted on the placed widget), and the built-in User role may add it to any page the user can edit (`ADD_TO_PAGE`, company scope). Verified on 2026.Q4.3 with a widget deployed through the hot deploy folder, as a guest and as a site member without any role. Write no row for a persona who only sees or places a widget; what the widget shows is decided by the permissions on the data it reads (objects, content, the token row above). <!-- skill-rule user-permission-management.widget-no-row -->

A row is needed only to give a widget action to a user that the defaults don't cover, which demos rarely do. Write it as `{"resource": "widget:<client extension ERC>", "actions": [...]}` with the actions `VIEW`, `ADD_TO_PAGE`, `CONFIGURATION`, `PREFERENCES`, `PERMISSIONS`, `ACCESS_IN_CONTROL_PANEL`. The script turns it into the widget's portlet ID (`com_liferay_client_extension_web_internal_portlet_ClientExtensionEntryPortlet_<companyId>_LXC_<ERC>`, every `-` as `_`), so the file holds no instance-specific id. Deploy the client extension first: Liferay answers HTTP 404 for a widget it doesn't know. <!-- skill-rule user-permission-management.widget-resource -->

## Behavior

- Running the same file again updates the role; permissions removed from the file are removed from the role.
- Permissions on single items (individual scope) are not part of the role file and never reported as unexpected. After deploying, the script lists the role's per-item grants by resource name and says that the file doesn't control them.
- `--remove-item-grants` also removes the role's grants on single documents (`DLFileEntry`) and on single object or CMS entries, so that its access comes from the file alone. It never touches page permissions (`Layout`) or other resources: a page's layout file sets those on purpose. Use it when the listing shows grants on content, after adding the Space- or company-scoped rows the role needs.
- Who holds the role is set in the users file, not here. <!-- skill-rule user-permission-management.role-holders-in-users-file -->
- Success ends with `deployed and verified`. Any other outcome is a failure: report the script's message.
