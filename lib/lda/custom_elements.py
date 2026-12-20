"""
Checks and scaffolding for custom element client extension projects (create-custom-element skill, #32).

The rules come from Liferay's custom element YAML reference, the sample workspace and live checks; they are
documented in skills/create-custom-element/references/CUSTOM_ELEMENT_GUIDE.md.
"""

import difflib
import json
import re
import shutil
import zipfile
from pathlib import Path

from lda import client_extensions as cx
from lda import cms, identifiers

# Every property a customElement entry accepts (CustomElementCET, the workspace plugin's schema)
KNOWN_KEYS = {
    "baseURL",
    "cssURLs",
    "description",
    "friendlyURLMapping",
    "htmlElementName",
    "instanceable",
    "name",
    "panelAppOrder",
    "panelCategoryKey",
    "portletCategoryName",
    "properties",
    "sourceCodeURL",
    "type",
    "typeSettings",
    "urls",
    "useESM",
}
REQUIRED_KEYS = ("name", "htmlElementName", "urls")
# A valid custom element name in LDA's projects: lowercase words joined by '-', at least two
ELEMENT_NAME = re.compile(r"^[a-z][a-z0-9]*(-[a-z0-9]+)+$")
PROJECT_NAME = ELEMENT_NAME
TEMPLATE = "custom-element-template"
SOURCE_SUFFIXES = {".js", ".jsx", ".ts", ".tsx", ".mjs"}
BARE_FETCH = re.compile(r"(?<![.\w])fetch\(\s*[`'\"]/o/")
# Present in a bundle that contains React itself instead of importing it from Liferay's import map
BUNDLED_REACT = "__SECRET_INTERNALS_DO_NOT_USE_OR_YOU_WILL_BE_FIRED"


def _suggest(key):
    match = difflib.get_close_matches(key, KNOWN_KEYS, n=1, cutoff=0.6) or [
        k for k in KNOWN_KEYS if k.lower() == key.lower()
    ]
    return f" (did you mean '{match[0]}'?)" if match else ""


def _sources(project):
    src = Path(project) / "src"
    if not src.is_dir():
        return {}
    return {
        path: path.read_text(encoding="utf-8", errors="replace")
        for path in sorted(src.rglob("*"))
        if path.suffix in SOURCE_SUFFIXES and "node_modules" not in path.parts
    }


def entry_problems(erc, entry):
    """Problems of one customElement entry of client-extension.yaml."""
    problems = []
    where = f"client-extension.yaml > {erc}"
    if not re.match(r"^[a-z0-9]+(-[a-z0-9]+)*$", erc):
        problems.append(
            f"{where}: [create-custom-element.one-erc] the ERC (the key) must be lowercase words joined by '-'"
        )
    for key in sorted(set(entry) - KNOWN_KEYS):
        problems.append(f"{where}: unknown key '{key}'{_suggest(key)}; Liferay ignores it silently")
    for key in REQUIRED_KEYS:
        if not entry.get(key):
            problems.append(f"{where}: '{key}' is required")
    element = entry.get("htmlElementName")
    if element and not ELEMENT_NAME.match(str(element)):
        problems.append(
            f"{where}: [create-custom-element.one-erc] htmlElementName '{element}' must be lowercase words joined by '-' (at least one '-')"
        )
    for key in ("urls", "cssURLs"):
        value = entry.get(key)
        if value in (None, ""):
            continue
        if not isinstance(value, list):
            problems.append(f"{where}: '{key}' must be a list (-   index.*.js)")
            continue
        for url in value:
            if str(url).startswith(("static/", "/static/")):
                problems.append(f"{where}: {key} '{url}' must be relative to static/, without the 'static/' prefix")
    if "properties" in entry and not isinstance(entry["properties"], dict):
        problems.append(f"{where}: 'properties' must be a map (key: value), not a list or a string")
    if ("panelCategoryKey" in entry) != ("panelAppOrder" in entry):
        problems.append(f"{where}: panelCategoryKey and panelAppOrder only take effect together")
    if str(entry.get("useESM", "")).lower() != "true":
        problems.append(f"{where}: set useESM: true (the template is an ES module that imports React from Liferay)")
    for key in ("instanceable", "useESM"):
        if key in entry and str(entry[key]).lower() not in ("true", "false"):
            problems.append(f"{where}: '{key}' must be true or false")
    return problems


