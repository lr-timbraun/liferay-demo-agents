# Users File Reference

A users file describes organizations, accounts, user groups, users, and every membership and role assignment between them. `scripts/deploy_users.py` creates or updates everything by external reference code, adds the memberships, and verifies the result, including that every user can log in with the demo password. Write the file to `liferay/users/<slug>/users.json`; the example is `templates/users.json`.

Items are created in the order organizations, accounts, user groups, users, memberships, so one file is complete on its own. Roles, sites and Spaces it refers to must be deployed first (role files, site files). <!-- skill-rule user-permission-management.same-file-references --> <!-- skill-rule user-permission-management.dependencies-first -->

## Top level

| Property | Required | Description |
| --- | --- | --- |
| `password` | yes | The shared demo password of every user: at least 8 characters with letters and digits (the script refuses less; Liferay's own password policy checks nothing). | <!-- skill-rule user-permission-management.demo-password -->
| `defaultLanguage` | no | Language of users without their own, e.g. `en-US` (default). | <!-- skill-rule user-permission-management.bcp47-languages -->
| `organizations`, `accounts`, `userGroups`, `users`, `memberships` | no | Lists, described below. |

Login behavior (no password change at first login, no terms of use, no reminder question) is set by the LDM instance; the script checks that every user can log in. <!-- skill-rule user-permission-management.login-behavior -->

## `organizations`

Parents before children. <!-- skill-rule user-permission-management.org-parent-order -->

| Property | Required | Description |
| --- | --- | --- |
| `erc` | yes | Organization ERC (uppercase letters, digits, `_`). |
| `name` | yes | Name. |
| `parent` | no | ERC of an organization listed earlier. |
| `country` | no | ISO 3166 alpha-2 code, e.g. `DE`. | <!-- skill-rule user-permission-management.country-alpha2 -->
| `region` | no | Region code within the country, e.g. `BY`. |
| `description` | no | What the organization stands for. |

## `accounts`

| Property | Required | Description |
| --- | --- | --- |
| `erc` | yes | Account ERC. |
| `name` | yes | Company or person name. |
| `type` | no | `business` (default) or `person`. A person account's user who buys gets the account roles `L_ACCOUNT_ADMINISTRATOR` and `L_BUYER` in its `account` membership: Liferay creates an order for a person account only for a user who may update that account, and Buyer alone answers every add to cart with 403 (verified on 2026.Q4.3). A new person account is created by that user (the member with `L_ACCOUNT_ADMINISTRATOR`), because Liferay's order lists name a person account after the user who created it. A person account has exactly one user, in its `account` memberships: Liferay refuses a second one (HTTP 500), and without one the account would be created by the administrator (verified on 2026.Q4.3). | <!-- skill-rule user-permission-management.account-type --> <!-- skill-rule user-permission-management.person-account-buyer --> <!-- skill-rule user-permission-management.person-account-one-user -->
| `description`, `taxId` | no | Text. |
| `domains` | no | Email domains, e.g. `["alpine-logistics.com"]`. Regular domains only: Liferay rejects reserved endings such as `.example`. | <!-- skill-rule user-permission-management.account-domains -->
| `parent` | no | ERC of an account listed earlier. |
| `organizations` | no | ERCs of organizations in this file. |
| `addresses` | no | List of addresses: `erc`, `name`, `type` (`billing`, `shipping`, `billing-and-shipping`), `street`, `postalCode`, `city`, `region` (optional code), `country` (alpha-2), and `defaultBilling` / `defaultShipping` (`true` on at most one address each). | <!-- skill-rule user-permission-management.address-types -->

## `accountGroups`

`erc`, `name`, `description`, and `accounts` (account ERCs from this file). Commerce price lists and discounts target account groups by ERC.

## `userGroups`

`erc`, `name`, `description`. Users join them through memberships of type `userGroup`.

## `users`

| Property | Required | Description |
| --- | --- | --- |
| `erc` | yes | User ERC. |
| `givenName`, `familyName` | yes | Realistic names, never "Test". | <!-- skill-rule user-permission-management.realistic-names -->
| `email` | yes | Lowercase, on the demo's regular domain (`firstname.lastname@<domain>`). Unique per user. | <!-- skill-rule user-permission-management.user-email -->
| `screenName` | yes | Lowercase letters, digits, `.`, `_`, `-`, e.g. `anna.berger`. | <!-- skill-rule user-permission-management.screen-name -->
| `jobTitle` | no | Job title. |
| `language` | no | e.g. `de-DE`. |
| `image` | no | Profile image file, relative to the users file (e.g. `anna-berger.jpg`). A missing file is a warning, not an error. |
| `birthDate` | no | Date of birth, e.g. `1985-04-12`. |
| `addresses` | no | The user's own postal addresses: `[{"erc", "type", "street", "street2", "postalCode", "city", "region", "country", "primary"}]`. `type` is `personal` (default), `business` or `other`; `country` is a two-letter code (`DE`), `region` a region code; at most one is `primary`. Every run replaces the user's addresses with these. |

## `memberships`

One row per user (or user group) and container. `roles` are role ERCs, built-in (`L_...`) or from role files.

| `type` | `container` | `roles` |
| --- | --- | --- |
| `regular` | none | Regular roles (at least one). | <!-- skill-rule user-permission-management.regular-membership -->
| `site` | Site ERC | Site roles; empty means plain membership (`L_SITE_MEMBER`). Any site role also makes the user a member. |
| `space` | Space ERC | Space roles; default `L_ASSET_LIBRARY_MEMBER`. Also allowed for a `userGroup` instead of a `user`. |
| `organization` | Organization ERC from this file | Organization roles (optional), e.g. `L_ORGANIZATION_ADMINISTRATOR`. |
| `account` | Account ERC from this file | Account roles (optional), e.g. `L_ACCOUNT_ADMINISTRATOR`, `L_BUYER`. Without roles the user reads the account and its users like `L_ACCOUNT_MEMBER`, whose only permission that is; buying needs `L_BUYER`. |
| `userGroup` | User group ERC from this file | None. | <!-- skill-rule user-permission-management.user-group-no-roles -->

Each row names `user` (an email from `users`) or, for Space memberships only, `userGroup` (an ERC from `userGroups`). <!-- skill-rule user-permission-management.user-group-space-only -->

## Behavior

- Running the same file again updates everything in place. Memberships and roles are only added, never removed: to take one away, remove it in Liferay.
- The password is only set when the demo login does not work yet, because Liferay refuses setting the current password again.
- A new person account is created by its person: the script gives the user a role with *Add Account* for that one call and removes the role right after. Liferay keeps an account's creator for good, so a person account created earlier by the admin keeps showing the admin's name in order lists; the script warns about it. Give such an account a new ERC to have it created again by its person.
- After the memberships, the script signs in as each user with regular roles and checks the company-scoped objects those roles may view: the user must list the entries the administrator sees (for a CMS content structure: in each Space where the administrator sees items), and where a role has `DOWNLOAD_FILE`, an entry with an attachment must carry its download link. Where a role may view or add an object's entries, the user must also read the picklists of its fields. A role without the permission fails the deploy here, because roles are deployed before their users exist. When the administrator's own read of a list fails, the script prints a note that the check could not run instead of failing.
- Success ends with `deployed and verified`. Any other outcome is a failure: report the script's message.
