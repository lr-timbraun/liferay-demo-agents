"""
Shared checks and scaffolding for global CSS and global JS client extension projects (#139, #140): one entry, a
single `url`, hashify with a wildcard, scope, and copying the template with its names replaced.
"""

import difflib
import fnmatch
import re
import shutil
from pathlib import Path

from lda import client_extensions as cx

PROJECT_NAME = re.compile(r"^[a-z][a-z0-9]*(-[a-z0-9]+)*$")
SCOPES = {"layout", "company"}
COMMON_KEYS = {"baseURL", "description", "name", "scope", "sourceCodeURL", "type", "url"}


def _suggest(key, known):
    if key == "urls":
        return " (a global resource takes one 'url', not a list)"
    match = difflib.get_close_matches(key, known, n=1, cutoff=0.6)
    return f" (did you mean '{match[0]}'?)" if match else ""


def hashed_name(name):
    """What hashify makes of a file name: name.<sha1>.ext."""
    stem, _, extension = name.rpartition(".")
    return f"{stem}.0123456789abcdef0123456789abcdef01234567.{extension}"


def check_project(project, entry_type, extension, known_keys, company_warning):
    """
    Checks the descriptor of a global CSS or JS project. Returns (problems, warnings, erc, entry, source paths):
    the one entry of `entry_type` and the `.<extension>` files of the assemble block's `from` folder.
    """
    project = Path(project)
    descriptor = project / "client-extension.yaml"
    if not descriptor.is_file():
        return ["client-extension.yaml is missing"], [], None, None, []
    try:
        parsed = cx.read_descriptor(descriptor.read_text(encoding="utf-8"))
    except ValueError as error:
        return [f"client-extension.yaml: {error}"], [], None, None, []
    problems, warnings = [], []
    assemble = parsed.pop("assemble", None)
    items = [i for i in assemble or [] if isinstance(i, dict) and i.get("into") == "static" and i.get("from")]
    if not items:
        problems.append(
            "client-extension.yaml needs a top-level assemble block with 'from: <folder>' and 'into: static'"
        )
    entries = {erc: e for erc, e in parsed.items() if isinstance(e, dict) and e.get("type") == entry_type}
    for erc, entry in parsed.items():
        if not isinstance(entry, dict):
            problems.append(f"client-extension.yaml > {erc}: not an entry (assemble must be a top-level key)")
        elif erc not in entries:
            problems.append(
                f"client-extension.yaml > {erc}: type '{entry.get('type')}'; this project holds only its "
                f"{entry_type} entry"
            )
    if len(entries) != 1:
        problems.append(
            f"client-extension.yaml must declare exactly one {entry_type} entry (with two, Liferay injects only one)"
        )
        return problems, warnings, None, None, []
    erc, entry = next(iter(entries.items()))
    where = f"client-extension.yaml > {erc}"
    if not PROJECT_NAME.match(erc):
        problems.append(f"{where}: the ERC (the key) must be lowercase words joined by '-'")
    for key in sorted(set(entry) - known_keys):
        problems.append(f"{where}: unknown key '{key}'{_suggest(key, known_keys)}; Liferay ignores it silently")
    for key in ("name", "url"):
        if not entry.get(key):
            problems.append(f"{where}: '{key}' is required")
    scope = entry.get("scope", "layout")
    if scope not in SCOPES:
        problems.append(f"{where}: scope '{scope}' must be layout (the default) or company")
    elif scope == "company":
        warnings.append(f"{where}: {company_warning}")
    url = entry.get("url")
    if isinstance(url, list):
        problems.append(f"{where}: 'url' is a single file name, not a list")
        url = None
    if not items or not isinstance(url, str) or not url:
        return problems, warnings, erc, entry, []
    if url.startswith(("static/", "/static/")) or "/" in url.strip("/"):
        problems.append(f"{where}: url '{url}' must be a file name relative to static/, without folders")
        return problems, warnings, erc, entry, []
    item = items[0]
    source_dir = project / item["from"]
    sources = sorted(source_dir.glob(f"*.{extension}")) if source_dir.is_dir() else []
    names = [p.name for p in sources]
    if not sources:
        problems.append(f"no .{extension} file in {item['from']}/ (the assemble block's 'from')")
        return problems, warnings, erc, entry, []
    hashify = item.get("hashify")
    hashed = [n for n in names if hashify and fnmatch.fnmatch(n, hashify)]
    if "*" in url:
        if not hashed:
            problems.append(
                f"{where}: url '{url}' has a wildcard, but no hashify in assemble matches a .{extension} file"
            )
        else:
            matches = [n for n in hashed if fnmatch.fnmatch(hashed_name(n), url)]
            if len(matches) != 1:
                problems.append(
                    f"{where}: url '{url}' must match exactly one hashed file (it matches {len(matches)} of "
                    f"{', '.join(hashed_name(n) for n in hashed)})"
                )
    elif url in hashed:
        problems.append(f"{where}: hashify renames {url}; write url: {url.rsplit('.', 1)[0]}.*.{extension}")
    elif url not in names:
        problems.append(f"{where}: url '{url}' is not in {item['from']}/")
    return problems, warnings, erc, entry, sources


def initials(name):
    """The initials of a project name's words (acme-global-css -> agc)."""
    return "".join(part[0] for part in name.split("-") if part)


def title_of(name):
    return " ".join(part.capitalize() for part in name.split("-"))


def scaffold(template, target, name, replacements):
    """Copies the template to target, applying (old, new) replacements to every text file. Returns the files."""
    template, target = Path(template), Path(target)
    if not PROJECT_NAME.match(name):
        raise ValueError(f"'{name}' must be lowercase words joined by '-'")
    if target.exists():
        raise ValueError(f"{target} already exists")
    written = []
    for source in sorted(template.rglob("*")):
        relative = source.relative_to(template)
        if source.is_dir() or {"build", "dist", "node_modules"} & set(relative.parts):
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
