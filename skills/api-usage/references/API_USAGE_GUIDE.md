# Guide: Liferay Headless REST API Integration

Headers, authentication, endpoints and verified pitfalls (finding one object entry, uploading documents, CMS items in widgets, checking file links) for calling Liferay's headless REST APIs.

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

## 8. CMS Items in Widgets

Custom elements and fragments that list or show CMS content (items of a content structure or file type in a Space) call `/o/c/<plural>` like any object. Five things differ. Verified on 2026.Q4.3:

- **REST name from the ERC.** <!-- skill-rule api-usage.cms-rest-name --> `<plural>` is the structure's ERC without underscores, in lower case and made plural the way Liferay does it (`s` gets `es`, a final `y` becomes `ies`, anything else gets `s`): `ACME_NEWS_ARTICLE` is `/o/c/acmenewsarticles`, `ACME_NEWS` is `/o/c/acmenewses`, `ACME_CATEGORY` is `/o/c/acmecategories`. Never derive it from the structure's display name (`News Article` is not `/o/c/newsarticles`): that path answers 404. `deploy_custom_element.py` and `deploy_fragments.py` warn about a call with one of the workspace's Spaces as scope whose name is none of the workspace's structures. Verified on 2026.Q1.16.

- **Lists per Space, never per site.** <!-- skill-rule api-usage.cms-lists-per-space --> List a structure's items with a Space as scope, `/o/c/<plural>/scopes/<Space ERC>/approved`, for every user: guests, personas and administrators alike. Never use the site as scope (its ERC, `scopeGroupId`, `Liferay.ThemeDisplay.getScopeGroupId()`). A list that spans several Spaces makes one call per Space and merges the results. The reason is a Liferay bug (#499): with a site as scope, a user who may view the items in one connected Space but not in every Space connected to the site gets an empty list. Most sites have such a Space (the design library, or a Space for internal content). An administrator sees every item either way, so an admin's check does not show the problem: check a list as a guest or a persona. `deploy_custom_element.py` and `deploy_fragments.py` warn about a call to one of the workspace's CMS structures whose scope is a site. Site-scoped objects (business records) are listed per site as before; Collections and Collection Displays on pages are not affected (page-creation skill).

- **Edit link.** Link an "Edit" button to `/c/cms/edit_content_item?objectEntryId=<id>&redirect=<URL-encoded page to return to>`, the same URL the CMS's own lists use. It needs only the entry's `id` and works for content structures and file types. Liferay forwards it to `/web/cms/e/c_<object name in lower case>/<classNameId>/<id>`; don't build that form yourself: the `classNameId` differs per database (`GET /o/c/<plural>/<id>?nestedFields=systemProperties.objectDefinitionBrief` gives it as `systemProperties.objectDefinitionBrief.classNameId`), and on a structure deployed shortly before, that form answers 404 until `edit_content_item` has opened one of its items. Any other number in place of the `classNameId` (the object definition id, for example) answers 404 as well.
- **DELETE moves to the Recycle Bin.** The first `DELETE /o/c/<plural>/<id>` answers 204 and moves the item to the CMS Recycle Bin: lists leave it out, but `GET` by id or by ERC still answers 200, with `status` `{"code": 8, "label": "in-trash"}`. Code that deletes and then checks must look at `status.code`, not at the HTTP status. A second `DELETE` removes the item; then `GET` answers 404.
- **Images for guests.** An image or attachment field has `link.href` and `fileURL`. For a guest `link.href` is empty (`""`) even when the guest may see the file, while `fileURL` (absolute, with `imageThumbnail=1`; the image opens without it too) opens. Widgets that show images to guests use `fileURL`. An empty `link.href` doesn't mean the guest lacks a permission. Which items guests may see at all is set by the structure's `guestView` (liferay-content skill).

```js
const response = await Liferay.Util.fetch(`/o/c/acmenewsarticles/scopes/${spaceErc}/approved`);   // ACME_NEWS_ARTICLE
const {items} = await response.json();
for (const item of items) {
  const image = item.heroImage?.fileURL;   // never item.heroImage.link.href: empty for guests
  const edit = `/c/cms/edit_content_item?objectEntryId=${item.id}&redirect=${encodeURIComponent(location.pathname)}`;
}
```

## 9. Checking `/documents/...` Links

File URLs (`link.href`, `fileURL`, `contentUrl`) start with `/documents/...`. That servlet ignores Basic authentication and answers as a guest. A script or test that checks such a link with the admin's Basic auth header gets Liferay's HTML 404 page for any file guests may not download, although a signed-in admin opens the same URL. Verified on 2026.Q4.3: an image field's `link.href` answered 404 to Basic auth and the image to the admin's browser session.

Check a file in one of two ways:
- **Its bytes:** `GET /o/headless-delivery/v1.0/documents/<id>?nestedFields=contentValue`, with the field's `id`, returns the file Base64-encoded in `contentValue`. This takes Basic auth.
- **The link as users meet it:** open the URL in a browser session of the persona (browser-use skill). A request without a session tells you what guests get, nothing more.
