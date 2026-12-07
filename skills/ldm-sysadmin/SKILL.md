---
name: ldm-sysadmin
description: Packages and hot-deploys frontend client extensions (custom elements, global CSS and JS) into a Liferay Docker Manager (LDM) workspace and verifies them; the shared packaging and deployment reference for every client extension skill.
---

# Skill: LDM Client Extension Deployment

Run this from the workspace root, using this skill's own directory (`<skill_dir>`), i.e. the directory this `SKILL.md` was loaded from.

## Reference

- **[references/DEPLOYMENT_GUIDE.md](references/DEPLOYMENT_GUIDE.md)**: the shared rules for every client extension. It covers:
  - project layout and grouping;
  - the `assemble` block, `hashify` and wildcard URLs;
  - the zip layout;
  - deploying through LDM's hot deploy folder (no container for frontend extensions);
  - verification and references between extensions.

## Available Script

- **`scripts/deploy-client-extensions.py`**: builds the frontend client extension projects in `./liferay/client-extensions/` and hot-deploys them into LDM's `deploy/` folder. It then verifies that Liferay started each one and serves its files.

Other items are not deployed here: each builder agent deploys and verifies its own item with its skill's script.

- Fragments and Style Books go into the site's design library: `deploy_fragments.py` in create-fragment, `deploy_style_book.py` in style-book-creation.
- Microservices run as containers and have `deploy_microservice.py` in liferay-microservices. This script skips them.

## Client Extensions Deployment

*   **Command:**
    ```bash
    python <skill_dir>/scripts/deploy-client-extensions.py [<project> ...]
    ```
*   **Arguments:**
    *   Without project names, it deploys every frontend project; with names, only those folders.
    *   `--dry-run` lists what would be deployed without building.
*   **What it does:** for each project:
    1. builds it with the workspace's Gradle wrapper;
    2. checks the zip (directory entries, forward slashes, every named file present);
    3. removes old copies in LDM's `client-extensions/` and in `osgi/client-extensions/`;
    4. places the zip in `deploy/`;
    5. waits for `STARTED <projectId>_` in Liferay's log;
    6. checks that every file answers 200 under `/o/<project>/`.
*   **Verification:** each project prints `ok`, and the run ends with `Deployed and verified <n> client extension project(s).` A `FAIL` line names the project and the problem.
