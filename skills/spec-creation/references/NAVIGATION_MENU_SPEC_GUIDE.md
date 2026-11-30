# Specification Guide: Navigation Menus (`liferay/specs/navigation/`)

A Navigation Menu specification describes one site navigation menu: its name, its role on the site, and its full item tree. The page-assembly-agent builds it with the Headless Admin Site API: `PUT /o/headless-admin-site/v1.0/sites/{siteExternalReferenceCode}/navigation-menus/{navigationMenuExternalReferenceCode}` creates the menu or replaces it with the items in the request, matched by item ERC (use this API, not the deprecated navigation menu resource of Headless Delivery). Pages that show the menu (usually the master page's header and footer) name it by its ERC, so the menu is built after the pages it links to and before the pages that display it.

Name the file after the menu: `liferay/specs/navigation/<slug>-spec.md`. The page-assembly-agent builds everything from this file alone, so write every value out.

---

## Mandatory Markdown Structure

### Build Target
*   **Output:** `liferay/navigation/<slug>/`, where the page-assembly-agent keeps the menu payload and its re-runnable deployment script.
*   **Depends on:** the site (by ERC), every page the menu links to (by page ERC), every content item it links to (content structure or object ERC, item ERC, and Space ERC), every vocabulary it lists (by ERC), and the display page templates those content items and categories open in (by page ERC).

### 1. Menu Identity
*   **Name:** the menu's name as editors see it, e.g. `Main Navigation`. Names are unique within the site.
*   **ERC:** stable External Reference Code (uppercase letters, digits, `_`), e.g. `ACME_MAIN_NAVIGATION`. Pages and menu display fragments refer to the menu by this code.
*   **Site ERC:** the site the menu belongs to.
*   **Menu Role:** `Primary`, `Secondary`, `Social` or `None` (a plain menu). Give each role to at most one menu per site.
*   **Add New Pages:** `yes` when new top-level pages are added to this menu automatically, otherwise `no`.

### 2. Item Tree
One row per item, top to bottom, with its level shown by numbering (`1`, `1.1`, `1.1.1`). For each item:
*   **Item ERC:** stable code (uppercase letters, digits, `_`), e.g. `ACME_NAV_SERVICES`. The builder updates items in place by this code.
*   **Type** and its target:
    *   **Page:** a site page, by page ERC.
    *   **URL:** an absolute URL (`https://...`) or a site path (`/web/acme/contact`), and whether it opens in a new tab.
    *   **Submenu:** a heading without a link that groups its child items (e.g. a dropdown `Services`).
    *   **Content item:** one CMS content item or object entry, opened in its display page: the content structure or object ERC, the item ERC, and the Space ERC (CMS content) or site ERC (site-scoped object). A display page template for that type must exist.
    *   **Vocabulary:** lists the categories of one vocabulary as menu entries, each opening the category's display page: vocabulary ERC, the ERC of the site or Space that owns it (`L_GLOBAL` for global vocabularies), and whether the vocabulary name appears as its own level above the categories.
*   **Label:** per language the demo uses. For a Page item, write `page name` to show the page's own name in each language instead of a custom label.
*   **Children:** items numbered below this one. Any item type can have children; the menu display decides how many levels are shown.

### 3. Visibility
*   Page items follow the page's view permissions: a page that guests cannot view is hidden from guests in the menu. State which items each demo audience (guest, signed-in user, a role) sees, so the result can be checked.

### Demo Requirements
Concrete outcomes the demo relies on, e.g. "the header shows Home, Services, Insights, Contact in this order", "Services opens a dropdown with 3 entries", "the LinkedIn entry opens in a new tab", "guests do not see My Tickets".
