---
name: create-custom-element
description: Implementation guidance for creating React-based Custom Element Client Extensions in Liferay.
---

# Skill: Create Custom Element (Sub-Agent Implementation)

## Description
This skill provides implementation guidance for creating sophisticated, decoupled UI components using React-based Custom Element Client Extensions. It is designed to be executed by a sub-agent using an intent-based specification.

## STRICT EXECUTION PROTOCOL (MANDATORY READS)

You MUST NOT attempt to build React-based client extensions from memory. You MUST read the following reference documents BEFORE generating any code:

- **React CX Guide**: Read **[REACT_CUSTOM_ELEMENT_GUIDE.md](references/REACT_CUSTOM_ELEMENT_GUIDE.md)** to obtain the verified project structure, `client-extension.yaml` configuration, and React mounting logic.
- **YAML Configuration Schema**: Read **[LIFERAY_CUSTOM_ELEMENT_YAML_REFERENCE.md](references/LIFERAY_CUSTOM_ELEMENT_YAML_REFERENCE.md)** to obtain the validated properties and options of a custom element.
- **API calls and OAuth2**: Read the api-usage skill's **[OAUTH2_GUIDE.md](../api-usage/references/OAUTH2_GUIDE.md)** whenever the element calls an API. Liferay's own APIs need only `Liferay.Util.fetch` (session and CSRF token, no OAuth application). A microservice is called with `OAuth2Client` and the microservice's user agent application.

## Supplemental Guidance

### 1. Spec Ingestion
- **Read the Spec:** Locate and read the provided technical specification (e.g., `specs/client-extensions/user-dashboard.md`).
- **Build From the Spec Alone:** The spec is complete: take the project name, extension id, element name, properties, UI texts and API calls from it exactly, because pages place the element by its id and set its properties by key.
- **Identify Technology:** Unless otherwise specified, you MUST use **React** for all custom element development.

### 2. Implementation: Project Structure
- **Location:** `liferay/client-extensions/{project-name}/`
- **Mandatory Logic:**
  - Every project must include a valid `client-extension.yaml` with an `assemble` block.
  - React components MUST be mounted within a standard Web Component class using `createRoot`.
  - Use `/* global Liferay */` for all platform API interactions.

### 3. Styling & Polish
- **MANDATE:** You MUST exclusively use `var(--token-name)` for all declarations where a matching Classic theme token exists.
- **Isolation:** Ensure React component styling is scoped to prevent collisions with the theme.

### 4. Validation Phase
- **Build Simulation:** Verify that the `assemble` block correctly maps `build/static` to `static`.
- **YAML Validation:** Ensure `htmlElementName` matches the custom element definition in the JS source.
- **Interaction Check:** Confirm `disconnectedCallback` correctly unmounts the React root to prevent memory leaks.

## Available Resources
- Liferay Learn - Creating a basic custom element: https://learn.liferay.com/w/dxp/development/integrating-external-applications/creating-a-basic-custom-element
- Liferay Learn - Custom Element YAML Configuration Reference: https://learn.liferay.com/w/dxp/development/integrating-external-applications/creating-a-basic-custom-element/custom-element-yaml-configuration-reference
- Reference: React Custom Element Guide: `references/REACT_CUSTOM_ELEMENT_GUIDE.md`
- Reference: YAML Configuration Schema: `references/LIFERAY_CUSTOM_ELEMENT_YAML_REFERENCE.md`
- Reference: OAuth2 Guide (api-usage skill): `../api-usage/references/OAUTH2_GUIDE.md`
- **Official Liferay Custom Element Samples:**
  - [Sample 1](https://github.com/liferay/liferay-portal/tree/master/workspaces/liferay-sample-workspace/client-extensions/liferay-sample-custom-element-1)
  - [Sample 2](https://github.com/liferay/liferay-portal/tree/master/workspaces/liferay-sample-workspace/client-extensions/liferay-sample-custom-element-2)
  - [Sample 3](https://github.com/liferay/liferay-portal/tree/master/workspaces/liferay-sample-workspace/client-extensions/liferay-sample-custom-element-3)
  - [Sample 4](https://github.com/liferay/liferay-portal/tree/master/workspaces/liferay-sample-workspace/client-extensions/liferay-sample-custom-element-4)
  - [Sample 5](https://github.com/liferay/liferay-portal/tree/master/workspaces/liferay-sample-workspace/client-extensions/liferay-sample-custom-element-5)
  - [Sample 6](https://github.com/liferay/liferay-portal/tree/master/workspaces/liferay-sample-workspace/client-extensions/liferay-sample-custom-element-6)
  - [Sample 7](https://github.com/liferay/liferay-portal/tree/master/workspaces/liferay-sample-workspace/client-extensions/liferay-sample-custom-element-7)
