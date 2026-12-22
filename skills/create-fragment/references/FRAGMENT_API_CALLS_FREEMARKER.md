# Calling Liferay APIs from a Fragment Template (restClient)

A fragment template reads Liferay data server-side with `restClient`. Everything here was verified on 2026.Q4.2.

Use it only for data the page cannot map. Content items and object entries that a page shows in a Collection Display or a display page template reach the fragment as mapped editables (page-creation skill), with no API call. `restClient` is for anything else: counts, the signed-in user's own records, lookups.

## How restClient Behaves

- **Paths start after `/o`:** `restClient.get("/c/tickets")`, `restClient.get("/headless-admin-user/v1.0/my-user-account")`. A path with `/o` (`"/o/c/tickets"`) throws, and Liferay replaces the whole fragment with "FreeMarker syntax is invalid ... RESTClient.get(String) threw an exception". `deploy_fragments.py` refuses `/o/` paths.
- **It returns parsed JSON:** the result is a hash, ready to use (`tickets.items`, `tickets.totalCount`). No string parsing is needed.
- **It runs as the viewing user:** guests get what Guest may see, often an empty list (`items` with size 0, no error). Plan the guest view: show a sign-in hint or hide the block.
- **Errors break the fragment:** a failing call either throws or returns an error text instead of JSON (both seen on 2026.Q4.2, depending on the path and the page's language). A `!` default catches neither, and reading `.items` from a text breaks the fragment too. Wrap every call in `[#attempt]` and keep the result only when it is a hash, as in the pattern below.
- **Square-bracket syntax:** fragments use `[#assign ... /]`, `[#if]`, `[#list]`.

## The Pattern

```html
[#attempt]
  [#assign tickets = restClient.get("/c/tickets?filter=status eq 'open'&sort=dateCreated:desc&pageSize=5") /]
[#recover]
  [#assign tickets = {} /]
[/#attempt]
[#if !tickets?is_hash][#assign tickets = {} /][/#if]

<div class="acme-tickets">
  [#if (tickets.items)?has_content]
    <ul>
    [#list tickets.items as ticket]
      <li>
        <span>${(ticket.subject)!''}</span>
        <time>${(ticket.dateCreated?datetime.iso?string("dd.MM.yyyy"))!''}</time>
      </li>
    [/#list]
    </ul>
  [#else]
    <p>No open tickets.</p>
  [/#if]
</div>
```

- `(tickets.items)?has_content` is false for an empty list, a missing key and a failed call alike.
- Read every field with a default: `${(ticket.subject)!''}`. Parentheses make the default cover the whole chain: `${(ticket.creator.name)!''}`.
- Ask only for what you show: `?fields=id,subject,dateCreated` makes the response smaller.

## Common Paths

| Data | Path |
|---|---|
| Object entries | `/c/<plural name>` (e.g. `/c/tickets`), with `filter`, `sort`, `pageSize`, `fields` |
| One object entry | `/c/<plural name>/<id>` or `/c/<plural name>/by-external-reference-code/<erc>` |
| The signed-in user | `/headless-admin-user/v1.0/my-user-account` (a guest gets the guest user) |

Look up other paths and their fields in the API explorer at `/o/api` on the instance.

## Dates

APIs return ISO dates (`2026-12-08T10:23:59Z`). Format them with `?datetime.iso?string("<Java date pattern>")`:

```html
${(ticket.dateCreated?datetime.iso?string("dd.MM.yyyy"))!''}        [#-- 08.12.2026 --]
${(ticket.dateCreated?datetime.iso?string("d MMMM yyyy"))!''}       [#-- 8 December 2026 --]
```

Wrap the expression in parentheses with a default: an entry without the date would otherwise break the fragment.

## The Signed-In User

`themeDisplay` gives the user without an API call: `themeDisplay.isSignedIn()`, `themeDisplay.getUser().getFirstName()`, `themeDisplay.getUser().getFullName()`. Use `restClient` only for data `themeDisplay` does not have.
