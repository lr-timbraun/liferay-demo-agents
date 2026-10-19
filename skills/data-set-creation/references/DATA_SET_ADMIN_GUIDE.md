# Liferay Data Sets Administration Guide

This reference guide provides the exact REST API endpoints, JSON payload structures, and best practices for creating and configuring Liferay **Data Sets** via the `data-set-admin` API.

---

## 1. Overview & Core Endpoints

A **Data Set** is a configurable table, list, or card view over any Liferay REST collection (most commonly custom Objects at `/o/c/<plural>`, Commerce products, or headless delivery collections).

### Key Architectural Rules
1. **No Version Segment:** The module path is strictly `/o/data-set-admin/data-sets`. Do NOT use `/v1.0/` (which returns a `404`).
2. **Target REST Path Construction:** The full fetch URL constructed by Liferay is `"/o" + restApplication + restEndpoint`.
   - For custom Objects: `restApplication: "/c/<plural>"`, `restEndpoint: "/"`
   - For versioned Headless modules (e.g. Accounts): `restApplication: "/headless-admin-user"`, `restEndpoint: "/v1.0/accounts"`
3. **Idempotent Single-Call Creation:** Send the Data Set and all child elements (columns, sorts, filters) **inline in a single PUT request** to `/o/data-set-admin/data-sets/by-external-reference-code/{ERC}`. This creates the set if new and updates all child elements in place.

---

## 2. Unified Idempotent PUT Payload Schema

```json
{
  "active": true,
  "defaultItemsPerPage": 20,
  "defaultVisualizationMode": "table",
  "externalReferenceCode": "MY_OBJECT_DATA_SET",
  "hideManagementBarInEmptyState": false,
  "label": "My Object Data Set",
  "listOfItemsPerPage": "10, 20, 50",
  "restApplication": "/c/myobjects",
  "restEndpoint": "/",
  "restSchema": "MyObject",
  "showSearch": true,
  "tableSectionsOrder": "col_title,col_status,col_date",
  "dataSetToDataSetTableSections": [
    {
      "externalReferenceCode": "col_title",
      "fieldName": "title",
      "label_i18n": {
        "en-US": "Title"
      },
      "renderer": "default",
      "rendererType": "internal",
      "sortable": true,
      "type": "string"
    },
    {
      "externalReferenceCode": "col_status",
      "fieldName": "status.name",
      "label_i18n": {
        "en-US": "Status"
      },
      "renderer": "label",
      "rendererType": "internal",
      "sortable": false,
      "type": "string"
    },
    {
      "externalReferenceCode": "col_date",
      "fieldName": "createDate",
      "label_i18n": {
        "en-US": "Created Date"
      },
      "renderer": "dateTime",
      "rendererType": "internal",
      "sortable": true,
      "type": "string"
    }
  ],
  "dataSetToDataSetSorts": [
    {
      "externalReferenceCode": "sort_createDate_desc",
      "fieldName": "createDate",
      "order": "desc",
      "type": "field"
    }
  ]
}
```

---

## 3. Columns & Renderers (`dataSetToDataSetTableSections`)

### Built-in `renderer` Keys
- `default`: Raw string or number.
- `label`: Pill / badge display (ideal for statuses, tags, or picklists).
- `date`: Formatted date (e.g. `MMM DD, YYYY`).
- `dateTime`: Local date and time.
- `boolean`: Localized Yes/No switch.
- `status`: Native Liferay workflow status badge.
- `link`: Clickable text hyperlink.
- `image`: Thumbnail / image preview.
- `actionLink`: Actionable button.

### Dot-Notation Rules
- **Picklists:** Use `fieldName.name` (localized label) or `fieldName.key` (raw key).
- **Relationships:** Use `<relationshipName>.<field>` (e.g. `accountToOrders.accountName`) to display parent or related entity attributes.
- **Sorting Restriction:** Only direct fields can be sorted (`sortable: true`). Relationship dotted fields cannot be sorted by the backend API and must have `sortable: false`.

---

## 4. Filters & Actions

### Selection Filters (`dataSetToDataSetSelectionFilters`)
Provides multi-select dropdown filters over picklist or status fields:
```json
{
  "externalReferenceCode": "filter_status",
  "fieldName": "status.key",
  "label_i18n": {
    "en-US": "Status"
  },
  "multiple": true,
  "type": "string"
}
```

### Date Filters (`dataSetToDataSetDateFilters`)
Provides date-range picker filtering:
```json
{
  "externalReferenceCode": "filter_createDate",
  "fieldName": "createDate",
  "label_i18n": {
    "en-US": "Date Range"
  },
  "type": "date"
}
```
