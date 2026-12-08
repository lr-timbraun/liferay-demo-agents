"""
Checks and scaffolding for global CSS client extension projects (global-css-creation skill, #139, #122).

The rules are documented in skills/global-css-creation/references/GLOBAL_CSS_GUIDE.md.
"""

import difflib
import fnmatch
import re
import shutil
from pathlib import Path

from lda import client_extensions as cx

KNOWN_KEYS = {"baseURL", "description", "name", "scope", "sourceCodeURL", "type", "url"}
SCOPES = {"layout", "company"}
PROJECT_NAME = re.compile(r"^[a-z][a-z0-9]*(-[a-z0-9]+)*$")
TEMPLATE = "global-css-template"
TEMPLATE_TITLE = "Global CSS Template"
CLASS_PREFIX = "gct"  # class prefix in the template (Global CSS Template)
WRAPPER = ":where(#wrapper)"
# Selectors that restyle Liferay's own UI or every element of a kind, fragments included
FORBIDDEN_SELECTOR = re.compile(
    r"(^|[\s>+~(,])(html|body|:root)(?![\w-])|\.lfr-|\.control-menu|\.portlet-topper|#wrapper(?!\))"
)
BARE_ELEMENT = re.compile(
    r"^(a|h[1-6]|p|button|input|select|textarea|img|ul|ol|li|table|section|div|span|nav|header|footer)"
    r"([:\[]|$)"
)
BARE_CLAY = re.compile(r"^\.(btn|form-control|card|nav-link|navbar|dropdown-menu)(?![\w-])")
HARD_CODED_COLOR = re.compile(r"(?<![\w-])(#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\()")


def _suggest(key):
    if key == "urls":
        return " (global CSS takes one 'url', not a list)"
    match = difflib.get_close_matches(key, KNOWN_KEYS, n=1, cutoff=0.6)
    return f" (did you mean '{match[0]}'?)" if match else ""


def _strip_comments(css):
    return re.sub(r"/\*.*?\*/", lambda m: re.sub(r"[^\n]", " ", m.group(0)), css, flags=re.S)


def _blocks(css):
    """Yields (prelude, depth, at-rule chain) for every block of a comment-free stylesheet. Raises ValueError for
    unbalanced braces."""
    stack, start = [], 0
    for index, char in enumerate(css):
        if char == "{":
            prelude = css[start:index].strip().split(";")[-1].strip()
            yield prelude, [p for p in stack if p.startswith("@")]
            stack.append(prelude)
            start = index + 1
        elif char == "}":
            if not stack:
                line = css.count("\n", 0, index) + 1
                raise ValueError(f"line {line}: '}}' without a matching '{{'")
            stack.pop()
            start = index + 1
    if stack:
        raise ValueError(f"'{stack[-1][:40]}' is never closed (missing '}}')")


def css_problems(css, name="global.css"):
    """(problems, warnings) for one stylesheet."""
    problems, warnings = [], []
    css = _strip_comments(css)
    try:
        blocks = list(_blocks(css))
    except ValueError as error:
        return [f"{name}: {error}"], []
    if "!important" in css:
        problems.append(f"{name}: '!important' overrides fragment and Style Book styles; remove it")
    for match in re.finditer(r"@import\s+(url\()?\s*['\"]?(https?:)?//", css):
        problems.append(f"{name}: remote @import ({match.group(0)[:40]}...); demos must not load third-party CSS")
    for prelude, at_rules in blocks:
        if not prelude or prelude.startswith("@"):
            continue
        if any(a.startswith("@keyframes") for a in at_rules):
            continue
        in_layer = any(a.startswith("@layer") for a in at_rules)
        for selector in (s.strip() for s in prelude.split(",")):
            if FORBIDDEN_SELECTOR.search(selector):
                problems.append(
                    f"{name}: '{selector}' styles Liferay's page or UI itself (html, body, :root, #wrapper, .lfr-*, "
                    "control menu); style your own classes under :where(#wrapper)"
                )
                continue
            rest = selector
            if selector.startswith(WRAPPER):
                rest = selector[len(WRAPPER) :].strip()
            elif not in_layer:
                problems.append(f"{name}: '{selector}' must start with {WRAPPER} (zero specificity: fragments win)")
                continue
            rest = rest.lstrip(">").strip()
            if BARE_ELEMENT.match(rest) or BARE_CLAY.match(rest):
                problems.append(
                    f"{name}: '{selector}' restyles every {rest.split(':')[0].split('[')[0]} on the page, fragments "
                    "included; target a class of your own"
                )
    for match in HARD_CODED_COLOR.finditer(css):
        line = css.count("\n", 0, match.start()) + 1
        warnings.append(f"{name}: line {line}: hard-coded color '{match.group(0)}'; use a token (var(--primary), ...)")
    animated = re.search(r"(?<![\w-])(animation|transition)\s*:", css) is not None
    if animated and "prefers-reduced-motion" not in css:
        warnings.append(f"{name}: animations without a prefers-reduced-motion: reduce rule")
    return problems, warnings


