"""
Checks and scaffolding for global JS client extension projects (global-js-creation skill, #140).

The rules are documented in skills/global-js-creation/references/GLOBAL_JS_GUIDE.md.
"""

import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from lda import global_assets as ga

KNOWN_KEYS = ga.COMMON_KEYS | {"scriptElementAttributes", "scriptLocation"}
SCRIPT_LOCATIONS = {"head", "bottom"}
TEMPLATE = "global-js-template"
TEMPLATE_TITLE = "Global JS Template"
GUARD_PREFIX = "gjt"  # prefix of the template's guard flag and event names (Global JS Template)
TOP_LEVEL_DECLARATION = re.compile(r"^(var|let|const|function|class|async\s+function)\s", re.M)
BARE_FETCH = re.compile(r"(?<![.\w])fetch\(\s*[`'\"]/o/")


def _strip_comments(code):
    code = re.sub(r"/\*.*?\*/", lambda m: re.sub(r"[^\n]", " ", m.group(0)), code, flags=re.S)
    return re.sub(r"(?m)(^|[^:\\])//.*$", r"\1", code)


def syntax_problem(code, module):
    """The first syntax error `node --check` reports, '' when the code parses, None when Node is not installed."""
    node = shutil.which("node")
    if not node:
        return None
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / ("check.mjs" if module else "check.cjs")
        path.write_text(code, encoding="utf-8")
        result = subprocess.run(
            [node, "--check", str(path)], capture_output=True, text=True, encoding="utf-8", errors="replace"
        )
    if result.returncode == 0:
        return ""
    lines = [line for line in result.stderr.splitlines() if line.strip()]
    detail = next((line for line in lines if "Error" in line), lines[-1] if lines else "syntax error")
    where = next((line.rsplit(":", 1)[-1] for line in lines if "check." in line and ":" in line), "")
    return f"{detail.strip()}" + (f" (line {where.strip()})" if where.strip().isdigit() else "")


def js_problems(code, name, attributes):
    """(problems, warnings) for one script. `attributes` is the entry's scriptElementAttributes map."""
    problems, warnings = [], []
    module = str(attributes.get("type", "")).lower() == "module"
    syntax = syntax_problem(code, module)
    if syntax:
        problems.append(f"{name}: does not parse: {syntax}")
    elif syntax is None:
        warnings.append(f"{name}: Node is not installed, so the syntax was not checked")
    plain = _strip_comments(code)
    if not module and TOP_LEVEL_DECLARATION.search(plain):
        problems.append(
            f"{name}: top-level declarations become globals on every page; wrap the code in an IIFE "
            "((function () { ... })();) or load it as a module (scriptElementAttributes: type: module)"
        )
    if BARE_FETCH.search(plain):
        problems.append(f"{name}: plain fetch('/o/...') sends no session; use Liferay.Util.fetch")
    if "/api/jsonws" in plain:
        problems.append(f"{name}: JSON web services (/api/jsonws); use the headless REST APIs (/o/...)")
    for call in ("alert(", "document.write("):
        if re.search(rf"(?<![.\w]){re.escape(call)}", plain):
            problems.append(f"{name}: {call[:-1]} blocks or breaks the page; never use it in global JS")
    permanent = str(attributes.get("data-senna-track", "")).lower() == "permanent"
    if permanent and "endNavigate" not in plain:
        problems.append(
            f"{name}: with data-senna-track: permanent the script runs once; re-run its work on "
            "Liferay.on('endNavigate', ...) for pages reached by navigation"
        )
    if "DOMContentLoaded" not in plain and "readyState" not in plain:
        warnings.append(f"{name}: wait for the page (DOMContentLoaded or document.readyState) before touching the DOM")
    return problems, warnings


def project_problems(project):
    """(problems, warnings, entry ERC) of a global JS project before building."""
    problems, warnings, erc, entry, sources = ga.check_project(
        project,
        "globalJS",
        "js",
        KNOWN_KEYS,
        "scope company also runs the script on Control Panel and admin pages; prefer layout and attach it to the "
        "master page",
    )
    attributes = {}
    if entry:
        where = f"client-extension.yaml > {erc}"
        location = entry.get("scriptLocation", "head")
        if location not in SCRIPT_LOCATIONS:
            problems.append(f"{where}: scriptLocation '{location}' must be head (the default) or bottom")
        raw = entry.get("scriptElementAttributes", {})
        if isinstance(raw, dict):
            attributes = raw
        else:
            problems.append(f"{where}: scriptElementAttributes must be a map (data-senna-track: permanent)")
        ignored = sorted(k for k in attributes if k.lower() in ("async", "defer"))
        if ignored:
            warnings.append(
                f"{where}: scriptElementAttributes {', '.join(ignored)} are dropped by Liferay; the master page's "
                "binding decides how the script loads"
            )
    for source in sources:
        found, cautions = js_problems(
            source.read_text(encoding="utf-8"), f"{source.parent.name}/{source.name}", attributes
        )
        problems += found
        warnings += cautions
    return problems, warnings, erc


def scaffold(template, target, name, title=None):
    """Copies the template to target with the template's ERC, title and guard prefix replaced."""
    return ga.scaffold(
        template,
        target,
        name,
        [(TEMPLATE, name), (TEMPLATE_TITLE, title or ga.title_of(name)), (f"{GUARD_PREFIX}", ga.initials(name))],
    )
