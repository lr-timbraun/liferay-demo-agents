import json
import os
import shutil
import sys


def command(*args):
    """The argument list that starts LDM with these arguments: ldm resolved the way a terminal resolves it.

    Python starts a program named in an argument list without a shell, and on Windows that finds only ldm.exe, never
    the ldm.cmd that LDM 2.28.0's upgrade leaves where a single-file install's ldm.exe was (#516). shutil.which()
    searches PATH with PATHEXT, as the terminal does. When nothing is found, the plain name stays, so the caller's
    "ldm is not on PATH" handling still applies.
    """
    return [shutil.which("ldm") or "ldm", *[str(arg) for arg in args]]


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
    LDM writes it as JSON and converts an older key=value file to JSON whenever it reads one,
    so a file that is not JSON is refused with the command that converts it.
    """
    meta_path = os.path.join(os.getcwd(), "meta")
    if not os.path.exists(meta_path):
        print("Error: LDM 'meta' file not found in the project root. Run this from an LDM project directory.")
        sys.exit(1)

    with open(meta_path, encoding="utf-8-sig") as f:
        content = f.read()
    if not content.strip():
        return {}  # LDM, too, reads an empty meta file as a project without metadata
    try:
        meta = json.loads(content)
    except ValueError:
        meta = None
    if not isinstance(meta, dict):
        print(
            "Error: the LDM 'meta' file is not in LDM's JSON format. Run 'ldm info' in the project root once: "
            "LDM converts an older meta file to JSON when it reads it. Then run this again."
        )
        sys.exit(1)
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
    Returns the (email, password) of the portal's default administrator: the "admin" entry of the meta's
    credentials list, which LDM fills from the portal properties, or the portal default without one.
    """
    admin_email = "test@liferay.com"
    admin_password = "test"

    credentials = meta.get("credentials")
    for cred in credentials if isinstance(credentials, list) else []:
        if isinstance(cred, dict) and cred.get("type") == "admin":
            admin_email = cred.get("email", admin_email)
            admin_password = cred.get("password", admin_password)
            break

    return admin_email, admin_password