def project_problems(project):
    """(problems, warnings, entry ERC) of a global CSS project before building."""
    project = Path(project)
    descriptor = project / "client-extension.yaml"
    if not descriptor.is_file():
        return ["client-extension.yaml is missing"], [], None
    try:
        parsed = cx.read_descriptor(descriptor.read_text(encoding="utf-8"))
    except ValueError as error:
        return [f"client-extension.yaml: {error}"], [], None
    problems, warnings = [], []
    assemble = parsed.pop("assemble", None)
    items = [i for i in assemble or [] if isinstance(i, dict) and i.get("into") == "static" and i.get("from")]
    if not items:
        problems.append(
            "client-extension.yaml needs a top-level assemble block with 'from: <folder>' and 'into: static'"
        )
    entries = {erc: e for erc, e in parsed.items() if isinstance(e, dict) and e.get("type") == "globalCSS"}
    for erc, entry in parsed.items():
        if not isinstance(entry, dict):
            problems.append(f"client-extension.yaml > {erc}: not an entry (assemble must be a top-level key)")
        elif erc not in entries:
            problems.append(
                f"client-extension.yaml > {erc}: type '{entry.get('type')}'; a global CSS project holds only its "
                "globalCSS entry"
            )
    if len(entries) != 1:
        problems.append(
            "client-extension.yaml must declare exactly one globalCSS entry (with two, Liferay injects only one)"
        )
        return problems, warnings, None
    erc, entry = next(iter(entries.items()))
    where = f"client-extension.yaml > {erc}"
    if not PROJECT_NAME.match(erc):
        problems.append(f"{where}: the ERC (the key) must be lowercase words joined by '-'")
    for key in sorted(set(entry) - KNOWN_KEYS):
        problems.append(f"{where}: unknown key '{key}'{_suggest(key)}; Liferay ignores it silently")
    for key in ("name", "url"):
        if not entry.get(key):
            problems.append(f"{where}: '{key}' is required")
    scope = entry.get("scope", "layout")
    if scope not in SCOPES:
        problems.append(f"{where}: scope '{scope}' must be layout (the default) or company")
    elif scope == "company":
        warnings.append(
            f"{where}: scope company also loads the CSS on Control Panel and admin pages; prefer layout and attach "
            "it to the master page"
        )
    url = entry.get("url")
    if isinstance(url, list):
        problems.append(f"{where}: 'url' is a single file name, not a list")
        url = None
    if not items or not url:
        return problems, warnings, erc
    if url.startswith(("static/", "/static/")) or "/" in url.strip("/"):
        problems.append(f"{where}: url '{url}' must be a file name relative to static/, without folders")
        return problems, warnings, erc
    item = items[0]
    source_dir = project / item["from"]
    sources = sorted(p.name for p in source_dir.glob("*.css")) if source_dir.is_dir() else []
    if not sources:
        problems.append(f"no .css file in {item['from']}/ (the assemble block's 'from')")
        return problems, warnings, erc
    hashify = item.get("hashify")
    hashed = [s for s in sources if hashify and fnmatch.fnmatch(s, hashify)]
    if "*" in url:
        if not hashed:
            problems.append(f"{where}: url '{url}' has a wildcard, but no hashify in assemble matches a .css file")
        else:
            matches = [s for s in hashed if fnmatch.fnmatch(_hashed_name(s), url)]
            if len(matches) != 1:
                problems.append(
                    f"{where}: url '{url}' must match exactly one hashed file (it matches {len(matches)} of "
                    f"{', '.join(_hashed_name(s) for s in hashed)})"
                )
    elif url in hashed:
        problems.append(f"{where}: hashify renames {url}; write url: {url.rsplit('.', 1)[0]}.*.css")
    elif url not in sources:
        problems.append(f"{where}: url '{url}' is not in {item['from']}/")
    for source in sources:
        found, cautions = css_problems((source_dir / source).read_text(encoding="utf-8"), f"{item['from']}/{source}")
        problems += found
        warnings += cautions
    return problems, warnings, erc


def _hashed_name(name):
    stem, _, extension = name.rpartition(".")
    return f"{stem}.0123456789abcdef0123456789abcdef01234567.{extension}"


def class_prefix(name):
    """The short prefix of the project's CSS classes: the initials of its words (acme-global-css -> agc)."""
    return "".join(part[0] for part in name.split("-"))


def title_of(name):
    return " ".join(part.capitalize() for part in name.split("-"))


def scaffold(template, target, name, title=None):
    """Copies the template to target with the template's ERC and name replaced. Returns the files written."""
    template, target = Path(template), Path(target)
    if not PROJECT_NAME.match(name):
        raise ValueError(f"'{name}' must be lowercase words joined by '-'")
    if target.exists():
        raise ValueError(f"{target} already exists")
    title = title or title_of(name)
    written = []
    for source in sorted(template.rglob("*")):
        relative = source.relative_to(template)
        if source.is_dir() or {"build", "dist"} & set(relative.parts):
            continue
        destination = target / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        try:
            text = source.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            shutil.copy2(source, destination)
        else:
            text = text.replace(TEMPLATE, name).replace(TEMPLATE_TITLE, title)
            destination.write_text(text.replace(f"{CLASS_PREFIX}-", f"{class_prefix(name)}-"), encoding="utf-8")
        written.append(destination)
    return written
