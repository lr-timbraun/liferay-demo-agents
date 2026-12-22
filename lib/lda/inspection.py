"""Read-only answers to the state questions the orchestrator has (scripts/inspect_state.py, #407).

Every function takes a client with a `get(path) -> (status, data)` method (lda.rest.Liferay) and returns lines of
text: short summaries, never whole API responses. Nothing here changes Liferay; the only non-GET call is the JSON-WS
read of a design library's fragment entries, which no REST API lists (see `library`).
"""

import re
from pathlib import Path

from lda import design_libraries, plan_status
from lda.rest import quote

SITES = "/o/headless-admin-site/v1.0/sites"
DESIGN = "/o/headless-admin-site/v1.0/design-libraries"
SPACES = "/o/headless-asset-library/v1.0/asset-libraries"
FRAGMENTS = "/o/headless-admin-fragment/v1.0/design-libraries"
OBJECTS = "/o/object-admin/v1.0/object-definitions"
ROLES = "/o/headless-admin-user/v1.0/roles"
USERS = "/o/headless-admin-user/v1.0/user-accounts"
TAXONOMY = "/o/headless-admin-taxonomy/v1.0"
CONTENT_FOLDER = "L_CMS_CONTENT_STRUCTURES"
PLAN = Path("liferay/specs/IMPLEMENTATION_PLAN.md")
SPECS = Path("liferay/specs")
TESTS = Path("liferay/tests")


class InspectError(Exception):
    """A question the script can't answer: an unknown task, a spec without the identifiers it needs."""


def _items(client, path, size=500):
    status, data = client.get(f"{path}{'&' if '?' in path else '?'}pageSize={size}")
    if status != 200 or not isinstance(data, dict):
        return None, status
    return data.get("items") or [], data.get("totalCount", len(data.get("items") or []))


def _count(client, path):
    status, data = client.get(f"{path}{'&' if '?' in path else '?'}pageSize=1")
    return data.get("totalCount") if status == 200 and isinstance(data, dict) else None


def _name(item):
    return (
        item.get("name")
        or (item.get("name_i18n") or {}).get("en_US")
        or next(iter((item.get("name_i18n") or {}).values()), "")
    )


def _url(item):
    urls = item.get("friendlyUrlPath_i18n") or {}
    return item.get("friendlyUrlPath") or urls.get("en_US") or next(iter(urls.values()), "")


def _missing(kind, erc, status):
    return [f"{kind} {erc}: not found (HTTP {status})"]


# ---- Liferay items ---------------------------------------------------------------------------------------------


def site(client, erc):
    status, data = client.get(f"{SITES}/{quote(erc)}")
    if status != 200:
        return _missing("site", erc, status)
    lines = [f"site {erc}: id {data.get('id')}, '{_name(data)}', /web{data.get('friendlyUrlPath', '')}"]
    pages, total = _items(client, f"{SITES}/{quote(erc)}/site-pages")
    if pages is None:
        lines.append(f"  pages: could not be read (HTTP {total})")
    else:
        lines.append(f"  pages ({total}):")
        lines += [f"    {_url(p)}  {p.get('externalReferenceCode')}  {p.get('type')}  '{_name(p)}'" for p in pages]
    masters, _ = _items(client, f"{SITES}/{quote(erc)}/master-pages")
    if masters:
        lines.append("  master pages: " + ", ".join(m.get("externalReferenceCode", "") for m in masters))
    spaces, _ = _items(client, SPACES)
    for space in spaces or []:
        connected, _ = _items(client, f"{SPACES}/{quote(space['externalReferenceCode'])}/connected-sites")
        if any(c.get("externalReferenceCode") == erc for c in connected or []):
            kind = "design library" if space.get("type") == "DesignLibrary" else "Space"
            lines.append(f"  connected {kind}: {space['externalReferenceCode']} '{space.get('name')}'")
    return lines


def _element_line(definition):
    """(kind, key) of a fragment, widget or collection display; None for layout elements (containers, grids)."""
    kind = definition.get("type") or ""
    instance = definition.get("fragmentInstance")
    if instance:
        ref = instance.get("fragmentReference") or {}
        return kind, ref.get("defaultFragmentKey") or ref.get("externalReferenceCode") or ref.get("key") or "?"
    if definition.get("widgetInstance"):
        name = definition["widgetInstance"].get("widgetName") or "?"
        return kind, name.rsplit("_portlet_", 1)[-1]
    if kind == "CollectionDisplay":
        ref = (definition.get("collectionSettings") or {}).get("collectionReference") or {}
        return kind, ref.get("externalReferenceCode") or ref.get("className") or "?"
    return None


