# Site File Reference

A site file describes one site and the Spaces it uses. `scripts/deploy_site.py` creates or updates them by external reference code, connects the Spaces to their sites, and reads everything back to verify it. Write the file to `liferay/sites/<site-slug>/site.json`; the example is `templates/site.json`.

Text values (names, descriptions) are a plain string in the default language or a map per language: `{"en-US": "Acme Newsroom", "de-DE": "Acme Pressebereich"}`. Language codes use the `en-US` form. <!-- skill-rule space-site-management.bcp47-languages -->

## `site`

| Property | Required | Description |
| --- | --- | --- |
| `erc` | yes | Site ERC: uppercase letters, digits, `_`. Never `L_...` (reserved for Liferay's own sites). | <!-- skill-rule space-site-management.erc-format -->
| `name` | yes | Text value; must include the default language. |
| `description` | no | Text value. |
| `friendlyUrl` | yes | Path such as `/acme`; pages open at `/web/acme/<page>`. Lowercase letters, digits, `-`. Set it once: every page and item URL contains it. | <!-- skill-rule space-site-management.friendly-url-format -->
| `membershipType` | no | `private` (default; administrators add members), `restricted` (users request membership) or `open` (anyone may join). | <!-- skill-rule space-site-management.membership-type -->
| `defaultLanguage` | yes | e.g. `en-US`. |
| `languages` | yes | Every language the site offers, including the default. The script always sets them explicitly: a site that inherits its languages from the instance can report a wrong default language, which later breaks page deployment. The instance must offer each of them before the site is created (`languages` in the instance file); the script refuses a site or Space language the instance lacks, because the site would never show it. When the site has no name in the instance's default language, the script sends its default-language name for that language too, so Liferay can create the site. | <!-- skill-rule space-site-management.explicit-languages -->
| `virtualHost` | no | A hostname for the site's public pages, e.g. `acme.demo`. That host then opens the site at `/`, with pages at `/<page>` instead of `/web/acme/<page>`. `""` removes the hostname; leave the property out to keep the current one. Only for a second hostname: the hostname the instance itself runs on (the host of the workspace's Liferay URL) belongs to the instance, and the script refuses it before it creates anything. To open the main site at the instance's own `/`, set `homeUrl` in the instance file instead (INSTANCE_FILE_REFERENCE.md). A hostname can belong to only one site or instance; Liferay rejects a taken one with HTTP 500 and no reason, and the script adds whether the instance holds it. It must also resolve to Liferay (through DNS or the hosts file, and the LDM proxy), otherwise the browser can't reach it. | <!-- skill-rule space-site-management.virtual-host -->

## `spaces`

One entry per Space the site uses.

On the 2026.Q1 LTS the script detects the earlier CMS API and creates a Space through the API, then sets its names, languages and friendly URL through JSON-WS: that API rejects every Space update. The file is the same on every release.

| Property | Required | Description |
| --- | --- | --- |
| `erc` | yes | Space ERC. |
| `create` | no | `true` (default): this file creates and updates the Space. `false`: the Space is created by another site's file; this file only connects it (the script stops if it does not exist yet). Every Space is created by exactly one site file. | <!-- skill-rule space-site-management.space-created-once -->
| `name`, `description` | created Spaces | Text values. |
| `friendlyUrl` | created Spaces | Path such as `/acme-newsroom`. It is part of every CMS item URL: `/web/<site>/<structure URL separator>/<space friendly URL>/<item URL title>`. Set it once. The site's and every Space's friendly URLs all differ. | <!-- skill-rule space-site-management.unique-friendly-urls -->
| `defaultLanguage`, `languages` | created Spaces | The Space's content languages. |
| `connectedSites` | no | `[{"site": "<site ERC>", "searchable": true}]`: the sites whose pages show the Space's content. Default: only this file's site, searchable. A site's pages can only show items from Spaces connected to it. |
| `guestView` | no | `true`: the whole Space is public, including content created later (see below). `false`: takes that away again. Leave it out to change nothing. Only in the file that creates the Space. | <!-- skill-rule space-site-management.guest-view-creator-only -->
| `signedInView` | no | `false`: the Space is closed to signed-in users without a role: only Space members and roles with the Space's scope see its content (see below). `true`: every signed-in user sees it again (Liferay's default). Leave it out to change nothing. Only in the file that creates the Space, and never `false` with `guestView: true`. | <!-- skill-rule space-site-management.signed-in-view-creator-only --> <!-- skill-rule space-site-management.closed-space-not-public -->

Space members and roles are not part of the site file: they are set in the users file, after the users exist. <!-- skill-rule space-site-management.space-members-in-users-file -->

A Space has no workflow property either. Review of a Space's content is a workflow linked to each of its structures in that Space: the liferay-workflows skill builds it (`links` in `workflow.json`, from a workflow spec). When a site spec asks for it, build the site without it and tell the orchestrator that it needs a workflow spec.

### `guestView`: a public Space

Use `guestView: true` for a Space whose content a visitor who is not signed in must see: every item, image and file in it, including those an editor, a custom element or an import creates during the demo. The script then: <!-- skill-rule space-site-management.public-space-whole -->

