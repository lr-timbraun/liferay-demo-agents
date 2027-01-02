# Specification Guide: Site & Space (`liferay/specs/sites/`)

A Site & Space specification describes one site and the Spaces it uses: the site's identity and languages, and each Space (where CMS content, files and tags live) with the sites it connects to. The administration-agent builds everything from this file alone, so write every value out.

Write one spec per site. Every Space is created by exactly one site spec, normally the site it mainly serves. When a site uses a Space that another site spec creates, list that Space as `connect only` and name it under **Depends on** by its ERC. <!-- covers space-site-management.space-created-once -->

Name the file after the site: `liferay/specs/sites/<site-slug>-spec.md`.

---

## Mandatory Markdown Structure

### Build Target
*   **Output:** `liferay/sites/<site-slug>/`, where the administration-agent writes the site file (`site.json`) it deploys.
*   **Depends on:** Spaces this site connects to but does not create (by ERC), and, in every site spec but the main one, the main site spec: its instance settings set the instance's languages before any other site is created. `None` in the main site spec when it connects to no other Space.

### 1. Site Identity
*   **Site Name:** per language the demo uses, e.g. `Acme Industries`.
*   **Site ERC:** stable External Reference Code (uppercase letters, digits, `_`), e.g. `ACME_SITE`. Pages, display page templates, style books and navigation menus are deployed to the site by this code. Never use the `L_` prefix: it is reserved for Liferay's own items (`L_GUEST`, `L_GLOBAL`). <!-- covers space-site-management.erc-format -->
*   **Friendly URL:** the site path, e.g. `/acme`; its pages open at `/web/acme/<page>`. Use lowercase letters, digits and `-`. Set it at creation: every page, item and display page URL contains it. It must differ from the friendly URL of every Space in this spec. <!-- covers space-site-management.friendly-url-format --> <!-- covers space-site-management.unique-friendly-urls -->
*   **Description:** one sentence, per language.
*   **Membership Type:** `open` (anyone may join), `restricted` (users request membership) or `private` (members are added by administrators). Use `private` unless the demo shows joining a site. <!-- covers space-site-management.membership-type -->
*   **Virtual Host:** `None`, unless the demo shows the site under a second domain of its own, e.g. `acme-partners.demo`, with pages at `acme-partners.demo/<page>`; that hostname must resolve to the Liferay instance. Never the hostname the instance runs on: it belongs to the instance, and the builder refuses it. To make the instance's own `/` open the main site, set its Home URL in **Instance Settings**. <!-- covers space-site-management.virtual-host -->

### 2. Languages
*   **Default Language:** e.g. `en-US`.
*   **Available Languages:** every language the site's pages and content are translated into, e.g. `en-US, de-DE`.

Always state both. The builder sets them on the site explicitly instead of inheriting them from the instance: a site that inherits its languages can report a wrong default language through the API, and page and content builders read the site's languages from there. Use BCP 47 codes (`en-US`); the builder converts them where an API expects `en_US`. <!-- covers space-site-management.explicit-languages --> <!-- covers space-site-management.bcp47-languages -->

### 3. Spaces
One block per Space the site uses.
*   **Space Name:** per language, e.g. `Acme Newsroom`. Editors see it in the CMS.
*   **Space ERC:** stable External Reference Code, written like the Site ERC (uppercase letters, digits, `_`, never the `L_` prefix), e.g. `ACME_NEWSROOM`. Content structures, items and files refer to the Space by this code, and taxonomy specs name it when their vocabulary or tags are limited to some Spaces.
*   **Type:** always `Space`. <!-- covers space-site-management.space-type -->
*   **Friendly URL:** e.g. `/acme-newsroom`. It becomes part of every CMS item's URL: `/web/<site>/<structure URL separator>/<space friendly URL>/<item URL title>`, e.g. `/web/acme/news/acme-newsroom/new-plant-opens`. Name it readably in the demo's language (lowercase letters, digits, `-`) and set it at creation: changing it later breaks every existing item URL. It must differ from the site's friendly URL and from every other Space's.
*   **Description:** one sentence, per language.
*   **Languages:** the default and available languages of the Space's content. Normally the same as the site's.
*   **Created Here:** `yes` when this spec creates the Space, `connect only` when another site spec creates it. <!-- covers space-site-management.space-created-once -->
*   **Connected Sites:** every site ERC the Space connects to (at least this site), and per site whether the Space's content is searchable there (`yes` when the site's search results must show the Space's items). A site shows a Space's content in Collection Displays, display pages and search only when connected.
*   **Public:** `yes` when visitors who are not signed in see the Space's content on public pages, `no` otherwise. A public Space is public as a whole: every item, image and file in it, including content that editors, custom elements or imports create during the demo, without anyone setting permissions on it. Keep content that only signed-in users may see in a Space of its own that is not public. A guest can read a draft of a public Space's item through the API when it knows the item's id, so drafts in a public Space hold nothing confidential. Only the spec that creates the Space (Created Here `yes`) sets Public; for a `connect only` Space write `-`, because its visibility comes from the spec that creates it. <!-- covers space-site-management.guest-view-creator-only --> <!-- covers space-site-management.public-space-whole --> <!-- covers space-site-management.public-space-drafts -->
*   **Signed-in Users:** `all` (the default) when every signed-in user may see the Space's content, `roles only` when only some personas may: Space members and roles that the Roles & Permissions spec gives `VIEW` on the Space's structures with the Space's scope. Liferay lets every signed-in user view every item of a Space unless the Space says `roles only`, so a storyboard where a persona must *not* see some content needs it. A Space with `roles only` is never Public (`yes`), and its content specs never set Guest View `yes`: signed-in users hold every Guest permission. Only the spec that creates the Space sets it; for a `connect only` Space write `-`. <!-- covers space-site-management.signed-in-view-creator-only --> <!-- covers space-site-management.closed-space-not-public --> <!-- covers space-site-management.closed-space-roles-decide -->

