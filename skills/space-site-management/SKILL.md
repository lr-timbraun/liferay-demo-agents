---
name: space-site-management
description: Creates or updates one Liferay site and its Spaces (languages, friendly URLs, connections), or one site navigation menu (pages, URLs, submenus, CMS items), from a site or navigation menu file deployed and verified by a script.
---

# Skill: Sites and Spaces

## Description
A site and the Spaces it uses are described in a **site file** (`liferay/sites/<site-slug>/site.json`) and deployed by `scripts/deploy_site.py`. The script creates or updates everything by external reference code, connects each Space to its sites, and reads the result back.

## STRICT EXECUTION PROTOCOL (MANDATORY READS)

Before writing a site file, read:
- **[references/SITE_FILE_REFERENCE.md](references/SITE_FILE_REFERENCE.md)**: the file format.
- **[templates/site.json](templates/site.json)**: the example.

For a Navigation Menu specification, read **[references/NAVIGATION_MENU_FILE_REFERENCE.md](references/NAVIGATION_MENU_FILE_REFERENCE.md)** and **[templates/navigation-menu.json](templates/navigation-menu.json)** instead, and use `scripts/deploy_navigation_menu.py` (same `--check` / deploy steps, file in `liferay/navigation/<slug>/navigation-menu.json`).

Never create sites, Spaces or menus with hand-written API calls: the script handles Liferay's pitfalls (explicit site languages, the `Space` type, upserts by ERC).

## Workflow

1. **Write the site file** from the Site & Space specification: every name, ERC, friendly URL and language as the spec states.
2. **Validate offline:**
   ```
   python <skill_dir>/scripts/deploy_site.py liferay/sites/<site-slug>/site.json --check
   ```
   Fix every reported problem; the script lists them all at once.
3. **Deploy** (from the workspace root):
   ```
   python <skill_dir>/scripts/deploy_site.py liferay/sites/<site-slug>/site.json
   ```
   Success ends with `deployed and verified`. Any other outcome is a failure: report the script's message, do not work around it with manual API calls.

Running the same file again updates in place, so redeploying is safe.

## Available Resources
- Deployment scripts: `scripts/deploy_site.py`, `scripts/deploy_navigation_menu.py`
- File formats: `references/SITE_FILE_REFERENCE.md`, `references/NAVIGATION_MENU_FILE_REFERENCE.md`
- Examples: `templates/site.json`, `templates/navigation-menu.json`
