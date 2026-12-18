# Specification Guide: Roles & Permissions (`liferay/specs/roles/`)

A Roles & Permissions specification describes one custom role: its type, its name and title per language, and every permission it grants. Write one when the demo needs users to do more (or less) than Liferay's built-in roles allow, e.g. a "Claims Reviewer" who may update claim entries but not delete them. Who holds the role is not part of this spec: users and their role assignments belong in the Users & Accounts specification. <!-- covers user-permission-management.role-holders-in-users-file -->

Name the file after the role: `liferay/specs/roles/<slug>-spec.md`, e.g. `claims-reviewer-spec.md`. The administration-agent builds the role from this file alone, so write every value out. Roles are built before the users who hold them.

---

## Mandatory Markdown Structure

### Build Target
*   **Output:** `liferay/roles/<slug>/`, where the administration-agent writes the role file (`role.json`) it deploys.
*   **Depends on:** the custom objects and content structures the permissions refer to (by ERC), and the sites or spaces a regular role is limited to (by ERC). `None` when the role only uses built-in resources. <!-- covers user-permission-management.role-dependencies-first -->

### 1. Definition
*   **Role Type:** where the role applies: <!-- covers user-permission-management.role-types -->
    *   `regular`: instance-wide, assigned to a user directly.
    *   `site`: inside the sites where the user holds it.
    *   `organization`: inside the organizations where the user holds it.
    *   `account`: inside the accounts where the user holds it. Account roles are shared by all accounts; a role owned by a single account is not used.
    *   `space`: inside the spaces where the user holds it (Liferay stores it as role type `depot`).

    The type cannot change once the role is built. A role that needs a different type is a new role with a new ERC and a new name. <!-- covers user-permission-management.role-type-fixed -->
*   **Name:** the system name, unique across all roles of the instance, in the default language, e.g. `Claims Reviewer`. Workflow tasks and assignments refer to the role by this name and by its ERC. <!-- covers user-permission-management.role-name-unique -->
*   **ERC:** stable External Reference Code (uppercase letters, digits, `_`), e.g. `ROLE_CLAIMS_REVIEWER`. Never start it with `L_`: that prefix belongs to Liferay's built-in roles. <!-- covers user-permission-management.role-erc -->
*   **Title:** the displayed name per language the demo uses, e.g. `en-US: Claims Reviewer; de-DE: Schadenprüfer`.
*   **Description:** one sentence per language saying what holders of the role do.

### 2. Permissions
One row per resource: resource label, resource name, actions (Liferay action IDs, uppercase), and scope.
*   **Resource Name:** the exact Liferay resource name. For a custom object or content structure, write `object:<ERC>` (e.g. `object:ACME_CLAIM`): the builder looks up the object's resource names by its ERC, because they differ per instance. Common resources:

