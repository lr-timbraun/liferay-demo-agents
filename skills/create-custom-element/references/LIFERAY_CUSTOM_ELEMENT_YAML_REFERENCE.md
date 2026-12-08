# Liferay Client Extension YAML Configuration Reference

This reference details the mandatory and optional properties allowed inside `client-extension.yaml` for the `customElement` client extension type. OAuth applications (`oAuthApplicationUserAgent`) belong in the microservice's project: see the api-usage skill's [OAUTH2_GUIDE.md](../../api-usage/references/OAUTH2_GUIDE.md).

---

## 1. Global Assembly Block

Every `client-extension.yaml` file must start with a global `assemble` block defining how raw static assets are compiled and packaged into Liferay-ready `.zip` (LUFFA) files.

```yaml
assemble:
    - from: build/static
      into: static
```
*   **`from`**: Directs the compiler to the build output directory of your compilation tool (for Create React App, this is `build/static`).
*   **`into`**: Directs Liferay's static server to host the assets inside the virtual `static/` directory of your deployed container.

---

## 2. Custom Element Configuration (`type: customElement`)

The custom element block defines the front-end widget that Liferay will register as a custom HTML5 Web Component.

### Schema Properties:

| Property Name | Type | Default Value | Required | Description |
| :--- | :--- | :--- | :--- | :--- |
| `type` | string | | **Yes** | MUST be set to `customElement`. |
| `name` | string | | **Yes** | The user-friendly name displayed in Liferay's Widget sidebar (e.g. "React User Profile"). |
| `htmlElementName` | string | | **Yes** | The custom HTML tag name registered in the browser (e.g. `react-user-profile`). MUST contain a hyphen and match the custom element definition in your JS source. |
| `friendlyURLMapping` | string | | **Yes** | Unique URL route mapper used by Liferay (typically matches the element ID, e.g. `react-user-profile`). |
| `instanceable` | boolean | | **Yes** | Set to `true` to allow multiple instances of this custom element to be placed on a single page. |
| `urls` | array | | **Yes** | List of JavaScript bundle relative paths (relative to `static/` mapping). Supports glob hashing: `js/main.*.js`. |
| `cssURLs` | array | | No | List of CSS relative paths. Supports glob hashing: `css/main.*.css`. Keys are case-sensitive: Liferay silently ignores `cssUrls`, and the widget then loads no CSS. |
| `useESM` | boolean | | No | Set to `true` if compiling the React elements to support ES modules (Modern DXP recommendation). |
| `portletCategoryName` | string | `category.client-extensions` | No | Sets where the element appears in Liferay's Page Widget sidebar. |
| `panelCategoryKey` | string | | No | Key of Liferay's Control Panel or Site Menu category where the custom element appears as an application (e.g., `site_administration.content`). Only takes effect when `panelAppOrder` is also set. |
| `panelAppOrder` | integer / string | | No | Order position of the custom element among applications inside its panel category (e.g., `700`). Only takes effect when `panelCategoryKey` is also set. |
| `properties` | map | | No | Properties to append as attributes to the custom HTML element, as a YAML map of `key: value` (e.g. `theme: dark`). A list (`- theme=dark`) breaks the workspace build. |
| `sourceCodeURL` | URL | `https://www.liferay.com` | No | The address to the client extension's source repository. |
| `description` | string | | No | A clear description of the custom element client extension. |

### Example:
```yaml
react-user-profile:
    name: React User Profile
    type: customElement
    friendlyURLMapping: react-user-profile
    htmlElementName: react-user-profile
    instanceable: true
    portletCategoryName: category.client-extensions
    panelCategoryKey: site_administration.content
    panelAppOrder: 700
    properties:
        theme: dark
        view: compact
    sourceCodeURL: https://github.com/lr-timbraun/liferay-demo-agents
    description: A React-based user profile dashboard.
    urls:
        - js/main.*.js
    cssURLs:
        - css/main.*.css
    useESM: true
```

---

## 3. API Calls and OAuth2

A custom element has no OAuth property. It calls Liferay's own APIs with `Liferay.Util.fetch` (the user's session, no OAuth application), and a microservice with `OAuth2Client` and the microservice's user agent application. The api-usage skill's [OAUTH2_GUIDE.md](../../api-usage/references/OAUTH2_GUIDE.md) covers both, including scope names.
