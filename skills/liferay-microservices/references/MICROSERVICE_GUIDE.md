# Microservice Guide (Backend Actions)

A backend action is a **microservice client extension**: a small Python (FastAPI) service that Liferay calls when an object event fires (object action) or a workflow reaches a step (workflow action). LDM runs it as a container next to Liferay. Everything below was verified on Liferay 2026.Q4 with LDM.

## Project layout

Copy `templates/python-microservice/` to `liferay/client-extensions/<project>/` (project name: lowercase words with `-`, e.g. `acme-claims-actions`) and adapt it:

| File | Purpose |
| --- | --- |
| `client-extension.yaml` | One `oAuthApplicationUserAgent` and the actions that use it (see below). |
| `app.py` | One route per action, with the business rules of the spec. |
| `liferay.py` | Request verification and the Liferay client. Copy unchanged. |
| `Dockerfile` | Python image; must install `curl` (LDM's health check uses it). |
| `LCP.json` | Container settings: `id` (the project name without `-`), port, readiness path, and `env.LIFERAY_OAUTH_APPLICATION_EXTERNAL_REFERENCE_CODES` (the OAuth application ERC). |
| `requirements.txt` | Python dependencies. |
| `object-actions.json` | Which object events call which object action (wired by the deploy script). |

## `client-extension.yaml`

- **`oAuthApplicationUserAgent`** (one per project): `.serviceAddress` and `.serviceScheme` (the deploy script sets them), `name`, and `scopes`. Scopes name the APIs the service calls back:
  - a custom object: `c_<objectname>.everything` in lowercase, e.g. `c_claim.everything` for `C_Claim` (the object's REST scope; `C_Claim.everything` grants nothing);
  - workflow transitions: `Liferay.Headless.Admin.Workflow.everything`;
  - other headless APIs: `Liferay.Headless.<Name>.everything`, e.g. `Liferay.Headless.Admin.User.everything`.
- **`objectAction`**: `name`, `oAuth2ApplicationExternalReferenceCode` (the application's ERC), `resourcePath` (the route in `app.py`).
- **`workflowAction`**: the same keys. A workflow uses it in a task action: `<script-language>function#<workflowAction ERC></script-language>` with an empty `<script>`, usually `onEntry`.
- `objectValidationRule` and `notificationType` follow the same pattern.

Every call carries a JWT. `liferay.verify(request)` checks its signature against Liferay's keys and that it was issued for this application, and returns a client acting as the user who triggered the action. Use that client for every call back; never store credentials.

## Payloads

**Object action** (JSON body):
- `objectActionTriggerKey` (`onAfterAdd`, `onAfterUpdate`, `onAfterDelete`, `standalone`), `classPK` (entry id), `userId`, `userName`, `preferredLanguageId`;
- `objectEntry.values`: the entry's field values;
- `objectEntryDTO<ObjectName>`: the entry as the REST API returns it (`externalReferenceCode`, `properties`, `status`, scope).

Write back with the object's REST API, e.g. `portal.patch(f"/o/c/claims/{payload['classPK']}", {...})`. Avoid loops: an `onAfterUpdate` action that updates its own entry triggers itself again; check a field before writing.

**Workflow action** (JSON body): `entryClassPK`, `entryClassName`, `entryType`, `taskName`, `nextTransitionNames`, `userId`, `entryDTO` (the entry, with `properties`), `workflowTaskId`, and `transitionURL`. To complete the task, POST `{"transitionName": "<transition>"}` to `transitionURL` (a relative path; `portal.post` handles it). This only works when the task is assigned to the user who triggered it (`<assignments><user/></assignments>`); with a role assignment Liferay answers 403. Liferay waits for the response, and the transition shows a moment later.

## External services

Demos must not depend on third-party systems: mock external calls inside the service (a fixed, realistic response) unless the spec names a public endpoint that needs no credentials. Secrets never go into the project; when one is unavoidable, read it from an environment variable named in the spec.

## Deployment

```
python <skill_dir>/scripts/deploy_microservice.py liferay/client-extensions/<project> --check
python <skill_dir>/scripts/deploy_microservice.py liferay/client-extensions/<project>
```

Run from the LDM project root. The script:
1. sets `.serviceAddress` to the service's container on LDM's network (`<ldm project>-<LCP id>:<port>`): inside Liferay's container, the service's subdomain does not reach the service;
2. builds the project with Gradle and hands the zip to Liferay and LDM;
3. on the **first** deployment of a project, stops with exit code 2: LDM has to add the container, which needs `ldm stop` and `ldm run` in the LDM project (the user approves an administrator prompt for the hosts entry); then run the script again;
4. rebuilds the container, waits until it is healthy and Liferay has registered the application with the new address;
5. creates or updates the object actions in `object-actions.json` (`object` ERC, camelCase `name`, `label`, `trigger`, `action` = objectAction ERC, optional `condition` expression and `errorMessage`);
6. ends with `deployed and verified` and prints the `function#...` value of each workflow action.

Liferay marks an object action as successful even when the service was unreachable, so check the service log (`docker logs <container>`) for the action's log line when testing.