def source_problems(project, entries):
    """Problems in the project's package.json and src/ for its customElement entries."""
    project = Path(project)
    problems = []
    package = project / "package.json"
    if not package.is_file():
        problems.append("package.json is missing (its build script bundles src/)")
    else:
        try:
            manifest = json.loads(package.read_text(encoding="utf-8"))
        except ValueError as error:
            manifest = {}
            problems.append(f"package.json is not valid JSON: {error}")
        dependencies = {**manifest.get("dependencies", {}), **manifest.get("devDependencies", {})}
        if "react-scripts" in dependencies:
            problems.append("package.json uses react-scripts (Create React App is retired); use the template's esbuild")
        if not (manifest.get("scripts") or {}).get("build"):
            problems.append("package.json has no 'build' script")
    sources = _sources(project)
    if not sources:
        problems.append("src/ has no JavaScript sources")
        return problems
    code = "\n".join(sources.values())
    if "customElements.define" not in code:
        problems.append("src/ never calls customElements.define")
    if "disconnectedCallback" not in code or ".unmount()" not in code:
        problems.append("src/ must unmount the React root in disconnectedCallback")
    for erc, entry in entries.items():
        element = entry.get("htmlElementName")
        if element and not re.search(rf"[`'\"]{re.escape(str(element))}[`'\"]", code):
            problems.append(
                f"{erc}: htmlElementName '{element}' does not appear in src/ (customElements.define must use it)"
            )
        for key in (entry.get("properties") or {}) if isinstance(entry.get("properties"), dict) else {}:
            if not re.search(rf"[`'\"]{re.escape(key)}[`'\"]", code):
                problems.append(
                    f"{erc}: property '{key}' is not read in src/ (list it in observedAttributes and read the attribute)"
                )
    for path, text in sources.items():
        if BARE_FETCH.search(text):
            problems.append(
                f"{path.relative_to(project)}: [api-usage.liferay-util-fetch] plain fetch('/o/...') sends no session; use Liferay.Util.fetch"
            )
    return problems


MICROSERVICE_CLIENT = re.compile(r"@liferay/oauth2-provider-web/client|FromUserAgentApplication")


def upload_warnings(project):
    """Warnings for uploads in src/ that would collide on the second file with the same name (#60)."""
    project = Path(project)
    return identifiers.upload_warnings(
        {path.relative_to(project).as_posix(): text for path, text in _sources(project).items()}
    )


def cms_scope_warnings(workspace, project):
    """Warnings for src/ code that lists a CMS structure's items with a site as scope or
    with a REST name no CMS structure of the workspace has (#503)."""
    project = Path(project)
    sources = {path.relative_to(project).as_posix(): text for path, text in _sources(project).items()}
    names = cms.workspace_cms_names(workspace)
    return cms.site_scope_warnings(sources, names, cms.workspace_site_ercs(workspace)) + cms.rest_name_warnings(
        sources, names, cms.workspace_space_ercs(workspace)
    )


