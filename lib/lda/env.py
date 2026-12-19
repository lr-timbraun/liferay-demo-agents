import os
import sys


def get_env_path():
    """
    Finds the .env file by searching upwards from the current directory.
    This ensures sub-agents in nested folders can always find the root config.
    """
    current_dir = os.getcwd()
    while current_dir != os.path.dirname(current_dir):  # Stop at filesystem root
        env_path = os.path.join(current_dir, ".env")
        if os.path.exists(env_path):
            return env_path
        current_dir = os.path.dirname(current_dir)
    return None


def read_env_variable(key_name, default_value=None, required=False):
    """
    Helper to read a single specific variable from the .env file on-demand.
    """
    env_path = get_env_path()
    if not env_path:
        print("Error: .env file not found in project root or any parent directory.")
        sys.exit(1)

    with open(env_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                if key.strip() == key_name:
                    return value.strip()

    if required:
        print(f"Error: Mandatory configuration key '{key_name}' missing in {env_path}")
        sys.exit(1)

    return default_value


ALLOW_REMOTE_HOST = "LDA_ALLOW_REMOTE_HOST"


def remote_host_allowed():
    """True when .env opts in to a Liferay host other than the local LDM instance (LDA_ALLOW_REMOTE_HOST=true)."""
    return str(read_env_variable(ALLOW_REMOTE_HOST, default_value="")).strip().lower() == "true"


def host_problem(host):
    """Why LDA refuses to send requests to the host, or "" when it may (#475).

    LDA works with an administrator account and changes, creates and deletes data, so it talks only to the LDM
    project's own instance: its host from LDM's meta (never from .env), or localhost. Another host needs
    LDA_ALLOW_REMOTE_HOST=true in .env, which only the person adds.
    """
    from lda import tls

    env_path = get_env_path()
    hosts = tls.local_hosts(os.path.dirname(env_path) if env_path else None)
    if tls.is_local_host(host, hosts) or remote_host_allowed():
        return ""
    project = ", ".join(sorted(h for h in hosts if h != "localhost")) or "none: no LDM meta file found"
    return (
        f"LIFERAY_HOST in .env is {host}, which is not this LDM project's host ({project}). LDA uses an "
        "administrator account and changes data, so it works only on the project's local LDM instance. Set "
        "LIFERAY_HOST to the project's URL (https://<host_name from meta>). To work on another instance on purpose, "
        f"add {ALLOW_REMOTE_HOST}=true to .env yourself."
    )


def get_host(check=True):
    """
    Parses .env and returns the LIFERAY_HOST value on-demand, defaulting to standard LDM https://localhost.
    Refuses a host that is not the LDM project's own (host_problem), unless check is False: only for code that
    compares host names and sends nothing (the PreToolUse hook).
    """
    host = read_env_variable("LIFERAY_HOST", default_value="https://localhost")
    if check:
        problem = host_problem(host)
        if problem:
            raise SystemExit(f"Error: {problem}")  # builder-only
    return host


def get_admin_email():
    """
    Parses .env and returns the LIFERAY_ADMIN_EMAIL_ADDRESS on-demand.
    """
    return read_env_variable("LIFERAY_ADMIN_EMAIL_ADDRESS", required=True)


def get_admin_password():
    """
    Parses .env and returns the LIFERAY_ADMIN_PASSWORD on-demand.
    """
    return read_env_variable("LIFERAY_ADMIN_PASSWORD", required=True)


def get_auth_headers():
    """
    Returns an HTTP Basic Authorization header dict for the active admin account in .env.
    """
    import base64

    token = base64.b64encode(f"{get_admin_email()}:{get_admin_password()}".encode()).decode("utf-8")
    return {"Authorization": f"Basic {token}"}


if __name__ == "__main__":
    # Run as a script (the resume skill does): make the lda package importable for the host check
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    # Test output (safe keys only)
    host = get_host()
    email = get_admin_email()
    print(f"Verified connection configuration for {email} targeting {host}")
