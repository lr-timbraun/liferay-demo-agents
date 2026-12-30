# Microservice Guide (Backend Actions)

A backend action is a **microservice client extension**: a small service that Liferay calls when an object event fires (object action), a workflow reaches a step (workflow action) or an entry is saved (validation rule). LDM runs it as a container next to Liferay. Everything below was checked against Liferay's source (`portal-catapult-impl`, the object and workflow function executors, `client-extension-util-spring-boot3`) and on Liferay 2026.Q4 with LDM.

## Runtimes

The spec names one of two runtimes; both templates are tested end to end: <!-- skill-rule liferay-microservices.runtime -->

| Runtime | Template | Choose it when |
| --- | --- | --- |
| **Spring Boot 3** (Java 21) | `templates/spring-boot-microservice/` | Presenters show the code or architecture, or the demo may become a POC: it is Liferay's reference stack, and Liferay's client extension library verifies tokens and provides the HTTP helpers. ~300 MB memory, starts in 10-20 s. |
| **Python** (FastAPI; the version is set in the template's `Dockerfile`) | `templates/python-microservice/` | The logic stays behind the scenes: small (~60 MB), starts in a second, rebuilds in seconds. |

## Project layout

Create the project with the deploy script (project name: lowercase words with `-`, e.g. `acme-claims-actions`): <!-- skill-rule liferay-microservices.project-name -->

```
python <skill_dir>/scripts/deploy_microservice.py --new <project> --stack python|spring-boot [--title "<Display Name>"]
```

It copies the template to `liferay/client-extensions/<project>/` and derives every name that the files repeat from `<project>`, so they agree:

| Name | Value | Where |
| --- | --- | --- |
| OAuth application ERC | `<project>-oaua` | `client-extension.yaml` (the application and every function's `oAuth2ApplicationExternalReferenceCode`), `LCP.json` env, `application-default.properties` |
| Function ERCs | `<project>-triage`, `<project>-auto-approve`, `<project>-amount-limit` | the template's examples: replace them with the spec's functions, named `<project>-<what it does>` | <!-- skill-rule liferay-microservices.function-erc-prefix -->
| `LCP.json` id | `<project>` without `-` | the container is `<ldm project>-<id>` |
| Java package, application class | `com.<words>`, `<Project>Application` | Spring Boot only |

`object-actions.json` and `object-validation-rules.json` start as empty lists, so the new project deploys before any object exists; the template's files show the format. `--check` reports a project whose names have drifted apart: a different application ERC in one file, a port that differs between `client-extension.yaml`, `LCP.json`, the `Dockerfile` and `server.port`, a wrong `LCP.json` id or routes variable, and a function whose `resourcePath` no route in the code serves. Python:

| File | Purpose |
| --- | --- |
| `client-extension.yaml` | One `oAuthApplicationUserAgent` and the actions that use it (see below). |
| `app.py` | One route per action, with the business rules of the spec. Keep the routes plain `def` functions, as in the template: FastAPI then runs them in parallel. With `async def`, a write-back that triggers this service's own validation rule waits for itself, and Liferay blocks the save. |
| `liferay.py` | Request verification and the Liferay client. Copy unchanged. |
| `Dockerfile` | Python image; must install `curl` (LDM's health check uses it). |
| `LCP.json` | Container settings: `id` (the project name without `-`), port, readiness path, and `env.LIFERAY_OAUTH_APPLICATION_EXTERNAL_REFERENCE_CODES` (the OAuth application ERC). Keep `LIFERAY_ROUTES_CLIENT_EXTENSION` and `LIFERAY_ROUTES_DXP`: they are Liferay Cloud's paths, as in Liferay's samples. LDM replaces them with its own on purpose, so `docker-compose.yml` lists both and LDM's win. |
| `requirements.txt` | Python dependencies. |
| `object-actions.json` | Which object events call which object action (wired by the deploy script). |
| `object-validation-rules.json` | Which objects use which validation rule, with the error message (wired by the deploy script). Only with an `objectValidationRule`. |

Spring Boot: `client-extension.yaml` (assembles `fromTask: bootJar`), `build.gradle` (keep the versions), `src/main/resources/application-default.properties` (`liferay.oauth.application.external.reference.codes` = the application ERC, `server.port`), `application.properties` (reads the routes trees; keep), one `@RestController` per action or validation rule extending Liferay's `BaseRestController` (`post`/`patch`/`get` take the caller's `"Bearer " + jwt.getTokenValue()`; `lxcDXPServerProtocol` and `lxcDXPMainDomain` give Liferay's address), `ReadyRestController`, `Dockerfile` (Java 21 with `curl`; imports LDM's certificate authority when the deploy script provides it), `LCP.json`, `object-actions.json`, `object-validation-rules.json`.

## `client-extension.yaml`

- **`oAuthApplicationUserAgent`** (one per project): <!-- skill-rule liferay-microservices.user-agent-app -->
  - `.serviceAddress: localhost:<port>` and `.serviceScheme: http`. Keep them: `ldm deploy` replaces them with the LDM addresses in the zip it gives Liferay.
  - `name` and `scopes`. Scopes name the APIs the service calls back:
    - a custom object: `c_<objectname>.everything` in lowercase, e.g. `c_claim.everything` for `C_Claim` (the object's REST scope; `C_Claim.everything` grants nothing);
    - workflow transitions: `Liferay.Headless.Admin.Workflow.everything`;
    - other headless APIs: `Liferay.Headless.<Name>.everything`, e.g. `Liferay.Headless.Admin.User.everything`, or `Liferay.Headless.Commerce.Admin.Order.everything` for commerce orders;
    - a call without a headless API (JSON web services): `liferay-json-web-services.everything.read` and `.everything.write`. Only then; the api-usage skill's OAUTH2_GUIDE.md, "Scopes", lists what each scope grants.
  - Optional: `description`, `homePageURL` (default: the service address), `privacyPolicyURL`.
- **`objectAction`:**
  - `name`, `oAuth2ApplicationExternalReferenceCode` (the application's ERC), `resourcePath` (the route);
  - `allowedObjectDefinitionNames`: the objects it may be wired to, as `C_<ObjectName>` (`C_Claim`). Liferay then offers it only on those objects, so it can't end up on the wrong one. Set it, and spell the name exactly as the object's internal name (`C_` plus the name, case-sensitive). A system object has no `C_`: the order object is `CommerceOrder`.
- **`workflowAction`:** `name`, `oAuth2ApplicationExternalReferenceCode` and `resourcePath`. A workflow uses it in a task action: `<script-language>function#<workflowAction ERC></script-language>` with an empty `<script>`, usually `onEntry`.
- **`objectValidationRule`:** the same keys as `objectAction`, including `allowedObjectDefinitionNames`. See [Validation rules](#validation-rules).
- **`oAuthApplicationHeadlessServer`** (optional, `<project>-oahs`): the service's own token for privileged steps. See [Whose token for which step](#whose-token-for-which-step).

The OAuth rules (application properties, token checks, scope names, routes, calls from custom elements) are in the api-usage skill's [OAUTH2_GUIDE.md](../../api-usage/references/OAUTH2_GUIDE.md). A service that creates entries or uploads documents in Liferay gives each one identifiers that cannot collide: the api-usage skill's [API_USAGE_GUIDE.md](../../api-usage/references/API_USAGE_GUIDE.md#7-identifiers-created-at-run-time), "Identifiers Created at Run Time" (a generated id in file names, ERCs never derived from user input). Users other than admins who call the service from a custom element need a regular role with `VIEW` and `CREATE_TOKEN` on OAuth2 applications ("Who can get a token" there); object and workflow actions need nothing.

## Verifying the call

Every call carries a JWT. Accept only tokens Liferay issued to this service's application:

- **Python:** `liferay.verify(request)` checks:
  - the signature against Liferay's published RS256 keys. Liferay's tokens name no key (`kid`), so each key is tried, as Liferay's own library does; a token naming an unknown key is refused. The keys are fetched once and again only when none fits, at most every 30 seconds;
  - the type `at+jwt`, RS256, and the expiry;
  - that `client_id` is this application's, read from the routes (`<erc>.oauth2.user.agent.client.id`).

  It returns the token, its claims and a client that calls Liferay with the caller's token. Without the routes it answers 503 and logs why.
- **Spring Boot:** Liferay's library does the same check, and the controller receives the `Jwt`.

Call back with the caller's token; never store credentials.

## Whose token it is

The token decides whose permissions the call back has. <!-- skill-rule liferay-microservices.whose-token -->

| Call | Token of |
| --- | --- |
| Object action | the user who triggered the event |
| Workflow action | the user the task is **assigned to when the action runs** (after a reassignment, the new assignee; with several assignees, the first entry), when that is a user; otherwise (a role assignment, or no task) Liferay's `default-service-account`. Never the user who completes the task. |
| Validation rule | `default-service-account` |

Liferay's `FunctionActionExecutorImpl` (in `portal-workflow-kaleo-runtime-impl`) takes the first entry of the task's assignee list as it stands when the action runs.

For a workflow action that takes a transition, assign the task to `<assignments><user/></assignments>`. Liferay then assigns the creator of the entry, and the transition runs as that user. With a role assignment the token belongs to `default-service-account`, and taking the transition fails with 403. <!-- skill-rule liferay-microservices.workflow-user-assignment -->

## Whose token for which step

The token Liferay sends belongs to the persona who triggered the call. Decide per step of the handler: <!-- skill-rule liferay-microservices.token-per-step -->

- **A step the persona may do in the storyline** (update their own claim, take the transition of their task): call Liferay with the **caller's token**. Liferay then applies the persona's permissions, and the audit trail names them.
- **A privileged step that the persona triggers but may not do** (create a site from a site template, link a workflow, add a user group to a site, read workflow definitions): call Liferay with the **service's own token**, from a headless server application whose service user has only the roles those steps need. Before the step, the service checks that the caller may trigger it, for example by a role of the caller, and refuses otherwise. Never give the persona's role the privileged permissions instead: some can't be given at all (workflow definitions are only for the Administrator role or the regular role CMS Administrator; any other user gets 404 from the whole workflow definitions API).

How both templates do it:

```python
# Python (liferay.py)
token, claims, portal = liferay.verify(request)          # the caller's client
if "Claims Manager" not in liferay.caller_roles(portal):  # read with the caller's token
    raise HTTPException(403, "only claims managers may open a claims site")
service = liferay.service_client()                       # the service's own token
service.post("/o/headless-admin-site/v1.0/sites", {...})
```

```java
// Spring Boot (ServiceAccess)
if (!_serviceAccess.callerRoles(jwt).contains("Claims Manager")) {
	return ResponseEntity.status(HttpStatus.FORBIDDEN).build();
}
post(_serviceAccess.serviceAuthorization(), body, URI.create("/o/headless-admin-site/v1.0/sites"));
```

- **`caller_roles` / `callerRoles`** reads `GET /o/headless-admin-user/v1.0/my-user-account` with the caller's token: add `Liferay.Headless.Admin.User.everything.read` to the user agent application's scopes.
- **The service user** is the headless server application's `userAccountScreenName`. Name a dedicated user (in the users file) with only the roles the privileged steps need; without one the token acts as `default-service-account`, an administrator, and `--check` warns. Give it the Administrator role only for a step that needs it, such as workflow definitions.
- **Declare the application** as in the api-usage skill's [OAUTH2_GUIDE.md](../../api-usage/references/OAUTH2_GUIDE.md), "Headless server application": `<project>-oahs`, listed after `<project>-oaua` in `LCP.json` (and for Spring Boot in `application-default.properties`, with `liferay.service.application.external.reference.code`). Adding it to a deployed microservice needs `ldm stop` and `ldm run` once; the deploy script stops with exit code 2 and says so.
- **Object actions** run their work on the worker pool ([Callback rules](#callback-rules)): check the caller's roles in the route, before `run_later`, and log a refusal, because Liferay doesn't show the action's answer.

Checked on Liferay 2026.Q4.3 with both templates.

## Background tasks

Some calls answer at once and do their work in a background task. A step that starts one checks the task's result before the service reports success: the call's 200 only means that the task was queued. <!-- skill-rule liferay-microservices.background-task-check -->

- **A site from a site template** (`POST /o/headless-admin-site/v1.0/sites` with `templateType: site-template` and `templateKey`, the site template's id) answers 200 with an empty site. Liferay copies the template's pages in a background task (`LayoutSetPrototypeMergeBackgroundTaskExecutor`) that runs as the creating user. Check: read the new site's pages (`GET /o/headless-admin-site/v1.0/sites/<site ERC>/site-pages`) every few seconds until the template's pages are there; after 60 seconds, fail and say that the merge didn't finish (Liferay's log names the cause). Checked on Liferay 2026.Q4.3: as an administrator the page was there after 10 seconds. As a user whose role may only add sites, the site stayed empty, and the task failed with `User ... must have PERMISSIONS permission for com.liferay.portal.kernel.model.Layout`. So create such a site with the service's token.
- **Imports and other batch work:** check the result the same way, by reading what the task should have created.

## Verified calls for backend actions

Calls a backend action often needs, checked on Liferay 2026.Q4.3 as an administrator:

| What | Call |
|---|---|
| Connect a Space or design library to a site | `PUT /o/headless-asset-library/v1.0/asset-libraries/<library ERC>/connected-sites/<site ERC>` with `{"searchable": true}` |
| Link a workflow to a CMS content structure in a Space | `POST /o/headless-admin-workflow/v1.0/workflow-definitions/by-external-reference-code/<definition ERC>/workflow-definition-links` with `className` (`com.liferay.object.model.ObjectDefinition#<structure ERC>`), `groupExternalReferenceCode` (the Space) and `externalReferenceCode` (the link's). `PUT /o/headless-admin-workflow/v1.0/workflow-definition-links/by-external-reference-code/<link ERC>` updates the link in the group the body names (`groupExternalReferenceCode` or `groupId`) and creates one when that group has none. There is no DELETE; the liferay-workflows skill's script detaches a link instead. Administrator role or CMS Administrator only. |
| Site languages | `PUT /o/headless-admin-site/v1.0/sites/<site ERC>` with `inheritLocales: false`, `locales` and `defaultLanguageId` (with the site's other fields) |
| A site's Style Book from a design library | set per page, not on the site: the page's `settings.styleBookItemExternalReference` with `{"externalReferenceCode": <style book ERC>, "scope": {"externalReferenceCode": <library ERC>, "type": "AssetLibrary"}}` (the page-creation skill writes it) |
| Add a user group to a site | no headless API: `POST /api/jsonws/usergroup/add-group-user-groups?groupId=<site id>&userGroupIds=<user group id>`, with the JSON web services scopes |

## What Liferay does with your answer

| Call | Liferay waits? | What counts |
| --- | --- | --- |
| Object action | no | Nothing. Liferay queues the call and shows the action as successful at once, also when the service is down or answers 500. A `standalone` action's error message shows only when Liferay can't start the call at all (for example a missing OAuth application), never because of the service's answer. | <!-- skill-rule liferay-microservices.actions-dont-wait -->
| Workflow action | no | Nothing. The workflow stays at the node until the service takes a transition. |
| Validation rule | yes | `{"validationCriteriaMet": true}` lets the save through. `false` blocks it with the rule's error message. An error, an unreachable service or a missing value also blocks it. |

So for actions, the service's own log is the only signal: log one line per handled call, and check it when testing (`docker logs <container>`).

## Payloads

Checked against Liferay's source and on Liferay 2026.Q4.

**Object action:**

```json
{
  "objectActionTriggerKey": "onAfterAdd",
  "classPK": 40370,
  "companyId": "95785911389008",
  "objectDefinitionId": "38357",
  "status": 0,
  "userId": "38283",
  "userExternalReferenceCode": "85f2bf33-...",
  "userName": "Shirley Temple",
  "preferredLanguageId": "en_US",
  "objectEntry": {"values": {"claimedAmount": 5000, "priority": ""}, "externalReferenceCode": "...", "status": 0},
  "objectEntryDTOClaim": {"id": "40370", "externalReferenceCode": "...", "properties": {"claimedAmount": 5000}, "status": {"code": 0, "label": "approved"}}
}
```

- `objectActionTriggerKey`: `onAfterAdd`, `onAfterUpdate`, `onAfterDelete` or `standalone`. Liferay refuses `standalone` on system objects (`L_...`). The order object has two triggers of its own, see [Order events](#order-events). <!-- skill-rule liferay-microservices.object-action-triggers -->
- Read fields from `objectEntry.values`.
- `objectEntryDTO<ObjectName>` is the entry as its REST API returns it, with the fields under `properties`. For a system object the key is `model<Name>` (e.g. `modelUser`).
- For `onAfterUpdate`, the previous values come as `originalObjectEntry.values` (and `originalObjectEntryDTO<ObjectName>`).

Write back with the object's REST API, e.g. `portal.patch(f"/o/c/claims/{payload['classPK']}", {...})`, following the [callback rules](#callback-rules).

**Workflow action:**

```json
{
  "entryClassPK": "42086",
  "entryClassName": "...",
  "entryType": "...",
  "taskName": "review",
  "nextTransitionNames": ["approve", "reject"],
  "workflowTaskId": 42110,
  "transitionURL": "/o/headless-admin-workflow/v1.0/workflow-tasks/42110/change-transition",
  "userId": "38283",
  "entryDTO": {"id": 42086, "externalReferenceCode": "...", "status": {"code": 1, "label": "pending"}, "claimedAmount": 5000, "priority": "normal"}
}
```

- **`entryDTO` holds the entry's fields at its top level** (`entryDTO["claimedAmount"]`). There is no `properties` in it.
- To complete the task, POST `{"transitionName": "<transition>"}` to `transitionURL`, a relative path that `portal.post` handles.
- The templates call only the configured Liferay. An absolute URL to another host is refused with HTTP 400 before the caller's token is sent; keep that check when you adapt them.
- The transition shows in Liferay a moment after the service takes it.

### Order events

Liferay Commerce orders are the system object `L_COMMERCE_ORDER`, so a microservice reacts to orders with object actions. Besides `onAfterAdd`, `onAfterUpdate` and `onAfterDelete`, the order has two triggers of its own, the events a demo shows: <!-- skill-rule liferay-microservices.order-triggers -->

| Trigger | Fires when | Payload, besides `classPK`, `userId`, `userName` |
| --- | --- | --- |
| `liferay/commerce_order_status` | Liferay's order engine changes the order status, e.g. at checkout (open `2` to pending `1`). A `PUT` of `orderStatus` through the order admin API sets the status without the engine and does **not** fire it. | `orderStatus` (the new code), `commerceOrder`, `originalCommerceOrder` |
| `liferay/commerce_payment_status` | the payment status is written: the payment, or a `PATCH`/`PUT` of `paymentStatus` through the order admin API, **also when the value stays the same**. | `paymentStatus`, `previousPaymentStatus`, `commerceOrder`, `originalCommerceOrder` |

- **`commerceOrder` is the order as the order admin API returns it:** `id`, `externalReferenceCode`, `accountId`, `accountExternalReferenceCode`, `channelId`, `orderStatus` and `orderStatusInfo` (`{"code": 1, "label": "pending"}`), `paymentStatus` and `paymentStatusInfo`, `total`, `currencyCode`, `printedNote`, the addresses. `originalCommerceOrder` is the stored order before the change, with Liferay's internal field names (`commerceOrderId`, `commerceAccountId`, `orderStatus`).
- **These two payloads have no `objectActionTriggerKey`.** Give each trigger its own route, as below.
- **Status codes:** order `2` open (a cart), `1` pending, `10` processing, `0` completed; payment `1` pending, `0` completed (paid).
- **Don't use `onAfterAdd` for "an order was placed":** it fires when a cart is created, before its items, with total `0` and a generated ERC. Use `liferay/commerce_order_status` and check `orderStatus`.
- **`onAfterAdd`/`onAfterUpdate` on an order carry no `objectEntry`:** the order is `modelCommerceOrder` (and `originalCommerceOrder` on an update), with the internal field names. `liferay.own_update` (Java: `LoopGuard.ownUpdate`) needs `objectEntry` and always answers no for an order; a handler on `onAfterUpdate` that writes the order compares `modelCommerceOrder` with `originalCommerceOrder` itself.
- **Write back** with the order admin API and the scope `Liferay.Headless.Commerce.Admin.Order.everything`. A write of other fields (a `PATCH` of `printedNote`) fires `onAfterUpdate`, never the two commerce triggers, so a handler on them does not call itself.
- **A buyer's token cannot write the order:** at checkout the token is the buyer's, and a buyer may read a placed order through the order admin API but not change it (HTTP 403 for `paymentStatus` and for `printedNote` alike). A payment provider confirms a payment as a [payment integration](#payment-integrations), never through an order action.

```yaml
northwind-order-actions-payment:
    allowedObjectDefinitionNames:
        -   CommerceOrder
    name: Northwind Order Payment
    oAuth2ApplicationExternalReferenceCode: northwind-order-actions-oaua
    resourcePath: /orders/payment
    type: objectAction
```

```json
[{"object": "L_COMMERCE_ORDER", "name": "northwindOrderPaid", "label": {"en-US": "Order paid"}, "trigger": "liferay/commerce_payment_status", "action": "northwind-order-actions-payment"}]
```

```python
ORDERS = "/o/headless-commerce-admin-order/v1.0/orders"


@app.post("/orders/payment")
def order_payment(request: Request, payload: Annotated[dict, Body()]):
    token, claims, portal = liferay.verify(request)
    if payload.get("paymentStatus") != 0 or payload.get("previousPaymentStatus") == 0:
        return {"status": "skipped"}  # not a new payment
    log.info("ACTION order %s paid", payload["classPK"])
    liferay.run_later(f"ACTION order paid {payload['classPK']}", confirm_payment, portal, payload["commerceOrder"])
    return {"status": "accepted"}


def confirm_payment(portal, order):
    note = f"Payment confirmed for {order['externalReferenceCode']}."
    if order.get("printedNote") != note:
        portal.patch(f"{ORDERS}/{order['id']}", {"printedNote": note})
```

Checked on Liferay 2026.Q4.3 with a Python service: an order created through the admin API (`onAfterAdd`), a cart checked out through the delivery cart API (`liferay/commerce_order_status`, open to pending) and payment status changes (`liferay/commerce_payment_status`), and the handler's write back.

## Callback rules

A write back to Liferay can make Liferay call this service again before it answers: the entry's validation rules, its `onAfterUpdate` actions, and on an object with a workflow a new workflow run with its workflow actions. In a demo project this deadlocked a service, restarted workflows in a loop, and lost two child entries' updates because the parent's PATCH waited longer than the 30 s timeout the template had then. Both templates follow four rules; keep them when you adapt the code:

1. **Do the work on a worker pool and answer at once.** Liferay doesn't use the answer of an object or workflow action, so the route checks the token, hands the work over and returns. Liferay's request then never waits for this service's calls back, and a nested call from Liferay finds a free request thread. Validation rules stay synchronous: Liferay needs their answer, and they never call back.
   - Python: `liferay.run_later("<what>", function, *args)` (pool size `LIFERAY_WORKERS`, default 8).
   - Spring Boot: `ActionWorkers.run("<what>", () -> ...)` (pool size `liferay.action.workers`, default 8).

   Failures are logged as `<what> failed`, with the error: the log is the only signal anyway (see [What Liferay does with your answer](#what-liferay-does-with-your-answer)).
2. **Guard against loops.** Skip the update your own write caused, and write only values that change: <!-- skill-rule liferay-microservices.loop-guard -->
   - `own_update(payload, {"priority"})` (Java: `LoopGuard.ownUpdate`) is true for an `onAfterUpdate` that changed nothing but the fields the handler writes, by comparing `objectEntry.values` with `originalObjectEntry.values` (picklists by key). A user's edit of any other field runs the handler again.
   - `changes(values, {"priority": priority})` (Java: `LoopGuard.changes`) keeps only the fields whose value differs; write nothing when it is empty. This also stops workflow loops: every write to an entry under a workflow starts a new workflow run, which calls the workflow action again, which then finds nothing to change.
3. **Write the parent entry last.** When a handler updates child entries and their parent, write the children first. The parent's write can start its workflow and actions, which read the children; written first, they read the old values, and the parent's request waits for all of it. <!-- skill-rule liferay-microservices.parent-last -->
4. **Wait long enough for Liferay.** A write's answer can include Liferay's nested calls. The Python template waits up to 120 s for an answer (`LIFERAY_READ_TIMEOUT`). Liferay's Spring Boot library waits without a limit; rule 1 keeps that off Liferay's request.

```python
@app.post("/orders/approve")
def approve_order(request: Request, payload: Annotated[dict, Body()]):
    token, claims, portal = liferay.verify(request)
    if liferay.own_update(payload, {"approvalStatus"}):
        return {"status": "skipped"}
    liferay.run_later(f"ACTION approve order {payload['classPK']}", approve, portal, payload)
    return {"status": "accepted"}


def approve(portal, payload):
    for line in portal.get(f"/o/c/orders/{payload['classPK']}/orderToLines")["items"]:
        portal.patch(f"/o/c/orderlines/{line['id']}", {"approved": True})  # children first
    update = liferay.changes(payload["objectEntry"]["values"], {"approvalStatus": "approved"})
    if update:
        portal.patch(f"/o/c/orders/{payload['classPK']}", update)  # the parent last
```

## Validation rules

A validation rule asks the service whether an entry may be saved. Use it for checks that the object's own validations can't express, such as a limit from another system. Liferay waits for the answer on every save of the object, so keep the route fast and free of calls back to Liferay. <!-- skill-rule liferay-microservices.validation-fast -->

- **Declare** an `objectValidationRule` in `client-extension.yaml`, with `allowedObjectDefinitionNames`.
- **Wire it** to the object in `object-validation-rules.json`; the deploy script creates or updates the rule:

  ```json
  [{"object": "ACME_CLAIM", "externalReferenceCode": "ACME_CLAIM_AMOUNT_LIMIT", "label": {"en-US": "Claim amount limit"}, "rule": "acme-claims-amount-limit", "errorMessage": {"en-US": "Claims above 50,000 need a manual filing."}}]
  ```

  `rule` is the `objectValidationRule` ERC. `errorMessage` is what the user sees when the save is blocked: the service can't send its own message. <!-- skill-rule liferay-microservices.validation-one-message -->
  `externalReferenceCode` is the rule's own ERC: uppercase letters, digits and `_`, starting with a letter. <!-- skill-rule liferay-microservices.validation-rule-erc -->
- **Payload:** the entry, with its fields at the top level, plus `creator`, `dateCreated`, `dateModified`, `externalReferenceCode` and `status`:

  ```json
  {"externalReferenceCode": "...", "status": {"code": 0, "label": "approved"}, "creator": {"id": "38283", "name": "Shirley Temple"}, "dateCreated": "...", "dateModified": "...", "claimedAmount": 75000, "priority": ""}
  ```

- **Answer** `{"validationCriteriaMet": true}` to allow the save, `false` to block it.
- **While the service is down, every save of the object fails** with the rule's message. Deploy the service before the object gets entries, and mention this in the demo notes.

## Custom routes

A custom route is a plain GET or POST route that a custom element calls from the browser, with the signed-in user's token. Use one only for a request whose answer the user waits for and that is not stored (an estimate, a quote, an eligibility check, a live lookup) and that needs a server (a secret, an outside system, protected logic). When the result changes or belongs to a record, use an object action or workflow action instead: it stores the result, and Liferay's permissions, workflow and audit trail apply. <!-- skill-rule liferay-microservices.custom-route-unstored -->

The templates serve one example, `GET /claims/estimate?amount=<amount>&deductible=<deductible>`:

- **Python:** a plain `def` route that calls `liferay.verify(request)` first, as every route does. The token's `sub` claim is the calling user's id.
- **Spring Boot:** a `@RestController` with `@GetMapping(produces = MediaType.APPLICATION_JSON_VALUE)`; Liferay's library checks the token before the method runs, and the method receives the `Jwt` (`jwt.getSubject()` is the user's id). Without `produces`, Spring answers a `String` as `text/plain`, and the custom element receives a `Response` instead of the parsed JSON.

A custom route has no entry in `client-extension.yaml`: Liferay doesn't call it. `--check` accepts a project whose only routes are custom routes, and warns while the template's example route is still served.

**The custom element:**

```js
import {FromUserAgentApplication} from '@liferay/oauth2-provider-web/client';

const client = await FromUserAgentApplication('<project>-oaua');
const estimate = await client.fetch('/claims/estimate?amount=12500');
```

- The client finds the service by the application's home page URL, which the deploy script sets to the service's public LDM address (`https://<LCP id>.<LDM host>`). The element never names a host.
- Both templates answer the browser's CORS preflight for the instance's own domains (`com.liferay.lxc.dxp.domains`) and refuse every other origin.
- **Who can call it:** signed-in users with a **regular** role that has `VIEW` and `CREATE_TOKEN` on `com.liferay.oauth2.provider.model.OAuth2Application` at company scope. Users without it get HTTP 400 when the client asks for a token, and the route is never called. Guests get no token. Name that role in the spec.

Details (the client's errors, the bundle setting): the api-usage skill's [OAUTH2_GUIDE.md](../../api-usage/references/OAUTH2_GUIDE.md), "Custom element → microservice". Checked on Liferay 2026.Q4.3 with both templates, as a signed-in user who is not an administrator.

## Payment integrations

A microservice can be a commerce payment method: a `commercePaymentIntegration` entry makes it one, and Liferay calls it while the buyer pays an order (the order's payment URL, `/o/commerce-payment`). It is the way to demo a payment provider; the provider is a mock (see [External services](#external-services)). The pattern with its catalog and custom element: catalog-management, [FEE_PAYMENT_GUIDE.md](../../catalog-management/references/FEE_PAYMENT_GUIDE.md).

```yaml
northwind-fee-payments-provider:
    key: northwind-fee-payments-provider
    name: Northwind Pay
    oAuth2ApplicationExternalReferenceCode: northwind-fee-payments-oaua
    paymentIntegrationType: 3
    type: commercePaymentIntegration
```

- **Routes:** Liferay POSTs to `/set-up-payment`, `/authorize`, `/capture`, `/cancel` and `/refund` at the OAuth application's home page URL, with a JWT (`liferay.verify`). For type `3` (online standard) it calls set-up, authorize and capture one after the other when the buyer opens the payment URL. The body has `commercePaymentEntry` (order id in `classPK`, `amount`, `currencyCode`, `callbackURL`), `httpServletRequestParameterMap` and `typeSettings`.
- **Answer** `paymentStatus` (`18` created, `2` authorized, `0` completed, `8` cancelled, `17` refunded, `4` failed) and, from `/authorize`, a `transactionCode`; Liferay stores both on the payment entry and the order (`paymentStatus`, `transactionId`). Other fields it reads: `redirectURL`, `errorMessages`, `note`.
- **Address:** Liferay calls the home page URL itself, from its container, so the deploy script gives the application a payment integration uses the container's address (`http://<ldm project>-<LCP id>:<port>`) instead of the public one. `ldm deploy` would give it the public host, so the script wires and places such a project itself (LDM bug, LDA #410). That application then serves no custom element; give custom routes their own project. The deploy script and `--repair` read back the home page URL Liferay holds (`routes/default/<project>/<erc>.oauth2.home.page.uri`) and require exactly `http://<container>`: with `https`, every payment fails with `SSLException: Unsupported or unrecognized SSL message` and the order's payment status becomes failed. `--repair` rewires a zip that carries `https` (built by an LDA version before #394) and redeploys it; if the home page is still wrong after that, it fails and names the plain deploy.
- **The channel's payment method:** `key` is the `engine` of the catalog file's `channel.paymentMethods` entry. Deploy the microservice before the catalog that lists it.
- **Liferay deletes the payment method from every channel** whenever the integration is deactivated: on each shutdown and each redeploy of a changed zip (#393). The deploy script and `--repair` put it back from the workspace's catalog files (`liferay/commerce/*/catalog.json`) and print `restored payment method ...`; a channel that is not deployed yet is skipped.
- Checked on Liferay 2026.Q4.3: a buyer paid a fee order through the payment URL; the service logged set-up, authorize and capture, and the order read back with payment status `0` and the transaction code.

## External services

Demos must not depend on third-party systems: mock external calls inside the service (a fixed, realistic response) unless the spec names a public endpoint that needs no credentials. Secrets never go into the project; when one is unavoidable, read it from an environment variable named in the spec. <!-- skill-rule liferay-microservices.mock-external --> <!-- skill-rule liferay-microservices.no-secrets -->

## Packaging

- **The keys are ERCs.** Object actions, validation rules and workflows call a function as `function#<ERC>`, and the functions name the application by its ERC. Renaming a key breaks them: change every reference with it, and `--check` reports the ones that no longer agree.
- **Grouping:** a microservice project holds its OAuth application and microservice entries (`objectAction`, `workflowAction`, `objectValidationRule`, `notificationType`) only. A frontend or batch entry in the same project fails the build: give it its own project.
- **Only the script builds and deploys.** Never pack the zip by hand, copy it into LDM's folders or run `ldm deploy` yourself.
- **Builds in one workspace run one at a time.** Every Gradle build runs the workspace's yarn install, which links all client extension projects into `liferay/node_modules`; two builds at once break each other (`EEXIST ... symlink`). The script holds the lock file `liferay/.lda-build.lock` while it builds: a second build started meanwhile prints `Waiting for the build of <project> ...` and starts when the first ends. Let it wait; delete the file only when no build runs (the script also takes over the lock of a process that has ended).

## Deployment

```
python <skill_dir>/scripts/deploy_microservice.py liferay/client-extensions/<project> --check
python <skill_dir>/scripts/deploy_microservice.py liferay/client-extensions/<project>
```

Run from the LDM project root. The script:
1. builds the project with Gradle and records the hash of the project's source in the zip (`lda-source.sha256`), which reaches Liferay's copy, LDM's build folder and the container; for Java it adds the public certificate of LDM's local certificate authority to the image, because LDM's https certificates are self-signed;
2. hands the zip to `ldm deploy`, which writes the service's addresses into the copy it gives Liferay (`client-extension.yaml` stays unchanged), and reads them back:
   - the user agent OAuth application gets the service's public LDM route, `https://<LCP id>.<LDM host>`, where browsers (custom elements) call it;
   - each action's `resourcePath` becomes the absolute URL of the service's container on LDM's network, `http://<ldm project>-<LCP id>:<port><path>`. Inside Liferay's container the public host resolves to Liferay itself, and Liferay calls an absolute `resourcePath` as it is.

   A project with a payment integration is wired and placed by the script itself (see [Payment integrations](#payment-integrations));
3. on the **first** deployment of a project, and when `LCP.json`'s `env` changed since the last `ldm run` (for example a new OAuth application in the list), stops with exit code 2: LDM adds the container and gives it `LCP.json`'s `env` only at `ldm run`, which needs `ldm stop` and `ldm run` in the LDM project (the user approves an administrator prompt for the hosts entry); then run the script again;
4. rebuilds the container, checks that it runs the new build (its source hash), and waits until it is healthy and Liferay has registered the application with the new address. Liferay deletes and rewrites the routes trees while it registers the redeployed application, and a service that reads them at startup can exit when a file disappears under it: Spring Boot's `configtree` lists the files at startup and fails when one is gone by the time it reads it, and so did older copies of `liferay.py` (LDA #299; the current one skips such a file, at startup and on every call: copy it into older Python projects). LDM's containers restart on failure at most 3 times, and those retries can all fall into the rewrite. A container that stopped is therefore not an error yet: the script prints its log, waits until Liferay has registered the application (the routes are written), and restarts it if it started before the routes' last write. A container that still fails, crashed after the routes were written, or runs but is unhealthy fails the deploy with its last log lines;
5. creates or updates the object actions in `object-actions.json` (`object` ERC, camelCase `name`, `label`, `trigger`, `action` = objectAction ERC, optional `condition` expression) and the validation rules in `object-validation-rules.json` (see [Validation rules](#validation-rules));
6. checks that Liferay's container reaches the service and that each OAuth application holds every scope `client-extension.yaml` asks for, as that scope's family grants it;
7. ends with `deployed and verified` and prints the `function#...` value of each workflow action.

It also works around LDM bugs, each tracked in an LDA issue until LDM fixes it (see [LDM workarounds](#ldm-workarounds)).

Liferay marks an object action as successful even when the service was unreachable (see [What Liferay does with your answer](#what-liferay-does-with-your-answer)), so check the service log (`docker logs <container>`) for the action's log line when testing.

## After Every Liferay Start

```
python <skill_dir>/scripts/deploy_microservice.py liferay/client-extensions/<project> --repair
```

**`--repair` builds nothing, so a code change always needs the plain deploy** (the command without `--repair`). `--repair` repairs grants, routes and the container after a Liferay start. It first checks that the deployed build is the project's current source: the source hash in the running container, in LDM's build folder and in Liferay's copy of the zip must match the project's. A changed `app.py` or Java class, or a snapshot restore that brought an older build back, fails here with the plain deploy as the fix; `--repair` never redeploys an older zip without saying so.

Then the scope grant race described in the api-usage skill's [OAUTH2_GUIDE.md](../../api-usage/references/OAUTH2_GUIDE.md). When Liferay starts, it registers each client extension's OAuth application again. If that runs before an object's or a REST application's API is up, the application keeps only some of its methods (for example GET without PATCH): every action that writes the object then fails with 403, while Liferay reports healthy. `--repair` checks that Liferay reaches the service and that every scope is granted as its family grants it. When object or REST grants are missing, it redeploys the zip and waits until they are back; it doesn't redeploy for other families, and says when a redeploy didn't help. It repairs the routes and restarts a stale container only after that, because the redeploy makes Liferay write the routes again, and checks reachability last. The preflight (run by `/lda:resume`) lists projects that need it. Entries saved while the service was unreachable stay pending at their workflow action node; saving them again does not restart them.

For a payment integration, `--repair` also checks the home page URL Liferay calls it at, and repairs it in the same redeploy ([Payment integrations](#payment-integrations)). `--repair` also puts back the channel payment methods of the project's payment integrations, which Liferay deletes on every shutdown ([Payment integrations](#payment-integrations)).

`--repair` also strips the port Liferay appends to the domains in the routes and restarts the service when its container stopped or started before its routes changed (see [Liferay's port in the routes](#liferays-port-in-the-routes)). After `ldm run` this concerns every Spring Boot microservice of the LDM project, not only the one just deployed: the preflight checks each microservice's container (stopped, unhealthy, `:8080` in the routes for a service whose code doesn't ignore it, a Spring Boot service started before its routes changed) and names the `--repair` command for each one that needs it.

## Comparing Without Changes

```
python <skill_dir>/scripts/deploy_microservice.py liferay/client-extensions/<project> --verify
```

`--verify` runs the checks of `--repair` and changes nothing: no redeploy, no route edit, no restart, no restored payment method. It reports, one line each, a deployed build older than the source (fixed by the plain deploy), missing scope grants, a payment integration's wrong home page URL, the container problems the preflight reports (missing, stopped or unhealthy, a port in the routes that the service's code doesn't ignore, a Spring Boot service started before its OAuth routes changed, an `LCP.json` env LDM hasn't applied), a payment method Liferay deleted from its channel, and a service Liferay can't reach, each with the command that fixes it. It exits 1 when anything differs. The upgrade skill runs it after a Liferay upgrade; use `--repair` to fix what it reports.

## LDM workarounds

The script works around these LDM bugs. Each LDA issue tracks the LDM fix; remove the workaround once LDM has it.

| LDM bug | What the script does | Issue |
|---|---|---|
| `ldm deploy` gives the OAuth application of a payment integration the public host over https; Liferay calls the integration at that address from its container, where the public host resolves to Liferay itself. | Wires such a project itself (container address over http) and places its zip without `ldm deploy` (see [Payment integrations](#payment-integrations)). | #410 |

## Liferay's port in the routes

Liferay writes the instance's domains into `routes/default/dxp` (`com.liferay.lxc.dxp.domains`, `main.domain`, `mainDomain`) when it starts and again every two minutes, from its virtual hosts. Before writing, it appends a port: the local port of the first request its main servlet served since the start (a page, not a `/o/` API call), counted separately for http and https. This is a Liferay defect (found in LDA #558, tracked upstream in LDA #158): the local port is Tomcat's, which a microservice outside Liferay's container can't reach. Remove the workaround below once Liferay writes the public domain.

- **Up to two minutes after every start:** LDM's health check calls Liferay over plain http on port 8080, so Liferay writes `<host>:8080` at once. Its next scheduled write replaces it.
- **From the first page view through LDM's proxy until the next restart:** the workspace's Tomcat valve (`files/tomcat/conf/Catalina/localhost/ROOT.xml`, written by the scaffold) marks the request as https and gives it the proxy's port, so Liferay writes `<host>:443`, which the proxy serves. A workspace whose valve lacks `changeLocalPort="true"` (scaffolded before LDA #558) gets `<host>:8080` instead; the preflight reports it, and `/lda:resume` plus a Liferay restart fixes it.
- **To see `:8080` on demand** on such a workspace: restart Liferay, wait for the next scheduled write (the files say `<host>`), then send one page request marked as https straight to the container, for example from a microservice container: `docker exec <ldm project>-<LCP id> curl -s -o /dev/null -H "X-Forwarded-Proto: https" http://<liferay container>:8080/c/portal/layout`. The files say `<host>:8080` at once and keep it until the next restart.

How LDA handles it:

| Where | What it does |
|---|---|
| Templates | Both drop `:8080` and `:443` from an https domain themselves: the Python template's `portal_url()` in `liferay.py` on every call, the Spring Boot template's `InternalPortFix` before its beans start. Keep both when you change the template code: callbacks, token checks and (Spring Boot) the allowed browser origins depend on them. |
| Deploy and `--repair` | Strip both ports from the domain files and restart a service that stopped or started before the repair. This helps services built from older templates for one run of the container: Liferay writes the files again within two minutes, but the Spring Boot library keeps what it read at startup. |
| Preflight | Reports a microservice whose code doesn't ignore the port (older template) while the routes say `:8080`, with the lasting fix: copy `liferay.py` or `InternalPortFix.java` from the template and deploy. |

## Removing a Microservice

```
python <skill_dir>/scripts/deploy_microservice.py liferay/client-extensions/<project> --remove
```

Run from the LDM project root, before deleting the project folder (the script reads its `LCP.json`). It removes the microservice in the order that keeps its objects working:

1. **Refuses while an active workflow still calls it,** and lists those workflows. Change or deactivate them first: a workflow task action whose extension is gone fails, and the entry stays pending. The script doesn't change workflows.
2. **Deletes the object actions and validation rules** that use its functions (`function#<ERC>`). A validation rule whose extension is gone blocks every save of its object ("Engine function#... does not exist").
3. **Undeploys it with `ldm undeploy`:** LDM deletes `<project>.zip` from `osgi/client-extensions/`, its own copy (`client-extensions/<project>/` and `.zip`), the container, its image and its entry in `docker-compose.yml`. The script waits until Liferay has removed the OAuth application and checks that nothing is left. LDM doesn't check what in Liferay still uses the extension, which is why steps 1 and 2 come first.

No restart is needed. Afterwards delete the project from `liferay/client-extensions/` if it shouldn't be deployed again.

## Errors

Never treat a 403 from Liferay as "no permission, skip": it usually means a missing scope grant or role permission, and skipping hides it until the demo breaks. Let the call fail (the templates raise an error and the action returns 500), and log the method, path and status.
