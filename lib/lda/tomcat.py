"""
Makes Liferay's Tomcat honour LDM's TLS proxy (#522, #558).

LDM serves Liferay over https through a proxy that terminates TLS and talks plain http to Tomcat. Liferay builds most
absolute URLs from the portal properties LDM writes (web.server.protocol=https), but some come from the request
itself: the friendly URL servlet redirects an object entry's id URL (/web/<site>/c_<object>/<id>) to its friendly URL
with portal.getCurrentCompleteURL(request), which is http there, and nothing serves http. Tomcat's RemoteIpValve
takes the scheme from the proxy's X-Forwarded-Proto header, so those URLs are https as well.

The valve also sets the request's local port to the proxy's https port (changeLocalPort, #558). Without it a request
the valve marks secure keeps Tomcat's connector port 8080 as its local port. Liferay records the local port of the
first secure request it serves through the main servlet (a page view) and appends it to the domains it writes into the
microservice routes (routes/default/dxp) every two minutes, until the next restart: microservices then call
https://<host>:8080, where nothing listens. With the proxy's port the routes say <host>:443, which the proxy serves.

The valve goes into the ROOT context file under the LDM project's files/ folder, which the Liferay image copies over
/opt/liferay when the container starts: it applies after a restart. The image's own ROOT.xml holds only the JarScanner
line (the same on every release from 2026.Q1 to 2026.Q4), which the file keeps.
"""

import re
from pathlib import Path

ROOT_CONTEXT = Path("files/tomcat/conf/Catalina/localhost/ROOT.xml")

VALVE = (
    '<Valve className="org.apache.catalina.valves.RemoteIpValve" protocolHeader="X-Forwarded-Proto" '
    'changeLocalPort="true" />'
)

DEFAULT_CONTEXT = (
    '<Context crossContext="true">\n'
    '\t<JarScanner className="com.liferay.support.tomcat.util.scan.NOPJarScanner" />\n'
    f"\t{VALVE}\n"
    "</Context>\n"
)

_VALVE_TAG = re.compile(r"<Valve\b[^>]*>", re.IGNORECASE)
_CONTEXT_END = re.compile(r"</Context\s*>", re.IGNORECASE)
_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
_PROTOCOL_HEADER = re.compile(r'protocolHeader\s*=\s*"X-Forwarded-Proto"', re.IGNORECASE)
_CHANGE_LOCAL_PORT = re.compile(r'\s*changeLocalPort\s*=\s*"[^"]*"', re.IGNORECASE)


def _proxy_valves(text):
    """The RemoteIpValve tags outside comments that read X-Forwarded-Proto, as regex matches on the text."""
    comments = [m.span() for m in _COMMENT.finditer(text)]
    return [
        m
        for m in _VALVE_TAG.finditer(text)
        if "RemoteIpValve" in m[0]
        and _PROTOCOL_HEADER.search(m[0])
        and not any(start <= m.start() < end for start, end in comments)
    ]


def _changes_local_port(tag):
    return bool(re.search(r'changeLocalPort\s*=\s*"true"', tag, re.IGNORECASE))


def has_valve(text):
    """True when a context file's text holds a RemoteIpValve that reads X-Forwarded-Proto."""
    return bool(_proxy_valves(text))


def has_local_port(text):
    """True when that valve also sets the local port to the proxy's port (changeLocalPort="true", #558)."""
    return any(_changes_local_port(m[0]) for m in _proxy_valves(text))


def with_valve(text):
    """The context file's text with the valve added before its closing tag, or None when it has no closing tag."""
    matches = list(_CONTEXT_END.finditer(text))
    if not matches:
        return None
    end = matches[-1].start()
    return text[:end].rstrip() + f"\n\t{VALVE}\n" + text[end:]


def with_local_port(text):
    """The context file's text with changeLocalPort="true" on its first proxy valve (replacing another value)."""
    match = _proxy_valves(text)[0]
    tag = _CHANGE_LOCAL_PORT.sub("", match[0])
    end = len(tag) - 2 if tag.endswith("/>") else len(tag) - 1
    tag = tag[:end].rstrip() + ' changeLocalPort="true"' + (" />" if tag.endswith("/>") else ">")
    return text[: match.start()] + tag + text[match.end() :]


def ensure_root_context(root="."):
    """Makes sure the ROOT context file has the valve with changeLocalPort. Returns "created", "updated", None when it
    already had it, or "unreadable" when the file exists but has no </Context> to add the valve to (it is left
    unchanged)."""
    path = Path(root) / ROOT_CONTEXT
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(DEFAULT_CONTEXT, encoding="utf-8")
        return "created"
    text = path.read_text(encoding="utf-8")
    if has_local_port(text):
        return None
    updated = with_local_port(text) if has_valve(text) else with_valve(text)
    if updated is None:
        return "unreadable"
    path.write_text(updated, encoding="utf-8")
    return "updated"


def problem(root="."):
    """What the preflight reports when the valve or its changeLocalPort is missing, or None when the file has both."""
    path = Path(root) / ROOT_CONTEXT
    fix = "run the scaffold (/lda:resume), then restart Liferay (`ldm restart`)"
    why = (
        "object entry id URLs and other URLs Liferay builds from the request redirect to http, which LDM does not serve"
    )
    if not path.exists():
        return f"{ROOT_CONTEXT.as_posix()} is missing, so {why}: {fix}"
    text = path.read_text(encoding="utf-8")
    if not has_valve(text):
        return f"{ROOT_CONTEXT.as_posix()} has no RemoteIpValve for X-Forwarded-Proto, so {why}: {fix}"
    if not has_local_port(text):
        return (
            f'{ROOT_CONTEXT.as_posix()}: the RemoteIpValve has no changeLocalPort="true", so after the first page view '
            f"Liferay writes its container port :8080 into the microservice routes (LDA #558): {fix}"
        )
    return None
