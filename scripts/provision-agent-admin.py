#!/usr/bin/env python3
import base64
import json
import os
import secrets
import string
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

# Locate the extension's shared library (lib/lda) from wherever this script lives
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import env, ldm

AGENT_EMAIL = "shirley.temple@liferay.com"


def generate_secure_password(length=16):
    """Generates a secure password containing uppercase, lowercase, digits, and punctuation."""
    alphabet = string.ascii_letters + string.digits + "!@#$%"
    while True:
        password = "".join(secrets.choice(alphabet) for _ in range(length))
        if (
            any(c.islower() for c in password)
            and any(c.isupper() for c in password)
            and any(c.isdigit() for c in password)
            and any(c in "!@#$%" for c in password)
        ):
            return password


def make_request(url, payload=None, method="GET", auth_header=None, form=None):
    """Helper to perform standard urllib JSON requests."""
    headers = {
        "Accept": "application/json",
    }
    if auth_header:
        headers["Authorization"] = auth_header

    data_bytes = None
    if form is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
        data_bytes = urllib.parse.urlencode(form).encode("utf-8")
    elif payload is not None:
        headers["Content-Type"] = "application/json"
        data_bytes = json.dumps(payload).encode("utf-8")
    elif method == "POST":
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


def basic_auth(email, password):
    return "Basic " + base64.b64encode(f"{email}:{password}".encode()).decode("utf-8")


def can_log_in(host, auth_header):
    code, _ = make_request(f"{host}/o/headless-admin-user/v1.0/my-user-account", auth_header=auth_header)
    return code == 200


def find_agent_user(host, admin_auth):
    """Returns the agent user's account JSON, or None if the user does not exist yet."""
    url = (
        f"{host}/o/headless-admin-user/v1.0/user-accounts/by-email-address/{urllib.parse.quote(AGENT_EMAIL, safe='@')}"
    )
    code, res = make_request(url, auth_header=admin_auth)
    if code == 200:
        return res
    if code == 404:
        return None
    print(f"Error: Failed to look up agent user '{AGENT_EMAIL}'. HTTP {code}: {res.get('title', 'Unknown error')}")
    sys.exit(1)


def create_agent_user(host, admin_auth, password):
    print(f"Creating dedicated agent administrator user '{AGENT_EMAIL}'...")
    payload = {
        "alternateName": "shirley",
        "emailAddress": AGENT_EMAIL,
        "familyName": "Temple",
        "givenName": "Shirley",
        "password": password,
    }
    code, res = make_request(
        f"{host}/o/headless-admin-user/v1.0/user-accounts", payload=payload, method="POST", auth_header=admin_auth
    )
    if code not in (200, 201):
        print(f"Error: Failed to create user account. HTTP {code}: {res.get('title', 'Unknown error')}")
        sys.exit(1)
    print(f"Agent user created successfully! User ID: {res.get('id')}")
    return res


def reset_agent_password(host, admin_auth, user_id, password):
    """The agent user exists from an earlier, unfinished run; give it a known password."""
    print(f"Agent user already exists (ID {user_id}); setting a new password...")
    form = {"userId": user_id, "password1": password, "password2": password, "passwordReset": "false"}
    code, res = make_request(
        f"{host}/api/jsonws/user/update-password", method="POST", auth_header=admin_auth, form=form
    )
    if code != 200 or (isinstance(res, dict) and res.get("exception")):
        detail = res.get("exception") or res.get("title", "Unknown error")
        print(f"Error: Failed to reset the agent user's password. HTTP {code}: {detail}")
        sys.exit(1)


def ensure_administrator_role(host, admin_auth, user):
    if any(r.get("name") == "Administrator" for r in user.get("roleBriefs", [])):
        print("Agent user already has the 'Administrator' role.")
        return

    code, res = make_request(f"{host}/o/headless-admin-user/v1.0/roles?search=Administrator", auth_header=admin_auth)
    admin_role_id = None
    if code == 200:
        for item in res.get("items", []):
            if item.get("name") == "Administrator":
                admin_role_id = item.get("id")
                break
    if not admin_role_id:
        print("Error: Could not resolve 'Administrator' role ID dynamically.")
        sys.exit(1)

    print(f"Assigning 'Administrator' role to agent user (ID {user['id']})...")
    assoc_url = f"{host}/o/headless-admin-user/v1.0/roles/{admin_role_id}/association/user-account/{user['id']}"
    code, res = make_request(assoc_url, method="POST", auth_header=admin_auth)
    if code not in (200, 204):
        print(f"Error: Failed to assign role to agent user. HTTP {code}: {res.get('title', 'Unknown error')}")
        sys.exit(1)
    print("Role assigned successfully.")


