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
5. `data-set-creation/data-set.json`, `collection-creation/collection.json`, `collection-creation/manual-collection.json`
6. `style-book-creation/acme-style/` (the folder name is the Style Book key), `page-creation/master-page.layout.json`
7. `catalog-management/categories.json`, `page-creation/category-page.layout.json`, `page-creation/product-display-page-template.layout.json`, `page-creation/display-page-template.layout.json`, `page-creation/content-page.layout.json`
8. `catalog-management/catalog.json`, `space-site-management/navigation-menu.json`
9. `liferay-workflows/sample-approval/` (the folder name is the workflow name)

## Verification state

Not all fixtures are verified yet; the first run of the version test suite (#78) does that on a fresh workspace per supported version. Until then:

- **Verified:** the unit tests validate the catalog, data set, users, role, collection, navigation menu and object fixtures offline. All files except the ones below were deployed once, with "deployed and verified", on 2026.Q4.3 (on a workspace with leftovers from other tests, not a fresh one).
- **Known broken:** `page-creation/content-page.layout.json` deploys but renders wrong:
  - its grid modules have no size and stack at full width (#478);
  - a card without image and link shows the fragment's placeholder;
  - its Collection Display lists nothing (cause unknown);
  - its tabs sit outside the page container.
- **Fails the page checks as guest:** `page-creation/product-display-page-template.layout.json` passes them for a signed-in buyer on 2026.Q4.3; for guests its Add to Cart fragment gets a 403 and leaves a script error (#473).
- **Never deployed:** `liferay-workflows/sample-approval/`, `space-site-management/instance.json` and `space-site-management/brand-assets.site.json` as a file.
- **No fixtures yet:** fragments, custom elements, global CSS and JS, and microservices; the suites use the skills' scaffolds for them.
