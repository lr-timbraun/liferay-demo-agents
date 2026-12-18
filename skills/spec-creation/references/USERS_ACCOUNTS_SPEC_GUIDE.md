# Specification Guide: Users & Accounts (`liferay/specs/users/`)

A Users & Accounts specification describes the people and business structures of a demo: organizations, accounts, user groups, the users themselves, and which sites, spaces, organizations and accounts each user belongs to with which roles. Its main purpose is the demo personas: the presenter logs in as them, so every persona must be able to do exactly what the demo shows. Roles themselves are defined in Roles & Permissions specifications; this spec only assigns them.

Name the file after the directory it describes: `liferay/specs/users/<slug>-spec.md`, e.g. `acme-directory-spec.md`. One spec per demo is the norm; split it (e.g. one per customer account) only when it becomes hard to read, and only into parts that do not refer to each other: parent accounts, account organizations, account groups and memberships may only name organizations, accounts, user groups and users of the same spec. The administration-agent builds everything from this file alone, so write every value out. <!-- covers user-permission-management.same-file-references -->

---

## Mandatory Markdown Structure

### Build Target
*   **Output:** `liferay/users/<slug>/`, where the administration-agent writes the users file (`users.json`) and the profile images it deploys.
*   **Depends on:** roles by ERC (custom roles from Roles & Permissions specs, built-in roles such as `L_SITE_ADMINISTRATOR`), sites by ERC and spaces by ERC that users join. Custom roles must be built before this spec. <!-- covers user-permission-management.dependencies-first -->

### 1. Directory Settings
*   **Email Domain:** the domain every demo email address uses, e.g. `acme-industries.com`. Use the prospect's domain or a believable one for the demo company; never `example.com`, `test.com` or `liferay.com`, and never a reserved ending such as `.example`, `.test`, `.invalid`, `.localhost` or `.local`. <!-- covers user-permission-management.user-email -->
*   **Default Language:** the language users get unless their row says otherwise, as a BCP 47 code, e.g. `en-US`, `de-DE`. <!-- covers user-permission-management.bcp47-languages -->
*   **Demo Password:** the one password all demo logins share, written out, e.g. `Northwind!2026`. At least 8 characters with letters and digits (the builder refuses less); 10 or more with upper and lower case, a digit and a symbol is better. Never `test`, `password` or the administrator's password. <!-- covers user-permission-management.demo-password -->
*   **Login Behavior:** demo users sign in straight to the site: no password change at first login, terms of use already accepted, no password reminder question. The LDM instance already behaves this way; the builder only checks that every user can sign in with the Demo Password. Never ask for changes to the instance's password policy. <!-- covers user-permission-management.login-behavior -->

### 2. Organizations
Every ERC in this spec (organizations, accounts, addresses, account groups, user groups, users) is uppercase letters, digits and `_`, e.g. `ACC_HOFFMANN_LOGISTIK`; only built-in roles start with `L_`.

One row per organization, parents before children: name, ERC, parent organization ERC (`-` for a top-level one), country (ISO 3166-1 alpha-2, e.g. `DE`), region code (e.g. `BY`, or `-`), and a one-line description of what it stands for (region, branch, department). Organizations model the internal structure (sales regions, branches, partner networks). Leave the section as `None` when the demo does not show them. <!-- covers user-permission-management.org-parent-order --> <!-- covers user-permission-management.country-alpha2 -->

### 3. Accounts
One block per account:
*   **Name / ERC:** e.g. `Hoffmann Logistik GmbH` / `ACC_HOFFMANN_LOGISTIK`.
*   **Type:** `business` (a company with several users) or `person` (a single private customer; exactly one user, never more or none). <!-- covers user-permission-management.account-type --> <!-- covers user-permission-management.person-account-one-user --> A person account's user who shops holds the account roles Account Administrator and Buyer on it; Buyer alone cannot place orders for a person account. <!-- covers user-permission-management.person-account-buyer -->
*   **Description, Tax ID, Email Domains:** the account's domains are the email domains of its users, e.g. `hoffmann-logistik.de`. Account users may have emails on the account's domain instead of the Email Domain above. Use regular domains: Liferay rejects reserved endings such as `.example`, `.test`, `.invalid`, `.localhost` and `.local`. <!-- covers user-permission-management.account-domains -->
*   **Parent Account:** ERC, or `-`.
*   **Organizations:** ERCs of the organizations that manage the account, or `-`.
*   **Addresses:** one row per address: address ERC, name, type (`billing`, `shipping` or `billing-and-shipping`), street, postal code, city, region code, country (alpha-2), default billing / default shipping. <!-- covers user-permission-management.address-types -->

