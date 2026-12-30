#!/usr/bin/env python3
"""
Creates or updates one fragment set and its fragments in a design library, then verifies them.

  python <skill_dir>/scripts/deploy_fragments.py liferay/fragments/<set>/<fragment> --new --name "<Name>" [--library <ERC>]
                                                                                       New fragment from the template.
  python <skill_dir>/scripts/deploy_fragments.py liferay/fragments/<set>                Deploy the set and all its fragments.
  python <skill_dir>/scripts/deploy_fragments.py liferay/fragments/<set>/<fragment>     Deploy the set and this one fragment.
  python <skill_dir>/scripts/deploy_fragments.py liferay/fragments/<set> --check        Validate offline, without Liferay.
  python <skill_dir>/scripts/deploy_fragments.py liferay/fragments/<set> --verify       Compare Liferay with the files,
                                                                                       write nothing.

Run it from the workspace root. The set's collection.json names the design library ("designLibrary"); the
site file creates the library and connects it to the sites whose pages use the fragments. Sets and fragments are
matched by key (their folder names) and updated in place, so a run never duplicates anything.

Fragment propagation is on in every LDA workspace: an updated fragment reaches every page that uses it, keeping
the values pages set for its editables and configuration. Never redeploy pages because a fragment changed.

Liferay's Fragment Management API (headless-admin-fragment) can read design libraries but cannot write into them
(verified on 2026.Q4.1 and in the master source, 2026-12-03), so the script writes through Liferay's fragment
services (JSON-WS) and reads back through both. --verify reads with the fragment services' list calls only
(get-fragment-collections, get-fragment-entries) and the REST APIs, and takes no deploy lock.

A Liferay without design libraries (the 2026.Q1 LTS) gets the set in the Global site instead, which every site can
use (#506); the script decides by what the instance offers, not by its release, and the set's designLibrary stays
as it is, so the same files deploy into the design library on a release that has them.

Fragment agents run in parallel and often deploy into the same set. Liferay writes a set and the pages a fragment
propagates to with an optimistic lock (mvccVersion) and rejects the second of two overlapping writes with HTTP 500
(#440). So a deploy holds the lock file liferay/fragments/<set>/.deploy.lock while it writes (another deploy into the
set waits), updates the set only when its name or description changed, and repeats a write once after HTTP 5xx.
"""

import argparse
import json
import re
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import cms, design_libraries, identifiers, locks
from lda.rest import Liferay, error_text, quote

