---
name: liferay-microservices
description: Builds and deploys one microservice client extension (Spring Boot or Python) that handles object actions, workflow actions and validation rules (verifies Liferay's token, calls back with the caller's token), runs it as an LDM container, wires its object actions and validation rules and verifies it.
---

# Skill: Microservices (Backend Actions)

## Description
A backend action is a microservice client extension in `liferay/client-extensions/<project>/`, built from `templates/spring-boot-microservice/` or `templates/python-microservice/` (the spec names the runtime) and deployed by `scripts/deploy_microservice.py`, which runs it as a container next to Liferay, wires its object actions and validation rules and verifies that Liferay can reach it.

## STRICT EXECUTION PROTOCOL (MANDATORY READS)

Before writing the project, read:
- **[references/MICROSERVICE_GUIDE.md](references/MICROSERVICE_GUIDE.md)**: project layout, descriptor, token checks, whose token each call carries, what Liferay does with the answer, payloads, validation rules, deployment.
- The api-usage skill's **[OAUTH2_GUIDE.md](../api-usage/references/OAUTH2_GUIDE.md)**: the OAuth application, token verification, calling Liferay back, scope names, the routes, and calls from custom elements (CORS).
- The template of the spec's runtime: **[templates/spring-boot-microservice/](templates/spring-boot-microservice/)** or **[templates/python-microservice/](templates/python-microservice/)**.

Never invent payload fields or callback URLs: use the ones the guide documents.

## Workflow

1. **Copy the template** to `liferay/client-extensions/<project>/` and rename the ERCs, routes, `LCP.json` id and the application ERC to the spec's names.
2. **Implement the spec's logic**, one route per action or validation rule (Spring Boot: one `@RestController`; Python: one route in `app.py`), calling back with the caller's token. Delete the template's example routes the spec doesn't need, with their entries in `client-extension.yaml`. Mock external services as the spec states. Log one line per handled action (the spec's Verification names it).
3. **List the object events** in `object-actions.json`, and each validation rule's object and error message in `object-validation-rules.json` (delete the file when the spec has no validation rule).
4. **Validate offline:**
   ```
   python <skill_dir>/scripts/deploy_microservice.py liferay/client-extensions/<project> --check
   ```
5. **Deploy** (from the LDM project root), the same command without `--check`. Exit code 2 on the first deployment means the user must run `ldm stop` and `ldm run` once (report this to the Orchestrator), then run the script again. Success ends with `deployed and verified`.
6. **After every Liferay restart**, run the same command with `--verify`: Liferay can drop the OAuth application's scope grants when it starts, and `--verify` checks and repairs them, and the routes LDM breaks on 2026.Q4 (see the guide, "After Every Liferay Start").
7. **To remove a deployed microservice**, run the same command with `--remove` before deleting its folder (see the guide, "Removing a Microservice").

## Available Resources
- Deployment script: `scripts/deploy_microservice.py` (`--check`, `--verify`, `--remove`)
- Guide: `references/MICROSERVICE_GUIDE.md`
- Templates: `templates/spring-boot-microservice/`, `templates/python-microservice/`
