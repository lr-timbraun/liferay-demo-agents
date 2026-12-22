# Specification Guide: Navigation Menus (`liferay/specs/navigation/`)

A Navigation Menu specification describes one site navigation menu: its name, its role on the site, and its full item tree. The administration-agent builds it, after the pages it links to. Pages show the menu with a Menu Display element that names the menu's ERC; Liferay resolves it when the page renders, so a master page may name a menu that is built later.

Name the file after the menu: `liferay/specs/navigation/<slug>-spec.md`. The administration-agent builds everything from this file alone, so write every value out.

---

## Mandatory Markdown Structure

### Build Target
*   **Output:** `liferay/navigation/<slug>/`, where the administration-agent writes the navigation menu file (`navigation-menu.json`) it deploys.
*   **Depends on:** the site (by ERC), every page the menu links to (by page ERC), every CMS content item or object entry it links to (structure or object ERC, item ERC, Space or site ERC), every product it links to (product ERC, from the Commerce Catalog spec), and the display page templates those items and products open in (by page ERC). <!-- covers space-site-management.menu-targets-exist -->

### 1. Menu Identity
*   **Name:** the menu's name as editors see it, e.g. `Main Navigation`. Names are unique within the site. <!-- covers space-site-management.menu-name-unique -->
*   **ERC:** stable External Reference Code (uppercase letters, digits, `_`), e.g. `ACME_MAIN_NAVIGATION`. Pages and menu display fragments refer to the menu by this code.
*   **Site ERC:** the site the menu belongs to.
*   **Menu Role:** `Primary`, `Secondary`, `Social` or `None` (a plain menu). Give each role to at most one menu per site. <!-- covers space-site-management.menu-role-unique -->
*   **Add New Pages:** `yes` when new top-level pages are added to this menu automatically, otherwise `no`.

### 2. Item Tree
One row per item, top to bottom, with its level shown by numbering (`1`, `1.1`, `1.1.1`). For each item:
*   **Item ERC:** optional stable code (uppercase letters, digits, `_`), e.g. `ACME_NAV_SERVICES`; without one the builder derives it from the target or label.
*   **Type** and its target:
    *   **Page:** a site page, by page ERC.
    *   **URL:** a link outside Liferay (`https://...`, `mailto:`, `tel:`), and whether it opens in a new tab. Pages and content inside Liferay are always Page or Content items, never URLs. <!-- covers space-site-management.menu-url-external -->
    *   **Submenu:** a heading without a link that groups its child items (e.g. a dropdown `Services`).
    *   **Content item:** one CMS content item or object entry, opened in its display page: the content structure ERC, the item ERC and the Space ERC, or the object ERC, the entry ERC and (for a site-scoped object) the site ERC. A display page template for that structure or object must exist on the site. <!-- covers space-site-management.menu-content-item -->
    *   **Product:** one commerce product, by product ERC (from the Commerce Catalog spec), opened in its product page. The label is optional; without one the item shows the product's own name in each language. <!-- covers space-site-management.menu-product-item --> The site needs a default display page template for products, or Liferay hides the item: list that template under Depends on. <!-- covers space-site-management.menu-product-display-page -->
    *   **Product category:** a shop category entry ("Shop > Valves"), by the category ERC from the Commerce Catalog spec (section 3), opened in the channel's category page, which lists its products. The label is optional; without one the item shows the category's own name in each language.
    *   Categories and vocabularies of CMS taxonomy cannot be menu items: their links lead nowhere; link a page that lists the category's content instead. <!-- covers space-site-management.menu-no-vocabulary-items -->
*   **Label:** per language the demo uses. For a Page item, write `page name` to show the page's own name in each language instead of a custom label.
*   **Children:** items numbered below this one. Any item type can have children; the menu display decides how many levels are shown.

### 3. Visibility
*   Page items follow the page's view permissions: a page that guests cannot view is hidden from guests in the menu. State which items each demo audience (guest, signed-in user, a role) sees, so the result can be checked.

### Demo Requirements
Concrete outcomes the demo relies on, e.g. "the header shows Home, Services, Insights, Contact in this order", "Services opens a dropdown with 3 entries", "the LinkedIn entry opens in a new tab", "guests do not see My Tickets".
