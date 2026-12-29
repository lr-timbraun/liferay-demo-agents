---
name: global-js-creation
description: Creates, checks, builds, hot-deploys and verifies one global JS client extension (site-wide behavior that pages opt into with classes, safe across single-page navigation) from the skill's template with a script.
---

# Skill: Global JS Creation

## Description
A global JS client extension is one script in `liferay/client-extensions/<name>/` that Liferay adds to the pages it is attached to. `scripts/deploy_global_js.py` creates the project from `templates/global-js/`, checks the descriptor and the script rules, builds only this project, hot-deploys it into LDM's `deploy/` folder (no container) and verifies it.

## STRICT EXECUTION PROTOCOL (MANDATORY READS)

Before writing any JavaScript, read **[references/GLOBAL_JS_GUIDE.md](references/GLOBAL_JS_GUIDE.md)**. It covers when to use global JS, `client-extension.yaml` with hashify, scope and script attributes, the script rules the check enforces (no globals, page load, single-page navigation, idempotence, Liferay's APIs), and attaching the script to the master page.

## Workflow

Run every command from the LDM project root.

1. **Create:** `python <skill_dir>/scripts/deploy_global_js.py --new <ERC> [--title "<Display Name>"]`, with the spec's ERC.
2. **Write the spec's behavior** in the project's `global.js` (folder `assets`), keeping the template's structure: one IIFE, `init()` on page load and on `endNavigate`, and a mark on each handled element.
3. **Check:** `python <skill_dir>/scripts/deploy_global_js.py <ERC> --check`. Fix every problem, and every warning unless the spec needs otherwise.
4. **Deploy:** the same command without `--check`. Done when it prints `Global JS '<ERC>' deployed and verified`.
5. **Attach** it to the whole site with page-creation: `"globalJS": ["<ERC>"]` in the layout file of the site's master page, which every page of the site uses (scope `layout`, the default). <!-- skill-rule global-js-creation.master-page -->

**Check without changing anything** (for example after a Liferay upgrade): `python <skill_dir>/scripts/deploy_global_js.py <ERC> --verify`. It builds and deploys nothing. It fails when the sources changed after the last build, or when Liferay doesn't serve each file of that build with status 200, the right content type and exactly the built content. Otherwise it prints `Global JS '<ERC>' matches the project`.

Never build or deploy by hand: no Gradle or `ldm deploy` calls, and no copies into LDM's folders.

## Available Resources
- Script: `scripts/deploy_global_js.py` (`--new`, `--check`, `--dry-run`, `--verify`)
- Guide: `references/GLOBAL_JS_GUIDE.md`
- Template: `templates/global-js/`
