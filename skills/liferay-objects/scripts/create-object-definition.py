#!/usr/bin/env python3
import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

# Locate the extension's shared library (lib/lda) from wherever this script lives
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import env, roles
from lda.rest import Liferay


def make_request(url, payload=None, method="POST"):
    """Helper to perform urllib JSON requests, authenticated with the admin account from .env."""
    headers = {
        "Accept": "application/json",
    }
    headers.update(env.get_auth_headers())

    data_bytes = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data_bytes = json.dumps(payload).encode("utf-8")
    elif method in ("POST", "PUT"):
        data_bytes = b""

    req = urllib.request.Request(url, data=data_bytes, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req) as response:
            status = response.status
            body = response.read().decode("utf-8")
            return status, json.loads(body) if body else {}
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8")
        try:
            err_json = json.loads(body)
        except Exception:
            err_json = {"title": body}
        return e.code, err_json
    except Exception as e:
        return 500, {"title": str(e)}


def find_existing_definition(host, payload):
    """Returns the ID of an existing Object Definition matching the payload's ERC or name, or None."""
    base_url = f"{host}/o/object-admin/v1.0/object-definitions"
    erc = payload.get("externalReferenceCode")
    if erc:
        code, res = make_request(
            f"{base_url}/by-external-reference-code/{urllib.parse.quote(erc, safe='')}", method="GET"
        )
        if code == 200 and res.get("id"):
            return res["id"]

    # No ERC match: page through every definition (the API returns 20 per page by default).
    page, last_page = 1, 1
    while page <= last_page:
        code, res = make_request(f"{base_url}?page={page}&pageSize=100", method="GET")
        if code != 200:
            return None
        for item in res.get("items", []):
            if item.get("name") == payload.get("name") or (erc and item.get("externalReferenceCode") == erc):
                return item.get("id")
        last_page = res.get("lastPage", 1)
        page += 1
    return None


def main():
    parser = argparse.ArgumentParser(
        description="Create and publish a Liferay Object Definition. Credentials are read from the workspace .env."
    )
    parser.add_argument("payload_path", type=str, help="Path to the object-definition.json payload")
    parser.add_argument("--host", help="Override Liferay host URL")

    args = parser.parse_args()

    host = (args.host or env.get_host()).rstrip("/")

    # Check payload file
    if not os.path.exists(args.payload_path):
        print(f"Error: Payload file missing at {args.payload_path}")
        sys.exit(1)

    with open(args.payload_path, encoding="utf-8") as f:
        try:
            payload = json.load(f)
        except Exception as e:
            print(f"Error: Failed to parse JSON payload ({e})")
            sys.exit(1)

    # LDA's own property, not Liferay's: visitors who are not signed in may view the entries (public pages)
    guest_view = payload.pop("guestView", False)
    if not isinstance(guest_view, bool):
        print("Error: 'guestView' must be true or false")
        sys.exit(1)
    # Also LDA's own: visitors who are not signed in may add entries (they see and can submit the object's forms)
    guest_add = payload.pop("guestAdd", False)
    if not isinstance(guest_add, bool):
        print("Error: 'guestAdd' must be true or false")
        sys.exit(1)

    print(f"Connecting to Liferay instance at {host}...")

    # 1. Create the Object Definition
    create_url = f"{host}/o/object-admin/v1.0/object-definitions"
    print(f"Submitting Object Definition creation request for: {payload.get('name', 'Unnamed Object')}")

    code, res = make_request(create_url, payload=payload, method="POST")

    if code in (200, 201):
        definition_id = res.get("id")
        print(f"[SUCCESS] Object Definition created! ID: {definition_id}")
    elif code == 409 or (code == 400 and "Duplicate" in str(res.get("title", ""))):
        # Liferay answers an existing object with 400 "Duplicate name ..." (2026.Q4), older releases with 409
        print("[INFO] Object already exists. Attempting to resolve details...")
        definition_id = find_existing_definition(host, payload)
        if definition_id:
            print(f"Found existing Object Definition ID: {definition_id}")
        else:
            print("Error: Conflict detected but could not resolve existing definition ID.")
            sys.exit(1)
    else:
        print(f"Error: Failed to create Object Definition. HTTP {code}: {res.get('title', 'Unknown error')}")
        sys.exit(1)

    # 2. Publish the Object Definition
    publish_url = f"{host}/o/object-admin/v1.0/object-definitions/{definition_id}/publish"
    print(f"Publishing Object Definition (ID: {definition_id})...")

    pub_code, pub_res = make_request(publish_url, method="POST")

    if pub_code in (200, 202):
        print("[SUCCESS] Object Definition published and synchronized successfully!")
    elif pub_code == 409 or (pub_code == 400 and "already published" in str(pub_res.get("title", ""))):
        print("[INFO] Object Definition is already published.")
    else:
        print(f"Error: Failed to publish Object Definition. HTTP {pub_code}: {pub_res.get('title', 'Unknown error')}")
        sys.exit(1)

    if guest_view:
        grant_guest_view(host, definition_id)
    if guest_add:
        grant_guest_add(definition_id)


def grant_guest_add(definition_id):
    """Guest may add entries: Liferay shows an object's form only to users with this permission (2026.Q4.2)."""
    liferay = Liferay()
    resource = f"com.liferay.object#{definition_id}"
    added = roles.grant(liferay, "Guest", resource, ["ADD_OBJECT_ENTRY"])
    if not roles.holds(roles.find(liferay, "Guest"), resource, "ADD_OBJECT_ENTRY"):
        print("Error: Guest still has no permission to add entries.")
        sys.exit(1)
    print("[SUCCESS] Guests may add entries" + (" (granted)." if added else " (already granted)."))


def grant_guest_view(host, definition_id):
    """Guest may view every entry of the object (company scope), checked with a call that has no credentials."""
    code, definition = make_request(f"{host}/o/object-admin/v1.0/object-definitions/{definition_id}", method="GET")
    if code != 200:
        print(f"Error: cannot read the Object Definition back (HTTP {code}).")
        sys.exit(1)
    liferay = Liferay()
    added = roles.grant(liferay, "Guest", definition["className"], ["VIEW"])
    if not roles.holds(roles.find(liferay, "Guest"), definition["className"], "VIEW"):
        print("Error: Guest still has no view permission on the entries.")
        sys.exit(1)
    # A site-scoped object lists entries per site (/scopes/<site>); the role check above covers it
    status = 200
    if definition.get("scope") != "site":
        status, _ = liferay.as_guest().get(f"{definition['restContextPath']}?pageSize=1")
    if status != 200:
        print(f"Error: a visitor who is not signed in cannot read the entries (HTTP {status}).")
        sys.exit(1)
    print("[SUCCESS] Guests may view the entries" + (" (granted)." if added else " (already granted)."))


if __name__ == "__main__":
    main()
