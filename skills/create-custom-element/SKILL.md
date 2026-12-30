---
name: create-custom-element
description: Creates, checks, builds, hot-deploys and verifies one React custom element client extension (a widget pages place by its ERC) from the skill's template with a script.
---

# Skill: Create Custom Element

## Description
A custom element is a React app in `liferay/client-extensions/<name>/` that Liferay registers as a widget. `scripts/deploy_custom_element.py` creates the project from `templates/react-custom-element/`, checks it, builds only this project, hot-deploys it into LDM's `deploy/` folder (no container) and verifies it.

## STRICT EXECUTION PROTOCOL (MANDATORY READS)

Before writing any code, read:
- **[references/CUSTOM_ELEMENT_GUIDE.md](references/CUSTOM_ELEMENT_GUIDE.md)**: workflow, project layout, `client-extension.yaml`, the esbuild build with Liferay's React, the element wrapper, API calls, texts, styling, and what the check covers.
- The api-usage skill's **[API_USAGE_GUIDE.md](../api-usage/references/API_USAGE_GUIDE.md)** and **[OAUTH2_GUIDE.md](../api-usage/references/OAUTH2_GUIDE.md)**, whenever the element calls an API (finding one entry, uploading documents, CMS items, authentication). An element that creates entries or uploads files follows its [Identifiers Created at Run Time](../api-usage/references/API_USAGE_GUIDE.md#7-identifiers-created-at-run-time): a unique file name and title per upload, no ERC derived from user input. Liferay's own APIs use `Liferay.Util.fetch` (session and CSRF token, no OAuth application). A microservice is called with `OAuth2Client` and the microservice's user agent application.
- **[references/COMMERCE_CART_RECIPE.md](references/COMMERCE_CART_RECIPE.md)**, whenever the element sells (products with the account's prices, cart, checkout, payment): it comes with the tested module `templates/commerce/commerce.js`, which `--new <name> --commerce` copies into the project.

## Workflow

Run every command from the LDM project root.

1. **Create:** `python <skill_dir>/scripts/deploy_custom_element.py --new <ERC> [--title "<Display Name>"]`, with the spec's ERC (lowercase words joined by `-`, at least two).
2. **Implement the spec** in `src/App.jsx`, `src/i18n.js`, `src/index.css` and `client-extension.yaml`, keeping the template's structure. Add each property to `ATTRIBUTES` in `src/index.jsx`.
3. **Check:** `python <skill_dir>/scripts/deploy_custom_element.py <ERC> --check`. Fix every problem it lists. A warning that the element calls a microservice without a `Direct Call Reason` in its spec goes into your report: the spec, not the code, decides whether the call belongs in an object action.
4. **Deploy:** the same command without `--check`. Done when it prints `Custom element '<ERC>' deployed and verified`.

**Check without changing anything** (for example after a Liferay upgrade): `python <skill_dir>/scripts/deploy_custom_element.py <ERC> --verify`. It builds and deploys nothing. It fails when the sources changed after the last build, or when Liferay doesn't serve each file of that build with status 200, the right content type and exactly the built content. Otherwise it prints `Custom element '<ERC>' matches the project`.

Never build or deploy by hand: no Gradle, npm or `ldm deploy` calls, and no copies into LDM's folders.

## Available Resources
- Script: `scripts/deploy_custom_element.py` (`--new`, `--check`, `--dry-run`, `--verify`)
- Guide: `references/CUSTOM_ELEMENT_GUIDE.md`
- Template: `templates/react-custom-element/`
- Commerce module: `templates/commerce/commerce.js` ([references/COMMERCE_CART_RECIPE.md](references/COMMERCE_CART_RECIPE.md))
- Liferay's samples: [liferay-sample-custom-element-2](https://github.com/liferay/liferay-portal/tree/master/workspaces/liferay-sample-workspace/client-extensions/liferay-sample-custom-element-2) (esbuild, OAuth2Client), [liferay-sample-custom-element-6](https://github.com/liferay/liferay-portal/tree/master/workspaces/liferay-sample-workspace/client-extensions/liferay-sample-custom-element-6) (properties)