def _elements(elements, depth=0):
    """Fragments, widgets and collection displays of a page, in order, one line each, nested under their parents."""
    lines = []
    for element in elements or []:
        line = _element_line(element.get("pageElementDefinition") or {})
        if line:
            lines.append(f"{'  ' * depth}    {line[0]} {line[1]} (ERC {element.get('externalReferenceCode')})")
        lines += _elements(element.get("pageElements"), depth + (1 if line else 0))
    return lines


def page(client, site_erc, ref):
    """A content page, master page, display page template or utility page by ERC, or a content page by friendly URL."""
    erc = ref
    if ref.startswith("/") or client.get(f"{SITES}/{quote(site_erc)}/site-pages/{quote(ref)}")[0] != 200:
        # A friendly URL; given without its leading slash too, which Git Bash would rewrite into a file path
        pages, status = _items(client, f"{SITES}/{quote(site_erc)}/site-pages")
        if pages is None:
            return _missing("site", site_erc, status)
        url = "/" + ref.lstrip("/")
        match = [p for p in pages if _url(p) == url]
        if match:
            erc = match[0]["externalReferenceCode"]
        elif ref.startswith("/"):
            return [f"page {ref} in site {site_erc}: not found ({len(pages)} pages, none at that URL)"]
    found = None
    for collection, label in (
        ("site-pages", "content page"),
        ("master-pages", "master page"),
        ("display-page-templates", "display page template"),
        ("utility-pages", "utility page"),
    ):
        status, data = client.get(
            f"{SITES}/{quote(site_erc)}/{collection}/{quote(erc)}?nestedFields=pageSpecifications"
        )
        if status == 200:
            found = label
            break
    if not found:
        return [
            f"page {erc} in site {site_erc}: not found as content page, master page, display page template or utility page"
        ]
    head = f"{found} {erc} in site {site_erc}: '{_name(data)}'"
    if found == "utility page":
        head += f" ({data.get('type')}{', the default' if data.get('markedAsDefault') else ''})"
    if _url(data):
        head += f", {_url(data)}"
    lines = [head + f", modified {data.get('dateModified', '?')}"]
    for spec in data.get("pageSpecifications") or []:
        if spec.get("externalReferenceCode", "").endswith("-draft"):
            continue
        settings = spec.get("settings") or {}
        master = (settings.get("masterPageItemExternalReference") or {}).get("externalReferenceCode")
        book = (settings.get("styleBookItemExternalReference") or {}).get("externalReferenceCode")
        if master or book:
            lines.append(f"  master page: {master or 'none'}, Style Book: {book or 'inherited'}")
        experiences = spec.get("pageExperiences") or []
        elements = experiences[0].get("pageElements") if experiences else []
        lines.append(f"  {spec.get('externalReferenceCode')}: status {spec.get('status')}")
        lines += _elements(elements)
    return lines


def space(client, erc):
    status, data = client.get(f"{SPACES}/{quote(erc)}")
    if status != 200:
        return _missing("Space", erc, status)
    lines = [f"{data.get('type', 'Space')} {erc}: id {data.get('id')}, '{data.get('name')}'"]
    connected, _ = _items(client, f"{SPACES}/{quote(erc)}/connected-sites")
    if connected:
        lines.append("  connected sites: " + ", ".join(c.get("externalReferenceCode", "") for c in connected))
    structures, _ = _items(
        client, f"{OBJECTS}?filter=" + quote(f"objectFolderExternalReferenceCode eq '{CONTENT_FOLDER}'")
    )
    for structure in structures or []:
        rest = structure.get("restContextPath")
        if not rest or structure.get("system"):
            continue
        count = _count(client, f"{rest}/scopes/{quote(erc)}")
        if count:
            lines.append(f"  structure {structure['externalReferenceCode']} '{_name(structure)}': {count} items")
    vocabularies, _ = _items(client, f"{TAXONOMY}/asset-libraries/{data.get('id')}/taxonomy-vocabularies")
    if vocabularies:
        lines.append("  vocabularies: " + ", ".join(f"'{_name(v)}'" for v in vocabularies))
    return lines