TEMPLATE = Path(__file__).resolve().parents[1] / "templates" / "fragment"
# Placeholders in the template that --new replaces with the fragment's key and name
TEMPLATE_KEY, TEMPLATE_NAME = "fragment-key", "Fragment Name"
LIBRARIES = "/o/headless-asset-library/v1.0/asset-libraries"
SITES = "/o/headless-admin-site/v1.0/sites"
FRAGMENT_API = "/o/headless-admin-fragment/v1.0"
# The lock file in a set's folder that deploys into the set hold while they write (#440)
DEPLOY_LOCK = ".deploy.lock"
# How long a deploy waits for another deploy into the set, and the age after which a lock is taken over
DEPLOY_LOCK_TIMEOUT, DEPLOY_LOCK_STALE = 600, 900
# Seconds before a write that failed with HTTP 5xx is repeated (a concurrent write held the row)
RETRY_DELAY = 2
KEY = re.compile(r"^[a-z0-9][a-z0-9-]*$")
ERC = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
FIELD_NAME = re.compile(r"^[A-Za-z0-9]+$")
# Liferay's FragmentConstants: component fragments are type 1, form (input) fragments type 3
TYPES = {"component": 1, "input": 3}
# The configuration field types a layout file can set (page-creation skill). Liferay offers more, but a field no page
# can set keeps its default forever in an LDA demo.
FIELD_TYPES = {"checkbox", "colorPalette", "colorPicker", "length", "navigationMenuSelector", "select", "text", "url"}
# What to use instead of the types Liferay offers that pages cannot set
OTHER_FIELD_TYPES = {
    "itemSelector": "map the item's fields into editables (Collection Display or display page template) or read it with restClient",
    "collectionSelector": "place a Collection Display on the page around the fragment",
    "videoSelector": "use the built-in External Video fragment",
    "categoryTreeNodeSelector": "read the categories with restClient",
    "targetCollectionDisplay": "place a Collection Display with filters on the page",
}
# <lfr-widget-*> aliases Liferay accepts (2026.Q4.2; others are rejected on save). Any other widget is embedded with
# [@liferay_portlet["runtime"] portletName="<portlet id>" /]
WIDGET_ALIASES = {
    "asset-list",
    "breadcrumb",
    "categories-nav",
    "form",
    "iframe",
    "media-gallery",
    "nav",
    "related-assets",
    "rss",
    "search-bar",
    "site-map",
    "tag-cloud",
    "tags-nav",
    "web-content",
}
# The editable types a layout file can fill (page-creation skill)
EDITABLE_TYPES = {"date-time", "html", "image", "link", "rich-text", "text"}
WIDGET_TAG = re.compile(r"<lfr-widget-([A-Za-z0-9_-]+)")
# restClient paths start after /o (/c/tickets, /headless-delivery/v1.0/...); a path with /o throws and breaks the page
RESTCLIENT_O_PATH = re.compile(r"""restClient\.\w+\(\s*["']/o/""")
# The field types a form fragment can serve, as Liferay stores them (read back from the Fragment Management API,
# 2026.Q4.1). captcha, stepper and formButton stand alone. Liferay's services accept any string, so check here.
INPUT_FIELD_TYPES = {
    "boolean",
    "date",
    "date-time",
    "email",
    "file",
    "friendly-url",
    "html",
    "localizationSelect",
    "long-text",
    "multiselect",
    "number",
    "phone-number",
    "relationship",
    "select",
    "text",
}
SOLO_FIELD_TYPES = {"captcha", "stepper", "formButton"}
SET_KEYS = {"name", "description", "designLibrary"}
FRAGMENT_KEYS = {
    "name",
    "type",
    "icon",
    "fieldTypes",
    "htmlPath",
    "cssPath",
    "jsPath",
    "configurationPath",
    "cacheable",
    "fragmentEntryKey",
    "thumbnailPath",
}
# FreeMarker interpolations ${...} and directives [#...] / [@...] in index.html
FREEMARKER = re.compile(r"\$\{[^}]*\}|\[[#@][^\]]*\]")
# configuration.<name>, its sub-keys, an optional closing parenthesis ((configuration.x)!false), then what follows: a default (!x, not !=), a
# test (??, ?has_content, ?default) or nothing
CONFIGURATION_READ = re.compile(
    r"configuration\.([A-Za-z0-9_]+)(?:\.[A-Za-z0-9_]+)*\s*\)?\s*(!(?!=)|\?\?|\?has_content|\?default)?"
)
INTERNAL_LINK = re.compile(r"""(?:href|src)\s*=\s*["'](/web/|/group/|/documents/|/o/|/c/)""")
# An image data URI and the character that opens it (a quote or url's parenthesis), which also ends it: SVG data URIs
# quote their attributes with the other quote
DATA_IMAGE = re.compile(r"""(["'(]?)\s*(data:image/)""", re.IGNORECASE)
DATA_IMAGE_END = {'"': '"', "'": "'", "(": ")"}
# The longest image data URI a fragment may embed: a small icon or a neutral placeholder. A logo or photo is an image
# editable that the page sets (#311)
MAX_DATA_IMAGE = 1024


def read_json(path, problems, where):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except OSError:
        problems.append(f"{where}: {path.name} is missing")
    except ValueError as error:
        problems.append(f"{where}: {path.name} is not valid JSON ({error})")
    return None


def check_configuration(text, where, problems):
    """Checks configuration.json. Returns the names of its fields, or None when they cannot be read."""
    if not text.strip():
        return set()
    try:
        configuration = json.loads(text)
    except ValueError as error:
        problems.append(f"{where}: configuration.json is not valid JSON ({error})")
        return None
    if not isinstance(configuration.get("fieldSets"), list):
        problems.append(f"{where}: configuration.json needs a 'fieldSets' list")
        return None
    names = set()
    for field_set in configuration["fieldSets"]:
        for field in (field_set or {}).get("fields") or []:
            name, field_type = field.get("name"), field.get("type")
            if not isinstance(name, str) or not FIELD_NAME.match(name):
                problems.append(f"{where}: configuration field name {name!r} must be letters and digits only")
            elif name in names:
                problems.append(f"{where}: configuration field '{name}' is defined twice")
            names.add(name)
            if field_type in OTHER_FIELD_TYPES:
                problems.append(
                    f"{where}: [create-fragment.config-types] configuration field '{name}' has type '{field_type}', which no layout file can set; "
                    f"{OTHER_FIELD_TYPES[field_type]}"
                )
            elif field_type not in FIELD_TYPES:
                problems.append(
                    f"{where}: configuration field '{name}' has type {field_type!r}; use one of {sorted(FIELD_TYPES)}"
                )
    return names


def undefined_configuration(html, names):
    """The configuration names index.html reads in FreeMarker without a default although configuration.json does
    not define them. Liferay saves such a template, then replaces the fragment on the page with "FreeMarker syntax
    is invalid ... has evaluated to null or missing" (verified on 2026.Q4.2)."""
    found = []
    for segment in FREEMARKER.findall(html):
        for match in CONFIGURATION_READ.finditer(segment):
            name, guard = match.groups()
            if guard:
                continue
            if name not in names and name not in found:
                found.append(name)
    return found


