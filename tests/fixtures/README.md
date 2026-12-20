# Test fixtures

Full-featured input files for every skill that deploys from a file, together one ACME demo on `ACME_SITE`. Unlike the skills' `templates/` (minimal scaffolds and small examples that agents read), these files use as many features of each file format as possible:
- the unit tests read them;
- the version test suite (#78) and the agent test suite (#467) deploy them on every supported Liferay version.

Agents never read this folder. `tests/unit/test_templates_coherent.py` checks that every name a fixture refers to is defined by another fixture or is Liferay's own, and that every file a fixture names exists.

Deploy order, each with its skill's script from the workspace root:
1. `space-site-management/brand-assets.site.json` (the Space `site.json` connects with `"create": false`), then `space-site-management/site.json`
2. `liferay-objects/definition.json`, `liferay-objects/entries.json`
3. `liferay-content/content.json` (stops at the missing categories), `liferay-content/taxonomy.json`, `liferay-content/tags.json`, `liferay-content/content.json` again, `liferay-content/file-type.json`
4. `user-permission-management/role.json`, `user-permission-management/site-role.json`, `user-permission-management/users.json`
5. `data-set-creation/data-set.json`, `collection-creation/collection.json`, `collection-creation/manual-collection.json`, `collection-creation/news-collection.json`
6. `style-book-creation/acme-style/` (the folder name is the Style Book key), `create-fragment/acme-components/` (the site's header and footer; copy the folder to `liferay/fragments/acme-components/`, where the page script finds custom fragments), `page-creation/master-page.layout.json`
7. `catalog-management/categories.json`, `page-creation/category-page.layout.json`, `page-creation/product-display-page-template.layout.json`, `page-creation/display-page-template.layout.json`, `page-creation/content-page.layout.json`
8. `catalog-management/catalog.json`, `space-site-management/navigation-menu.json`
9. `liferay-workflows/sample-approval/` (the folder name is the workflow name)

## Verification state

Not all fixtures are verified yet; the first run of the version test suite (#78) does that on a fresh workspace per supported version. Until then:

- **Verified:** the unit tests validate the catalog, data set, users, role, collection, navigation menu and object fixtures offline. Every file was deployed in the order above, with "deployed and verified", on 2026.Q4.3. That run used a workspace with leftovers from other tests, not a fresh one: its content structure already had another URL separator, so `content.json` ran from a copy with that separator.
- **Page checks pass** (`check_page.py`, 2026.Q4.3) as guest and as the buyer persona: the partners page (`content-page.layout.json`), the product page, a news item page and a category page with its products.
- **Header and footer** (`create-fragment/acme-components/`, #497): deployed with the site, Space, Style Book and master page fixtures into a fresh workspace on 2026.Q4.3, with a small menu of its own instead of `navigation-menu.json`. A guest sees "Sign In" ("Anmelden" on the German page), a signed-in user their first name and "Sign Out"; `check_page.py` passes.
- **No fixtures yet:** fragments other than the header and footer, custom elements, global CSS and JS, and microservices; the suites use the skills' scaffolds for them.