def direct_call_warnings(workspace, project):
    """
    A warning when src/ calls a microservice (OAuth2Client) and the element's spec gives no reason (#233): a result
    that changes or belongs to a record comes from an object or workflow action, and a direct call needs a
    "Direct Call Reason" in liferay/specs/client-extensions/<project>-spec.md (or <project>.md).
    """
    project = Path(project)
    if not any(MICROSERVICE_CLIENT.search(text) for text in _sources(project).values()):
        return []
    folder = Path(workspace) / "liferay" / "specs" / "client-extensions"
    spec = next((s for s in (folder / f"{project.name}-spec.md", folder / f"{project.name}.md") if s.is_file()), None)
    rule = (
        "a result that changes or belongs to a record comes from an object or workflow action instead "
        '(spec-creation SKILL.md, "Where a custom element\'s logic runs")'
    )
    if spec is None:
        return [
            f"src/ calls a microservice, and no spec {folder.name}/{project.name}-spec.md gives the Direct Call "
            f"Reason: {rule}"
        ]
    if "direct call reason" not in spec.read_text(encoding="utf-8", errors="replace").lower():
        return [f"src/ calls a microservice, but {spec.name} gives no Direct Call Reason: {rule}"]
    return []


def project_problems(project):
    """Every problem --check finds before building. Returns (problems, customElement entries)."""
    project = Path(project)
    descriptor = project / "client-extension.yaml"
    if not descriptor.is_file():
        return ["client-extension.yaml is missing"], {}
    try:
        parsed = cx.read_descriptor(descriptor.read_text(encoding="utf-8"))
    except ValueError as error:
        return [f"client-extension.yaml: {error}"], {}
    problems = []
    assemble = parsed.pop("assemble", None)
    if not isinstance(assemble, list) or not any(isinstance(i, dict) and i.get("into") == "static" for i in assemble):
        problems.append("client-extension.yaml needs a top-level assemble block with 'into: static'")
    entries = {}
    for erc, entry in parsed.items():
        if not isinstance(entry, dict):
            problems.append(f"client-extension.yaml > {erc}: not an entry (assemble must be a top-level key)")
            continue
        group = cx.group_of(entry.get("type"))
        if group not in ("frontend", "configuration"):
            problems.append(
                f"client-extension.yaml > {erc}: type '{entry.get('type')}' ({group}) can't share a project with "
                "a custom element"
            )
        if entry.get("type") == "customElement":
            entries[erc] = entry
            problems += entry_problems(erc, entry)
    if not entries:
        problems.append("client-extension.yaml declares no customElement")
    return problems + source_problems(project, entries), entries


def bundle_problems(zip_path, entries):
    """Problems in the built zip's JavaScript: React bundled in, process.env left over, element name missing."""
    problems = []
    with zipfile.ZipFile(zip_path) as archive:
        scripts = {n: archive.read(n).decode("utf-8", "replace") for n in archive.namelist() if n.endswith(".js")}
    code = "\n".join(scripts.values())
    for name, text in scripts.items():
        if BUNDLED_REACT in text:
            problems.append(f"{name} contains React itself; mark react and react-dom external in the build script")
        if "process.env" in text:
            problems.append(f'{name} still reads process.env; define process.env.NODE_ENV as "production"')
    for erc, entry in entries.items():
        element = entry.get("htmlElementName")
        if element and element not in code:
            problems.append(f"{erc}: the built JavaScript doesn't define '{element}'")
    return problems


def title_of(name):
    return " ".join(part.capitalize() for part in name.split("-"))


def scaffold(template, target, name, title=None):
    """Copies the template to target with every template name replaced. Returns the files written."""
    template, target = Path(template), Path(target)
    if not PROJECT_NAME.match(name):
        raise ValueError(f"'{name}' must be lowercase words joined by '-' (at least two: a custom element name)")
    if target.exists():
        raise ValueError(f"{target} already exists")
    title = title or title_of(name)
    replacements = [
        (TEMPLATE, name),
        (title_of(TEMPLATE), title),
        ("".join(p.capitalize() for p in TEMPLATE.split("-")), "".join(p.capitalize() for p in name.split("-"))),
    ]
    written = []
    for source in sorted(template.rglob("*")):
        relative = source.relative_to(template)
        if source.is_dir() or {"node_modules", "build", "dist"} & set(relative.parts):
            continue
        destination = target / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        try:
            text = source.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            shutil.copy2(source, destination)
        else:
            for old, new in replacements:
                text = text.replace(old, new)
            destination.write_text(text, encoding="utf-8")
        written.append(destination)
    return written