def embedded_images(text):
    """The lengths of the image data URIs in text that are longer than MAX_DATA_IMAGE."""
    found = []
    for match in DATA_IMAGE.finditer(text):
        start = match.start(2)
        end_char = DATA_IMAGE_END.get(match.group(1))
        if end_char:
            end = text.find(end_char, start)
        else:
            end = next((i for i in range(start, len(text)) if text[i] in " \t\r\n\"'<>)"), len(text))
        length = (len(text) if end < 0 else end) - start
        if length > MAX_DATA_IMAGE:
            found.append(length)
    return found


def load_fragment(folder, problems):
    """Reads and checks one fragment folder. Returns the fragment as Liferay stores it, or None."""
    where = folder.as_posix()
    meta = read_json(folder / "fragment.json", problems, where)
    if meta is None:
        return None
    unknown = sorted(set(meta) - FRAGMENT_KEYS)
    if unknown:
        problems.append(f"{where}: unknown fragment.json keys {unknown}")
    if not KEY.match(folder.name):
        problems.append(
            f"{where}: [create-fragment.key-format] the folder name is the fragment key: lowercase letters, digits and '-'"
        )
    if meta.get("fragmentEntryKey") not in (None, folder.name):
        problems.append(f"{where}: fragmentEntryKey must be the folder name '{folder.name}' (or left out)")
    if not meta.get("name"):
        problems.append(f"{where}: fragment.json needs a 'name'")
    fragment_type = meta.get("type", "component")
    if fragment_type not in TYPES:
        problems.append(f"{where}: type must be 'component' or 'input' (a form fragment), not {fragment_type!r}")
    type_options = ""
    if fragment_type == "input":
        field_types = meta.get("fieldTypes")
        if not isinstance(field_types, list) or not field_types:
            problems.append(f'{where}: an input fragment needs \'fieldTypes\', e.g. ["text", "long-text"]')
        elif not set(field_types) <= INPUT_FIELD_TYPES | SOLO_FIELD_TYPES:
            problems.append(
                f"{where}: [create-fragment.form-input-field-types] unknown fieldTypes {sorted(set(field_types) - INPUT_FIELD_TYPES - SOLO_FIELD_TYPES)}; "
                f"use {sorted(INPUT_FIELD_TYPES)}, or one of {sorted(SOLO_FIELD_TYPES)} alone"
            )
        elif set(field_types) & SOLO_FIELD_TYPES and len(field_types) > 1:
            problems.append(
                f"{where}: {sorted(set(field_types) & SOLO_FIELD_TYPES)} cannot be combined with other field types"
            )
        else:
            type_options = json.dumps({"fieldTypes": field_types})
    elif "fieldTypes" in meta:
        problems.append(f"{where}: 'fieldTypes' only applies to input fragments")

    def read(key, default, required):
        path = folder / meta.get(key, default)
        if path.is_file():
            return path.read_text(encoding="utf-8")
        if required or key in meta:
            problems.append(f"{where}: {path.name} is missing" + (f" (fragment.json {key})" if key in meta else ""))
        return ""

    html = read("htmlPath", "index.html", True)
    css = read("cssPath", "index.css", False)
    js = read("jsPath", "index.js", False)
    configuration = read("configurationPath", "configuration.json", False)
    names = check_configuration(configuration, where, problems)
    undefined = undefined_configuration(html, names) if names is not None else []
    if undefined:
        problems.append(
            f"{where}: index.html reads configuration {undefined}, which configuration.json does not define "
            f"(fields: {sorted(names) or 'none'}); Liferay would show an error instead of the fragment. Fix the name, "
            "add the field, or give a default: ${configuration.x!'...'}, [#if (configuration.x)!false]"
        )
    if "[resources:" in html + css:
        problems.append(
            f"{where}: [create-fragment.images-set-by-page] [resources:...] files are not supported; make the image an image editable (the page sets it "
            "from a Space document) and give it a neutral placeholder"
        )
    if (folder / "resources").is_dir() or (folder.parent / "resources").is_dir():
        problems.append(
            f"{where}: [create-fragment.images-set-by-page] a resources folder is not supported (see [resources:...] above)"
        )
    for file_name, text in (
        ("index.html", html),
        ("index.css", css),
        ("index.js", js),
        ("configuration.json", configuration),
    ):
        lengths = embedded_images(text)
        if lengths:
            problems.append(
                f"{where}: [create-fragment.images-set-by-page] {file_name} embeds {len(lengths)} image(s) as a data URI "
                f"({', '.join(str(n) for n in lengths)} characters; at most {MAX_DATA_IMAGE} for a small icon or a "
                "placeholder). Make the image an image editable with a neutral placeholder and let the page set it from "
                "a file or a Space document (FRAGMENT_RECIPES.md, The Site Header: Logo)"
            )
    match = INTERNAL_LINK.search(html)
    if match:
        problems.append(
            f"{where}: [create-fragment.links-set-by-page] index.html links into Liferay by URL ({match.group(1)}...); use a link or image editable, "
            "or a url configuration field, so the page sets it as a reference"
        )
    editable_types = sorted(set(re.findall(r'data-lfr-editable-type="([^"]+)"', html)) - EDITABLE_TYPES)
    if editable_types:
        problems.append(
            f"{where}: [create-fragment.editable-types] editable type(s) {editable_types} cannot be filled by a layout file; use one of "
            f"{sorted(EDITABLE_TYPES)}"
        )
    unknown_widgets = sorted({alias for alias in WIDGET_TAG.findall(html) if alias.lower() not in WIDGET_ALIASES})
    if unknown_widgets:
        problems.append(
            f"{where}: [create-fragment.widget-aliases] index.html uses <lfr-widget-{unknown_widgets[0]}>, which Liferay does not know (aliases: "
            f"{sorted(WIDGET_ALIASES)}); embed other widgets with "
            '[@liferay_portlet["runtime"] portletName="<portlet id>" /]'
        )
    if RESTCLIENT_O_PATH.search(html):
        problems.append(
            f"{where}: [create-fragment.restclient-path] index.html calls restClient with a path starting with /o/; restClient paths start after /o "
            '(restClient.get("/c/tickets"), not "/o/c/tickets"). With /o Liferay throws and shows an error instead of '
            "the fragment"
        )
    if re.search(r"<lfr-drop-zone(?![^>]*data-lfr-drop-zone-id=)[^>]*>", html):
        problems.append(
            f'{where}: [create-fragment.drop-zone-ids] every <lfr-drop-zone> needs data-lfr-drop-zone-id="<id>"; pages fill drop zones by that id'
        )
    ids = re.findall(r'data-lfr-editable-id="([^"]+)"', html)
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        problems.append(f"{where}: [create-fragment.editable-ids-unique] editable ids {duplicates} are used twice")
    return {
        "key": folder.name,
        "name": meta.get("name", ""),
        "type": TYPES.get(fragment_type, 1),
        "typeOptions": type_options,
        "html": html,
        "css": css,
        "js": js,
        "configuration": configuration,
        "icon": meta.get("icon", "code"),
        "cacheable": bool(meta.get("cacheable", False)),
    }