def save_agent_credentials(password):
    """Points LIFERAY_ADMIN_EMAIL_ADDRESS / LIFERAY_ADMIN_PASSWORD in .env at the agent account."""
    env_path = env.get_env_path()
    print(f"Saving agent admin credentials to {env_path}...")
    lines = []
    with open(env_path, encoding="utf-8") as f:
        for line in f:
            if line.strip().startswith("LIFERAY_ADMIN_EMAIL_ADDRESS="):
                lines.append(f"LIFERAY_ADMIN_EMAIL_ADDRESS={AGENT_EMAIL}\n")
            elif line.strip().startswith("LIFERAY_ADMIN_PASSWORD="):
                lines.append(f"LIFERAY_ADMIN_PASSWORD={password}\n")
            else:
                lines.append(line)
    with open(env_path, "w", encoding="utf-8") as f:
        f.writelines(lines)
    print("Credentials saved successfully.")


def verify_proxy():
    """Verifies the Liferay API Proxy MCP Server is active and communicating over JSON-RPC stdio."""
    print("Verifying Liferay API Proxy MCP Server is active and available...")

    extension_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    index_path = os.path.join(extension_dir, "index.js")

    if not os.path.exists(index_path):
        print(f"Error: MCP Proxy script not found at {index_path}")
        sys.exit(1)

    # The proxy reads .env from its working directory, which it inherits from this process
    proc_env = os.environ.copy()
    proc_env["NODE_TLS_REJECT_UNAUTHORIZED"] = "0"

    try:
        proc = subprocess.Popen(
            ["node", index_path],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=proc_env,
        )

        # A. Send standard MCP 'initialize' JSON-RPC message
        init_req = (
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "method": "initialize",
                    "params": {
                        "protocolVersion": "2024-11-05",
                        "capabilities": {},
                        "clientInfo": {"name": "scaffold-verifier", "version": "1.0.0"},
                    },
                    "id": 1,
                }
            )
            + "\n"
        )

        proc.stdin.write(init_req)
        proc.stdin.flush()

        init_res_line = proc.stdout.readline()
        init_res = json.loads(init_res_line)

        if "error" in init_res:
            print(f"Error: MCP Proxy initialization failed: {init_res['error'].get('message')}")
            sys.exit(1)

        # B. Send standard MCP 'tools/call' JSON-RPC message to execute 'liferay_get_openapis'
        call_req = (
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "method": "tools/call",
                    "params": {"name": "liferay_get_openapis", "arguments": {}},
                    "id": 2,
                }
            )
            + "\n"
        )

        proc.stdin.write(call_req)
        proc.stdin.flush()

        call_res_line = proc.stdout.readline()
        call_res = json.loads(call_res_line)

        # Close the subprocess cleanly
        proc.terminate()

        if "error" in call_res:
            print(f"Error: MCP Proxy failed to execute tool: {call_res['error'].get('message')}")
            sys.exit(1)

        # Parse the content returned by 'liferay_get_openapis'
        content = call_res.get("result", {}).get("content", [])
        if content and content[0].get("type") == "text":
            text_val = content[0].get("text", "")
            # A successful response from the proxy includes standard OpenAPI categories/links
            if "headless-delivery" in text_val or "headless-admin-user" in text_val or "services" in text_val:
                print("Liferay API Proxy verification successful! Proxy is active, authenticated, and communicating.")
                return

        print("Error: MCP Proxy returned an unexpected response schema during verification.")
        sys.exit(1)

    except Exception as e:
        print(f"Error: Failed to verify connection via MCP Proxy: {e}")
        sys.exit(1)


def main():
    host = ldm.https_host(env.get_host())

    # Already provisioned (e.g. a retry after the proxy check failed): only re-verify the proxy
    if env.get_admin_email() == AGENT_EMAIL and can_log_in(host, env.get_auth_headers()["Authorization"]):
        print(f"Agent admin account '{AGENT_EMAIL}' is already provisioned and working.")
        verify_proxy()
        print("AI Agent Admin Provisioning Complete!")
        return

    # Act as the portal's default administrator. Once .env holds the agent account,
    # the default credentials are only available from LDM meta.
    if env.get_admin_email() == AGENT_EMAIL:
        admin_email, admin_password = ldm.get_default_admin(ldm.read_meta())
    else:
        admin_email, admin_password = env.get_admin_email(), env.get_admin_password()
    admin_auth = basic_auth(admin_email, admin_password)

    print(f"Connecting to Liferay instance at {host} as the default administrator...")
    if not can_log_in(host, admin_auth):
        print(f"Error: Unable to authenticate as the default administrator '{admin_email}'.")
        sys.exit(1)
    print("Authentication with default administrator successful.")

    agent_password = generate_secure_password()
    user = find_agent_user(host, admin_auth)
    if user:
        reset_agent_password(host, admin_auth, user["id"], agent_password)
    else:
        user = create_agent_user(host, admin_auth, agent_password)

    ensure_administrator_role(host, admin_auth, user)

    print("Verifying the agent admin account can log in...")
    if not can_log_in(host, basic_auth(AGENT_EMAIL, agent_password)):
        print(f"Error: Agent admin account '{AGENT_EMAIL}' failed verification.")
        sys.exit(1)
    print("Verification successful! Dedicated agent admin account is functional.")

    # Save before the proxy check, so a failed check can simply be retried
    save_agent_credentials(agent_password)
    verify_proxy()
    print("AI Agent Admin Provisioning Complete!")


if __name__ == "__main__":
    main()
