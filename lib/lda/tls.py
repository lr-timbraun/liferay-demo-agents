"""TLS settings for calls to Liferay and other hosts.

LDM serves a project with SSL on its own host name (meta "host_name", for example acme.demo) with a certificate
that mkcert issues, and installs mkcert's root CA in the operating system's trust store. Python does not always
read that store (python.org's builds on macOS do not), so the LDM host is verified against mkcert's root CA
explicitly. Every other host is verified the normal way. When mkcert's root CA cannot be found, a call to the LDM
host stops with a message that says how to fix it: it is never made without verification (#625).

index.js (the Liferay API proxy) makes the same decision; keep the two in step.
"""

import json
import os
import ssl
import subprocess
import sys
import urllib.parse
from functools import lru_cache
from pathlib import Path

CA_FILE = "rootCA.pem"


def mkcert_ca_root_candidates(environ=None, platform=None, home=None):
    """Folders where mkcert keeps its root CA, in the order mkcert itself looks (without asking mkcert)."""
    environ = os.environ if environ is None else environ
    platform = platform or sys.platform
    home = Path(home) if home else Path.home()
    folders = []
    if environ.get("CAROOT"):
        folders.append(Path(environ["CAROOT"]))
    if platform.startswith("win"):
        if environ.get("LOCALAPPDATA"):
            folders.append(Path(environ["LOCALAPPDATA"]) / "mkcert")
    elif platform == "darwin":
        folders.append(home / "Library" / "Application Support" / "mkcert")
    else:
        if environ.get("XDG_DATA_HOME"):
            folders.append(Path(environ["XDG_DATA_HOME"]) / "mkcert")
        folders.append(home / ".local" / "share" / "mkcert")
    return folders


def _mkcert_caroot():
    """The folder `mkcert -CAROOT` names, or None when mkcert is not on the PATH."""
    try:
        result = subprocess.run(["mkcert", "-CAROOT"], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    folder = result.stdout.strip()
    return Path(folder) if result.returncode == 0 and folder else None


@lru_cache(maxsize=1)
def mkcert_ca_search():
    """(path of mkcert's root CA certificate or None, the folders searched for it, in order)."""
    folders = mkcert_ca_root_candidates()
    for folder in folders:
        if (folder / CA_FILE).is_file():
            return folder / CA_FILE, tuple(folders)
    caroot = _mkcert_caroot()
    if caroot and caroot not in folders:
        folders.append(caroot)
        if (caroot / CA_FILE).is_file():
            return caroot / CA_FILE, tuple(folders)
    return None, tuple(folders)


def mkcert_ca_file():
    """Path of mkcert's root CA certificate, or None when it cannot be found."""
    return mkcert_ca_search()[0]


def missing_ca_error(host, folders):
    """The message for a call to the LDM host while mkcert's root CA can't be found. index.js says the same."""
    searched = ", ".join(str(folder) for folder in folders) or "none (CAROOT is not set and mkcert is not on the PATH)"
    return (
        f"Error: mkcert's root CA ({CA_FILE}) was not found, so the certificate of the local LDM host {host} can't be "
        f"verified, and LDA doesn't call it unverified. Searched: {searched}. Fix: run 'mkcert -install' (it creates "
        f"the CA and trusts it; it needs administrator rights), or set the environment variable CAROOT to the folder "
        f"that holds {CA_FILE}, then run this again."
    )


def _find_meta(start=None):
    """The LDM project's meta file: in the working directory or the nearest folder above it that has one."""
    folder = Path(start or os.getcwd()).resolve()
    for candidate in (folder, *folder.parents):
        if (candidate / "meta").is_file():
            return candidate / "meta"
    return None


def local_hosts(start=None):
    """Host names of the local LDM instance: the project's host_name from meta (never from .env), and localhost."""
    hosts = {"localhost"}
    meta_path = _find_meta(start)
    if meta_path:
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            meta = None
        host_name = meta.get("host_name") if isinstance(meta, dict) else None
        if isinstance(host_name, str) and host_name.strip():
            hosts.add(host_name.strip().lower())
    return hosts


def is_local_host(url, hosts=None):
    """True when the URL's host is the local LDM instance (or a name under .localhost)."""
    host = (urllib.parse.urlsplit(url).hostname or "").lower()
    if not host:
        return False
    if host == "localhost" or host.endswith(".localhost"):
        return True
    return host in (local_hosts() if hosts is None else hosts)


def context_for(url, hosts=None, ca_file=None):
    """The SSL context for a request to the URL.

    Other hosts: the default context, which verifies certificates against the system's CAs.
    The LDM host: the default context plus mkcert's root CA; without that CA, SystemExit with missing_ca_error (#625).
    """
    if not is_local_host(url, hosts):
        return ssl.create_default_context()
    folders = ()
    if ca_file is None:
        ca_file, folders = mkcert_ca_search()
    if not ca_file:
        raise SystemExit(missing_ca_error(urllib.parse.urlsplit(url).hostname or url, folders))
    context = ssl.create_default_context()
    context.load_verify_locations(cafile=str(ca_file))
    return context


def certificate_error(url, reason):
    """The message for a certificate that failed verification."""
    host = urllib.parse.urlsplit(url).hostname or url
    return (
        f"Error: the certificate of {host} could not be verified ({getattr(reason, 'verify_message', None) or reason}). "
        "LDA checks certificates against the system's CAs, and those of the local LDM project's host "
        "(meta host_name) also against mkcert's root CA. Check that LIFERAY_HOST in .env is the LDM project's URL."
    )