def load(path):
    """Reads a set folder (or one fragment folder inside it). Returns (set, fragments, problems)."""
    path = Path(path)
    problems = []
    if (path / "collection.json").is_file():
        set_dir, folders = path, sorted(p for p in path.iterdir() if (p / "fragment.json").is_file())
    elif (path / "fragment.json").is_file() and (path.parent / "collection.json").is_file():
        set_dir, folders = path.parent, [path]
    else:
        return (
            None,
            [],
            [
                f"{path.as_posix()} is neither a fragment set folder (with collection.json) nor a fragment folder inside one"
            ],
        )
    if (set_dir / "fragments").is_dir():
        problems.append(
            f"{set_dir.as_posix()}: [create-fragment.no-fragments-subfolder] a fragment set has no 'fragments' subfolder; put each fragment folder next to collection.json"
        )
    meta = read_json(set_dir / "collection.json", problems, set_dir.as_posix()) or {}
    unknown = sorted(set(meta) - SET_KEYS)
    if unknown:
        problems.append(f"{set_dir.as_posix()}: unknown collection.json keys {unknown}")
    if not KEY.match(set_dir.name):
        problems.append(
            f"{set_dir.as_posix()}: [create-fragment.key-format] the folder name is the set key: lowercase letters, digits and '-'"
        )
    if not meta.get("name"):
        problems.append(f"{set_dir.as_posix()}: collection.json needs a 'name'")
    library = meta.get("designLibrary")
    if not isinstance(library, str) or not ERC.match(library):
        problems.append(
            f"{set_dir.as_posix()}: collection.json needs 'designLibrary': the ERC of the design library from the site file"
        )
    if not folders:
        problems.append(f"{set_dir.as_posix()}: no fragment folders (each needs a fragment.json)")
    fragments = [f for f in (load_fragment(folder, problems) for folder in folders) if f]
    fragment_set = {
        "key": set_dir.name,
        "name": meta.get("name", ""),
        "description": meta.get("description", ""),
        "library": library,
        "dir": set_dir,
    }
    return fragment_set, fragments, problems


