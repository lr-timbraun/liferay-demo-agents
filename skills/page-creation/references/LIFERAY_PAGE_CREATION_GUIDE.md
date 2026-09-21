# Liferay Page Management API (LPD-35443) Reference Guide

This reference guide provides the exact REST API endpoints, JSON payload structures, and programmatic schemas required to programmatically create, layout, and assemble Liferay pages using the native **Page Management API (Feature Flag LPD-35443)** inside the `headless-admin-site` application.

---

## 1. Single Unified REST Endpoint

Under the `LPD-35443` feature flag, all page operations (creation, updates, and layout composition) are consolidated into a single, unified endpoint suffix:

- **Create or Update Page:** 
  `PUT /o/headless-admin-site/v1.0/sites/{siteExternalReferenceCode}/site-pages/{sitePageExternalReferenceCode}`
  *(Creates the page when no page carries that ERC, and updates it when one does).*

- **Read Scraped Page Layouts (MANDATORY):** 
  To retrieve a page's layout specifications and URL history, you MUST append the `nestedFields` parameter to your GET request:
  `GET /o/headless-admin-site/v1.0/sites/{siteExternalReferenceCode}/site-pages/{sitePageExternalReferenceCode}?nestedFields=pageSpecifications,friendlyUrlHistory`
  *(Warning: A page read without nestedFields carries no specifications. Sending that response to an environment will create an empty page!)*

---

## 2. Core SitePage Properties & DTO Schema

Every `site-pages` payload requires setting localized maps for names and friendly URL paths, and matching the `type` parameter to the page entity:

### A. Page Type Mapping
- `ContentPage`: Content page
- `EmbeddedPage`: Embedded page
- `LinkToPagePage`: Link to a Page of This Site
- `LinkToURLPage`: Link to URL
- `PageSetPage`: Page Set
*(Note: A request body without a type defaults to creating a widget page, bypassing the Widget Pages flag check).*

### B. Localization Schema
Page titles and URL slugs must be mapped using standard ISO language-locale JSON dictionaries:
*   `name_i18n`: `{"en_US": "My Page Name"}`
*   `friendlyUrlPath_i18n`: `{"en_US": "/my-page"}`

---

## 3. Nested Page Specifications Schema

Page layouts (experiences, rows, columns, and fragment instances) are sent as a nested **`pageSpecifications`** array directly inside the main `site-page` payload.
- A Content Page always has a draft layout and a published layout, each with its own page specification.
- Creating a page allows sending one (Liferay derives the other).
- Updating a page requires sending **both** specifications in the payload.

### A. Example Unified LPD-35443 Payload Schema
```json
{
  "externalReferenceCode": "partner-storefront-erc",
  "type": "ContentPage",
  "name_i18n": {
    "en_US": "Partner Storefront"
  },
  "friendlyUrlPath_i18n": {
    "en_US": "/partner-storefront"
  },
  "pageSpecifications": [
    {
      "draft": true,
      "type": "CONTENT_PAGE_SPECIFICATION",
      "pageExperiences": [
        {
          "externalReferenceCode": "experience-default-erc",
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
    },
    {
      "draft": false,
      "type": "CONTENT_PAGE_SPECIFICATION",
      "pageExperiences": [
        {
          "externalReferenceCode": "experience-default-erc",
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
  ]
}
```

---

## 4. Programmatic API Assembly (Python)

```python
import sys
import os
import json
import urllib.request

# Import environment config
sys.path.append(os.path.abspath(os.path.join(os.getcwd(), 'scripts')))
import env_utils

def put_content_page(site_erc, page_erc, page_name, friendly_url, page_elements):
    """
    Creates or updates a Content Page using Liferay's LPD-35443 single-endpoint
    PUT API, nesting both draft and published layout specifications.
    """
    host = env_utils.get_host().rstrip('/')
    auth_headers = env_utils.get_auth_headers()
    
    # Construct draft and published page specifications
    draft_spec = {
        "draft": True,
        "type": "CONTENT_PAGE_SPECIFICATION",
        "pageExperiences": [
            {
                "externalReferenceCode": "experience-draft-" + page_erc,
                "pageElements": page_elements
            }
        ]
    }
    
    published_spec = {
        "draft": False,
        "type": "CONTENT_PAGE_SPECIFICATION",
        "pageExperiences": [
            {
                "externalReferenceCode": "experience-pub-" + page_erc,
                "pageElements": page_elements
            }
        ]
    }
    
    # Unified Site Page DTO Payload
    payload = {
        "externalReferenceCode": page_erc,
        "type": "ContentPage",
        "name_i18n": {
            "en_US": page_name
        },
        "friendlyUrlPath_i18n": {
            "en_US": friendly_url
        },
        "pageSpecifications": [draft_spec, published_spec]
    }
    
    # Single LPD-35443 PUT Page creation/update endpoint
    api_url = f"{host}/o/headless-admin-site/v1.0/sites/{site_erc}/site-pages/{page_erc}"
    
    req_headers = {
        "Content-Type": "application/json",
        "Accept": "application/json"
    }
    req_headers.update(auth_headers)
    
    req = urllib.request.Request(
        api_url, 
        data=json.dumps(payload).encode('utf-8'), 
        headers=req_headers, 
        method='PUT'
    )
    
    try:
        with urllib.request.urlopen(req) as response:
            print(f"[SUCCESS] Page '{page_name}' created/updated programmatically via LPD-35443 REST API.")
            return True
    except urllib.error.HTTPError as e:
        print(f"Error: Unified SitePage PUT failed. HTTP {e.code}: {e.read().decode('utf-8')}")
        return False
```
