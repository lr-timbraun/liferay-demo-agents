---
name: space-site-management
description: Creates or updates one Liferay site and its Spaces (languages, friendly URLs, virtual host, connections), one site navigation menu (pages, URLs, submenus, CMS items, commerce products), or the instance's home URL, name, landing and logout pages, from a site, navigation menu or instance file deployed and verified by a script.
---

# Skill: Sites and Spaces

## Description
A site and the Spaces it uses are described in a **site file** (`liferay/sites/<site-slug>/site.json`) and deployed by `scripts/deploy_site.py`. The script creates or updates everything by external reference code, connects each Space to its sites, and reads the result back.

## STRICT EXECUTION PROTOCOL (MANDATORY READS)

Before writing a site file, read:
- **[references/SITE_FILE_REFERENCE.md](references/SITE_FILE_REFERENCE.md)**: the file format.
- **[templates/site.json](templates/site.json)**: the example.

For a Navigation Menu specification, read **[references/NAVIGATION_MENU_FILE_REFERENCE.md](references/NAVIGATION_MENU_FILE_REFERENCE.md)** and **[templates/navigation-menu.json](templates/navigation-menu.json)** instead, and use `scripts/deploy_navigation_menu.py` (same `--check` / deploy steps, file in `liferay/navigation/<slug>/navigation-menu.json`).

For the instance settings (the default and available languages, the home URL and instance name, the landing page after sign-in and the page after sign-out), read **[references/INSTANCE_FILE_REFERENCE.md](references/INSTANCE_FILE_REFERENCE.md)** and **[templates/instance.json](templates/instance.json)** instead. Use `scripts/deploy_instance_settings.py` with the same `--check` and deploy steps; the file is `liferay/instance.json`. Deploy it **before the site** when your spec has instance settings: the instance's languages must be set before any site exists; its pages don't have to exist yet, a missing page is only a warning. Success ends with `saved`. A warning that a page doesn't exist yet is fine when that page is built later.

Never create sites, Spaces or menus with hand-written API calls: the script handles Liferay's pitfalls (explicit site languages, the `Space` type, upserts by ERC).

## Workflow

1. **Write the site file** from the Site & Space specification: every name, ERC, friendly URL and language as the spec states. A Space's Public setting becomes `guestView`, its Signed-in Users `roles only` becomes `signedInView: false` (references/SITE_FILE_REFERENCE.md).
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

**Check without changing anything** (for example after a Liferay upgrade):
```
python <skill_dir>/scripts/deploy_site.py liferay/sites/<site-slug>/site.json --verify
python <skill_dir>/scripts/deploy_navigation_menu.py liferay/navigation/<slug>/navigation-menu.json --verify
python <skill_dir>/scripts/deploy_instance_settings.py liferay/instance.json --verify
```
`--verify` validates the file, reads what the deploy run reads back and writes nothing. It ends with `matches <file>. Nothing was changed.` (exit 0), or lists each difference (item, field, the value found and the value expected) and exits 1. The site compares its names, description, friendly URL, membership type, languages and virtual host, each Space's and design library's type, names, friendly URL, languages and site connections, and `guestView` and `signedInView`; the menu compares its name, role and items in order with their type, name, target and submenus. Liferay does not report the stored instance settings, so their check covers what a guest sees: the Guest site shows the default language and offers each language, each page exists, and `/` shows the home page with the instance name in its title. Ids and other values Liferay fills in are not compared.

## Available Resources
- Deployment scripts: `scripts/deploy_site.py`, `scripts/deploy_navigation_menu.py`, `scripts/deploy_instance_settings.py`
- File formats: `references/SITE_FILE_REFERENCE.md`, `references/NAVIGATION_MENU_FILE_REFERENCE.md`, `references/INSTANCE_FILE_REFERENCE.md`
- Examples: `templates/site.json`, `templates/navigation-menu.json`, `templates/instance.json`
