---
name: global-css-creation
description: Creates, checks, builds, hot-deploys and verifies one global CSS client extension (site-wide classes scoped so fragments always win) from the skill's template with a script.
---

# Skill: Global CSS Creation

## Description
A global CSS client extension is one stylesheet in `liferay/client-extensions/<name>/` that Liferay adds to the pages it is attached to. `scripts/deploy_global_css.py` creates the project from `templates/global-css/`, checks the descriptor and the CSS scoping rules, builds only this project, hot-deploys it into LDM's `deploy/` folder (no container) and verifies it.

## STRICT EXECUTION PROTOCOL (MANDATORY READS)

Before writing any CSS, read **[references/GLOBAL_CSS_GUIDE.md](references/GLOBAL_CSS_GUIDE.md)**. It covers when to use global CSS instead of Style Book tokens, `client-extension.yaml` with hashify and scope, the scoping rules the check enforces, and attaching the CSS to the master page.

## Workflow

Run every command from the LDM project root.

1. **Create:** `python <skill_dir>/scripts/deploy_global_css.py --new <ERC> [--title "<Display Name>"]`, with the spec's ERC.
2. **Write the spec's rules** in the project's `global.css` (folder `assets`): every selector under `:where(#wrapper)`, only classes of your own, only tokens.
3. **Check:** `python <skill_dir>/scripts/deploy_global_css.py <ERC> --check`. Fix every problem, and every warning unless the spec needs otherwise.
4. **Deploy:** the same command without `--check`. Done when it prints `Global CSS '<ERC>' deployed and verified`.
5. **Attach** it to the whole site with page-creation: `"globalCSS": ["<ERC>"]` in the layout file of the site's master page, which every page of the site uses (scope `layout`, the default). <!-- skill-rule global-css-creation.master-page -->

**Check without changing anything** (for example after a Liferay upgrade): `python <skill_dir>/scripts/deploy_global_css.py <ERC> --verify`. It builds and deploys nothing. It fails when the sources changed after the last build, or when Liferay doesn't serve each file of that build with status 200, the right content type and exactly the built content. Otherwise it prints `Global CSS '<ERC>' matches the project`.

Never build or deploy by hand: no Gradle or `ldm deploy` calls, and no copies into LDM's folders.

## Available Resources
- Script: `scripts/deploy_global_css.py` (`--new`, `--check`, `--dry-run`, `--verify`)
- Guide: `references/GLOBAL_CSS_GUIDE.md`
- Template: `templates/global-css/`