Who works in a Space (Space members and roles) belongs to the Users & Accounts specification, because the users are built after the site. What a role may do with a Space's content belongs to the Roles & Permissions specification, as permissions with the Space's scope, never to the Space's default permissions: those become grants on single items that no file controls. <!-- covers space-site-management.space-members-in-users-file --> <!-- covers space-site-management.no-role-default-permissions -->

A Space's content review (all items in the Space go through approval) is not part of this specification: the administration-agent cannot build it. Plan it in a Workflow specification (`WORKFLOW_SPEC_GUIDE.md`) whose **Applies To** lists the Space's structures with the Space's ERC, and leave it out of the Space block here.

### 4. Design Libraries
The design library holds the custom fragments and Style Books the site's pages use. Master pages and display page templates are built in the site itself, never in the design library. Normally one per demo, created by the main site spec and connected to every site that uses its fragments.
*   **Design Library Name:** per language, e.g. `Acme Design`.
*   **Design Library ERC:** written like the Site ERC (uppercase letters, digits, `_`, never the `L_` prefix), e.g. `ACME_DESIGN`. Fragment specs name it for their fragment set.
*   **Created Here:** `yes`, or `connect only` when another site spec creates it.
*   **Connected Sites:** every site ERC whose pages use its fragments (at least this site).

Write this section on every Liferay release. On one without design libraries (the 2026.Q1 LTS) the site script skips it, fragments go into the Global site and Style Books into each **Connected Site**, so the list of connected sites matters there too.

### 5. Instance Settings
The demo's main site spec always has them, so that the instance's own URL behaves like the main site: `/` opens its home page, signing in lands on its pages and signing out returns to it. Every other site spec writes `None`. They apply to the whole instance. <!-- covers space-site-management.one-instance-file --> <!-- covers space-site-management.instance-routes-main-site -->
*   **Default Language:** the instance's default language: the main site's default language, e.g. `de-DE`. Liferay takes a site's key from its name in this language.
*   **Languages:** every language a site or Space of the demo uses, e.g. `de-DE, nl-NL, pl-PL`. A site created before the instance offers one of its languages never shows it. <!-- covers space-site-management.instance-languages -->
*   **Instance Name:** the name Liferay shows at the end of page titles and in e-mails, e.g. `Acme Group`. It must differ from the name of every site and Space of the demo, in the default language: Liferay refuses an instance name that a site or Space has, so when the main site is called `Acme Industries`, name the instance `Acme Group` or `Acme`. <!-- covers space-site-management.instance-name-unique -->
*   **Home URL:** where `/` goes, normally the main site's home page, e.g. `/web/acme/home`.
*   **Landing Page:** where users land after signing in, e.g. `/web/acme/dashboard`.
*   **Logout Page:** where users land after signing out, e.g. `/web/acme/home`.

The administration-agent writes them to `liferay/instance.json` and deploys it before the main site; the pages are built later, so a page that doesn't exist yet is only a warning. Setting the Home URL overwrites the instance's name with the Instance Name and clears its legal details (legal name, ID, type and the like), which a demo instance doesn't use. The site logo and "show site name" can't be set through Liferay's APIs, so leave them out: the logo goes into the header fragment on the master page, SVG or PNG. The site's Style Book and global CSS/JS go on its master page (Page Assembly spec). <!-- covers space-site-management.no-site-logo --> <!-- covers space-site-management.style-book-on-master-page -->

### Demo Requirements
Concrete outcomes the demo relies on, e.g. "`/web/acme/home` opens for a visitor who is not signed in", "the site shows its pages in English and German", "`anna.berger@acme.com` can create News Article items in the Acme Newsroom Space".

---