def object_definition(client, erc):
    status, data = client.get(f"{OBJECTS}/by-external-reference-code/{quote(erc)}")
    if status != 200:
        return _missing("object", erc, status)
    status_label = (data.get("status") or {}).get("label", "?")
    lines = [f"object {erc}: '{_name(data)}', {status_label}, scope {data.get('scope')}, {data.get('restContextPath')}"]
    if status_label == "approved" and data.get("scope") == "company":
        count = _count(client, data["restContextPath"])
        lines.append(f"  entries: {count if count is not None else 'could not be counted (a system object)'}")
    elif status_label == "approved":
        lines.append("  entries: site-scoped; count them per site with the object's REST path and scopes/<site ERC>")
    return lines


def _fragment_keys(call, group_id):
    """{set key: (set name, [fragment keys])} of a group, from JSON-WS: no REST API lists the fragments of a design
    library's set (the sites/{erc}/fragments paths refuse a library), as in create-fragment's deploy script."""
    entries = {}
    for collection in call("fragment.fragmentcollection/get-fragment-collections", groupId=group_id) or []:
        entries[collection.get("fragmentCollectionKey")] = (
            collection.get("name"),
            [
                e.get("fragmentEntryKey")
                for e in call(
                    "fragment.fragmententry/get-fragment-entries",
                    fragmentCollectionId=collection.get("fragmentCollectionId"),
                )
                or []
            ],
        )
    return entries


def _global_library(client, erc, call):
    """What stands in for a design library on a Liferay without design libraries: the Global site's fragments (#506)."""
    site = design_libraries.global_site(client.get)
    if site is None:
        return [f"design library {erc}: this Liferay has no design libraries, and the Global site cannot be read"]
    lines = [
        f"design library {erc}: this Liferay has no design libraries; its fragments are in the Global site "
        f"(id {site['id']}), which every site can use"
    ]
    for key, (name, keys) in (_fragment_keys(call, site["id"]) if call else {}).items():
        listed = f": {', '.join(keys)}" if keys else ""
        lines.append(f"  fragment set {key} '{name}'{listed}")
    return lines


def library(client, erc, call=None):
    """A design library: fragment sets and keys, Style Books, display page templates, connected sites."""
    if not design_libraries.available(client.get):
        return _global_library(client, erc, call)
    status, data = client.get(f"{SPACES}/{quote(erc)}")
    if status != 200:
        return _missing("design library", erc, status)
    lines = [f"design library {erc}: id {data.get('id')}, '{data.get('name')}'"]
    connected, _ = _items(client, f"{SPACES}/{quote(erc)}/connected-sites")
    if connected:
        lines.append("  connected sites: " + ", ".join(c.get("externalReferenceCode", "") for c in connected))
    sets, _ = _items(client, f"{FRAGMENTS}/{quote(erc)}/fragment-sets")
    entries = _fragment_keys(call, data["siteId"]) if call and data.get("siteId") else {}
    for fragment_set in sets or []:
        keys = entries.get(fragment_set.get("key"), (None, None))[1]
        listed = f": {', '.join(keys)}" if keys else ""
        lines.append(f"  fragment set {fragment_set.get('key')} '{fragment_set.get('name')}'{listed}")
    books, _ = _items(client, f"{DESIGN}/{quote(erc)}/style-books")
    if books:
        lines.append("  Style Books: " + ", ".join(b.get("key", "") for b in books))
    templates, _ = _items(client, f"{DESIGN}/{quote(erc)}/display-page-templates")
    if templates:
        lines.append("  display page templates: " + ", ".join(t.get("externalReferenceCode", "") for t in templates))
    return lines


def _site_style_books(client, library_erc, key, call, root):
    """Without design libraries a Style Book is in each site its library is connected to (#511), read over JSON-WS:
    the Style Book REST endpoints are unimplemented there."""
    sites = design_libraries.library_sites(library_erc, Path(root or ".") / design_libraries.SITE_FILES)
    if not sites:
        return [
            f"Style Book {key}: this Liferay has no design libraries, and no site file connects {library_erc} to a site"
        ]
    lines = []
    for site_erc in sites:
        status, site_data = client.get(f"{SITES}/{quote(site_erc)}")
        entry = (
            call(
                "stylebook.stylebookentry/fetch-style-book-entry-by-external-reference-code",
                externalReferenceCode=key,
                groupId=site_data["id"],
            )
            if call and status == 200
            else None
        )
        if not entry:
            lines.append(f"Style Book {key} in site {site_erc}: not found")
            continue
        tokens = entry.get("frontendTokensValues") or ""
        lines.append(
            f"Style Book {key} in site {site_erc} (no design libraries on this Liferay): '{entry.get('name')}', "
            f"{tokens.count('cssVariableMapping')} token values"
        )
    return lines


