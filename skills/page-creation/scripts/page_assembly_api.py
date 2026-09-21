#!/usr/bin/env python3
import os
import sys
import json
import urllib.request
import urllib.error

# Append workspace root directory to sys.path (going up three levels from skills/page-creation/scripts/)
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))
from scripts import env_utils

def put_content_page(site_erc, page_erc, page_name, friendly_url, page_elements):
    """
    Creates or updates a Content Page using Liferay's Page Management single-endpoint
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
    
    # Single PUT Page creation/update endpoint (Page Management API)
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
        # Ignore SSL checks for local container operations
        import ssl
        ctx = ssl._create_unverified_context()
        with urllib.request.urlopen(req, context=ctx) as response:
            print(f"[SUCCESS] Page '{page_name}' created/published programmatically via Page Management REST API.")
            return True
    except urllib.error.HTTPError as e:
        print(f"Error: Unified SitePage PUT failed. HTTP {e.code}: {e.read().decode('utf-8')}")
        return False
    except Exception as e:
        print(f"Error: Connection to {host} failed: {e}")
        return False

if __name__ == "__main__":
    # Test script locally if executed directly
    if len(sys.argv) < 5:
        print("Usage: python page_assembly_api.py <site_erc> <page_erc> <page_name> <friendly_url>")
        sys.exit(1)
        
    site_erc = sys.argv[1]
    page_erc = sys.argv[2]
    page_name = sys.argv[3]
    friendly_url = sys.argv[4]
    
    # Standard blank container for initial bootstrap test
    test_container = {
        "externalReferenceCode": "test-container-erc",
        "position": 0,
        "pageElementDefinition": {
            "type": "Container",
            "indexed": True
        },
        "pageElements": [],
        "parentExternalReferenceCode": ""
    }
    
    success = put_content_page(site_erc, page_erc, page_name, friendly_url, [test_container])
    sys.exit(0 if success else 1)
