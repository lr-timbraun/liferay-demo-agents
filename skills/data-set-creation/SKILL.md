---
name: data-set-creation
description: Implementation guidance for creating and configuring Liferay Data Sets (interactive tables, lists, cards, and filters) over Object and Headless REST collections.
---

# Skill: Data Set Creation (Sub-Agent Implementation)

## Description
This skill provides implementation guidance for programmatically defining, configuring, and publishing Liferay **Data Sets** via the `data-set-admin` API, mapping columns, renderers, sorts, and filters to display live REST collections in interactive portal tables and cards.

## STRICT EXECUTION PROTOCOL (MANDATORY READS)

You MUST NOT attempt to configure Data Sets from memory. You MUST load and read these files BEFORE executing Data Set creation tasks:
- **Data Sets Administration Guide**: Read **[references/DATA_SET_ADMIN_GUIDE.md](references/DATA_SET_ADMIN_GUIDE.md)** to obtain the exact unversioned REST paths, single idempotent PUT payloads, renderer types, and dot-notation rules.

## Supplemental Guidance

### 1. Unified Idempotent PUT Call
- Always use the idempotent single-call endpoint: `PUT /o/data-set-admin/data-sets/by-external-reference-code/{ERC}`.
- Send the Data Set definition and all child elements (table columns, sorts, selection filters) **inline in the single request body** using child arrays (`dataSetToDataSetTableSections`, `dataSetToDataSetSorts`, `dataSetToDataSetSelectionFilters`).

### 2. REST Path Construction
- The full fetch URL constructed by Liferay is `"/o" + restApplication + restEndpoint`.
- For custom Objects: `restApplication: "/c/<plural>"`, `restEndpoint: "/"`.
- For versioned Headless modules: `restApplication: "/headless-admin-user"`, `restEndpoint: "/v1.0/accounts"`.

### 3. Column Formatters & Sorting
- Direct fields can be sorted (`sortable: true`).
- Dotted fields (relationship traversals or picklist names) cannot be sorted by backend APIs; set `sortable: false`.
- Use `renderer: "label"` for picklist/status pills, `renderer: "dateTime"` for timestamps, and `renderer: "default"` for raw text.

## Available Resources
- Data Sets Administration Guide: `references/DATA_SET_ADMIN_GUIDE.md`
- Data Set View Template: `templates/data-set-view.json`
