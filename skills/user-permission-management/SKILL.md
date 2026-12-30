---
name: user-permission-management
description: Creates or updates Liferay roles with exact permissions, and organizations, accounts (with addresses), user groups, demo users and all their site, Space, organization, account and role memberships, from role and users files deployed and verified by scripts.
---

# Skill: Roles, Users and Accounts

## Description
Two file types, each deployed and verified by a script:
- A **role file** (`liferay/roles/<slug>/role.json`) describes one role and its permissions; `scripts/deploy_role.py` makes the role's permissions match the file exactly.
- A **users file** (`liferay/users/<slug>/users.json`) describes organizations, accounts, user groups, users and every membership and role assignment; `scripts/deploy_users.py` creates them and checks that every user can log in.

Both match everything by external reference code, so running a file again updates in place.

## STRICT EXECUTION PROTOCOL (MANDATORY READS)

Read the reference and example for the file you write:
- Roles & Permissions spec: **[references/ROLE_FILE_REFERENCE.md](references/ROLE_FILE_REFERENCE.md)**, examples **[templates/role.json](templates/role.json)** and **[templates/site-role.json](templates/site-role.json)**.
- Users & Accounts spec: **[references/USERS_FILE_REFERENCE.md](references/USERS_FILE_REFERENCE.md)**, example **[templates/users.json](templates/users.json)**.

Never create roles, users, accounts or memberships with hand-written API calls: Liferay ignores the ERC in the path when creating, replaces whole accounts on update, only adds role permissions, and identifies Space roles by name. The scripts handle all of this.

## Workflow

1. **Write the file** from the specification: every ERC, name, email, address and role exactly as the spec states.
2. **Profile images (users file):** when the spec describes a portrait, generate it with the `generate-images` skill (square, 1K, compressed JPEG) and save it next to the users file under the name the spec gives.
3. **Validate offline:**
   ```
   python <skill_dir>/scripts/deploy_role.py liferay/roles/<slug>/role.json --check
   python <skill_dir>/scripts/deploy_users.py liferay/users/<slug>/users.json --check
   ```
   Fix every reported problem; the scripts list them all at once.
4. **Deploy** (from the workspace root), the same commands without `--check`. Success ends with `deployed and verified`. Any other outcome is a failure: report the script's message, do not work around it with manual API calls.

Roles, sites and Spaces a users file refers to must be deployed before it; the script stops and names what is missing. After deploying, the users script signs in as each user and checks the objects their roles may view, CMS content structures per Space (the download links where a role may download attachments, and the picklists of objects a role may view or add entries of): a failure there means a role file lacks a permission.

**Read-only check:** `--verify` (either script) validates the file, then reads every item back and compares it with the file the same way a deploy's read-back does, and writes nothing. For a role: its name, type, title, description and the exact permissions in company, site, Space and own scope. For a users file: organizations (name, description, parent, country and region), accounts (name, type, description, tax ID, domains, organizations, parent, addresses and default addresses), account groups with their accounts, user groups, users (names, email, screen name, job title, language, birth date, addresses) and every membership with its roles. It prints each difference (item, field, the value found and the value expected) and exits 1 when anything differs or is missing; when everything matches it ends with `Nothing was changed.` Ids, dates and keys Liferay sets itself, profile images and grants on single items are not compared; memberships, roles and account addresses that Liferay holds beyond the file are not reported, since a deploy only adds them. `--verify` never signs in as the users and never checks the demo password; the object access check runs only after a deploy.

A role's access to content comes from Space-, site- or company-scoped rows in its role file, never from grants on single items. When the role script lists per-item grants on content (documents, object or CMS entries), report them; `--remove-item-grants` removes them once the file's rows cover the access, and never touches page permissions ([ROLE_FILE_REFERENCE.md](references/ROLE_FILE_REFERENCE.md#access-to-content-comes-from-rules-never-from-grants-on-single-items)).

## Available Resources
- Scripts: `scripts/deploy_role.py`, `scripts/deploy_users.py`
- File formats: `references/ROLE_FILE_REFERENCE.md`, `references/USERS_FILE_REFERENCE.md`
- Examples: `templates/role.json`, `templates/site-role.json`, `templates/users.json`
