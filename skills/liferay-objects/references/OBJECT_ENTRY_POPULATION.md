# Guide: Populating Liferay Object Entries

This guide provides the implementation patterns for programmatically generating and submitting demo data entries to published Liferay Objects.

## Core API Details
- **Endpoint:** `POST /o/c/{objectPluralName}/`
- **Auth:** Basic Auth (using credentials resolved securely via the shared `lda.env` library).

## Implementation Pattern (Python)

```python
import sys
import os
import requests
import json

# This script lives in the demo workspace, so point at the extension's shared library explicitly
sys.path.insert(0, r"<extension_root>/lib")
from lda import env

email = env.get_admin_email()
password = env.get_admin_password()
host = env.get_host()

def create_entry(plural_name, entry_data):
    url = f"{host}/o/c/{plural_name}/"
    response = requests.post(url, auth=(email, password), json=entry_data)
    return response.json()
```

## Mandatory Standards
- **Industry Relevance:** Data MUST be directly related to the prospect's industry (e.g., "Healthcare Patient Records" for a hospital).
- **No Placeholders:** Avoid "test", "lorem ipsum", or "123". Use realistic names, dates, and descriptions.
- **Spec Alignment:** Create every explicit entry from the spec exactly as listed, then the generated entries following its count and distributions. Check the spec's Demo Requirements against the result.
- **Relational Integrity:** When linking entries, use the `r_{relationshipName}_{relatedObject}Id` format and provide the exact integer ID of the related entity.

## Data Generation Tips
- Use Python's `random` or `faker` (if available) to create variability.
- Always include a unique `externalReferenceCode` for every entry to allow for idempotent updates: the spec's entry ERC for explicit entries, a derived one (e.g. `<object-erc>-gen-001`) for generated entries.
- Format dates according to ISO 8601 (e.g., `2025-12-16T14:30:00Z`).
