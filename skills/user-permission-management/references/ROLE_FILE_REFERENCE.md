# Role File Reference

A role file describes one role and every permission it grants. `scripts/deploy_role.py` creates or updates the role by external reference code, makes its company-, site- and own-scoped permissions match the file exactly (it removes those Liferay still holds beyond the file; permissions on single items are left alone), and verifies them. Write the file to `liferay/roles/<slug>/role.json`; examples are `templates/role.json` (regular) and `templates/site-role.json`.

## Properties

| Property | Required | Description |
| --- | --- | --- |
| `erc` | yes | Role ERC: uppercase letters, digits, `_`. Never `L_...` (Liferay's built-in roles). |
| `type` | yes | `regular` (instance-wide), `site`, `organization`, `account` (shared by all accounts) or `space`. A role's type cannot change once it exists. |
| `name` | yes | Unique system name, e.g. `Claims Reviewer`. |
| `title` | yes | Display name per language: `{"en-US": "Claims Reviewer", "de-DE": "Schadenprüfer"}`. |
| `description` | no | One sentence per language. |
| `permissions` | no | List of permission rows (below). Leave out what every signed-in user already has (User, Site Member). |

## Permission rows

| Property | Description |
| --- | --- |
| `resource` | The resource name, e.g. `90` (Control Panel / Applications menu access), or `object:<object ERC>` for a custom object or CMS content structure. The script turns `object:` into Liferay's two resources: entry actions (`VIEW`, `UPDATE`, `DELETE`, `PERMISSIONS`, `ADD_DISCUSSION`) go to the definition's class name, `ADD_OBJECT_ENTRY` goes to the add-entry resource. |
| `actions` | Action ids, e.g. `["VIEW", "UPDATE", "ADD_OBJECT_ENTRY"]`, or `["VIEW_CONTROL_PANEL"]` for resource `90`. |
| `scope` | Regular roles: `company` (default; everywhere), `site:<site ERC>` or `space:<space ERC>` (one row per site or Space). Site, organization, account and Space roles: `own` (default; the permission applies where the user holds the role). |

Sites, Spaces and objects named in the file must be deployed first; the script stops with a message otherwise.

## Behavior

- Running the same file again updates the role; permissions removed from the file are removed from the role.
- Permissions on single items (individual scope), such as VIEW on one page that the page script grants, are not part of the role file: the script never removes them and does not report them as unexpected.
- Who holds the role is set in the users file, not here.
- Success ends with `deployed and verified`. Any other outcome is a failure: report the script's message.
