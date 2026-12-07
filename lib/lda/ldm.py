import json
import os
import sys


def https_host(url):
    """
    Normalizes a Liferay host URL. LDA always runs Liferay over SSL, so plain http:// is rejected.
    """
    url = url.strip().rstrip("/")
    if url.startswith("http://"):
        print(f"Error: '{url}' uses http://. LDA requires Liferay to run with SSL (https://).")
        sys.exit(1)
    if not url.startswith("https://"):
        url = "https://" + url
    return url


def read_meta():
    """
    Reads the LDM project's ./meta file (written by `ldm init`) from the project root.
    Accepts both the JSON and the key=value format.
    """
    meta_path = os.path.join(os.getcwd(), "meta")
    if not os.path.exists(meta_path):
        print("Error: LDM 'meta' file not found in the project root. Run this from an LDM project directory.")
        sys.exit(1)

    with open(meta_path, encoding="utf-8") as f:
        content = f.read()
    try:
        return json.loads(content)
    except ValueError:
        meta = {}
        for line in content.splitlines():
            line = line.strip()
            if line and "=" in line:
                key, val = line.split("=", 1)
                meta[key.strip()] = val.strip().strip('"').strip("'")
        return meta


def get_host(meta):
    """
    Reconstructs LIFERAY_HOST from LDM meta. Fails if the project does not have SSL enabled.
    """
    if str(meta.get("ssl", "false")).lower() != "true":
        print(
            "Error: This LDM project does not have SSL enabled (meta 'ssl' is not true). LDA requires Liferay to run with SSL."
        )
        sys.exit(1)
    url = f"https://{meta.get('host_name', 'localhost')}"
    ssl_port = str(meta.get("ssl_port", "443"))
    if ssl_port != "443":
        url += f":{ssl_port}"
    return url


def get_default_admin(meta):
    """
    Returns the (email, password) of the portal's default administrator from LDM meta.
    """
    admin_email = "test@liferay.com"
    admin_password = "test"

    credentials = meta.get("credentials", [])
    if isinstance(credentials, list):
        for cred in credentials:
            if isinstance(cred, dict) and cred.get("type") == "admin":
                admin_email = cred.get("email", admin_email)
                admin_password = cred.get("password", admin_password)
                break
    else:
        # key=value meta files store the admin as a prefix and password
        admin_email = f"{meta.get('admin_prefix', 'test')}@liferay.com"
        admin_password = meta.get("admin_password", "test")

    return admin_email, admin_password
