# Guide: Liferay Headless REST API Integration

Headers, authentication, endpoints and verified pitfalls (finding one object entry, uploading documents) for calling Liferay's headless REST APIs.

---

## 1. Authentication

How a request authenticates depends on who sends it:

| Caller | Authentication |
|---|---|
| Custom element calling Liferay | `Liferay.Util.fetch(path, options)`: sends the session cookie and the CSRF token (`x-csrf-token`), so the request runs as the signed-in user. No OAuth application, no bearer token. |
| FreeMarker template (fragment, widget template) | `restClient`: runs as the user viewing the page. |
| Custom element calling a microservice | `OAuth2Client` with the service's user agent application. |
| Microservice called by Liferay or a custom element | The caller's bearer token, passed on to Liferay. |
| Microservice job with no caller | A headless server application (client credentials). |
| LDA's deploy scripts | Basic authentication with the credentials in `.env`, read through `lda.env`. |

The OAuth cases are in **[OAUTH2_GUIDE.md](OAUTH2_GUIDE.md)**.

`Liferay.Util.fetch` returns the plain `Response`: check `response.ok` before `response.json()`.

## 2. Headers

```
Accept: application/json
Content-Type: application/json      (requests with a body)
Accept-Language: en-US              (optional: the language of localized fields)
```

---

## 3. Standard Endpoint Targets

*   **Structured content (web content):** `/o/headless-delivery/v1.0/sites/{siteId}/structured-contents`
*   **Custom objects:** `/o/c/{pluralObjectName}`, e.g. `/o/c/claims`
*   **Accounts:** `/o/headless-admin-user/v1.0/accounts`
*   **Workflow tasks:** `/o/headless-admin-workflow/v1.0/workflow-tasks/{id}/change-transition`

---

## 4. The Current Commerce Account

On a site with a commerce channel, browser code (fragment JavaScript, custom elements) reads the buyer's current account and the channel from `Liferay.CommerceContext`. Pass them as filters to the commerce delivery APIs. Sites without a channel have no `Liferay.CommerceContext`. Verified on 2026.Q4.2:

```javascript
const context = Liferay.CommerceContext;
if (context && context.account) {
  const accountId = context.account.accountId;       // also context.account.accountName
  const channelId = context.commerceChannelId;
}
```

---

## 5. Finding One Object Entry

Look an entry up by its external reference code: `GET /o/c/{pluralObjectName}/by-external-reference-code/{erc}`. Entries LDA creates all have ERCs, so pass the ERC to the code that needs the entry (a link's query parameter, a custom element property).

Object entries cannot be found by their friendly URL (the last part of their display page URL), verified on 2026.Q4.2:
- `filter=friendlyUrlPath eq '...'` answers 400 ("A property used in the filter criteria is not supported"), and `search` ignores the friendly URL. The object API has no path by friendly URL.
- The friendly URL is the entry's title field turned into a URL (`Hardware` becomes `hardware`), or the ERC when the object has no title field.

Never page through all entries to compare friendly URLs. When only the title is known, filter on the title field (`filter=name eq 'Hardware'`); otherwise pass the ERC.

## 6. Uploading Documents

`POST /o/headless-delivery/v1.0/sites/{siteId}/documents` takes multipart form data: a `document` part with the JSON (`title`, `viewableBy`, ...) and a `file` part. From a custom element, send a `FormData` body with `Liferay.Util.fetch` and no `Content-Type` header (the browser sets it). Verified on 2026.Q4.2:

- **File names are unique per folder.** A second upload with the same file name answers 409 ("A document already exists with file name ..."), even with another title. Give every upload a unique file name, e.g. the entry's ERC or a timestamp before the original name.
- **`viewableBy` decides who else can open the file:**

| `viewableBy` | Owner | Other site members | Guests |
|---|---|---|---|
| not set (default) | yes | no (404) | no |
| `Owner` | yes | no (404) | no |
| `Members` | yes | yes | no |
| `Anyone` | yes | yes | the file URL (`contentUrl`) only; the documents API answers 403 to guests |

Set `Members` when colleagues (for example a reviewer) must open the file, `Anyone` when visitors who are not signed in must download it.

