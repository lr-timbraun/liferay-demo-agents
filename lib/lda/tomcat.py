"""
Makes Liferay's Tomcat honour LDM's TLS proxy (#522).

LDM serves Liferay over https through a proxy that terminates TLS and talks plain http to Tomcat. Liferay builds most
absolute URLs from the portal properties LDM writes (web.server.protocol=https), but some come from the request
itself: the friendly URL servlet redirects an object entry's id URL (/web/<site>/c_<object>/<id>) to its friendly URL
with portal.getCurrentCompleteURL(request), which is http there, and nothing serves http. Tomcat's RemoteIpValve
takes the scheme from the proxy's X-Forwarded-Proto header, so those URLs are https as well.

The valve goes into the ROOT context file under the LDM project's files/ folder, which the Liferay image copies over
/opt/liferay when the container starts: it applies after a restart. The image's own ROOT.xml holds only the JarScanner
line (the same on every release from 2026.Q1 to 2026.Q4), which the file keeps.
"""

import re
from pathlib import Path

ROOT_CONTEXT = Path("files/tomcat/conf/Catalina/localhost/ROOT.xml")

VALVE = '<Valve className="org.apache.catalina.valves.RemoteIpValve" protocolHeader="X-Forwarded-Proto" />'

DEFAULT_CONTEXT = (
    '<Context crossContext="true">\n'
    '\t<JarScanner className="com.liferay.support.tomcat.util.scan.NOPJarScanner" />\n'
    f"\t{VALVE}\n"
    "</Context>\n"
)

_VALVE_TAG = re.compile(r"<Valve\b[^>]*>", re.IGNORECASE)
_CONTEXT_END = re.compile(r"</Context\s*>", re.IGNORECASE)


def has_valve(text):
    """True when a context file's text holds a RemoteIpValve that reads X-Forwarded-Proto."""
    for tag in _VALVE_TAG.findall(_without_comments(text)):
        if "RemoteIpValve" in tag and re.search(r'protocolHeader\s*=\s*"X-Forwarded-Proto"', tag, re.IGNORECASE):
            return True
    return False


def with_valve(text):
    """The context file's text with the valve added before its closing tag, or None when it has no closing tag."""
    matches = list(_CONTEXT_END.finditer(text))
    if not matches:
        return None
    end = matches[-1].start()
    return text[:end].rstrip() + f"\n\t{VALVE}\n" + text[end:]


def ensure_root_context(root="."):
    """Makes sure the ROOT context file has the valve. Returns "created", "updated", None when it already had it, or
    "unreadable" when the file exists but has no </Context> to add the valve to (it is left unchanged)."""
    path = Path(root) / ROOT_CONTEXT
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(DEFAULT_CONTEXT, encoding="utf-8")
        return "created"
    text = path.read_text(encoding="utf-8")
    if has_valve(text):
        return None
    updated = with_valve(text)
    if updated is None:
        return "unreadable"
    path.write_text(updated, encoding="utf-8")
    return "updated"


def problem(root="."):
    """What the preflight reports when the valve is missing, or None when the file has it."""
    path = Path(root) / ROOT_CONTEXT
    fix = "run the scaffold (/lda:resume), then restart Liferay (`ldm restart`)"
    why = (
        "object entry id URLs and other URLs Liferay builds from the request redirect to http, which LDM does not serve"
    )
    if not path.exists():
        return f"{ROOT_CONTEXT.as_posix()} is missing, so {why}: {fix}"
    if not has_valve(path.read_text(encoding="utf-8")):
        return f"{ROOT_CONTEXT.as_posix()} has no RemoteIpValve for X-Forwarded-Proto, so {why}: {fix}"
    return None


def _without_comments(text):
    return re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