def fragment(client, library_erc, key, call=None):
    lines = library(client, library_erc, call)
    if lines[0].endswith(")") and "not found" in lines[0]:
        return lines
    found = [
        line for line in lines if line.startswith("  fragment set ") and re.search(rf"[ :,]{re.escape(key)}(,|$)", line)
    ]
    place = "the Global site" if "has no design libraries" in lines[0] else f"design library {library_erc}"
    if found:
        return [f"fragment {key}: deployed in {place} ({found[0].strip()})"]
    return [f"fragment {key}: not found in {place}"] + lines


def style_book(client, library_erc, key, call=None, root=None):
    if not design_libraries.available(client.get):
        return _site_style_books(client, library_erc, key, call, root)
    status, data = client.get(f"{DESIGN}/{quote(library_erc)}/style-books/{quote(key)}")
    if status != 200:
        return _missing(f"Style Book in design library {library_erc}:", key, status)
    tokens = data.get("frontendTokensValues") or ""
    return [
        f"Style Book {key} in design library {library_erc}: '{data.get('name')}', {tokens.count('tokenDefinitionId')} token values"
    ]


def navigation_menu(client, site_erc, erc):
    status, data = client.get(f"{SITES}/{quote(site_erc)}/navigation-menus/{quote(erc)}")
    if status != 200:
        return _missing(f"navigation menu in site {site_erc}:", erc, status)
    items = data.get("navigationMenuItems") or []
    return [
        f"navigation menu {erc} in site {site_erc}: '{data.get('name')}', {len(items)} top-level items: "
        + ", ".join(f"'{_name(i)}'" for i in items)
    ]


def role(client, erc):
    status, data = client.get(f"{ROLES}/by-external-reference-code/{quote(erc)}")
    if status != 200:
        return _missing("role", erc, status)
    return [f"role {erc}: id {data.get('id')}, '{data.get('name')}', type {data.get('roleType')}"]


def user(client, ref):
    if ref.isdigit():
        status, data = client.get(f"{USERS}/{ref}")
    else:
        field = "emailAddress" if "@" in ref else "alternateName"
        items, status = _items(client, f"{USERS}?filter=" + quote(f"{field} eq '{ref}'"), size=2)
        data = items[0] if items else None
        status = 200 if data else (status if items is None else 404)
    if status != 200 or not data:
        return _missing("user", ref, status)
    lines = [
        f"user {data.get('id')}: {data.get('name')} <{data.get('emailAddress')}>, screen name {data.get('alternateName')}, ERC {data.get('externalReferenceCode')}"
    ]
    roles = [r.get("name") for r in data.get("roleBriefs") or []]
    if roles:
        lines.append("  roles: " + ", ".join(roles))
    sites = [s.get("name") for s in data.get("siteBriefs") or []]
    if sites:
        lines.append("  sites: " + ", ".join(sites))
    return lines


# ---- Tasks and references ----------------------------------------------------------------------------------------

FIELD_RE = re.compile(r"^\s*[*-]\s+\*\*(?P<label>[^*:]+):?\*\*:?\s*(?P<value>.*)$")


def spec_fields(text):
    """The `**Label:** value` lines of a spec's header, label in lower case, value as written."""
    fields = {}
    for line in text.splitlines():
        match = FIELD_RE.match(line)
        if match:
            fields.setdefault(match.group("label").strip().lower(), match.group("value").strip())
    return fields


def first_id(value):
    """The first identifier in a field value: a backticked one, else the first word (brackets and quotes dropped)."""
    if not value:
        return None
    quoted = re.search(r"`([^`]+)`", value)
    if quoted:
        return quoted.group(1).strip()
    word = re.match(r"[\[\"']?([\w./-]+)", value)
    return word.group(1) if word else None


def library_of(value):
    match = re.search(r"design library:?\s*`?([\w-]+)`?", value or "", re.I)
    return match.group(1) if match else None


def spec_path(root, spec_id, hint=None):
    if hint and (root / hint).is_file():
        return root / hint
    for path in sorted((root / SPECS).rglob("*.md")):
        try:
            head = path.read_text(encoding="utf-8", errors="replace")[:600]
        except OSError:
            continue
        if re.search(rf"^(id:\s*|#\s*){re.escape(spec_id)}\b", head, re.M | re.I):
            return path
    return None