def normalized(configuration):
    try:
        return json.loads(configuration) if configuration.strip() else None
    except ValueError:
        return configuration


def type_name(value):
    """A stored fragment type as fragment.json names it ('component', 'input'), or the stored value."""
    return next((name for name, number in TYPES.items() if str(number) == str(value)), value)


def field_types(type_options):
    """The form field types in a fragment's typeOptions (JSON text), or [] when it names none."""
    try:
        options = json.loads(type_options) if (type_options or "").strip() else {}
    except (TypeError, ValueError):
        return type_options
    return (options.get("fieldTypes") or []) if isinstance(options, dict) else options


def text_difference(found, expected):
    """Where a stored text differs from the file: 'at line N: found ..., expected ...', or '' when they are equal."""
    if found == expected:
        return ""
    found_lines, expected_lines = found.split("\n"), expected.split("\n")
    for number, (held, wanted) in enumerate(zip(found_lines, expected_lines, strict=False), 1):
        if held != wanted:
            return f"at line {number}: found {shorten(held)!r}, expected {shorten(wanted)!r}"
    number = min(len(found_lines), len(expected_lines)) + 1
    if len(found_lines) > len(expected_lines):
        return f"at line {number}: found {shorten(found_lines[number - 1])!r}, expected the end of the file"
    return f"at line {number}: found the end, expected {shorten(expected_lines[number - 1])!r}"


def shorten(text, limit=80):
    text = text.strip()
    return text if len(text) <= limit else text[: limit - 3] + "..."


