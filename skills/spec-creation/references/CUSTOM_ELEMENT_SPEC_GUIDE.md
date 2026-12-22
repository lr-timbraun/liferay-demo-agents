# Specification Guide: Custom Elements (`liferay/specs/client-extensions/`)

A Custom Element specification describes one React custom element client extension: an interactive widget that pages place by its id. The custom-element-agent builds it from this file alone, so every identifier, property, API call and text is written out here.

Name the file after the element's ERC: `liferay/specs/client-extensions/<erc>-spec.md`. The deploy script looks for the spec under this name.

One element serves one purpose. Two purposes (e.g. a ticket list and a ticket form) are two elements with two specs; modes (section 2) only change settings of the one purpose. <!-- covers create-custom-element.one-purpose -->

---

## Mandatory Markdown Structure

### Build Target
*   **Output:** `liferay/client-extensions/<erc>/` (one client extension project per custom element).
*   **Depends on:** the objects, content structures and APIs it calls, by identifier, and the Style Book whose tokens it uses.

### 1. Identity
*   **ERC:** one value used as the project folder, the key in `client-extension.yaml` (pages place the element by it) and the HTML element name: lowercase words joined by `-`, at least two, e.g. `acme-ticket-board`. Never write different values for these. <!-- covers create-custom-element.one-erc -->
*   **Display Name:** as editors see it in the widget list, plus a one-line description.
*   **Friendly URL Mapping:** the URL segment, usually the ERC.
*   **Instanceable:** whether a page can hold more than one instance.
*   **Placement:** the widget category in the page editor, and, when it is also an application, its Control Panel or Site Menu category and order.

### 2. Properties
One row per property the element reads from its attributes: key, allowed values, default, and what it changes. Properties are written as a YAML map in `client-extension.yaml`. When pages use the element in different modes (e.g. `view: compact` on the home page, `view: full` on the detail page), list each mode here so page specs can name it. A mode changes a setting of the element's one purpose; a second purpose is a second element. An element that shows one entry receives the entry's ERC, as a property or a URL parameter, never its friendly URL: object entries cannot be found by friendly URL (api-usage skill, [API_USAGE_GUIDE.md](../../api-usage/references/API_USAGE_GUIDE.md#5-finding-one-object-entry)). Write `None` if the element has no properties. <!-- covers create-custom-element.one-purpose --> <!-- covers api-usage.erc-not-friendly-url -->

### 3. User Interface
*   **Views and Components:** each screen or state the element shows (list, detail, form, wizard steps) and the components on it.
*   **Layout and Styling:** layout per viewport, and the Style Book tokens for colors, spacing and typography (never hard-coded values). <!-- covers create-custom-element.style-book-tokens -->
*   **States:** loading, empty, error and success states, each with its text.
*   **Texts:** every visible label, button and message per language the demo uses.

### 4. Data and API Calls
One row per call: method, path, purpose, request body (fields and where their values come from), and the response fields used. For objects, use their REST path (e.g. `/o/c/supporttickets`). A call that creates an entry leaves out `externalReferenceCode` (Liferay generates one) or sets a generated id; an upload gets a file name with a generated id before the original name, and no title or a unique one. Never derive an ERC, file name or document title from user input or a fixed text: the second submit collides (api-usage skill, [API_USAGE_GUIDE.md](../../api-usage/references/API_USAGE_GUIDE.md#7-identifiers-created-at-run-time)). For each upload, state who must open the file: only the owner, site members (e.g. a reviewer) or anyone, guests included (`viewableBy` `Owner`, `Members` or `Anyone`). State the authentication: the signed-in user's session for Liferay's own APIs (`Liferay.Util.fetch`, no OAuth application), or, for a call to a microservice, the ERC of the microservice's user agent application (declared in the microservice's project, with its scopes). For a microservice call, name the regular role that lets the personas who use the element get a token (`VIEW` and `CREATE_TOKEN` on OAuth2 applications; see the Roles & Permissions guide). State what a guest sees: a guest never gets a token. Every list of CMS content, for guests and signed-in personas alike, calls `/o/c/<plural>/scopes/<Space ERC>/approved`, one call per Space when it spans several, never with the site as scope: a site-scoped list comes back empty for most users while an admin sees every item (guests may list approved items of guest-visible structures; the path without `/approved` answers them 403). Name the Space ERC in the row. The `<plural>` of a CMS structure is its ERC without underscores, in lower case and plural (`ACME_NEWS_ARTICLE` is `/o/c/acmenewsarticles`), never a name made from its display name. <!-- covers api-usage.cms-lists-per-space --> <!-- covers api-usage.cms-rest-name --> <!-- covers api-usage.generated-erc --> <!-- covers api-usage.unique-file-name --> <!-- covers api-usage.unique-document-title --> <!-- covers api-usage.upload-viewable-by --> <!-- covers api-usage.liferay-util-fetch --> <!-- covers api-usage.microservice-user-agent-app --> <!-- covers api-usage.token-role --> <!-- covers api-usage.guest-no-token -->

A call to a microservice is the last choice (the spec-creation skill's `SKILL.md`, "Where a custom element's logic runs"): logic that needs no server stays in the element, and a result that changes or belongs to a record comes from an object action or workflow action after the element saves the entry. For each microservice call, add a line `**Direct Call Reason:**` that says why the logic needs a server (a secret, an outside system, protected computation) and why its answer is not stored on a record. `deploy_custom_element.py` warns when the element calls a microservice and its spec has no such line. <!-- covers liferay-microservices.custom-route-unstored -->

When the element saves an entry or runs a `standalone` object action and then shows what the backend action wrote, state how it waits: Liferay runs the action after it has answered the element, so the element reads the entry again (e.g. every 2 seconds, for at most 20 seconds) until the field the action writes is set, and names the state it shows meanwhile and after the last try. <!-- covers liferay-microservices.actions-dont-wait -->

### 5. Behavior
Interactions (filtering, sorting, paging, submitting, navigation inside the element, links out to pages by URL), validation rules for forms, events the element sends or listens to, and what happens after a successful write. Write `None` for a read-only element without interaction.

### Demo Requirements
Concrete outcomes the demo relies on, e.g. "submitting the form creates a ticket owned by the signed-in user and shows it at the top of the list", "the compact view shows at most 3 items".
