---
name: liferay-microservices
description: Builds and deploys one microservice client extension (Spring Boot or Python) that handles object actions, workflow actions, validation rules, commerce payment integrations and custom routes that custom elements call (verifies Liferay's token, calls back with the caller's token or, for privileged steps, its own), runs it as an LDM container, wires its object actions and validation rules and verifies it.
---

# Skill: Microservices (Backend Actions)

## Description
A backend action is a microservice client extension in `liferay/client-extensions/<project>/`, built from `templates/spring-boot-microservice/` or `templates/python-microservice/` (the spec names the runtime) and deployed by `scripts/deploy_microservice.py`, which runs it as a container next to Liferay, wires its object actions and validation rules and verifies that Liferay can reach it.

## STRICT EXECUTION PROTOCOL (MANDATORY READS)

Before writing the project, read:
- **[references/MICROSERVICE_GUIDE.md](references/MICROSERVICE_GUIDE.md)**: project layout, descriptor, token checks, whose token each call carries and which token each step uses, background tasks, verified calls, what Liferay does with the answer, payloads, callback rules, validation rules, payment integrations, custom routes, deployment.
- The api-usage skill's **[OAUTH2_GUIDE.md](../api-usage/references/OAUTH2_GUIDE.md)**: the OAuth application, token verification, calling Liferay back, scope names, the routes, and calls from custom elements (CORS).
- The template of the spec's runtime: **[templates/spring-boot-microservice/](templates/spring-boot-microservice/)** or **[templates/python-microservice/](templates/python-microservice/)**.

Never invent payload fields or callback URLs: use the ones the guide documents.

## Workflow

1. **Create the project** from the spec's runtime (from the LDM project root):
   ```
   python <skill_dir>/scripts/deploy_microservice.py --new <project> --stack python|spring-boot
   ```
   It derives every name from `<project>`, consistently across the files: the OAuth application ERC `<project>-oaua`, `LCP.json`'s id, the example functions' ERCs (`<project>-<suffix>`) and for Spring Boot the Java package and application class. Never copy the template by hand.
2. **Implement the spec's logic**, one route per action, validation rule or custom route (Spring Boot: one `@RestController`; Python: one route in `app.py`), calling back with the token the spec names per step: the caller's, or for a privileged step the service's own, after checking that the caller may trigger it (the guide, "Whose token for which step"). Check the result of every step that starts a background task. Replace the template's example functions (route and `client-extension.yaml` entry) and its example custom route (`/claims/estimate`, route only) with the spec's, and delete the ones it doesn't need. Name new functions `<project>-<what it does>`. Mock external services as the spec states. Log one line per handled action (the spec's Verification names it). Keep the guide's callback rules: actions work on the worker pool and answer at once, skip the update their own write caused, write only changed values, and write a parent entry after its children.
3. **List the object events** in `object-actions.json`, and each validation rule's object and error message in `object-validation-rules.json`. `--new` creates both as empty lists; the template's files show the format.
4. **Validate offline:**
   ```
   python <skill_dir>/scripts/deploy_microservice.py liferay/client-extensions/<project> --check
   ```
   Fix every problem, and every warning unless the spec needs otherwise. Besides the files, it checks that the OAuth application ERC, the port and `LCP.json`'s id agree across the files, and that the code serves every function's `resourcePath`.
5. **Deploy** (from the LDM project root), the same command without `--check`. Exit code 2 on the first deployment, or after `LCP.json`'s `env` changed (a new OAuth application), means the user must run `ldm stop` and `ldm run` once (report this to the Orchestrator), then run the script again. Success ends with `deployed and verified`. **Every code change needs this plain deploy**: it is the only command that builds.
6. **After every Liferay restart**, run the same command with `--repair`. It builds nothing: it checks that the deployed build is the project's current source (and names the plain deploy when it isn't), checks and repairs the scope grants Liferay can drop when it starts and a payment integration's home page URL (Liferay must call it over http at the container), strips the port Liferay appends to its domains in the routes, and restarts a stopped or stale container (see the guide, "After Every Liferay Start"). The preflight names every microservice that needs `--repair`, or the plain deploy. To only compare the deployment with the project, without changing anything, use `--verify`: it reports what `--repair` or the plain deploy would fix and exits 1 when anything differs.
7. **To remove a deployed microservice**, run the same command with `--remove` before deleting its folder (see the guide, "Removing a Microservice").

## Available Resources
- Deployment script: `scripts/deploy_microservice.py` (`--new`, `--check`, `--verify`, `--repair`, `--remove`)
- Guide: `references/MICROSERVICE_GUIDE.md`
- Templates: `templates/spring-boot-microservice/`, `templates/python-microservice/`
