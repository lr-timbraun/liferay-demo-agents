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
Page titles and URL slugs must be mapped using standard BCP 47 language tags (using hyphens, e.g. `en-US`, NOT underscores `en_US`):
*   `name_i18n`: `{"en-US": "My Page Name"}`
*   `friendlyUrlPath_i18n`: `{"en-US": "/my-page"}`

---

## 3. Nested Page Specifications Schema

Page layouts (experiences, rows, columns, and fragment instances) are sent as a nested **`pageSpecifications`** array directly inside the main `site-page` payload.
- A Content Page always has a draft layout and a published layout, each with its own page specification.
- Creating a page allows sending one (Liferay derives the other).
- Updating an existing page requires sending **both** specifications in the payload.

### A. LPD-35443 Critical Validation Guardrails
To prevent DXP validation failures and server-side Java crashes during programmatic updates, you MUST strictly adhere to these six schema and verification constraints:

1.  **The `pageSettings` NullPointer Protection:** You MUST always supply the parent `"pageSettings"` configuration block with `"type": "ContentPageSettings"` inside your PUT payload. Omitting it causes Liferay's layout compiler (`LayoutUtil`) to crash on a null `typeSettingsUnicodeProperties` pointer (throwing a `500 Internal Server Error`).
2.  **The Draft/Published Relation Pointer:** When updating an existing page's layout, Liferay requires you to send both draft and published specifications simultaneously. Crucially, the published specification MUST declare its explicit relationship to the draft specification ERC using the **`draftContentPageSpecificationExternalReferenceCode`** property.
3.  **No `draft` Boolean inside `ContentPageSpecification`:** `draft` is NOT a valid property of the `ContentPageSpecification` object. Sending `"draft": true` or `"draft": false` inside the inner specification will crash Liferay's Jackson deserializer and cause a cascading API failure.
4.  **Strict Page Publication via Status:** To programmatically publish the page layout and prevent it from remaining as an unpublished draft (which returns a 404 at its friendly URL), you MUST explicitly send `"status": "Approved"` on both the draft and published layouts inside the `pageSpecifications` array of your PUT request.
5.  **Title Case Element Types:** Element definitions must use Title Case (Capitalized), NOT uppercase:
    *   `Container` (for rows/sections)
    *   `Grid` (for visual grid matrices)
    *   `Module` (for viewport columns)
    *   `BasicFragment` (for fragment instances)
6.  **Programmatic Publication Verification (The Draft Status Check):** To programmatically assert that a page is fully published and is **no longer a draft** (preventing 404 blocks), query the GET endpoint appending `?nestedFields=pageSpecifications`. In the returned JSON payload, iterate through the `pageSpecifications` array and locate the specification object whose `externalReferenceCode` exactly matches the page's parent `externalReferenceCode` (representing the published layout). You MUST verify that this specific object's **`"status"`** property is strictly set to **`"Approved"`**. If its status is `"Draft"`, the page remains unpublished.

### B. Example Unified LPD-35443 Payload Schema
```json
{
  "externalReferenceCode": "partner-storefront-erc",
  "type": "ContentPage",
  "name_i18n": {
    "en-US": "Partner Storefront"
  },
  "friendlyUrlPath_i18n": {
    "en-US": "/partner-storefront"
  },
  "pageSettings": {
    "hiddenFromNavigation": false,
    "type": "ContentPageSettings"
  },
  "pageSpecifications": [
    {
      "externalReferenceCode": "partner-storefront-erc",
      "draftContentPageSpecificationExternalReferenceCode": "partner-storefront-erc-draft",
      "type": "ContentPageSpecification",
      "status": "Approved",
      "pageExperiences": [
        {
          "externalReferenceCode": "experience-default-erc",
          "key": "DEFAULT",
          "name_i18n": {
            "en-US": "Default"
          },
          "pageElements": [
            {
              "externalReferenceCode": "row-container-erc",
              "position": 1,
              "pageElementDefinition": {
                "type": "Container",
                "indexed": true
              },
              "pageElements": [
                {
                  "externalReferenceCode": "hero-fragment-placement-erc",
                  "position": 1,
                  "pageElementDefinition": {
                    "type": "BasicFragment",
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
      "externalReferenceCode": "partner-storefront-erc-draft",
      "type": "ContentPageSpecification",
      "status": "Approved",
      "pageExperiences": [
        {
          "externalReferenceCode": "experience-default-erc",
          "key": "DEFAULT",
          "name_i18n": {
            "en-US": "Default"
          },
          "pageElements": [
            {
              "externalReferenceCode": "row-container-erc",
              "position": 1,
              "pageElementDefinition": {
                "type": "Container",
                "indexed": true
              },
              "pageElements": [
                {
                  "externalReferenceCode": "hero-fragment-placement-erc",
                  "position": 1,
                  "pageElementDefinition": {
                    "type": "BasicFragment",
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
    PUT API, nesting both draft and published layout specifications and setting
    their status strictly to Approved to publish.
    """
    host = env_utils.get_host().rstrip('/')
    auth_headers = env_utils.get_auth_headers()
    
    # Construct draft and published page specifications
    draft_spec = {
        "externalReferenceCode": page_erc + "-draft",
        "type": "ContentPageSpecification",
        "status": "Approved",
        "pageExperiences": [
            {
                "externalReferenceCode": "experience-draft-" + page_erc,
                "key": "DEFAULT",
                "name_i18n": {
                    "en-US": "Default"
                },
                "pageElements": page_elements
            }
        ]
    }
    
    published_spec = {
        "draftContentPageSpecificationExternalReferenceCode": page_erc + "-draft",
        "externalReferenceCode": page_erc,
        "type": "ContentPageSpecification",
        "status": "Approved",
        "pageExperiences": [
            {
                "externalReferenceCode": "experience-pub-" + page_erc,
                "key": "DEFAULT",
                "name_i18n": {
                    "en-US": "Default"
                },
                "pageElements": page_elements
            }
        ]
    }
    
    # Unified Site Page DTO Payload
    payload = {
        "externalReferenceCode": page_erc,
        "type": "ContentPage",
        "name_i18n": {
            "en-US": page_name
        },
        "friendlyUrlPath_i18n": {
            "en-US": friendly_url
        },
        "pageSettings": {
            "hiddenFromNavigation": False,
            "type": "ContentPageSettings"
        },
        "pageSpecifications": [published_spec, draft_spec]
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
            print(f"[SUCCESS] Page '{page_name}' created/published programmatically via LPD-35443 REST API.")
            return True
    except urllib.error.HTTPError as e:
        print(f"Error: Unified SitePage PUT failed. HTTP {e.code}: {e.read().decode('utf-8')}")
        return False
```
