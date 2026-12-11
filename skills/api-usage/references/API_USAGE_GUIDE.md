# Guide: Liferay Headless REST API Integration

Headers, authentication and endpoints for calling Liferay's headless REST APIs.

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
