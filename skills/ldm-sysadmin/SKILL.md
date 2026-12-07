---
name: ldm-sysadmin
description: Compiles client extensions (custom elements, global CSS and JS) and hot-deploys them into a Liferay Docker Manager (LDM) workspace.
---

# Skill: LDM Client Extension Deployment

Run this from the workspace root, using this skill's own directory (`<skill_dir>`), i.e. the directory this `SKILL.md` was loaded from.

## Available Script

- **`scripts/deploy-client-extensions.py`** — Compiles Node/React/static client extensions and hot-deploys them into the LDM stack.

Other items are not deployed here: each builder agent deploys and verifies its own item with its skill's script. Fragments and Style Books go into the site's design library (`deploy_fragments.py` in create-fragment, `deploy_style_book.py` in style-book-creation); microservices have `deploy_microservice.py` (liferay-microservices).

## Client Extensions Deployment

*   **Command:**
    ```bash
    python <skill_dir>/scripts/deploy-client-extensions.py
    ```
*   **Arguments:** `--dry-run` scans the projects and checks the build tools without building or deploying.
*   **What it does:** finds the projects in `./liferay/client-extensions/` (each with a `client-extension.yaml`), builds them with the workspace's Gradle wrapper, copies the built ZIP files to LDM's hot-deploy folder `./client-extensions/` and runs `ldm deploy`.
*   **Verification:** the run ends with `"All Liferay Client Extensions deployed and synchronized successfully!"`. Details and troubleshooting: [references/DEPLOYMENT_GUIDE.md](references/DEPLOYMENT_GUIDE.md).
