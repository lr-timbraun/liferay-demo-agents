---
name: liferay-objects
description: Implementation guidance for programmatically creating, publishing, and populating Liferay Objects.
---

# Skill: Liferay Objects (Sub-Agent Implementation)

## Description
This skill provides implementation guidance for programmatically creating, publishing, and populating Liferay Objects. It is designed to be executed by a sub-agent using an intent-based specification.

## STRICT EXECUTION PROTOCOL (MANDATORY READS)

You MUST NOT attempt to write Object creation or population scripts from memory. You MUST read the following reference documents BEFORE generating any code:

- **Object Definition**: Read **[OBJECT_DEFINITION_CREATION.md](references/OBJECT_DEFINITION_CREATION.md)** to obtain the validated field requirements and schema logic.
- **Object Population**: Read **[OBJECT_ENTRY_POPULATION.md](references/OBJECT_ENTRY_POPULATION.md)** to obtain the templates and industry-relevance standards for generating demo data entries.
- **API Payloads**: Read **[templates/object-definition.json](templates/object-definition.json)** to obtain the exact JSON structure required for Object Definition creation.

## Supplemental Guidance

### 1. Spec Ingestion
- **Read the Spec:** Locate and read the provided technical specification (e.g., `specs/objects/support-ticket.md`).
- **Analyze Schema:** Identify the definition, field names, types, labels, picklists, relationships, permissions and entries the spec defines. The spec is complete: build from it alone.
- **Contract Compliance:** You MUST strictly adhere to the field names and data types specified in the spec to ensure interoperability with related Fragments.

### 2. Implementation Preparation
- **Credentials:** You MUST NOT read or parse the local `.env` file directly. You MUST use the shared `lda.env` library (`<extension_root>/lib/lda/env.py`) (`get_host()`, `get_admin_email()`, `get_admin_password()`) to securely resolve credentials and host URLs for all scripts.
- **Python Setup:** The population pattern in `OBJECT_ENTRY_POPULATION.md` uses the `requests` library (`pip install requests`).

### 3. Implementation: API-Driven Workflow
- **Step 1: Definition:** Use the JSON structure in `templates/object-definition.json` to construct your payload.
  - Run the automated script from the project root, where `<skill_dir>` is this skill's own directory (the directory this `SKILL.md` was loaded from): `python <skill_dir>/scripts/create-object-definition.py <path_to_payload.json>`
  - This script handles both the creation and publication of the Object. Running it again finds the existing object by name and publishes it if needed.
  - When the spec's Permissions give Guest view, add `"guestView": true` to the payload: the script grants it and checks it as a guest. When they give Guest add (visitors submit a page's form), add `"guestAdd": true`. Permissions for other roles belong in role files (user-permission-management skill); the users script checks them as each demo user.
- **Step 2: Population:** Use the pattern in `OBJECT_ENTRY_POPULATION.md` to generate and submit industry-specific demo data.

### 3b. Demo-Day Dates
When the spec lists **Demo-Day Dates**, write them to `liferay/objects/<object-erc>/demo-day.json`:
```json
{"object": "ACME_SUPPORT_TICKET", "entries": [{"erc": "TICKET_0042", "dates": {"dueDate": "today+1", "closedAt": "today-2 14:30"}}]}
```
Then run, from the workspace root, `python <skill_dir>/scripts/demo_day.py liferay/objects/<object-erc>/demo-day.json --check`, and the same command without `--check`. Success ends with `Demo day ready`. The script changes only those fields, reads them back, and fails if an update changed an entry's workflow status. The presenter runs it again before every demo, for all objects at once.

### 4. Interoperability & Relationships
- **Relationship Fields:** When linking to other entities, follow the `r_{relationshipName}_{relatedObject}Id` naming convention.
- **Data Consistency:** Ensure that the data you populate matches the field types expected by the corresponding UI Fragments.

### 5. Validation Phase
- **API Check:** Verify that the Object exists and is `published`.
- **Entry Check:** Perform a `GET` request to the Object's REST endpoint to confirm entries were successfully created.

## Available Resources
- Liferay Learn - Objects Overview: https://learn.liferay.com/w/dxp/building-applications/objects
- Liferay Learn - Headless Admin Objects API: https://learn.liferay.com/w/dxp/integration/headless-apis/object-apis/custom-object-apis
- Reference: Object Definition Guide: `references/OBJECT_DEFINITION_CREATION.md`
- Reference: Object Population Guide: `references/OBJECT_ENTRY_POPULATION.md`
- Template: Object Definition Payload: `templates/object-definition.json`
- Automation Script: `scripts/create-object-definition.py`
- Demo-day dates: `scripts/demo_day.py`
