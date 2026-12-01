---
name: liferay-microservices
description: Builds and deploys one Python microservice client extension that handles object actions and workflow actions (verifies Liferay's token, calls back as the triggering user), runs it as an LDM container, wires its object actions and verifies it.
---

# Skill: Microservices (Backend Actions)

## Description
A backend action is a microservice client extension in `liferay/client-extensions/<project>/`, built from `templates/python-microservice/` and deployed by `scripts/deploy_microservice.py`, which runs it as a container next to Liferay, wires its object actions and verifies that Liferay can reach it.

## STRICT EXECUTION PROTOCOL (MANDATORY READS)

Before writing the project, read:
- **[references/MICROSERVICE_GUIDE.md](references/MICROSERVICE_GUIDE.md)**: project layout, descriptor, scopes, payloads, workflow rules, deployment.
- The template: **[templates/python-microservice/](templates/python-microservice/)** (`app.py`, `liferay.py`, `client-extension.yaml`, `LCP.json`, `Dockerfile`, `object-actions.json`).

Never invent payload fields or callback URLs: use the ones the guide documents.

## Workflow

1. **Copy the template** to `liferay/client-extensions/<project>/` and rename the ERCs, routes, `LCP.json` id and the application ERC to the spec's names.
2. **Implement the spec's logic** in `app.py`, one route per action, calling back through the client `liferay.verify()` returns. Mock external services as the spec states. Log one line per handled action (the spec's Verification names it).
3. **List the object events** in `object-actions.json`.
4. **Validate offline:**
   ```
   python <skill_dir>/scripts/deploy_microservice.py liferay/client-extensions/<project> --check
   ```
5. **Deploy** (from the LDM project root), the same command without `--check`. Exit code 2 on the first deployment means the user must run `ldm stop` and `ldm run` once (report this to the Orchestrator), then run the script again. Success ends with `deployed and verified`.

## Available Resources
- Deployment script: `scripts/deploy_microservice.py`
- Guide: `references/MICROSERVICE_GUIDE.md`
- Template: `templates/python-microservice/`
