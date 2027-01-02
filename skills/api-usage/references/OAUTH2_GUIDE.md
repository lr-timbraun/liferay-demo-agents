# Guide: OAuth2 for Client Extensions

Which authentication a client extension uses, and how: custom elements calling Liferay or a microservice, Liferay calling a microservice, and a microservice calling Liferay. This is the shared reference for the `create-custom-element` and `liferay-microservices` skills.

Sources: Liferay's source (`oauth2-provider-service` and `oauth2-provider-web`, `frontend-js-web`'s `fetch.es.js`, `portal-catapult-impl`, `client-extension-util-spring-boot3`, the workspace plugin's `client-extension.schema.json`), the sample workspace (`liferay-sample-custom-element-2`, `liferay-sample-etc-spring-boot`), and live checks on Liferay 2026.Q4 with LDM.

## Which one

| Caller → called | Authentication | OAuth application |
|---|---|---|
| Custom element → Liferay's own APIs | `Liferay.Util.fetch`: the user's session and CSRF token | None |
| Custom element → microservice | `OAuth2Client` from `@liferay/oauth2-provider-web/client`: a token for the signed-in user | `oAuthApplicationUserAgent` |
| Liferay → microservice (object action, workflow action, validation, notification) | Liferay sends a token: the triggering user's for object actions, the task's current assignee's for workflow actions (when that is a user), `default-service-account`'s for validation rules (the liferay-microservices skill's guide, "Whose token it is") | `oAuthApplicationUserAgent` |
| Microservice → Liferay, a step the caller may do | The caller's token, passed on unchanged: Liferay sees the same user | (the caller's) |
| Microservice → Liferay, a privileged step the caller may trigger but not do | The service's own token (client credentials, as its service user), after the service checked that the caller may trigger the step | `oAuthApplicationHeadlessServer` |
| Microservice → Liferay, with no caller (scheduled or background job) | Client credentials, as the service user | `oAuthApplicationHeadlessServer` |

Which of the first two a step uses is the decision rule in the liferay-microservices skill's MICROSERVICE_GUIDE.md, "Whose token for which step".

OAuth applications are declared in the **microservice's** project, next to the service that receives the tokens. A custom element that calls the service uses the service's application by its ERC: one application serves both the browser and Liferay. `customElement` has no OAuth property: `oAuth2ApplicationExternalReferenceCode` belongs to `objectAction`, `workflowAction`, `objectValidationRule` and `notificationType`. <!-- skill-rule api-usage.microservice-user-agent-app -->

## `Liferay.Util.fetch` (no OAuth application)

For a custom element calling Liferay's own REST APIs (`/o/headless-*`, `/o/c/<objects>`):

- A path that starts with `/` gets the portal's path context prepended.
- On same-origin requests it adds the `x-csrf-token` header (`Liferay.authToken`) and sends the session cookie (`credentials: 'include'`). It never adds a bearer token, and it never refreshes anything: the request runs as the signed-in user, with that user's permissions. A guest gets the guest's permissions.
- It returns the plain `Response`: check `response.ok`, then call `response.json()`.
- Cross-origin requests get none of this. Use `OAuth2Client` for a microservice.

```js
const response = await Liferay.Util.fetch('/o/c/claims?pageSize=20');
if (!response.ok) {
    throw new Error(`GET /o/c/claims failed with HTTP ${response.status}`);
}
const {items} = await response.json();
```

## User agent application (`oAuthApplicationUserAgent`)

```yaml
acme-claims-actions-oaua:
    .serviceAddress: localhost:8000
    .serviceScheme: http
    name: ACME Claims Actions
    scopes:
        -   c_claim.everything
        -   Liferay.Headless.Admin.Workflow.everything
    type: oAuthApplicationUserAgent
```