class Deployer:
    def __init__(self, liferay, fragment_set, fragments):
        self.liferay, self.set, self.fragments = liferay, fragment_set, fragments
        self.warnings = []
        # Where the set goes: the design library, or the Global site on a Liferay without design libraries (#506)
        self.target = f"design library '{fragment_set.get('library')}'"
        self.in_library = True

    def call(self, method, soft=False, retry=None, **params):
        """Calls a fragment service. `retry`, for a write, is called once when Liferay fails with HTTP 5xx (another
        process wrote the same row at the same moment): it reads the item back and returns the parameters to repeat
        the write with (or a method and parameters), or None when the write is no longer needed."""
        status, data = self.liferay.jsonws(method, **params)
        if status >= 500 and retry:
            print(f"Liferay failed {method} (HTTP {status}), most likely a concurrent write; trying once more.")
            time.sleep(RETRY_DELAY)
            again = retry()
            if again is None:
                return None
            method, params = again if isinstance(again, tuple) else (method, again)
            status, data = self.liferay.jsonws(method, **params)
        if status != 200 or (isinstance(data, dict) and ("exception" in data or "error" in data)):
            if soft:
                return None
            message = (data.get("exception") or data.get("error")) if isinstance(data, dict) else data
            if not message:
                message = "Liferay gave no reason; the Liferay container's log (docker logs <container>) names it"
            sys.exit(f"Error: Liferay rejected {method} (HTTP {status}): {error_text(message)}")
        return data

    def library_group(self):
        if not design_libraries.available(self.liferay.get):
            site = design_libraries.global_site(self.liferay.get)
            if site is None:
                sys.exit(
                    "Error: the Global site cannot be read, and this Liferay has no design libraries"
                )  # builder-only
            self.in_library, self.target = False, "the Global site"
            print(f"Note: {design_libraries.FALLBACK_NOTE}; design library '{self.set['library']}' is not used here.")
            return site["id"]
        erc = self.set["library"]
        status, library = self.liferay.get(f"{LIBRARIES}/{quote(erc)}")
        if status != 200:
            sys.exit(f"Error: design library '{erc}' does not exist; deploy the site file that creates it first")
        if library.get("type") != "DesignLibrary":
            sys.exit(f"Error: '{erc}' is an asset library of type {library.get('type')}, not a design library")
        status, sites = self.liferay.get(f"{LIBRARIES}/{quote(erc)}/connected-sites?pageSize=500")
        if status == 200 and not sites.get("items"):
            self.warnings.append(
                f"design library '{erc}' is connected to no site, so no page can use these fragments yet"
            )
        status, group = self.liferay.get(f"{SITES}/{quote(erc)}")
        if status != 200:
            sys.exit(f"Error: cannot read the group of design library '{erc}' (HTTP {status}): {error_text(group)}")
        return group["id"]

    def existing(self, group_id):
        """Maps set keys to collections and fragment keys to entries, across the library."""
        collections = {
            c["fragmentCollectionKey"]: c
            for c in self.call("fragment.fragmentcollection/get-fragment-collections", groupId=group_id) or []
        }
        entries = {}
        for collection in collections.values():
            for entry in (
                self.call(
                    "fragment.fragmententry/get-fragment-entries",
                    fragmentCollectionId=collection["fragmentCollectionId"],
                )
                or []
            ):
                entries[entry["fragmentEntryKey"]] = entry
        return collections, entries

    def deploy(self):
        self.group_id = self.library_group()
        collections, entries = self.existing(self.group_id)
        for fragment in self.fragments:
            entry = entries.get(fragment["key"])
            if entry and int(entry["type"]) != fragment["type"]:
                sys.exit(
                    f"Error: fragment '{fragment['key']}' exists with another type; Liferay cannot change a fragment's type. "
                    "Give the new fragment a new key (folder name). Nothing was changed."
                )
        collection = collections.get(self.set["key"])
        if collection and self.set_changed(collection):
            # Only when it changed: every update takes the set's row lock, which parallel deploys contend for (#440)
            update = dict(
                fragmentCollectionId=collection["fragmentCollectionId"],
                name=self.set["name"],
                description=self.set["description"],
            )

            def reread():
                stored = self.existing(self.group_id)[0].get(self.set["key"])
                return update if stored is None or self.set_changed(stored) else None

            collection = (
                self.call("fragment.fragmentcollection/update-fragment-collection", retry=reread, **update)
                or self.existing(self.group_id)[0][self.set["key"]]
            )
        elif not collection:
            collection = self.call(
                "fragment.fragmentcollection/add-fragment-collection",
                soft=True,
                externalReferenceCode=self.set["key"],
                groupId=self.group_id,
                fragmentCollectionKey=self.set["key"],
                name=self.set["name"],
                description=self.set["description"],
                marketplace="false",
                serviceContext="{}",
            )
            if collection is None:
                # Fragment agents run in parallel and deploy their own fragment: another run may have created the set
                collection = self.existing(self.group_id)[0].get(self.set["key"])
                if collection is None:
                    sys.exit(
                        f"Error: Liferay refused to create fragment set '{self.set['key']}' in {self.target}"
                    )  # builder-only
        self.collection_id = collection["fragmentCollectionId"]
        for fragment in self.fragments:
            self.write_fragment(fragment, entries.get(fragment["key"]))

    def write_fragment(self, fragment, entry):
        """Adds the fragment, or updates it in place; repeats the write once after HTTP 5xx."""
        common = dict(
            name=fragment["name"],
            css=fragment["css"],
            html=fragment["html"],
            js=fragment["js"],
            cacheable=str(fragment["cacheable"]).lower(),
            configuration=fragment["configuration"],
            icon=fragment["icon"],
            previewFileEntryId=0,
            readOnly="false",
            typeOptions=fragment["typeOptions"],
            status=0,
        )
        update = "fragment.fragmententry/update-fragment-entry"

        def updating(stored):
            return dict(fragmentEntryId=stored["fragmentEntryId"], fragmentCollectionId=self.collection_id, **common)

        if entry:
            # status 0 publishes the new version; with propagation on, Liferay updates every page that uses it
            self.call(update, retry=lambda: updating(entry), **updating(entry))
            return
        add = "fragment.fragmententry/add-fragment-entry"
        adding = dict(
            externalReferenceCode=fragment["key"],
            groupId=self.group_id,
            fragmentCollectionId=self.collection_id,
            fragmentEntryKey=fragment["key"],
            type=fragment["type"],
            serviceContext="{}",
            **common,
        )

        def reread():
            # Repeat as an update when the fragment exists by now, otherwise add it again
            stored = self.existing(self.group_id)[1].get(fragment["key"])
            return (update, updating(stored)) if stored else (add, adding)

        self.call(add, retry=reread, **adding)

    def set_changed(self, collection):
        return (collection.get("name") or "") != self.set["name"] or (collection.get("description") or "") != self.set[
            "description"
        ]

    def differences(self):
        """What differs between Liferay and the files, one line per difference (empty: they match). Reads only.

        The deploy run's read-back and --verify both use it. It compares what the files define: the set's name and
        description, and each fragment's set, type, publication, name, HTML, CSS, JS, configuration, icon, cacheable
        and form field types. Ids, dates, versions and keys Liferay fills in itself are not compared."""
        key = self.set["key"]
        collections, entries = self.existing(self.group_id)
        collection = collections.get(key)
        if not collection:
            return [f"fragment set '{key}' does not exist in {self.target}"]  # builder-only
        self.collection_id = collection["fragmentCollectionId"]
        item = f"fragment set '{key}'"
        problems = [
            f"{item}: {field} is {found!r}, expected {expected!r}"  # builder-only
            for field, found, expected in (
                ("name", collection.get("name") or "", self.set["name"]),
                ("description", collection.get("description") or "", self.set["description"]),
            )
            if found != expected
        ]
        for fragment in self.fragments:
            problems += self.fragment_differences(fragment, entries.get(fragment["key"]))
        if not self.in_library:
            return problems
        # The Fragment Management API sees the set in the library (what pages and the page editor use)
        status, data = self.liferay.get(
            f"{FRAGMENT_API}/design-libraries/{quote(self.set['library'])}/fragment-sets?pageSize=500"
        )
        if status == 200 and collection.get("externalReferenceCode") not in [
            s.get("externalReferenceCode") for s in data.get("items", [])
        ]:
            problems.append(  # builder-only
                f"the Fragment Management API does not list fragment set '{key}' in design library '{self.set['library']}'"
            )
        return problems

    def fragment_differences(self, fragment, entry):
        """What differs between one stored fragment entry and its files."""
        item = f"fragment '{fragment['key']}'"
        if not entry:
            return [f"{item} does not exist in {self.target}"]  # builder-only
        fragment["id"] = entry.get("fragmentEntryId")
        problems = []
        if str(entry.get("fragmentCollectionId")) != str(self.collection_id):
            problems.append(  # builder-only
                f"{item} is in another fragment set (id {entry.get('fragmentCollectionId')})"
            )
        if str(entry.get("type")) != str(fragment["type"]):
            problems.append(  # builder-only
                f"{item}: type is {type_name(entry.get('type'))!r}, expected {type_name(fragment['type'])!r}"
            )
        if str(entry.get("status", -1)) != "0":
            problems.append(  # builder-only
                f"{item} is not published (status {entry.get('status')}), expected published"
            )
        if (entry.get("name") or "") != fragment["name"]:
            problems.append(f"{item}: name is {entry.get('name')!r}, expected {fragment['name']!r}")  # builder-only
        for field, file_name in (("html", "index.html"), ("css", "index.css"), ("js", "index.js")):
            difference = text_difference(entry.get(field) or "", fragment[field])
            if difference:
                problems.append(f"{item}: {field} differs from {file_name} {difference}")  # builder-only
        if normalized(entry.get("configuration") or "") != normalized(fragment["configuration"]):
            difference = text_difference(entry.get("configuration") or "", fragment["configuration"])
            problems.append(  # builder-only
                f"{item}: configuration differs from configuration.json {difference or '(in its JSON values)'}"
            )
        # Fields older read-backs did not compare: only when Liferay returns them, so a Liferay that leaves one out
        # does not fail every deploy
        if "icon" in entry and (entry.get("icon") or "") != fragment["icon"]:
            problems.append(f"{item}: icon is {entry.get('icon')!r}, expected {fragment['icon']!r}")  # builder-only
        if "cacheable" in entry and str(entry.get("cacheable")).lower() != str(fragment["cacheable"]).lower():
            problems.append(  # builder-only
                f"{item}: cacheable is {entry.get('cacheable')!r}, expected {fragment['cacheable']!r}"
            )
        if "typeOptions" in entry and field_types(entry.get("typeOptions")) != field_types(fragment["typeOptions"]):
            problems.append(  # builder-only
                f"{item}: fieldTypes is {field_types(entry.get('typeOptions'))!r}, "
                f"expected {field_types(fragment['typeOptions'])!r}"
            )
        return problems

    def verify(self):
        """--verify: the deploy run's library checks and read-back without its writes. Returns the differences."""
        self.group_id = self.library_group()
        return self.differences()