def find_task(root, ref):
    text = (root / PLAN).read_text(encoding="utf-8")
    try:
        task = plan_status.find(plan_status.parse(text), ref)
    except plan_status.PlanError as error:
        raise InspectError(str(error)) from None
    lines = text.split("\n")
    end = next((i for i in range(task["task_line"] + 1, len(lines)) if plan_status.TASK_RE.match(lines[i])), len(lines))
    block = "\n".join(lines[task["task_line"] : end])
    hint = re.search(r"\*Spec:\*\s*`[^`]+`\s*\(`([^`]+)`\)", block)
    return task, (hint.group(1) if hint else None)


def task(client, root, ref, call=None):
    """Whether the item a plan task builds exists in Liferay, from the identifiers its spec names."""
    root = Path(root)
    found, hint = find_task(root, ref)
    spec_id = found["spec"]
    head = f"Task {found['id']}: {found['title']} [{found['status'] or 'no status'}], spec {spec_id}"
    if not spec_id:
        return [head, "  the task names no spec"]
    path = spec_path(root, spec_id, hint)
    if not path:
        return [head, f"  spec file for {spec_id} not found under {SPECS.as_posix()}"]
    f = spec_fields(path.read_text(encoding="utf-8", errors="replace"))
    kind = spec_id.upper()
    get = lambda *labels: next((first_id(f[label]) for label in labels if f.get(label)), None)  # noqa: E731
    lines = [head, f"  spec file: {path.relative_to(root).as_posix()}"]
    if kind.startswith(("SPEC-SITE-DESIGN", "SPEC-STYLE")):
        key = get("style book")
        lib = library_of(f.get("style book"))
        result = style_book(client, lib, key, call, root) if key and lib else None
    elif kind.startswith("SPEC-SITE-COPY"):
        result = None
    elif kind.startswith("SPEC-SITE"):
        erc = get("site erc")
        result = site(client, erc) if erc else None
    elif kind.startswith("SPEC-PAGE"):
        site_erc, erc = get("site erc", "site"), get("page erc", "erc", "master page erc", "template erc")
        result = page(client, site_erc, erc) if site_erc and erc else None
    elif kind.startswith("SPEC-FRAGMENT"):
        key = get("fragment key", "key")
        lib = library_of(f.get("fragment set")) or library_of(f.get("design library")) or get("design library")
        result = fragment(client, lib, key, call) if key and lib else None
    elif kind.startswith("SPEC-CONTENT"):
        structure, space_erc = get("structure erc", "erc"), get("space erc", "space")
        result = object_definition(client, structure) if structure else None
        if result and space_erc:
            status, data = client.get(f"{OBJECTS}/by-external-reference-code/{quote(structure)}")
            rest = data.get("restContextPath") if status == 200 else None
            if rest:
                result.append(f"  items in Space {space_erc}: {_count(client, f'{rest}/scopes/{quote(space_erc)}')}")
    elif kind.startswith("SPEC-OBJECT"):
        erc = get("erc", "object erc")
        result = object_definition(client, erc) if erc else None
    elif kind.startswith(("SPEC-NAVIGATION", "SPEC-MENU")):
        site_erc, erc = get("site erc", "site"), get("erc", "menu erc")
        result = navigation_menu(client, site_erc, erc) if site_erc and erc else None
    elif kind.startswith("SPEC-ROLE"):
        erc = get("erc", "role erc")
        result = role(client, erc) if erc else None
    else:
        result = None
    if result is None:
        named = ", ".join(
            f"{label}: {first_id(value)}" for label, value in f.items() if "erc" in label or "key" in label
        )
        lines.append(
            "  no live check for this kind of spec, or the spec lacks the identifiers it needs"
            + (f" (it names {named})" if named else "")
            + "; ask the sub-agent that built it to check it"
        )
        return lines
    return lines + ["  " + line for line in result]


def refs(root, term, limit=60):
    """Specs, change files and scene files that mention a term (an ERC, key or spec id), one line per mention."""
    root = Path(root)
    files = sorted((root / SPECS).rglob("*.md")) + sorted((root / TESTS).glob("scene-*.json"))
    pattern = re.compile(rf"(?<![\w-]){re.escape(term)}(?![\w-])")
    lines, total = [], 0
    for path in files:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for number, line in enumerate(text.splitlines(), 1):
            if pattern.search(line):
                total += 1
                if len(lines) < limit:
                    lines.append(f"{path.relative_to(root).as_posix()}:{number}: {line.strip()[:160]}")
    if not total:
        return [f"{term}: mentioned in no spec, change file or scene file"]
    head = f"{term}: {total} mentions in {len({line.split(':', 1)[0] for line in lines})} files"
    if total > limit:
        head += f" (first {limit} shown)"
    return [head] + lines
