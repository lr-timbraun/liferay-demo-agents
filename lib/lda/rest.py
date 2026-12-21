"""Minimal Liferay REST client shared by the deployment scripts.

Credentials and host come from the workspace .env through lda.env. Every call returns
(status, data): data is parsed JSON when the response is JSON, otherwise text.
"""

import base64
import json
import ssl
import urllib.error
import urllib.parse
import urllib.request
import uuid

from lda import env, tls


class Liferay:
    def __init__(self, email=None, password=None, guest=False):
        self.host = env.get_host().rstrip("/")
        if guest:
            self._auth = None
        else:
            email = email or env.get_admin_email()
            password = password or env.get_admin_password()
            self._auth = "Basic " + base64.b64encode(f"{email}:{password}".encode()).decode()
        # The local LDM host is verified against mkcert's root CA, every other host the normal way.
        self._ssl = tls.context_for(self.host)

    def as_user(self, email, password):
        """A client that authenticates as another user (e.g. to check that a demo login works)."""
        return Liferay(email, password)

    def as_guest(self):
        """A client without credentials: Liferay treats its calls as a visitor who is not signed in."""
        return Liferay(guest=True)

    def request(self, method, path, body=None, form=None, files=None, headers=None):
        headers = {"Accept": "application/json", **(headers or {})}
        if self._auth:
            headers["Authorization"] = self._auth
        data = None
        if files is not None:
            boundary = uuid.uuid4().hex
            parts = []
            for name, (filename, content, content_type) in files.items():
                parts.append(
                    f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; filename="{filename}"\r\n'
                    f"Content-Type: {content_type}\r\n\r\n".encode()
                    + content
                    + b"\r\n"
                )
            data = b"".join(parts) + f"--{boundary}--\r\n".encode()
            headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
        elif form is not None:
            data = urllib.parse.urlencode(form).encode()
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        elif body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.host + path, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, context=self._ssl, timeout=120) as response:
                return response.status, _parse(response.read())
        except urllib.error.HTTPError as error:
            return error.code, _parse(error.read())
        except urllib.error.URLError as error:
            if isinstance(error.reason, ssl.SSLCertVerificationError):
                raise SystemExit(tls.certificate_error(self.host, error.reason)) from None
            raise SystemExit(
                f"Error: cannot reach Liferay at {self.host} ({error.reason}). Is the instance running?"
            ) from None

    def get(self, path, headers=None):
        return self.request("GET", path, headers=headers)

    def jsonws(self, method_path, **params):
        """Calls a JSON-WS service method; Liferay matches the method by its full parameter set."""
        return self.request("POST", f"/api/jsonws/{method_path}", form={k: str(v) for k, v in params.items()})


def quote(value):
    return urllib.parse.quote(str(value), safe="")


def error_text(data):
    """Liferay's reason for a failed call: the title and the detail of the problem body, both when both are present
    and differ (the detail often carries the cause, #340), otherwise the start of the body."""
    if isinstance(data, dict):
        title, detail = data.get("title"), data.get("detail")
        parts = [str(p).strip() for p in (title, detail) if p not in (None, "") and str(p).strip()]
        if len(parts) == 2 and parts[0] == parts[1]:
            parts = parts[:1]
        if parts:
            return ": ".join(parts)
        return json.dumps(data)[:300]
    if data is None or data == "":
        return "(empty response)"
    return str(data)[:300]


def _parse(raw):
    if not raw:
        return None
    try:
        return json.loads(raw)
    except ValueError:
        return raw.decode(errors="replace")