def deploy(liferay, fragment_set, fragments, poll=2.0):
    """Deploys the set and the fragments, holding the set's deploy lock while it writes, and verifies them. Returns
    (deployer, problems)."""
    deployer = Deployer(liferay, fragment_set, fragments)
    keys = ", ".join(f["key"] for f in fragments)
    try:
        # Deploys into one set run one after another: Liferay rejects overlapping writes to the set (#440)
        with locks.file_lock(
            Path(fragment_set["dir"]) / DEPLOY_LOCK,
            f"the deploy of {keys} into fragment set '{fragment_set['key']}'",
            timeout=DEPLOY_LOCK_TIMEOUT,
            stale=DEPLOY_LOCK_STALE,
            noun="deploy lock",
            reason="deploys into one fragment set run one at a time",
            default="another deploy into this set",
            poll=poll,
        ):
            deployer.deploy()
    except locks.LockError as error:
        sys.exit(f"Error: {error}")  # builder-only
    return deployer, deployer.differences()


def create(path, name, library=None, set_name=None):
    """Creates a fragment folder from the template, and the set's collection.json when the set is new. Returns the
    problems (nothing is written when there are any)."""
    folder = Path(path)
    set_dir = folder.parent
    problems = []
    if not KEY.match(folder.name):
        problems.append(
            f"{folder.as_posix()}: [create-fragment.key-format] the folder name is the fragment key: lowercase letters, digits and '-'"
        )
    if folder.exists():
        problems.append(f"{folder.as_posix()} already exists; edit it, or choose another fragment key")
    if not (name or "").strip():
        problems.append("--name is required: the fragment's name in the page editor")
    if set_dir.name == "fragments" or not KEY.match(set_dir.name):
        problems.append(
            f"{folder.as_posix()}: give the path as liferay/fragments/<set>/<fragment>; the set folder name is its key"
        )
    new_set = not (set_dir / "collection.json").is_file()
    if new_set and not (library and ERC.match(library)):
        problems.append(
            f"{set_dir.as_posix()} is a new fragment set: --library names the design library ERC from the site file"
        )
    if problems:
        return problems
    if new_set:
        set_dir.mkdir(parents=True, exist_ok=True)
        title = set_name or set_dir.name.replace("-", " ").title()
        (set_dir / "collection.json").write_text(
            json.dumps({"name": title, "description": "", "designLibrary": library}, indent=2) + "\n", encoding="utf-8"
        )
    shutil.copytree(TEMPLATE, folder)
    for file in folder.iterdir():
        text = file.read_text(encoding="utf-8")
        file.write_text(text.replace(TEMPLATE_KEY, folder.name).replace(TEMPLATE_NAME, name.strip()), encoding="utf-8")
    return []


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("path", help="a fragment set folder (liferay/fragments/<set>) or one fragment folder inside it")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="validate the files offline, without Liferay")
    mode.add_argument("--verify", action="store_true", help="compare Liferay with the files and write nothing")
    parser.add_argument("--new", action="store_true", help="create the fragment folder from the template")
    parser.add_argument("--name", help="with --new: the fragment's name in the page editor")
    parser.add_argument("--library", help="with --new for a new set: the design library ERC (from the site file)")
    parser.add_argument("--set-name", help="with --new for a new set: the set's name (default: from its folder)")
    args = parser.parse_args()
    if args.new:
        problems = create(args.path, args.name, args.library, args.set_name)
        if not problems:
            problems = load(args.path)[2]
            if problems:
                problems.insert(0, "the new fragment does not pass its own check (a template bug)")
        if problems:
            print("Error: " + "\n  - ".join(problems))
            sys.exit(1)
        folder = Path(args.path)
        print(
            f"Fragment '{folder.name}' created in {folder.as_posix()} ({', '.join(sorted(p.name for p in folder.iterdir()))}). "
            "Write it from the spec (add index.js, and jsPath in fragment.json, only for behavior), "
            "then deploy it with this script."
        )
        return
    fragment_set, fragments, problems = load(args.path)
    if problems:
        print(f"Error: {args.path} has {len(problems)} problem(s):")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    keys = ", ".join(f["key"] for f in fragments)
    upload_warnings = identifiers.upload_warnings({f"{f['key']}/index.js": f["js"] for f in fragments if f.get("js")})
    sources = {
        f"{f['key']}/{name}": f[field]
        for f in fragments
        for field, name in (("html", "index.html"), ("js", "index.js"))
        if f.get(field)
    }
    cms_names = cms.workspace_cms_names()
    upload_warnings += cms.site_scope_warnings(sources, cms_names, cms.workspace_site_ercs())
    upload_warnings += cms.rest_name_warnings(sources, cms_names, cms.workspace_space_ercs())
    for warning in upload_warnings:
        print(f"Warning: {warning}")
    if args.check:
        print(f"OK: fragment set '{fragment_set['key']}' is valid ({keys}). Liferay was not contacted.")
        return
    if args.verify:
        deployer = Deployer(Liferay(), fragment_set, fragments)
        problems = deployer.verify()
    else:
        deployer, problems = deploy(Liferay(), fragment_set, fragments)
    for warning in deployer.warnings:
        print(f"Warning: {warning}")
    if problems:
        heading = "differs from the files" if args.verify else "was sent but does not match the files"
        print(f"Error: fragment set '{fragment_set['key']}' {heading} in {len(problems)} point(s):")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    keys = ", ".join(f"{f['key']} (id {f.get('id')})" for f in fragments)
    if args.verify:
        print(
            f"Fragment set '{fragment_set['key']}' (id {deployer.collection_id}) in {deployer.target} and its fragments "
            f"({keys}) match {Path(args.path).as_posix()}. Nothing was changed."
        )
        return
    print(
        f"Fragment set '{fragment_set['key']}' (id {deployer.collection_id}) deployed and verified in {deployer.target}: {keys}. "
        "Pages that use these fragments show the new version; do not redeploy them."
    )


if __name__ == "__main__":
    main()