Leave the section as `None` when the demo has no accounts.

**Account Groups:** one row per account group the demo's prices, discounts or catalog rules target: name, ERC, description, and the account ERCs it contains (e.g. `Gold Partners`: `ACME_ACC_ALPINE`, `ACME_ACC_NORDIC`). Commerce Catalog specs refer to them by ERC.

### 4. User Groups
One row per user group: name, ERC, description, and the space memberships of the group with its space roles (space ERC + role ERCs), if any. Use user groups for cross-cutting teams (e.g. "Content Editors"). Members are assigned in section 6. <!-- covers user-permission-management.user-group-space-only -->

### 5. Users
One row per user: ERC (uppercase, e.g. `USR_ANNA_BERGER`), given name, family name, email address, screen name (lowercase, e.g. `anna.berger`), job title, language (BCP 47, e.g. `de-DE`), and a profile image. Mark each **demo persona** (a user the presenter logs in as) with its role in the story, e.g. "Buyer at Hoffmann Logistik: reorders spare parts". Further users that only fill lists or data get `-`. <!-- covers user-permission-management.screen-name -->
*   **Names:** realistic, matching the demo's country and industry, varied in gender and background. Never "Test User", "Demo Admin", or numbered names. <!-- covers user-permission-management.realistic-names -->
*   **Emails:** `firstname.lastname@<domain>`, on the Email Domain or the user's account domain. Unique per user. <!-- covers user-permission-management.user-email -->
*   **Profile Image:** a file name under `liferay/users/<slug>/images/` and a one-line portrait description (age, look, setting), e.g. `anna-berger.jpg`: "woman in her 40s, short dark hair, warehouse office background, friendly business portrait". Personas always have one; for other users it may be `-`.

All users get the Demo Password and the Login Behavior from section 1.

### 6. Memberships & Role Assignments
One row per user and container: user email, container type (`regular` for instance-wide roles, `site`, `space`, `organization`, `account` or `user group`), container ERC (`-` for `regular`), and the role ERCs the user holds there.
*   Roles per container type: `regular` needs at least one role. `site` and `space` may write `-` for plain membership (Site Member, Space Member). `organization` and `account` may write `-` for plain membership; a plain account member sees the account and its users, the same as with Account Member (`L_ACCOUNT_MEMBER`). `user group` is always `-`: user groups have no roles. <!-- covers user-permission-management.regular-membership --> <!-- covers user-permission-management.user-group-no-roles -->
*   Site, space, organization and account roles only apply inside the container in the same row; a user always becomes a member of the container first.
*   Account roles: `L_BUYER` for users who place orders (on a person account together with `L_ACCOUNT_ADMINISTRATOR`), `L_ACCOUNT_ADMINISTRATOR` for users who manage the account, or a custom account role.
*   Space roles: `L_ASSET_LIBRARY_MEMBER` (shown as Space Member), `L_ASSET_LIBRARY_CONTENT_REVIEWER`, `L_ASSET_LIBRARY_ADMINISTRATOR`, or a custom space role.
*   Name only roles that exist when the builder runs: built-in ones by their `L_` ERC, custom ones by the ERC their Roles & Permissions spec defines. <!-- covers user-permission-management.dependencies-first -->

### Demo Requirements
Concrete outcomes the demo relies on, e.g. "`anna.berger@acme-industries.com` logs in with the Demo Password and lands on the site without any prompt", "`markus.weber@hoffmann-logistik.de` sees only the Hoffmann Logistik account in the account selector", "the Sales Bavaria organization has exactly 4 users".