- **`.serviceAddress`, `.serviceScheme`, `scopes`** are required. `name` defaults to the ERC; `description` and `privacyPolicyURL` are optional.
- **The home page URL** is `<.serviceScheme>://<.serviceAddress>` (a `homePageURL` property overrides it, but it's deprecated). It's the service's base address, and Liferay uses it twice:
  - Liferay calls an action at `<home page URL><resourcePath>`. A `resourcePath` that is an absolute URL (it contains `://`) is called as it is.
  - `OAuth2Client.fetch` sends requests only to URLs under the home page URL.
  Liferay publishes it as `<erc>.oauth2.home.page.uri`.
- **What Liferay creates:** a public client (no secret) with the authorization code grant with PKCE and the JWT bearer grant. It registers one redirect URI per virtual host of the instance, `<protocol>://<host>/o/oauth2/redirect`.
- **Who can get a token:** signed-in users whose role allows it. Liferay gives the application no role permissions, so only admins get a token until a **regular** role the users hold has `VIEW` and `CREATE_TOKEN` on `com.liferay.oauth2.provider.model.OAuth2Application` at company scope (`ROLE_FILE_REFERENCE.md` of the `user-permission-management` skill, "Permissions demo users often need"). Other users get HTTP 400 (`invalid_grant`). The token carries the user's identity and permissions, narrowed to the scopes. Object and workflow actions need no such permission: Liferay creates their token on the server. <!-- skill-rule api-usage.token-role -->

## Custom element → microservice

```js
import {FromUserAgentApplication} from '@liferay/oauth2-provider-web/client';

const client = await FromUserAgentApplication('acme-claims-actions-oaua');
const summary = await client.fetch('/claims/summary');
```

- **Import the module; keep it external in the bundle.** The import map resolves `@liferay/oauth2-provider-web/client` at runtime. Mark it external in the bundler (esbuild `--external:@liferay/oauth2-provider-web/client`, Vite `build.rollupOptions.external`).
- **`FromUserAgentApplication(erc)` is async.** It looks the application up with `GET /o/oauth2/application?externalReferenceCode=<erc>` and rejects when it doesn't exist.
- **Don't use the global `Liferay.OAuth2Client`.** It reads data that Liferay writes into the page only while a deprecation feature flag (`LPD-48862`) is on.
- **The user must be signed in, with a role that allows tokens** (see "Who can get a token"). The client gets its token in a hidden iframe (`prompt=none`), so a guest gets no token. Render the call only when `Liferay.ThemeDisplay.isSignedIn()`. <!-- skill-rule api-usage.guest-no-token -->
- **The page's origin must match a virtual host of the instance** (one of the redirect URIs), or the client rejects.
- **`client.fetch(url, options)`:**
  - a relative path is appended to the home page URL; an absolute URL outside it throws `This client only supports calls to <home page URL>`;
  - it adds `Authorization: Bearer <token>`;
  - a 2xx JSON response resolves to the **parsed body**; any other 2xx resolves to the `Response`;
  - a non-2xx response **rejects with the `Response`**: catch it and read `error.status`.
- The token is cached in session storage and fetched again silently when it expires.
- **The service must allow the page's origin (CORS).**
  - The Python template allows every origin whose host is one of the instance's domains (`com.liferay.lxc.dxp.domains`).
  - Liferay's Spring Boot library allows exactly `http://<domain>` and `https://<domain>`. Liferay can write the domains with a port (`test.demo:8080` or `test.demo:443`); the Spring Boot template's `InternalPortFix` drops it before the library reads the domains, so it allows `https://test.demo` (LDA #158, #558; checked on 2026.Q4.3).
- The service's route pattern (token check, JSON answer, when to use one): the liferay-microservices skill's MICROSERVICE_GUIDE.md, "Custom routes".

```js
try {
    const summary = await client.fetch('/claims/summary');
    setSummary(summary);
}
catch (error) {
    setError(error instanceof Response ? `HTTP ${error.status}` : error.message);
}
```

## One application for the browser and for Liferay

A custom element and Liferay's actions can share the service's user agent application. Both then need to reach the service:

- **Browsers** call it under the home page URL, so `.serviceAddress` must be an address the browser reaches.
- **Liferay** calls actions at the home page URL plus `resourcePath`, from inside its own server.

When the two can't use the same address, give each action an absolute `resourcePath` that Liferay reaches. On LDM, `deploy_microservice.py` does this in the built zip:
- the application gets the service's public route, `https://<LCP id>.<LDM host>`;
- each action gets `http://<ldm project>-<LCP id>:<port><path>`, the service's container on LDM's network.

## Microservice: verifying the token and calling back

Every call from Liferay or from a custom element carries `Authorization: Bearer <JWT>`. The service checks it before doing anything:

1. The signature, against Liferay's keys at `<erc>.oauth2.jwks.uri` (`/o/oauth2/jwks`) on the instance's main domain.
2. That the token was issued for this service's application: its `client_id` claim equals `<erc>.oauth2.user.agent.client.id` (or the application's `client_id` from `GET /o/oauth2/application?externalReferenceCode=<erc>`).
3. The header type `at+jwt` and the expiry.

Liferay's tokens have no audience to rely on, and their `iss` is the requesting host or, for tokens Liferay issues itself (actions), the instance's web id, so neither identifies the service. Never accept a token without the signature and client id checks.

- **Spring Boot:** Liferay's library does it (`LiferayOAuth2ResourceServerEnableWebSecurity`). Set `liferay.oauth.application.external.reference.codes` (the application ERCs, comma-separated); the service doesn't start without it. Paths in `liferay.oauth.urls.excludes` (for example `/ready`) need no token. A controller receives the `Jwt`; `BaseRestController`'s `get`, `post` and `patch` take `"Bearer " + jwt.getTokenValue()`.
- **Python:** the template's `liferay.verify(request)` does all three checks, caches Liferay's keys, and returns a client that calls Liferay with the caller's token.

To call Liferay back, pass the caller's token on. Liferay applies that user's permissions, narrowed to the application's scopes. Never store a token or exchange it for another one.

## Headless server application (`oAuthApplicationHeadlessServer`)

For privileged steps that a caller triggers but may not do, and for jobs with no caller, such as scheduled tasks. It goes into the microservice's project next to the user agent application:

```yaml
acme-claims-actions-oahs:
    .serviceAddress: localhost:8000
    .serviceScheme: http
    name: ACME Claims Service
    scopes:
        -   Liferay.Headless.Admin.Site.everything
    type: oAuthApplicationHeadlessServer
    userAccountScreenName: claims-service
```

- It uses the client credentials grant with a secret: POST `grant_type=client_credentials`, the client ID and the secret to `/o/oauth2/token`. Tokens last about 10 minutes.
- **It runs as one user:** `userAccountScreenName` or `userAccountEmailAddress`. Without them it runs as `default-service-account`, an administrator. Name a dedicated user with only the roles the job needs. Liferay resolves the user when it first creates the application.
- The client ID and secret are published in the routes (below), never written into the project. They change when the application is created again.
- **List it after the user agent application** in `LCP.json`'s `env.LIFERAY_OAUTH_APPLICATION_EXTERNAL_REFERENCE_CODES` (`<project>-oaua,<project>-oahs`). Spring Boot also lists both in `liferay.oauth.application.external.reference.codes` and names it in `liferay.service.application.external.reference.code`. `--check` of the liferay-microservices skill reports a list that doesn't match `client-extension.yaml`.
- **Adding it to a deployed microservice needs `ldm stop` and `ldm run`.** LDM gives `LCP.json`'s `env` to the container only at `ldm run`; until then the service doesn't know the new application. The deploy script stops with exit code 2 and says so.
- **Python:** the template's `liferay.service_client()` returns a client with this token. It reads the client ID and secret from the routes, caches the token until a minute before it expires, and fetches a new one when the client ID changes.
- **Spring Boot:** the template's `ServiceAccess.serviceAuthorization()` returns `Bearer <token>` through Liferay's `LiferayOAuth2AccessTokenManager`, which refreshes it. The library then also accepts this application's tokens on the service's routes; the Python template accepts only the user agent application's.

Checked on Liferay 2026.Q4.3 with both templates: the service token acted as its `userAccountScreenName` user and read an admin-only API.

## Scopes

A scope grants an API's methods to the application; the user's own permissions still apply. <!-- skill-rule api-usage.scopes-and-permissions -->

- **Custom object entries** (`/o/c/<objects>`): `c_<objectname>.everything` in lowercase, e.g. `c_claim.everything` for `C_Claim`. <!-- skill-rule api-usage.object-scope-lowercase -->
  - `.everything.read` grants only GET; `.everything.write` grants POST, PUT, PATCH and DELETE.
  - A user agent application silently ignores mixed case (`C_Claim.everything`): the token then grants nothing for the object.
  - `Liferay.Headless.Object.everything` doesn't cover `/o/c/*`.
- **Object definitions:** `Liferay.Object.Admin.REST.everything`.
- **Headless APIs:** `Liferay.Headless.<Name>.everything`, `.everything.read` or `.everything.write`, e.g. `Liferay.Headless.Admin.Workflow.everything`, `Liferay.Headless.Admin.User.everything.read`, `Liferay.Headless.Delivery.everything.read`.
- **JSON web services** (`/api/jsonws/...`): `liferay-json-web-services.everything.read` and `liferay-json-web-services.everything.write`, or `liferay-json-web-services.everything` for both. Use them only for a call that has no headless API (for example adding a user group to a site), and say so in a comment next to the call. <!-- skill-rule api-usage.jsonws-only-without-headless -->
- An unknown scope name is silently left out. Ask only for what the service calls.

What Liferay stores for each scope family, which the deploy script, `--verify`, `--repair` and the preflight compare (checked on Liferay 2026.Q4.3):

| Family | Scope | Grants stored |
|---|---|---|
| Objects | `c_<name>.everything` | GET, POST, PUT, PATCH, DELETE |
| | `.everything.read` / `.everything.write` | GET / POST, PUT, PATCH, DELETE |
| REST applications | `Liferay.<Name>.everything` | the methods the application has (at least GET and one write method; `Liferay.Segments.Asah.REST` has no PUT or PATCH) |
| | `.everything.read` / `.everything.write` | GET / its write methods |
| JSON web services | `liferay-json-web-services.everything.read` | `everything.read`, `everything.read.documents.download`, `everything.read.userprofile` |
| | `liferay-json-web-services.everything.write` | `everything.write` |
| | `liferay-json-web-services.everything` | `everything` and all of the above |

A scope of another family (for example `analytics.read`) passes the check with at least one grant, and the output says that the check doesn't know its family.

## The routes Liferay writes

For each application, Liferay publishes files the service reads at startup or per call. Their folders are named by `LIFERAY_ROUTES_CLIENT_EXTENSION` (the project's own) and `LIFERAY_ROUTES_DXP` (the instance's). LDM writes them to `<LDM project>/routes/default/<project>/` and `routes/default/dxp/`.

| File | Content |
|---|---|
| `<erc>.oauth2.home.page.uri` | The service's base address |
| `<erc>.oauth2.authorization.uri`, `.token.uri`, `.introspection.uri`, `.jwks.uri`, `.redirect.uris` | `/o/oauth2/authorize`, `/o/oauth2/token`, `/o/oauth2/introspect`, `/o/oauth2/jwks`, `/o/oauth2/redirect` |
| `<erc>.oauth2.user.agent.client.id`, `.user.agent.scopes`, `.user.agent.audience` | User agent application |
| `<erc>.oauth2.headless.server.client.id`, `.client.secret`, `.scopes`, `.audience` | Headless server application |
| `com.liferay.lxc.dxp.mainDomain`, `com.liferay.lxc.dxp.domains`, `com.liferay.lxc.dxp.server.protocol` | The instance: main domain, every virtual host, `http` or `https` |

Read them on each call or watch them: Liferay rewrites them when the extension is redeployed.

## Scope grants after a Liferay start

When Liferay starts, it registers every OAuth application again. If that happens before an object's or a REST application's API is up, the application keeps only some of its methods, for example GET without PATCH.

- **Symptom:** every call that writes the object fails with 403 while Liferay reports healthy. A custom element's reads may still work.
- **Check and repair:** `deploy_microservice.py <project> --repair` in the liferay-microservices skill compares the stored grants with what each scope's family grants (the table above). When object or REST grants are missing, it redeploys the extension and waits until they are back. Grants of another family can't go missing this way, so it doesn't redeploy for them; it tells you to check the scope names. When a redeploy doesn't bring the grants back, it says so: the start order is then not the cause. Run it after every Liferay start.
- **Never treat a 403 as "no permission, skip".** Let the call fail and log the method, path and status, so the missing grant shows.