| Resource | Resource Name | Typical Actions |
| :--- | :--- | :--- |
| Entries of a custom object or content structure | `object:<ERC>` | `VIEW`, `UPDATE`, `DELETE`, `PERMISSIONS`, `ADD_DISCUSSION`, `ADD_OBJECT_ENTRY` (add new entries), `DOWNLOAD_FILE` (download the entries' attachments). With `VIEW` or `ADD_OBJECT_ENTRY`, holders of a regular role can also read the object's picklists; no row needed. |
| Documents and files in a Space (images of CMS items, files of file types) | `com.liferay.document.library.kernel.model.DLFileEntry` | `VIEW`, `DOWNLOAD`, `UPDATE`, `DELETE`, with scope `space:<Space ERC>` (regular roles) or `own` (Space roles) |
| Tokens for custom elements that call a microservice | `com.liferay.oauth2.provider.model.OAuth2Application` | `VIEW`, `CREATE_TOKEN` (regular roles, scope `company`) | <!-- covers user-permission-management.oauth-token-row -->
| A custom element's widget (rarely needed, see below) | `widget:<client extension ERC>` | `VIEW`, `ADD_TO_PAGE`, `CONFIGURATION` | <!-- covers user-permission-management.widget-resource -->
| Control Panel / Applications menu access | `90` | `VIEW_CONTROL_PANEL` |
| An admin application | its portlet ID, e.g. `com_liferay_account_admin_web_internal_portlet_AccountEntriesAdminPortlet` | `ACCESS_IN_CONTROL_PANEL` |
| Account | `com.liferay.account.model.AccountEntry` | `VIEW`, `UPDATE`, `VIEW_USERS`, `ASSIGN_USERS`, `VIEW_ADDRESSES`, `MANAGE_ADDRESSES`, `VIEW_ACCOUNT_ROLES` |
| Organization | `com.liferay.portal.kernel.model.Organization` | `VIEW`, `MANAGE_ACCOUNTS`, `MANAGE_SUBORGANIZATIONS_ACCOUNTS` |
| Site | `com.liferay.portal.kernel.model.Group` | `VIEW`, `UPDATE`, `VIEW_MEMBERS`, `ASSIGN_MEMBERS` |
| Space | `com.liferay.depot.model.DepotEntry` | `VIEW`, `UPDATE` |
| Category | `com.liferay.asset.kernel.model.AssetCategory` | `VIEW`, `UPDATE`, `ADD_CATEGORY` |

*   **Scope:** only for `regular` roles: `company` (everywhere in the instance), or `site:<site ERC>` / `space:<space ERC>` to limit the permission to one site or space (one row per site or space). For site, organization, account and space roles write `own`: the permission applies inside the container where the user holds the role. <!-- covers user-permission-management.role-scope -->

Access to content is a rule, never a grant on single items: write one row per structure or object with the Space (`space:<ERC>`), site or `company` scope it applies in, e.g. "News Editor: `object:NEWS_ARTICLE`, `VIEW`, `UPDATE`, scope `space:NEWSROOM`". Liferay checks it whenever an item is read, so it covers items created later, and it is withdrawn in one place. Never ask for grants on single items, entries, documents or a Space's default permissions for a custom role. Every signed-in user views a Space's content anyway unless its site spec says Signed-in Users `roles only`: a `VIEW` row only restricts who sees content in such a Space. Page access belongs to the page specs, not here: a role with `VIEW` on pages (`com.liferay.portal.kernel.model.Layout`) sees every page, restricted ones included. <!-- covers user-permission-management.content-access-rules --> <!-- covers user-permission-management.no-page-access-in-role -->

List only what the role adds. Permissions every signed-in user already has (the built-in User and Site Member roles) need no row. Two are easy to miss because the admin never notices them: a persona who uses a custom element that calls a microservice needs the token row, and a persona who opens an object's attachments needs `DOWNLOAD_FILE` on that object. Picklists need no row in a regular role: `VIEW` or `ADD_OBJECT_ENTRY` on an object includes reading its picklists. A site, organization, account or Space role cannot grant that (Liferay checks picklists outside any site): when such a role's holders use an object with picklist fields, give them a regular role that may view or add its entries as well. Custom element widgets need no row: guests and members see them on every page that places them, and every signed-in user may add them to a page they can edit; what a widget shows depends on the permissions on its data. <!-- covers user-permission-management.only-added-permissions --> <!-- covers user-permission-management.oauth-token-row --> <!-- covers user-permission-management.attachments-download-file --> <!-- covers user-permission-management.picklists-regular-role --> <!-- covers user-permission-management.widget-no-row -->

### 3. Workflow Tasks
The workflow task nodes this role is assigned to, by workflow definition name and task name, or `None`. The role type must match the content: a site role for site content, a space role for content in a space, a regular role for company-scoped objects. The workflow itself is built from its Workflow specification; this list only ensures the role grants what the reviewers need to open the item (usually `VIEW` and `UPDATE` on its object).

### Demo Requirements
Concrete outcomes the demo relies on, e.g. "a holder of this role sees the Approve action on claim entries", "a holder can open the Claims application in the Applications menu but cannot delete a claim", "a holder cannot see entries of the Internal Notes object".