1. grants Guest `VIEW` and `DOWNLOAD` on documents (`DLFileEntry`) with the Space's scope. Images of CMS items and the files of file types are documents of the Space, so they open for guests whatever permissions each file got when it was made;
2. grants Guest `VIEW` on every CMS structure (Liferay's own ones included) with the Space's scope, plus `DOWNLOAD_FILE` on file types: all existing and future items of these structures in the Space are readable by guests. Liferay checks these grants when an item is read; no grant is put on single items;
3. adds Guest to the Space's default permissions (in the CMS: the Space's *Permissions* > *Default Permissions*), as that screen writes it: `VIEW` on folders and contents, `VIEW` and `DOWNLOAD_FILE` on files. Liferay copies them onto every item created in the Space afterwards, so items of structures created after the site deploy are public too. Every other role's default permissions stay as they are.

It reads all of it back and fails on a mismatch. `guestView: false` removes Guest from the default permissions, the document grant and the grants on Liferay's own structures (`L_CMS_...`), which only the site file sets; it leaves the grants on custom structures alone, because content files own them (a content file's own `guestView`). Items and images created while the Space was public keep the Guest permission Liferay copied onto them, and custom structures keep their Space grants until their content files are deployed again (they remove their structure's Guest grant unless their own `guestView` is true). A Space counts as public exactly when its default permissions give Guest `VIEW` on contents; content files read that to decide whether they may remove their structure's Guest grant, and only the site file sets it.

Good to know:
- A guest with `VIEW` can also read an item's draft through the API when it knows the item's id; pages and lists show only published items. Don't put anything in a draft of a public Space that a visitor must not see. <!-- skill-rule space-site-management.public-space-drafts -->
- For a guest, an image field's `link.href` stays empty; use the image's `fileURL`, which opens.
- Guests still can't list a Space's items through `/o/c/<plural>/scopes/<Space ERC>` (Liferay answers 403); public pages show lists with a Collection Display.

### `signedInView`: a Space only some signed-in users see

Liferay gives its User role, which every signed-in user holds, `VIEW` in the default permissions of each new Space (folders also `SUBSCRIBE`), and copies the defaults onto every item created in the Space. So without any role or membership, every signed-in user views all of a Space's items, drafts included. Use `signedInView: false` for a Space whose content only some personas may see: an internal newsroom, drafts under review, partner documents. The script then: <!-- skill-rule space-site-management.closed-space-roles-decide -->

1. takes User out of the Space's default permissions (folders, contents and files), so items created later, by a script or an editor, carry no User grant;
2. takes User off every item already in the Space (each CMS structure's items, drafts included): Liferay copied the old defaults onto them;
3. reads both back and fails on a mismatch.

Who sees the Space's content is then decided by role files (permissions with the Space's scope, or company scope) and Space membership (users file; Space members hold `VIEW` through the Space's own roles). Images and files of the Space's items follow their item. Deploy the site file before the content files, so no item is created before the Space is closed.

`signedInView: true` writes Liferay's User defaults back and gives every item in the Space User `VIEW` again. Folders that already exist keep their User grant either way; they show only their names.

Liferay gives signed-in users every permission of the Guest role, so a Guest grant opens a closed Space's content to all of them: `guestView: true` and `signedInView: false` on the same Space are refused, and a content file refuses its own `guestView: true` in a closed Space.

### Space default permissions and roles

The site file never adds demo roles to a Space's default permissions (it only adds or removes Liferay's Guest and User roles, through `guestView` and `signedInView`). Liferay turns default permissions into grants on each single item when it is created: no file owns these grants, they don't change when the role changes, and they can't be taken away in one place. A role's access to a Space's content comes from its role file, as permissions with the Space's scope (or company scope), which Liferay checks when an item is read and which cover items created later. <!-- skill-rule space-site-management.no-role-default-permissions -->

## `designLibraries`

One entry per design library the site uses. A design library holds the custom fragment sets (deployed by the fragment-agent with `deploy_fragments.py`); pages of connected sites use them.

| Property | Required | Description |
| --- | --- | --- |
| `erc` | yes | Design library ERC, e.g. `ACME_DESIGN`. Each fragment set's `collection.json` names it as `designLibrary`. |
| `create` | no | `true` (default) or `false` (another site file creates it; this file only connects it). |
| `name`, `description` | created libraries | Text values in the site's languages. |
| `connectedSites` | no | `[{"site": "<site ERC>"}]`: the sites whose pages use the library's fragments. Default: only this file's site. |

On a Liferay without design libraries (the 2026.Q1 LTS) the script prints a note and skips this section: fragments go into the Global site there, which every site can use (create-fragment skill), and Style Books into each site in `connectedSites` (style-book-creation skill). Keep the section in the file, with its `connectedSites`; on a release with design libraries the same file creates them.

## Behavior

- Running the same file again updates the site and its Spaces in place; nothing is duplicated. With `guestView` or `signedInView`, a second run grants nothing and leaves the default permissions as they are; with `signedInView: false` it takes User off items that were created in the meantime with an older default.
- A Space's type is always `Space`; a design library's is `DesignLibrary`. <!-- skill-rule space-site-management.space-type -->
- Success ends with `deployed and verified` and the site URL. Any other outcome is a failure: report the script's message.
