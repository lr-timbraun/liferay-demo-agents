# Liferay Headless Page Creation and Layout Assembly Guide

This guide details the standard REST API endpoints, JSON payload schemas, and programmatic workflows required to programmatically create, layout, and assemble Liferay Master Pages, Content Page Templates, and regular Content Pages inside a Site.

---

## 1. Native API-Driven Page Assembly Model

In Liferay DXP, page compositions are created and managed over the network via Liferay's native **Headless Delivery API (`/o/headless-delivery/v1.0/`)** endpoints. This completely bypasses any slow, flaky browser-based dragging and dropping inside the visual editor UI.

### A. Core Page Creation Endpoints
- **Create Page:** `POST /o/headless-delivery/v1.0/sites/{siteId}/site-pages`
- **Update Page Layout:** `PUT /o/headless-delivery/v1.0/site-pages/{sitePageId}`
- **Retrieve Page Structure:** `GET /o/headless-delivery/v1.0/site-pages/{sitePageId}`

---

## 2. Page Definition JSON Schema

The visual grid columns, container rows, and sequential fragment placements of a Content Page are defined programmatically inside a unified, hierarchical **`pageDefinition`** JSON tree nested inside your POST/PUT payload.

### A. Mandatory Layout Node Types
1.  **`root`:** The base layout wrapper of the page.
2.  **`row`:** Defines a horizontal grid row container.
3.  **`column`:** Defines a vertical grid column inside a row.
4.  **`fragment`:** Represents an atomic Liferay Page Fragment. Requires:
    *   `fragmentEntryKey`: The stable string-based External Reference Code (ERC) of the Page Fragment.
    *   `configuration`: Map of key-value options defined in the fragment's `configuration.json` schema.

### B. Standard API Payload Schema
```json
{
  "name": "Partner Storefront",
  "friendlyUrlPath": "/partner-storefront",
  "pageDefinition": {
    "pageElement": {
      "type": "root",
      "children": [
        {
          "type": "row",
          "children": [
            {
              "type": "column",
              "children": [
                {
                  "type": "fragment",
                  "fragmentEntryKey": "custom-fragment-erc",
                  "configuration": {
                    "cardBackground": "light",
                    "buttonSize": "large"
                  }
                }
              ]
            }
          ]
        }
      ]
    }
  }
}
```

---

## 3. Programmatic API Workflows (Python)

To assemble and publish a page programmatically inside your scenario, use this standard API layout composition pattern:

```python
import sys
import os
import json
import urllib.request

# Import environment config
sys.path.append(os.path.abspath(os.path.join(os.getcwd(), 'scripts')))
import env_utils

def assemble_content_page(site_id, page_name, friendly_url, fragment_ercs):
    """
    Programmatically creates and assemblies a Content Page inside Liferay Site 
    by submitting a nested pageDefinition JSON payload via Liferay's Headless API.
    """
    host = env_utils.get_host().rstrip('/')
    auth_headers = env_utils.get_auth_headers()
    
    # Construct the sequential layout children list
    layout_children = []
    for erc in fragment_ercs:
        layout_children.append({
            "type": "fragment",
            "fragmentEntryKey": erc,
            "configuration": {}
        })
        
    # Construct the complete pageDefinition JSON payload
    payload = {
        "name": page_name,
        "friendlyUrlPath": friendly_url,
        "pageDefinition": {
            "pageElement": {
                "type": "root",
                "children": [
                    {
                        "type": "row",
                        "children": [
                            {
                                "type": "column",
                                "children": layout_children
                            }
                        ]
                    }
                ]
            }
        }
    }
    
    api_url = f"{host}/o/headless-delivery/v1.0/sites/{site_id}/site-pages"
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
            res_json = json.loads(res_body) if res_body else {}
            print(f"[SUCCESS] Page '{page_name}' assembled successfully! ID: {res_json.get('id')}")
            return res_json.get("id")
    except urllib.error.HTTPError as e:
        print(f"Error: Failed to assemble page. HTTP {e.code}: {e.read().decode('utf-8')}")
        return None
```
