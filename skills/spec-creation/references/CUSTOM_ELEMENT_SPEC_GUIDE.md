# Specification Guide: Custom Elements (`liferay/specs/client-extensions/`)

A Custom Element specification describes one React custom element client extension: an interactive widget that pages place by its id. The custom-element-agent builds it from this file alone, so every identifier, property, API call and text is written out here.

Name the file after the extension: `liferay/specs/client-extensions/<extension-id>-spec.md`.

---

## Mandatory Markdown Structure

### Build Target
*   **Output:** `liferay/client-extensions/<project-name>/` (one client extension project per custom element).
*   **Depends on:** the objects, content structures and APIs it calls, by identifier, and the Style Book whose tokens it uses.

### 1. Identity
*   **Project Name:** the folder name under `liferay/client-extensions/`.
*   **Extension ID:** the top-level key in `client-extension.yaml`. Pages place the element by this id.
*   **Display Name:** as editors see it in the widget list, plus a one-line description.
*   **HTML Element Name:** the custom tag (lowercase, must contain a hyphen), e.g. `acme-ticket-board`.
*   **Friendly URL Mapping:** the URL segment, usually the same as the element name.
*   **Instanceable:** whether a page can hold more than one instance.
*   **Placement:** the widget category in the page editor, and, when it is also an application, its Control Panel or Site Menu category and order.

### 2. Properties
One row per property the element reads from its attributes: key, allowed values, default, and what it changes. Properties are written as a YAML map in `client-extension.yaml`. When pages use the element in different modes (e.g. `view: compact` on the home page, `view: full` on the detail page), list each mode here so page specs can name it. Write `None` if the element has no properties.

### 3. User Interface
*   **Views and Components:** each screen or state the element shows (list, detail, form, wizard steps) and the components on it.
*   **Layout and Styling:** layout per viewport, and the Style Book tokens for colors, spacing and typography (never hard-coded values).
*   **States:** loading, empty, error and success states, each with its text.
*   **Texts:** every visible label, button and message per language the demo uses.

### 4. Data and API Calls
One row per call: method, path, purpose, request body (fields and where their values come from), and the response fields used. For objects, use their REST path (e.g. `/o/c/supporttickets`). State the authentication: the signed-in user's session for Liferay's own APIs (`Liferay.Util.fetch`, no OAuth application), or, for a call to a microservice, the ERC of the microservice's user agent application (declared in the microservice's project, with its scopes). For a microservice call, name the regular role that lets the personas who use the element get a token (`VIEW` and `CREATE_TOKEN` on OAuth2 applications; see the Roles & Permissions guide). State what a guest sees: a guest never gets a token. A public list of CMS content calls `/o/c/<plural>/scopes/<Space ERC>/approved` (guests may list approved items of guest-visible structures; the path without `/approved` answers them 403).

A call to a microservice is the last choice (the spec-creation skill's `SKILL.md`, "Where a custom element's logic runs"): logic that needs no server stays in the element, and a result that changes or belongs to a record comes from an object action or workflow action after the element saves the entry. For each microservice call, add a line `**Direct Call Reason:**` that says why the logic needs a server (a secret, an outside system, protected computation) and why its answer is not stored on a record. `deploy_custom_element.py` warns when the element calls a microservice and its spec has no such line.

When the element saves an entry or runs a `standalone` object action and then shows what the backend action wrote, state how it waits: Liferay runs the action after it has answered the element, so the element reads the entry again (e.g. every 2 seconds, for at most 20 seconds) until the field the action writes is set, and names the state it shows meanwhile and after the last try.

### 5. Behavior
Interactions (filtering, sorting, paging, submitting, navigation inside the element, links out to pages by URL), validation rules for forms, events the element sends or listens to, and what happens after a successful write. Write `None` for a read-only element without interaction.

### Demo Requirements
Concrete outcomes the demo relies on, e.g. "submitting the form creates a ticket owned by the signed-in user and shows it at the top of the list", "the compact view shows at most 3 items".
