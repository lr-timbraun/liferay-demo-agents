# Guide: Liferay Headless REST API Integration

Headers, authentication, endpoints and verified pitfalls (finding one object entry, uploading documents) for calling Liferay's headless REST APIs.

---

## 1. Authentication

How a request authenticates depends on who sends it:

| Caller | Authentication |
|---|---|
| Custom element calling Liferay | `Liferay.Util.fetch(path, options)`: sends the session cookie and the CSRF token (`x-csrf-token`), so the request runs as the signed-in user. No OAuth application, no bearer token. | <!-- skill-rule api-usage.liferay-util-fetch -->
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

Look an entry up by its external reference code: `GET /o/c/{pluralObjectName}/by-external-reference-code/{erc}`. Entries LDA creates all have ERCs, so pass the ERC to the code that needs the entry (a link's query parameter, a custom element property). <!-- skill-rule api-usage.erc-not-friendly-url -->

Object entries cannot be found by their friendly URL (the last part of their display page URL), verified on 2026.Q4.2:
- `filter=friendlyUrlPath eq '...'` answers 400 ("A property used in the filter criteria is not supported"), and `search` ignores the friendly URL. The object API has no path by friendly URL.
- The friendly URL is the entry's title field turned into a URL (`Hardware` becomes `hardware`), or the ERC when the object has no title field.

Never page through all entries to compare friendly URLs. When only the title is known, filter on the title field (`filter=name eq 'Hardware'`); otherwise pass the ERC.

## 6. Uploading Documents

`POST /o/headless-delivery/v1.0/sites/{siteId}/documents` takes multipart form data: a `document` part with the JSON (`title`, `viewableBy`, ...) and a `file` part. From a custom element, send a `FormData` body with `Liferay.Util.fetch` and no `Content-Type` header (the browser sets it). Verified on 2026.Q4.2:

- **File names and titles are unique per folder.** A second upload with the same file name answers 409 ("A document already exists with file name ..."), even with another title, and a second upload with the same title answers 409 too ("A document already exists with title ..."), even with another file name. Without `title`, Liferay uses the file name as the title. Verified on 2026.Q4.3 by uploading twice from the browser. Give every upload a unique file name and leave out `title` or make it unique as well, as in [Identifiers Created at Run Time](#7-identifiers-created-at-run-time):

```js
const id = crypto.randomUUID();
const form = new FormData();
form.append('document', JSON.stringify({viewableBy: 'Members'}));  // no title: Liferay uses the unique file name
form.append('file', file, `${id}-${file.name}`);                    // never form.append('file', file)
await Liferay.Util.fetch(`/o/headless-delivery/v1.0/sites/${siteId}/documents`, {method: 'POST', body: form});
```
- **`viewableBy` decides who else can open the file:**

| `viewableBy` | Owner | Other site members | Guests |
|---|---|---|---|
| not set (default) | yes | no (404) | no |
| `Owner` | yes | no (404) | no |
| `Members` | yes | yes | no |
| `Anyone` | yes | yes | the file URL (`contentUrl`) only; the documents API answers 403 to guests |

Set `Members` when colleagues (for example a reviewer) must open the file, `Anyone` when visitors who are not signed in must download it. <!-- skill-rule api-usage.upload-viewable-by -->

## 7. Identifiers Created at Run Time

Code that creates records while the demo runs (custom elements, fragment JavaScript, microservices) must give each record identifiers that cannot collide, so the same action works the second and the hundredth time, for every user. Liferay refuses a duplicate with 409 or 400, usually only on the second try, which a single test run never sees.

| Identifier | Rule |
|---|---|
| Uploaded file name | A generated id before the original name: `` `${crypto.randomUUID()}-${file.name}` `` (Python `f"{uuid.uuid4()}-{name}"`, Java `UUID.randomUUID() + "-" + name`). Never the user's file name alone: Documents and Media refuses a second file with the same name in a folder. | <!-- skill-rule api-usage.unique-file-name -->
| Document title | Leave it out (Liferay uses the unique file name) or make it unique the same way, e.g. `` `${file.name} (${entryErc})` `` for one file per entry. Never a fixed text such as `"Receipt"`. | <!-- skill-rule api-usage.unique-document-title -->
| ERC of a new entry | Leave `externalReferenceCode` out (Liferay generates a UUID) or set `crypto.randomUUID()` / `uuid.uuid4()`. Never derive it from user input (a name, a title, an email): two users typing the same value collide, and the same user cannot submit twice. | <!-- skill-rule api-usage.generated-erc -->
| Folder per record | Name it after the record's ERC or id, never after a title users type. |

Read a record back by the id or ERC the create call returns, not by the name you sent. `deploy_custom_element.py` and `deploy_fragments.py` warn when code uploads a file under its original name (`form.append('file', file)` or `file.name` as the name).
