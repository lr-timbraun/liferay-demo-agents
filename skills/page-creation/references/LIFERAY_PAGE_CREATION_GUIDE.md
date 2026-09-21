# Liferay Page Management API (LPD-35443) Reference Guide

This reference guide provides the exact REST API endpoints, JSON payload structures, and programmatic schemas required to programmatically create, layout, and assemble Liferay Master Pages, Display Page Templates, and Content Pages over the network using Liferay's native **Page Management API (Feature Flag LPD-35443)**.

---

## 1. Core REST Endpoints (LPD-35443)

With the `LPD-35443` feature flag active, Liferay DXP exposes standard REST endpoints to post page specifications directly to sites, master layouts, or display page templates.

### A. Master Page Specifications
- **Post Master Page Specification:** `POST /o/headless-admin-site/v1.0/sites/{siteId}/master-pages/{masterPageId}/page-specifications`
- **Retrieve Master Page Specs:** `GET /o/headless-admin-site/v1.0/sites/{siteId}/master-pages/{masterPageId}/page-specifications`

### B. Display Page Template Specifications
- **Post Display Page Specification:** `POST /o/headless-admin-site/v1.0/sites/{siteId}/display-page-templates/{templateId}/page-specifications`

### C. Page Specification Version Management (`PageSpecificationVersion`)
- **Get Version:** `GET /o/headless-admin-site/v1.0/sites/{siteId}/site-pages/{sitePageId}/page-specification-versions/{versionId}`
- **Delete Version:** `DELETE /o/headless-admin-site/v1.0/sites/{siteId}/site-pages/{sitePageId}/page-specification-versions/{versionId}`
- **List Page Versions:** `GET /o/headless-admin-site/v1.0/sites/{siteId}/site-pages/{sitePageId}/page-specification-versions`

---

## 2. Page Specification JSON Schema

A page's complete visual layout is represented programmatically as a **`ContentPageSpecification`** containing a list of **`PageExperience`** objects, which in turn house a hierarchical tree of recursive **`PageElement`** definitions.

### A. DTO Hierarchy Mapping
1.  **`ContentPageSpecification` (or `PageSpecification`):**
    *   `type`: Must be set strictly to `"CONTENT_PAGE_SPECIFICATION"`.
    *   `pageExperiences`: Array of segment or default page experiences.
2.  **`PageExperience`:**
    *   `externalReferenceCode`: Stable External Reference Code of the experience.
    *   `pageElements`: Array of layout elements.
3.  **`PageElement`:**
    *   `externalReferenceCode`: Stable External Reference Code of the element node.
    *   `position`: Relative visual ordering index.
    *   `pageElementDefinition`: Mapped metadata defining the element type and layout properties:
        *   `type`: Must be set to `CONTAINER`, `DROP_ZONE`, or `FRAGMENT`.
        *   `layout`: Map of grid rows or flex alignments (e.g. `FLEX_ROW`).
    *   `pageElements`: Nested child page elements (for container groupings).

### B. Example LPD-35443 Payload Schema
```json
{
  "type": "CONTENT_PAGE_SPECIFICATION",
  "pageExperiences": [
    {
      "externalReferenceCode": "default-experience-erc",
      "pageElements": [
        {
          "externalReferenceCode": "row-container-erc",
          "position": 1,
          "pageElementDefinition": {
            "type": "CONTAINER",
            "layout": {
              "contentDisplay": "FLEX_ROW"
            }
          },
          "pageElements": [
            {
              "externalReferenceCode": "hero-fragment-placement-erc",
              "position": 1,
              "pageElementDefinition": {
                "type": "FRAGMENT",
                "fragmentEntryKey": "custom-hero-fragment-erc"
              },
              "pageElements": []
            }
          ]
        }
      ]
    }
  ]
}
```

---

## 3. Programmatic Assembly Handshake (Python)

To assemble layouts natively over the network inside your scenario without browser dragging, use this standard LPD-35443 Page Specification POST pipeline:

```python
import sys
import os
import json
import urllib.request

# Import environment config
sys.path.append(os.path.abspath(os.path.join(os.getcwd(), 'scripts')))
import env_utils

def post_page_specification(site_id, page_erc, page_elements):
    """
    Submits a pre-authorized ContentPageSpecification payload containing 
    a hierarchical PageElement layout tree to Liferay's LPD-35443 REST API.
    """
    host = env_utils.get_host().rstrip('/')
    auth_headers = env_utils.get_auth_headers()
    
    # Construct the complete ContentPageSpecification
    payload = {
        "type": "CONTENT_PAGE_SPECIFICATION",
        "pageExperiences": [
            {
                "externalReferenceCode": "experience-" + page_erc,
                "pageElements": page_elements
            }
        ]
    }
    
    # Target LPD-35443 Page Specification POST endpoint
    api_url = f"{host}/o/headless-admin-site/v1.0/sites/{site_id}/site-pages/{page_erc}/page-specifications"
    
    req_headers = {
        "Content-Type": "application/json",
        "Accept": "application/json"
    }
    req_headers.update(auth_headers)
    
    req = urllib.request.Request(
        api_url, 
        data=json.dumps(payload).encode('utf-8'), 
        headers=req_headers, 
        method='POST'
    )
    
    try:
        with urllib.request.urlopen(req) as response:
            res_body = response.read().decode('utf-8')
            print(f"[SUCCESS] Page Specification posted cleanly to page: {page_erc}")
            return True
    except urllib.error.HTTPError as e:
        print(f"Error: LPD-35443 API call failed. HTTP {e.code}: {e.read().decode('utf-8')}")
        return False
```
