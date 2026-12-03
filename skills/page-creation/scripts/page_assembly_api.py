#!/usr/bin/env python3
"""
Deploys one Liferay page (content page or master page) from a layout file.

  python <skill_dir>/scripts/page_assembly_api.py <layout.json>             Deploy and verify the page.
  python <skill_dir>/scripts/page_assembly_api.py <layout.json> --dry-run   Resolve every reference against Liferay,
                                                                            print the request, send nothing.
  python <skill_dir>/scripts/page_assembly_api.py <layout.json> --check     Validate the file offline (no Liferay).

Run it from the workspace root: custom fragments are read from ./liferay/fragments/ and client
extensions from ./liferay/client-extensions/. The layout file format is documented in
references/LAYOUT_FILE_REFERENCE.md. Deploying the same file again replaces the page's layout.
"""
import argparse
import base64
import hashlib
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

# Locate the extension's shared library (lib/lda) from wherever this script lives
sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import page_catalog

API = "/o/headless-admin-site/v1.0"
VIEWPORTS = ["Desktop", "Tablet", "LandscapeMobile", "PortraitMobile"]
STYLE_PROPERTIES = {
    "backgroundColor", "borderColor", "borderRadius", "borderWidth", "fontFamily", "fontSize", "fontWeight",
    "height", "hidden", "marginBottom", "marginLeft", "marginRight", "marginTop", "maxHeight", "maxWidth",
    "minHeight", "minWidth", "opacity", "overflow", "paddingBottom", "paddingLeft", "paddingRight", "paddingTop",
    "shadow", "textAlign", "textColor", "width",
}
# Spacing is always a Style Book spacer step: the Style Book (tokens spacer0 ... spacer10) sets the actual sizes
SPACING_PROPERTIES = {"marginBottom", "marginLeft", "marginRight", "marginTop", "paddingBottom", "paddingLeft", "paddingRight", "paddingTop"}
SPACER_STEPS = [str(n) for n in range(11)]
LAYOUT_CLASS = "com.liferay.portal.kernel.model.Layout"
FILE_ENTRY_CLASS = "com.liferay.portal.kernel.repository.model.FileEntry"
SPACES = "/o/headless-asset-library/v1.0/asset-libraries"
DOCUMENTS = "/o/headless-delivery/v1.0"
EXTERNAL_LINK = re.compile(r"^(https?://|mailto:|tel:|#)")
HTML_TAGS = ["Article", "Aside", "Div", "Footer", "Header", "Nav", "Section"]
LAYOUT_OPTIONS = {
    "contentDisplay": ["Block", "FlexColumn", "FlexRow"],
    "align": ["Baseline", "Center", "End", "None", "Start", "Stretch"],
    "justify": ["Center", "End", "None", "SpaceAround", "SpaceBetween", "Start"],
    "flexWrap": ["NoWrap", "Wrap", "WrapReverse"],
}
CONFIG_TYPES = {
    "select": "Select", "text": "Text", "checkbox": "Checkbox", "colorPicker": "ColorPicker",
    "length": "Length", "colorPalette": "ColorPalette", "url": "URL",
}
ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
LANGUAGE_PATTERN = re.compile(r"^[a-z]{2,3}(-[A-Za-z0-9]+)+$")
OBJECT_CLASS_PREFIX = "com.liferay.object.model.ObjectDefinition#"
SYSTEM_PROVIDER = "com.liferay.object.internal.system.info.collection.provider.SystemObjectEntrySingleFormVariationInfoCollectionProvider"
CLIENT_EXTENSION_WIDGET = "com_liferay_client_extension_web_internal_portlet_ClientExtensionEntryPortlet"
DATA_SET_RENDERER = "com.liferay.frontend.data.set.fragment.web.internal.fragment.renderer.FDSFragmentRenderer"
# The renderer's own configuration (fds/configuration.json in Liferay). For renderer fragments the Page
# Management API reads the field definitions from the request; without them it drops every value.
DATA_SET_CONFIGURATION = json.dumps({"fieldSets": [{"fields": [
    {"label": "data-set-view", "name": "itemSelector", "type": "itemSelector", "typeOptions": {"itemType": "FDSView"}},
    {"name": "apiURLTokenMappings", "type": "text"}], "label": "data-set-options"}]})
MENU_RENDERER = "com.liferay.fragment.renderer.menu.display.internal.MenuDisplayFragmentRenderer"
MENU_SUBLEVELS = ["-1"] + [str(n) for n in range(0, 21) if n != 16]
# The Menu Display renderer's configuration (its dependencies/configuration.json in Liferay).
MENU_CONFIGURATION = json.dumps({"fieldSets": [
    {"fields": [
        {"label": "source", "name": "source", "type": "navigationMenuSelector"},
        {"defaultValue": "horizontal", "label": "display-style", "name": "displayStyle", "type": "select",
         "typeOptions": {"validValues": [{"value": "horizontal"}, {"value": "stacked"}]}},
        {"defaultValue": "-1", "label": "sublevels", "name": "sublevels", "type": "select",
         "typeOptions": {"validValues": [{"value": v} for v in MENU_SUBLEVELS]}}],
     "label": "menu-display-options"},
    {"configurationRole": "style", "fields": [
        {"label": "hovered-item-color", "name": "hoveredItemColor", "type": "colorPicker"},
        {"label": "selected-item-color", "name": "selectedItemColor", "type": "colorPicker"}],
     "label": "menu-display-options"}]})

# --------------------------------------------------------------------------------------------------
# Liferay access
# --------------------------------------------------------------------------------------------------

class Liferay:
    """Thin client for the REST and JSON-WS calls the script needs. Credentials come from lda.env."""

    def __init__(self):
        from lda import env
        self.host = env.get_host().rstrip("/")
        self.headers = env.get_auth_headers()
        self._cache = {}

    def request(self, method, path, body=None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        request = urllib.request.Request(self.host + path, data=data, method=method)
        for key, value in self.headers.items():
            request.add_header(key, value)
        request.add_header("Accept", "application/json")
        if data is not None:
            request.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                status, text = response.status, response.read().decode("utf-8")
        except urllib.error.HTTPError as error:
            status, text = error.code, error.read().decode("utf-8", "replace")
        except urllib.error.URLError as error:
            sys.exit(f"Error: cannot reach Liferay at {self.host}: {error.reason}")
        try:
            return status, json.loads(text) if text else None
        except ValueError:
            return status, text

    def jsonws(self, path, **form):
        data = urllib.parse.urlencode(form).encode("utf-8")
        request = urllib.request.Request(f"{self.host}/api/jsonws{path}", data=data, method="POST")
        for key, value in self.headers.items():
            request.add_header(key, value)
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                return json.loads(response.read().decode("utf-8"))
        except (urllib.error.HTTPError, ValueError) as error:
            sys.exit(f"Error: JSON-WS call {path} failed: {error}")

    def upload(self, method, path, file_name, content, document):
        """Multipart request with the file and its document metadata (headless-delivery documents)."""
        boundary = hashlib.sha1(content).hexdigest()
        crlf = chr(13) + chr(10)
        head = (f'--{boundary}{crlf}Content-Disposition: form-data; name="document"{crlf}Content-Type: application/json{crlf}{crlf}'
                f'{json.dumps(document)}{crlf}--{boundary}{crlf}'
                f'Content-Disposition: form-data; name="file"; filename="{file_name}"{crlf}Content-Type: application/octet-stream{crlf}{crlf}')
        data = head.encode("utf-8") + content + f"{crlf}--{boundary}--{crlf}".encode("utf-8")
        request = urllib.request.Request(self.host + path, data=data, method=method)
        for key, value in self.headers.items():
            request.add_header(key, value)
        request.add_header("Accept", "application/json")
        request.add_header("Content-Type", f"multipart/form-data; boundary={boundary}")
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                return response.status, json.loads(response.read().decode("utf-8") or "null")
        except urllib.error.HTTPError as error:
            return error.code, error.read().decode("utf-8", "replace")[:500]

    def space(self, erc):
        def load():
            status, data = self.request("GET", f"{SPACES}/{urllib.parse.quote(erc)}")
            return data if status == 200 else None
        return self.cached(("space", erc), load)

    def cached(self, key, loader):
        if key not in self._cache:
            self._cache[key] = loader()
        return self._cache[key]

    def site(self, erc):
        def load():
            status, data = self.request("GET", f"{API}/sites/{urllib.parse.quote(erc)}")
            return data if status == 200 else None
        return self.cached(("site", erc), load)

    def company_id(self):
        return self.cached("company", lambda: str(self.jsonws("/user/get-current-user")["companyId"]))

    def fragment_index(self, groups):
        """Maps fragment keys to (external reference code, scope site ERC) for the given [(group id, site ERC)]."""
        def load():
            index = {}
            for group_id, site_erc in groups:
                for collection in self.jsonws("/fragment.fragmentcollection/get-fragment-collections", groupId=group_id) or []:
                    entries = self.jsonws("/fragment.fragmententry/get-fragment-entries",
                                          fragmentCollectionId=collection["fragmentCollectionId"])
                    for entry in entries or []:
                        if str(entry.get("status")) == "0":
                            index.setdefault(entry["fragmentEntryKey"], (entry["externalReferenceCode"], site_erc))
            return index
        return self.cached("fragments", load)

    def style_books(self, group_id):
        def load():
            entries = self.jsonws("/stylebook.stylebookentry/get-style-book-entries",
                                  groupId=group_id, start=-1, end=-1, **{"-orderByComparator": ""})
            return {e["styleBookEntryKey"]: e["externalReferenceCode"] for e in entries or []}
        return self.cached(("stylebooks", group_id), load)

    def object_definition(self, erc):
        def load():
            status, data = self.request("GET", f"/o/object-admin/v1.0/object-definitions/by-external-reference-code/{urllib.parse.quote(erc)}")
            return data if status == 200 else None
        return self.cached(("object", erc), load)

    def exists(self, path):
        return self.cached(("exists", path), lambda: self.request("GET", path)[0] == 200)

# --------------------------------------------------------------------------------------------------
# Workspace lookups (custom fragments and client extensions)
# --------------------------------------------------------------------------------------------------

def workspace_fragments():
    """Maps custom fragment keys (folder names) to their files in ./liferay/fragments/<set>/<key>/."""
    fragments = {}
    root = Path("liferay/fragments")
    for meta_path in root.glob("*/*/fragment.json"):
        folder = meta_path.parent
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except ValueError:
            continue
        def read(key, default):
            path = folder / meta.get(key, default)
            return path.read_text(encoding="utf-8") if path.is_file() else ""
        html = read("htmlPath", "index.html")
        configuration = read("configurationPath", "configuration.json")
        editables, background_images, drop_zones = page_catalog.parse_fragment_html(html)
        fragments[folder.name] = {
            "html": html, "css": read("cssPath", "index.css"), "js": read("jsPath", "index.js"),
            "configuration": configuration, "editables": editables, "dropZones": drop_zones,
            "path": folder.as_posix(),
        }
    return fragments

def workspace_client_extensions():
    """Returns the ids of custom element client extensions defined in ./liferay/client-extensions/."""
    ids = set()
    for yaml_path in Path("liferay/client-extensions").glob("*/client-extension.yaml"):
        current = None
        for line in yaml_path.read_text(encoding="utf-8").splitlines():
            top = re.match(r"^([A-Za-z0-9_.-]+):\s*$", line)
            if top:
                current = top.group(1)
            elif current and re.match(r"^\s+type:\s*customElement\s*$", line):
                ids.add(current)
    return ids

# --------------------------------------------------------------------------------------------------
# Layout file -> Page Management API request
# --------------------------------------------------------------------------------------------------

class Assembler:
    def __init__(self, layout, liferay, base_dir=Path(".")):
        self.layout = layout
        self.liferay = liferay            # None in --check mode
        self.base_dir = base_dir          # image files are relative to the layout file's folder
        self.uploads = {}                 # (document ERC, Space ERC) -> (where, file path), uploaded before the page
        self.shared_documents = {}        # (document ERC, Space ERC) -> where: existing documents guests must see
        self.errors = []
        self.warnings = []
        self.ids = set()
        self.element_count = 0
        self.builtin_fragments = page_catalog.load_fragments()
        self.builtin_widgets = page_catalog.load_widgets()
        self.custom_fragments = workspace_fragments()
        self.client_extensions = workspace_client_extensions()
        self.language = "en-US"
        self.languages = ["en-US"]        # languages every text value must cover
        self.inherits_locales = False
        self.site = None
        self.widget_configs = {}          # widget instance id -> (where, expected widgetConfig)
        self.display_type = None          # object definition a DisplayPageTemplate displays

    def error(self, where, message):
        self.errors.append(f"{where}: {message}")

    # ---- values ----------------------------------------------------------------------------------

    def i18n(self, where, value):
        """A plain string (default language) or {"en-US": ..., "de-DE": ...}."""
        if isinstance(value, str):
            return {language: value for language in self.languages}
        if isinstance(value, dict) and value and all(isinstance(v, str) for v in value.values()):
            bad = [k for k in value if not LANGUAGE_PATTERN.match(k)]
            if bad:
                self.error(where, f"language keys must look like 'en-US', got {bad}")
            missing = [language for language in self.languages if language not in value]
            if missing and self.inherits_locales:
                # The site API reports a stale default language for sites that inherit the instance's
                # languages (seen on 2026.Q4.0), so the real default can be any of the site's languages.
                self.error(where, f"site '{self.layout.get('site')}' inherits its languages from the instance and the API does not "
                                  f"report the real default language, so translations must cover every site language: missing {missing}")
            elif missing:
                self.error(where, f"translations must include the site's default language '{self.language}'")
            return value
        self.error(where, "expected a string or a map of language -> string")
        return {self.language: ""}

    def check_keys(self, where, element, allowed):
        unknown = sorted(set(element) - set(allowed))
        if unknown:
            self.error(where, f"unknown properties {unknown} (allowed: {sorted(allowed)})")

    def per_viewport(self, where, value, wrap):
        """An int/value for Desktop only, or {"Desktop": ..., "Tablet": ...}. Returns [(viewport, value)]."""
        if isinstance(value, dict):
            bad = [k for k in value if k not in VIEWPORTS]
            if bad:
                self.error(where, f"viewports must be {VIEWPORTS}, got {bad}")
            return [wrap(vp, value[vp]) for vp in VIEWPORTS if vp in value]
        return [wrap("Desktop", value)]

    def style(self, where, style):
        if style is None:
            return None
        if not isinstance(style, dict):
            self.error(where, "'style' must be an object")
            return None
        if style and all(k in VIEWPORTS for k in style):
            per_viewport = style
        else:
            per_viewport = {"Desktop": style}
        viewports = []
        for viewport in VIEWPORTS:
            if viewport not in per_viewport:
                continue
            values = per_viewport[viewport]
            bad = sorted(set(values) - STYLE_PROPERTIES)
            if bad:
                self.error(where, f"unknown style properties {bad}")
            for key in sorted(SPACING_PROPERTIES & set(values)):
                if str(values[key]) not in SPACER_STEPS:
                    self.error(where, f"'{key}' must be a Style Book spacer step '0' ... '10', got {values[key]!r}; "
                                      "change the sizes in the Style Book's spacer tokens (spacer0 ... spacer10), not on the page")
            viewports.append({"id": viewport, "fragmentViewportStyle": {k: (v if isinstance(v, bool) else str(v)) for k, v in values.items()}})
        return viewports

    # ---- editables -------------------------------------------------------------------------------

    def mapped(self, where, value, context):
        """{"field": f} inside a collection item or on a display page template, or {"object": ERC, ["space": ERC,] "entry": ERC, "field": f}."""
        field = value.get("field")
        if not isinstance(field, str):
            self.error(where, "a mapped value needs a 'field'")
            return None
        if "object" in value or "entry" in value or "space" in value:
            self.check_keys(where, value, {"object", "space", "entry", "field"})
            reference, definition = self.entry_reference(where, value)
            if reference is None:
                return None
            self.check_field(where, definition, field)
        else:
            self.check_keys(where, value, {"field"})
            reference, definition = self.context_reference(context)
            if reference is None:
                self.error(where, "{'field': ...} only works inside a CollectionDisplay 'item' or on a DisplayPageTemplate; elsewhere, add 'object' and 'entry'")
                return None
            self.check_field(where, definition, field)
        return {"type": "Mapped", "fragmentMappedValue": {"mapping": {"fieldKey": field, "itemReference": reference}}}

    def context_reference(self, context):
        """The current collection item (inside a CollectionDisplay 'item') or the item a display page template shows."""
        if context is not None:
            return {"type": "ContextReference", "contextSource": "CollectionItem"}, context
        if self.display_type is not None:
            return {"type": "ContextReference", "contextSource": "DisplayPageItem"}, self.display_type
        return None, None

    def entry_reference(self, where, value):
        """{"object": ERC, ["space": ERC,] "entry": ERC}: one CMS content item or custom object entry."""
        definition = self.object(where, value.get("object"))
        if definition is None:
            return None, None
        if self.liferay and not definition["className"].startswith(OBJECT_CLASS_PREFIX):
            self.error(where, f"object '{value['object']}' is a system object; single entries of system objects cannot be referenced (use a CollectionDisplay)")
            return None, None
        entry, space = value.get("entry"), value.get("space")
        if not isinstance(entry, str):
            self.error(where, "'entry' must be the entry's external reference code")
            return None, None
        if space is not None and not isinstance(space, str):
            self.error(where, "'space' must be the Space's external reference code")
            return None, None
        if self.liferay and definition.get("scope") == "depot" and space is None:
            self.error(where, f"'{value['object']}' is CMS content stored in a Space; add 'space' with the Space's external reference code")
            return None, None
        if self.liferay and definition.get("scope") != "depot" and space is not None:
            self.error(where, f"'{value['object']}' is not CMS content; remove 'space'")
            return None, None
        reference = {"type": "ItemExternalReference", "className": definition.get("className", "CHECK"), "externalReferenceCode": entry}
        path = f"{definition.get('restContextPath')}/by-external-reference-code/{urllib.parse.quote(entry)}"
        if space is not None:
            path = f"{definition.get('restContextPath')}/scopes/{urllib.parse.quote(space)}/by-external-reference-code/{urllib.parse.quote(entry)}"
            reference["scope"] = {"externalReferenceCode": space, "type": "AssetLibrary"}
        if self.liferay and not self.liferay.exists(path):
            where_text = f" in Space '{space}'" if space else ""
            self.error(where, f"object '{value['object']}' has no entry '{entry}'{where_text}")
        return reference, definition

    def content_link(self, where, content, context):
        """Link to the display page of a CMS item or object entry: {"object", ["space",] "entry"}, or "current"
        for the current collection item (or the item a display page template shows)."""
        if content == "current":
            reference, _ = self.context_reference(context)
            if reference is None:
                self.error(where, "'content': 'current' only works inside a CollectionDisplay 'item' or on a DisplayPageTemplate")
                return None
        elif isinstance(content, dict):
            self.check_keys(where, content, {"object", "space", "entry"})
            reference, _ = self.entry_reference(where, content)
            if reference is None:
                return None
        else:
            self.error(where, "'content' must be {'object': ERC, 'space': ERC, 'entry': ERC} or 'current'")
            return None
        # The item needs a display page template on this site, otherwise the link is empty
        return {"type": "FragmentMappedValue", "mapping": {"fieldKey": "displayPageURL", "itemReference": reference}}

    # ---- references to pages, content and documents (never URLs into this Liferay) ---------------

    def check_external(self, where, url, what):
        """URLs are only for targets outside this Liferay; everything inside it is referenced, so it survives
        renamed pages, moved content and new environments."""
        if not isinstance(url, str) or not url:
            self.error(where, f"{what} must be a non-empty string")
            return False
        internal = not EXTERNAL_LINK.match(url)
        if self.liferay and not internal:
            host = urllib.parse.urlparse(self.liferay.host).netloc
            internal = urllib.parse.urlparse(url).netloc == host
        if internal:
            self.error(where, f"{what} '{url}' points into this Liferay; reference the target instead of a URL "
                              "(links: 'page' or 'content'; images: 'file' or 'document')")
            return False
        return True

    def page_reference(self, where, page):
        """A content page of this layout's site, by ERC."""
        if not isinstance(page, str) or not ID_PATTERN.match(page):
            self.error(where, "'page' must be the external reference code of a content page")
            return None
        site = self.layout.get("site", "")
        if self.liferay and not self.liferay.exists(f"{API}/sites/{urllib.parse.quote(site)}/site-pages/{urllib.parse.quote(page)}"):
            # Verified on 2026.Q4: Liferay keeps the ERC and resolves it when rendering, so pages can link to
            # each other in any order; the link points to '#' until the page exists.
            self.warnings.append(f"{where}: page '{page}' does not exist in site '{site}' yet; the link works once it is deployed")
        return {"type": "ItemExternalReference", "className": LAYOUT_CLASS, "externalReferenceCode": page,
                "scope": {"externalReferenceCode": site, "type": "Site"}}

    def image_value(self, where, value, allow_alt):
        """An ImageValue: a document of a Space ('document' ERC, or a local 'file' the script uploads) or an external URL."""
        if isinstance(value, str):
            value = {"url": value}
        if not isinstance(value, dict) or len({"url", "document", "file"} & set(value)) != 1:
            self.error(where, "an image needs exactly one of 'file' (a local image), 'document' (a document ERC) or 'url' (external only)")
            return None
        self.check_keys(where, value, {"url", "document", "file", "space"} | ({"alt"} if allow_alt else set()))
        if "url" in value:
            if self.check_external(where, value["url"], "image URL"):
                return {"type": "URL", "url": value["url"]}
            return None
        space = value.get("space", self.layout.get("imageSpace"))
        if not isinstance(space, str):
            self.error(where, "an image document needs 'space' (or the page's 'imageSpace'): the ERC of the Space that stores it")
            return None
        if self.liferay and self.liferay.space(space) is None:
            self.error(where, f"Space '{space}' does not exist")
            return None
        if "document" in value:
            erc = value["document"]
            if self.liferay and self.liferay.space(space) is not None and not self.liferay.exists(
                    f"{DOCUMENTS}/asset-libraries/{self.liferay.space(space)['id']}/documents/by-external-reference-code/{urllib.parse.quote(str(erc))}"):
                self.error(where, f"Space '{space}' has no document '{erc}'")
            self.shared_documents[(erc, space)] = where
        else:
            path = (self.base_dir / str(value["file"])).resolve()
            if not path.is_file():
                self.error(where, f"image file '{value['file']}' not found (paths are relative to the layout file: {path})")
                return None
            # One document per image file and Space, shared by every page that uses the file
            relative = Path(str(value["file"])).as_posix()
            erc = "page-image-" + re.sub(r"[^a-z0-9]+", "-", relative.lower()).strip("-")
            self.uploads[(erc, space)] = (where, path)
        return {"type": "Item", "itemExternalReference": {"className": FILE_ENTRY_CLASS, "externalReferenceCode": erc,
                                                         "scope": {"externalReferenceCode": space, "type": "AssetLibrary"}}}

    def text_value(self, where, value, context):
        if isinstance(value, dict) and "field" in value:
            return self.mapped(where, value, context)
        return {"type": "Inline", "fragmentInlineValue": {"value_i18n": self.i18n(where, value)}}

    def editable(self, where, editable_type, value, context):
        if editable_type == "text":
            return {"type": "Text", "fragmentLinkTextValue": {"textFragmentValue": self.text_value(where, value, context)}}
        if editable_type == "rich-text":
            return {"type": "RichText", "htmlFragmentValue": self.text_value(where, value, context)}
        if editable_type == "html":
            return {"type": "HTML", "htmlFragmentValue": self.text_value(where, value, context)}
        if editable_type == "link":
            targets = [k for k in ("page", "content", "href") if k in (value if isinstance(value, dict) else {})]
            if len(targets) != 1:
                self.error(where, "a link editable needs {'text': ..., one of 'page' (page ERC), 'content' (a CMS item or object entry) "
                                  "or 'href' (external URL), 'target': 'Self'|'Blank'}")
                return None
            self.check_keys(where, value, {"text", "page", "content", "href", "target"})
            target = value.get("target", "Self")
            if target not in ("Self", "Blank"):
                self.error(where, "link 'target' must be 'Self' or 'Blank'")
            if "page" in value:
                # Mapped to the page itself: the link follows the page when its friendly URL changes
                reference = self.page_reference(where, value["page"])
                link_value = {"type": "FragmentMappedValue", "mapping": {"itemReference": reference}} if reference else None
            elif "content" in value:
                link_value = self.content_link(where, value["content"], context)
            else:
                hrefs = self.i18n(where, value["href"])
                ok = all(self.check_external(where, href, "link 'href'") for href in hrefs.values())
                link_value = {"type": "FragmentInlineValue", "value_i18n": hrefs} if ok else None
            if link_value is None:
                return None
            link = {"fragmentLink": {"target": target, "value": link_value}}
            text_value = {"textFragmentValue": self.text_value(where, value.get("text", ""), context), "fragmentEditableElementValueFragmentLink": link}
            return {"type": "Link", "fragmentLinkTextValue": text_value}
        if editable_type == "image":
            image_value = self.image_value(where, value, allow_alt=True)
            if image_value is None:
                return None
            image = {"fragmentImageValue": {"type": "Direct", "value_i18n": {lang: image_value for lang in self.languages}}}
            if isinstance(value, dict) and "alt" in value:
                image["description_i18n"] = self.i18n(where, value["alt"])
            return {"type": "Image", "fragmentImage": image}
        self.error(where, f"editables of type '{editable_type}' are not supported")
        return None

    # ---- configuration ---------------------------------------------------------------------------

    def configuration_values(self, where, configuration, values):
        fields = page_catalog.configuration_fields(configuration)
        options = page_catalog.configuration_options(configuration)
        result = {}
        for name, value in values.items():
            if name not in fields:
                self.error(where, f"unknown configuration field '{name}' (available: {sorted(fields)})")
                continue
            api_type = CONFIG_TYPES.get(fields[name])
            if api_type is None:
                self.error(where, f"configuration field '{name}' has type '{fields[name]}', which is not supported")
                continue
            if name in options and str(value) not in [str(v) for v in options[name]]:
                self.error(where, f"'{name}' must be one of {options[name]}, got {value!r}")
            entry = {"type": api_type}
            if api_type == "Checkbox":
                entry["value"] = bool(value)
            elif api_type == "URL":
                if isinstance(value, dict) and set(value) == {"page"}:
                    reference = self.page_reference(f"{where} > {name}", value["page"])
                    if reference:
                        entry["value"] = {"urlType": "SitePage", "sitePageItemExternalReference": {
                            "externalReferenceCode": reference["externalReferenceCode"], "scope": reference["scope"]}}
                elif self.check_external(f"{where} > {name}", value, "URL"):
                    entry["value"] = {"urlType": "Href", "href": str(value)}
            elif api_type == "ColorPalette":
                entry["value"] = value if isinstance(value, dict) else {"cssClass": str(value)}
            elif isinstance(value, dict):
                entry["value_i18n"] = self.i18n(where, value)
            else:
                entry["value"] = str(value)
            result[name] = entry
        return result

    # ---- references ------------------------------------------------------------------------------

    def object(self, where, erc):
        if not isinstance(erc, str):
            self.error(where, "'object' must be the object definition's external reference code")
            return None
        if self.liferay is None:
            return {"className": OBJECT_CLASS_PREFIX + "CHECK", "name": erc, "objectFields": None, "restContextPath": ""}
        definition = self.liferay.object_definition(erc)
        if definition is None:
            self.error(where, f"object definition '{erc}' does not exist")
        return definition

    def check_field(self, where, definition, field):
        fields = definition.get("objectFields")
        if fields is not None and field not in {f["name"] for f in fields}:
            self.error(where, f"object '{definition['name']}' has no field '{field}' (fields: {sorted(f['name'] for f in fields)})")

    def collection_provider(self, where, definition):
        if definition["className"].startswith(OBJECT_CLASS_PREFIX):
            return definition["className"]
        return f"{SYSTEM_PROVIDER}_{self.liferay.company_id()}_{definition['name']}"

    # ---- elements --------------------------------------------------------------------------------

    def elements(self, items, parent_erc, context, where):
        if not isinstance(items, list):
            self.error(where, "expected a list of elements")
            return []
        built = []
        for position, item in enumerate(items):
            element = self.element(item, position, parent_erc, context, where)
            if element:
                built.append(element)
        return built

    def element(self, item, position, parent_erc, context, where):
        if not isinstance(item, dict):
            self.error(where, "each element must be an object")
            return None
        element_id = item.get("id")
        where = f"{where} > {element_id or f'#{position + 1}'}"
        if not isinstance(element_id, str) or not ID_PATTERN.match(element_id):
            self.error(where, "every element needs an 'id' (letters, digits, '-' or '_')")
            return None
        if element_id in self.ids:
            self.error(where, f"duplicate id '{element_id}'")
        self.ids.add(element_id)
        erc = f"{self.layout.get('page')}-{element_id}"

        if "fragment" in item:
            definition, children = self.fragment(item, erc, context, where)
        elif "widget" in item or "clientExtension" in item:
            definition, children = self.widget(item, erc, where), []
        elif "dataSet" in item:
            definition, children = self.data_set(item, where), []
        elif "menu" in item:
            definition, children = self.menu(item, where), []
        else:
            kind = item.get("type")
            builders = {"Container": self.container, "Grid": self.grid, "DropZone": self.drop_zone, "CollectionDisplay": self.collection_display}
            if kind not in builders:
                self.error(where, "an element needs 'fragment', 'widget', 'clientExtension', 'dataSet', 'menu' or a 'type' of Container, Grid, DropZone or CollectionDisplay")
                return None
            definition, children = builders[kind](item, erc, context, where)
        if definition is None:
            return None
        return self.page_element(erc, position, parent_erc, definition, children)

    def page_element(self, erc, position, parent_erc, definition, children):
        self.element_count += 1
        element = {"externalReferenceCode": erc, "position": position, "pageElementDefinition": definition}
        if parent_erc:
            element["parentExternalReferenceCode"] = parent_erc
        if children:
            element["pageElements"] = children
        return element

    def container(self, item, erc, context, where):
        self.check_keys(where, item, {"id", "type", "tag", "width", "layout", "backgroundImage", "style", "cssClasses", "elements"})
        definition = {"type": "Container", "indexed": True}
        tag = str(item.get("tag", "Div")).capitalize()
        if tag not in HTML_TAGS:
            self.error(where, f"'tag' must be one of {HTML_TAGS}")
        definition["htmlProperties"] = {"htmlTag": tag}
        layout = {"widthType": item.get("width", "Fluid")}
        if layout["widthType"] not in ("Fixed", "Fluid"):
            self.error(where, "'width' must be 'Fixed' or 'Fluid'")
        for key, value in (item.get("layout") or {}).items():
            if key not in LAYOUT_OPTIONS:
                self.error(where, f"unknown layout option '{key}' (available: {sorted(LAYOUT_OPTIONS)})")
            elif value not in LAYOUT_OPTIONS[key]:
                self.error(where, f"layout '{key}' must be one of {LAYOUT_OPTIONS[key]}")
            else:
                layout[key] = value
        definition["layout"] = layout
        if "backgroundImage" in item:
            image_value = self.image_value(f"{where} > backgroundImage", item["backgroundImage"], allow_alt=False)
            if image_value:
                definition["backgroundImageValue"] = {"type": "Direct", "imageValue": image_value}
        viewports = self.style(where, item.get("style"))
        if viewports:
            definition["fragmentViewports"] = viewports
        if item.get("cssClasses"):
            definition["cssClasses"] = list(item["cssClasses"])
        return definition, self.elements(item.get("elements", []), erc, context, where)

    def grid(self, item, erc, context, where):
        self.check_keys(where, item, {"id", "type", "modules", "columnsPerRow", "gutters", "cssClasses"})
        modules = item.get("modules")
        if not isinstance(modules, list) or not modules:
            self.error(where, "a Grid needs a non-empty 'modules' list")
            return None, []
        definition = {"type": "Grid", "indexed": True, "numberOfModules": len(modules), "gutters": bool(item.get("gutters", True))}
        if "columnsPerRow" in item:
            definition["gridViewports"] = self.per_viewport(
                where, item["columnsPerRow"], lambda vp, n: {"id": vp, "gridViewportDefinition": {"modulesPerRow": int(n)}})
        if item.get("cssClasses"):
            definition["cssClasses"] = list(item["cssClasses"])
        children = []
        for position, module in enumerate(modules):
            module_where = f"{where} > module {position + 1}"
            if not isinstance(module, dict):
                self.error(module_where, "each module must be an object")
                continue
            self.check_keys(module_where, module, {"id", "size", "elements"})
            module_id = module.get("id", f"{item['id']}-module-{position + 1}")
            if module_id in self.ids:
                self.error(module_where, f"duplicate id '{module_id}'")
            self.ids.add(module_id)
            module_erc = f"{self.layout.get('page')}-{module_id}"
            module_definition = {"type": "Module"}
            if "size" in module:
                module_definition["moduleViewports"] = self.per_viewport(
                    module_where, module["size"], lambda vp, n: {"id": vp, "moduleViewportDefinition": {"size": int(n)}})
            grandchildren = self.elements(module.get("elements", []), module_erc, context, module_where)
            children.append(self.page_element(module_erc, position, erc, module_definition, grandchildren))
        return definition, children

    def drop_zone(self, item, erc, context, where):
        self.check_keys(where, item, {"id", "type"})
        if self.layout.get("type") != "MasterPage":
            self.error(where, "a DropZone is only allowed on a MasterPage (it marks where pages place their content)")
        self.drop_zones += 1
        return {"type": "DropZone", "addNewFragmentEntries": True, "allowedFragmentReferences": []}, []

    def collection_display(self, item, erc, context, where):
        self.check_keys(where, item, {"id", "type", "collection", "listStyle", "columns", "gutters", "maxItems",
                                      "pagination", "itemsPerPage", "emptyMessage", "item"})
        collection = item.get("collection")
        if not isinstance(collection, dict) or set(collection) != {"object"}:
            self.error(where, "'collection' must be {'object': '<object definition ERC>'}")
            return None, []
        definition_object = self.object(where, collection["object"])
        if definition_object is None:
            return None, []
        provider = self.collection_provider(where, definition_object) if self.liferay else "CHECK"
        list_style = item.get("listStyle", "Grid")
        if list_style not in ("Grid", "FlexColumn", "FlexRow"):
            self.error(where, "'listStyle' must be 'Grid', 'FlexColumn' or 'FlexRow'")
        pagination = item.get("pagination", "None")
        if pagination not in ("None", "Numeric", "Simple"):
            self.error(where, "'pagination' must be 'None', 'Numeric' or 'Simple'")
        definition = {
            "type": "CollectionDisplay",
            "collectionSettings": {"collectionReference": {"collectionType": "CollectionProvider", "className": provider}, "collectionConfig": {}},
            "collectionDisplayListStyle": {"collectionDisplayListStyleType": "ListStyle", "listStyleType": list_style,
                                           "listStyleDefinition": {"gutters": bool(item.get("gutters", True))}},
            "numberOfItems": int(item.get("maxItems", 20)),
            "paginationType": pagination,
            "displayAllItems": False,
            "displayAllPages": False,
        }
        if "itemsPerPage" in item:
            definition["numberOfItemsPerPage"] = int(item["itemsPerPage"])
        if "columns" in item:
            definition["collectionDisplayViewports"] = self.per_viewport(
                where, item["columns"], lambda vp, n: {"id": vp, "collectionDisplayViewportDefinition": {"numberOfColumns": int(n)}})
        if "emptyMessage" in item:
            definition["emptyCollectionConfig"] = {"displayMessage": True, "message_i18n": self.i18n(where, item["emptyMessage"])}
        if not item.get("item"):
            self.error(where, "a CollectionDisplay needs an 'item' list: the elements repeated for every entry")
            return None, []
        item_erc = f"{erc}-item"
        item_children = self.elements(item["item"], item_erc, definition_object, f"{where} > item")
        item_element = self.page_element(item_erc, 0, erc, {"type": "CollectionItem", "collectionItemConfig": {}}, item_children)
        return definition, [item_element]

    def fragment(self, item, erc, context, where):
        self.check_keys(where, item, {"id", "fragment", "editables", "config", "dropZones", "style", "cssClasses"})
        key = item["fragment"]
        instance = {}
        if key in self.builtin_fragments:
            source = self.builtin_fragments[key]
            instance["fragmentReference"] = {"fragmentReferenceType": "DefaultFragmentReference", "defaultFragmentKey": key}
            if source.get("configuration"):
                instance["configuration"] = source["configuration"]
        elif key in self.custom_fragments:
            source = self.custom_fragments[key]
            reference = {"fragmentReferenceType": "FragmentItemExternalReference", "externalReferenceCode": "CHECK"}
            if self.liferay:
                groups = [(self.global_site["id"], "L_GLOBAL"), (self.site["id"], self.layout["site"])]
                found = self.liferay.fragment_index(groups).get(key)
                if found is None:
                    self.error(where, f"custom fragment '{key}' exists in {source['path']} but is not deployed to Liferay; deploy the fragments first")
                else:
                    reference = {"fragmentReferenceType": "FragmentItemExternalReference", "externalReferenceCode": found[0],
                                 "scope": {"externalReferenceCode": found[1], "type": "Site"}}
            instance["fragmentReference"] = reference
            # Liferay renders the copy of the fragment code stored on the page. The copy starts as the fragment's
            # current code; later fragment imports update it on every page (propagateChanges, set by the scaffold),
            # so a changed fragment never needs its pages redeployed.
            instance.update(html=source["html"], css=source["css"], js=source["js"], configuration=source["configuration"])
        else:
            self.error(where, f"unknown fragment '{key}': not a built-in fragment (see BUILTIN_CATALOG.md) and not in ./liferay/fragments/")
            return None, []

        editables = []
        for editable_id, value in (item.get("editables") or {}).items():
            editable_type = page_catalog.find_editable(source["editables"], editable_id)
            if editable_type is None:
                self.error(where, f"fragment '{key}' has no editable '{editable_id}' (editables: {sorted(source['editables'])})")
                continue
            built = self.editable(f"{where} > {editable_id}", editable_type, value, context)
            if built:
                editables.append({"id": editable_id, "fragmentEditableElementValue": built})
        if editables:
            instance["fragmentEditableElements"] = editables
        if item.get("config"):
            instance["fragmentConfigurationFieldValues"] = self.configuration_values(where, source.get("configuration"), item["config"])
        viewports = self.style(where, item.get("style"))
        if viewports:
            instance["fragmentViewports"] = viewports
        if item.get("cssClasses"):
            instance["cssClasses"] = list(item["cssClasses"])

        children = []
        zone_ids = source.get("dropZones", [])
        for position, (zone_id, zone_items) in enumerate((item.get("dropZones") or {}).items()):
            if not any(z == zone_id or ("${" in z and page_catalog.editable_pattern(z).match(zone_id)) for z in zone_ids):
                self.error(where, f"fragment '{key}' has no drop zone '{zone_id}' (drop zones: {zone_ids})")
                continue
            zone_erc = f"{erc}-zone-{zone_id}"
            zone_children = self.elements(zone_items, zone_erc, context, f"{where} > drop zone {zone_id}")
            children.append(self.page_element(zone_erc, position, erc, {"type": "FragmentDropZone", "fragmentDropZoneId": str(zone_id)}, zone_children))
        return {"type": "BasicFragment", "fragmentInstance": instance}, children

    def widget(self, item, erc, where):
        self.check_keys(where, item, {"id", "widget", "clientExtension", "config", "style", "cssClasses"})
        if "widget" in item:
            name = item["widget"]
            if name not in self.builtin_widgets:
                self.error(where, f"unknown widget '{name}' (see BUILTIN_CATALOG.md)")
                return None
        else:
            extension = item["clientExtension"]
            if extension not in self.client_extensions:
                self.error(where, f"client extension '{extension}' is not a customElement in ./liferay/client-extensions/")
                return None
            company = self.liferay.company_id() if self.liferay else "CHECK"
            name = f"{CLIENT_EXTENSION_WIDGET}_{company}_LXC_{re.sub(r'[^A-Za-z0-9]', '_', extension)}"
        config = item.get("config") or {}
        if not isinstance(config, dict):
            self.error(where, "'config' must be a map of preference name -> string value")
            return None
        # Portlet preferences are strings; Liferay stores them as sent and the read-back compares them.
        config = {key: str(value).lower() if isinstance(value, bool) else str(value) for key, value in config.items()}
        known_keys = (self.builtin_widgets.get(item.get("widget")) or {}).get("configKeys")
        if config and known_keys:
            unknown = sorted(set(config) - set(known_keys))
            if unknown:
                self.warnings.append(f"{where}: config keys {unknown} are not in the verified list for this widget {sorted(known_keys)}; "
                                     "Liferay stores any key, but a misspelled one has no effect")
        elif config:
            self.warnings.append(f"{where}: no verified config keys are listed for this widget; the configuration is passed through unchecked")
        # Liferay applies widgetConfig only when the widget instance is new: a redeploy that keeps the
        # instance id leaves the widget with empty preferences, and they stay empty on later deploys
        # (verified on 2026.Q4.0, 2026-11-26). A configured widget therefore gets a fresh instance id on
        # every deploy; verify() reads the configuration back to catch a regression.
        salt = f"|{time.time_ns()}" if config else ""
        instance_id = hashlib.sha1(f"{erc}{salt}".encode("utf-8")).hexdigest()[:12]
        if config:
            self.widget_configs[instance_id] = (where, config)
        definition = {"type": "Widget", "widgetInstance": {"widgetName": name, "widgetInstanceId": instance_id, "widgetConfig": config}}
        viewports = self.style(where, item.get("style"))
        if viewports:
            definition["fragmentViewports"] = viewports
        if item.get("cssClasses"):
            definition["cssClasses"] = list(item["cssClasses"])
        return definition

    def data_set(self, item, where):
        """The Data Set fragment, showing the data set with the given ERC (data-set-creation skill)."""
        self.check_keys(where, item, {"id", "dataSet", "style", "cssClasses"})
        erc = item["dataSet"]
        if not isinstance(erc, str) or not erc:
            self.error(where, "'dataSet' must be the data set's external reference code")
            return None
        class_name = "CHECK"
        if self.liferay:
            definition = self.liferay.object_definition("L_DATA_SET")
            if definition is None:
                self.error(where, "Data Sets are not available in this Liferay (object L_DATA_SET is missing)")
                return None
            class_name = definition["className"]
            if not self.liferay.exists(f"/o/data-set-admin/data-sets/by-external-reference-code/{urllib.parse.quote(erc)}"):
                self.error(where, f"data set '{erc}' does not exist; deploy it first (data-set-creation skill)")
        instance = {
            "fragmentReference": {"fragmentReferenceType": "DefaultFragmentReference", "defaultFragmentKey": DATA_SET_RENDERER},
            "configuration": DATA_SET_CONFIGURATION,
            "fragmentConfigurationFieldValues": {"itemSelector": {"type": "Item", "value": {"itemExternalReference": {"className": class_name, "externalReferenceCode": erc}}}},
        }
        viewports = self.style(where, item.get("style"))
        if viewports:
            instance["fragmentViewports"] = viewports
        if item.get("cssClasses"):
            instance["cssClasses"] = list(item["cssClasses"])
        return {"type": "BasicFragment", "fragmentInstance": instance}

    def menu(self, item, where):
        """The Menu Display fragment, showing a site navigation menu by its ERC (administration-agent)."""
        self.check_keys(where, item, {"id", "menu", "displayStyle", "sublevels", "style", "cssClasses"})
        erc = item["menu"]
        if not isinstance(erc, str) or not erc:
            self.error(where, "'menu' must be the navigation menu's external reference code")
            return None
        style = item.get("displayStyle", "horizontal")
        if style not in ("horizontal", "stacked"):
            self.error(where, "'displayStyle' must be 'horizontal' or 'stacked'")
        sublevels = str(item.get("sublevels", -1))
        if sublevels not in MENU_SUBLEVELS:
            self.error(where, f"'sublevels' must be -1 (all) or 0-20, got {item.get('sublevels')!r}")
        if self.liferay and not self.liferay.exists(
                f"{API}/sites/{urllib.parse.quote(self.layout['site'])}/navigation-menus/{urllib.parse.quote(erc)}"):
            # Liferay resolves the menu by ERC when the page renders, so it may be deployed after the page.
            self.warnings.append(f"{where}: navigation menu '{erc}' does not exist yet; the page shows it once it is deployed")
        source = {"navigationMenuType": "SiteMenu", "navigationMenuItemExternalReference": {"externalReferenceCode": erc}}
        instance = {
            "fragmentReference": {"fragmentReferenceType": "DefaultFragmentReference", "defaultFragmentKey": MENU_RENDERER},
            "configuration": MENU_CONFIGURATION,
            "fragmentConfigurationFieldValues": {
                "source": {"type": "NavigationMenu", "value": source},
                "displayStyle": {"type": "Select", "value": style},
                "sublevels": {"type": "Select", "value": sublevels}},
        }
        viewports = self.style(where, item.get("style"))
        if viewports:
            instance["fragmentViewports"] = viewports
        if item.get("cssClasses"):
            instance["cssClasses"] = list(item["cssClasses"])
        return {"type": "BasicFragment", "fragmentInstance": instance}

    # ---- page ------------------------------------------------------------------------------------

    def build(self):
        layout = self.layout
        page_type = layout.get("type", "ContentPage")
        allowed = {"site", "type", "page", "name", "elements", "styleBook", "imageSpace"}
        if page_type == "ContentPage":
            allowed |= {"friendlyUrl", "parentPage", "hiddenFromNavigation", "masterPage"}
        elif page_type == "DisplayPageTemplate":
            allowed |= {"displays", "default", "masterPage"}
            if "displays" not in layout:
                self.error("layout", "a DisplayPageTemplate needs 'displays': the ERC of the object or CMS content structure it displays")
        elif page_type != "MasterPage":
            self.error("layout", "'type' must be 'ContentPage', 'MasterPage' or 'DisplayPageTemplate'")
        self.check_keys("layout", layout, allowed)
        for key in ("site", "page", "name", "elements"):
            if key not in layout:
                self.error("layout", f"'{key}' is required")
        page = layout.get("page", "")
        if page and not ID_PATTERN.match(page):
            self.error("layout", "'page' must contain only letters, digits, '-' and '_'")
        if page_type == "ContentPage" and "friendlyUrl" not in layout:
            self.error("layout", "a ContentPage needs a 'friendlyUrl'")

        settings = {}
        if self.liferay:
            self.site = self.liferay.site(layout.get("site", ""))
            self.global_site = self.liferay.site("L_GLOBAL")
            if self.site is None:
                self.error("layout", f"site '{layout.get('site')}' does not exist")
                return None
            self.language = self.site.get("defaultLanguageId", "en_US").replace("_", "-")
            self.languages = [self.language]
            if self.site.get("inheritLocales"):
                self.inherits_locales = True
                self.languages = list(dict.fromkeys([self.language, *(self.site.get("locales") or [])]))
            if layout.get("masterPage") and not self.liferay.exists(f"{API}/sites/{layout['site']}/master-pages/{layout['masterPage']}"):
                self.error("layout", f"master page '{layout['masterPage']}' does not exist yet; it must be deployed before this page")
            if layout.get("parentPage") and not self.liferay.exists(f"{API}/sites/{layout['site']}/site-pages/{layout['parentPage']}"):
                self.error("layout", f"parent page '{layout['parentPage']}' does not exist yet")
            if layout.get("styleBook"):
                style_books = self.liferay.style_books(self.site["id"])
                if layout["styleBook"] not in style_books:
                    self.error("layout", f"style book '{layout['styleBook']}' is not deployed to site '{layout['site']}' (deployed: {sorted(style_books)})")
                else:
                    settings["styleBookItemExternalReference"] = {"externalReferenceCode": style_books[layout["styleBook"]]}
        if layout.get("masterPage"):
            settings["masterPageItemExternalReference"] = {"externalReferenceCode": layout["masterPage"]}

        if page_type == "DisplayPageTemplate" and "displays" in layout:
            self.display_type = self.object("displays", layout["displays"])
            if "default" in layout and not isinstance(layout["default"], bool):
                self.error("default", "must be true or false")

        self.drop_zones = 0
        elements = self.elements(layout.get("elements", []), None, None, "elements")
        if page_type == "MasterPage" and self.drop_zones != 1:
            self.error("layout", f"a MasterPage needs exactly one DropZone element, found {self.drop_zones}")

        name = self.i18n("name", layout.get("name", ""))
        specifications = specifications_for(page, elements, settings, self.languages)
        plain_name = name[self.language] if self.language in name else next(iter(name.values()), "")
        if page_type == "MasterPage":
            return {"externalReferenceCode": page, "name": plain_name, "pageSpecifications": specifications}
        if page_type == "DisplayPageTemplate":
            if self.display_type is None:
                return None
            return {"externalReferenceCode": page, "name": plain_name,
                    "contentTypeReference": {"className": self.display_type["className"]},
                    "markedAsDefault": bool(layout.get("default", False)),
                    "pageSpecifications": specifications}
        body = {
            "externalReferenceCode": page,
            "type": "ContentPage",
            "name_i18n": name,
            "friendlyUrlPath_i18n": self.i18n("friendlyUrl", layout.get("friendlyUrl", "")),
            "pageSettings": {"type": "ContentPageSettings", "hiddenFromNavigation": bool(layout.get("hiddenFromNavigation", False))},
            "pageSpecifications": specifications,
        }
        for language, url in body["friendlyUrlPath_i18n"].items():
            if not url.startswith("/"):
                self.error("friendlyUrl", f"'{url}' must start with '/'")
        if layout.get("parentPage"):
            body["parentSitePageExternalReferenceCode"] = layout["parentPage"]
        return body

def specifications_for(page, elements, settings, languages):
    """The published and the draft specification. Liferay requires both when updating a page."""
    def specification(erc, draft_of=None):
        spec = {
            "type": "ContentPageSpecification",
            "externalReferenceCode": erc,
            "status": "Approved",
            "pageExperiences": [{"externalReferenceCode": f"{erc}-default", "key": "DEFAULT",
                                 "name_i18n": {language: "Default" for language in languages}, "pageElements": elements}],
        }
        if draft_of:
            spec["draftContentPageSpecificationExternalReferenceCode"] = draft_of
        if settings:
            spec["settings"] = settings
        return spec
    return [specification(page, f"{page}-draft"), specification(f"{page}-draft")]

# --------------------------------------------------------------------------------------------------
# Verification
# --------------------------------------------------------------------------------------------------

def count_elements(elements):
    return sum(1 + count_elements(e.get("pageElements", [])) for e in elements)

def widget_instances(elements):
    """Maps widget instance ids to their widgetConfig, for every widget in the element tree."""
    found = {}
    for element in elements:
        widget = (element.get("pageElementDefinition") or {}).get("widgetInstance")
        if widget:
            found[widget.get("widgetInstanceId")] = widget.get("widgetConfig") or {}
        found.update(widget_instances(element.get("pageElements") or []))
    return found

def verify(liferay, path, layout, expected, widget_configs):
    status, data = liferay.request("GET", f"{path}?nestedFields=pageSpecifications")
    if status != 200:
        return [f"could not read the page back (HTTP {status})"]
    problems = []
    specs = {s.get("externalReferenceCode"): s for s in data.get("pageSpecifications") or []}
    page = layout["page"]
    for erc in (page, f"{page}-draft"):
        spec = specs.get(erc)
        if spec is None:
            problems.append(f"specification '{erc}' is missing")
            continue
        if spec.get("status") != "Approved":
            problems.append(f"specification '{erc}' has status {spec.get('status')}, expected Approved")
        experiences = spec.get("pageExperiences") or []
        found = count_elements(experiences[0].get("pageElements", [])) if experiences else 0
        if found != expected:
            problems.append(f"specification '{erc}' has {found} elements, expected {expected}")
        stored = widget_instances(experiences[0].get("pageElements", [])) if experiences else {}
        for instance_id, (where, config) in widget_configs.items():
            if instance_id not in stored:
                problems.append(f"specification '{erc}': widget {where} (instance {instance_id}) is missing")
            elif {k: str(v) for k, v in stored[instance_id].items()} != config:
                problems.append(f"specification '{erc}': widget {where} lost its configuration "
                                f"(sent {json.dumps(config, sort_keys=True)}, Liferay stored {json.dumps(stored[instance_id], sort_keys=True)})")
        settings = spec.get("settings") or {}
        if layout.get("masterPage") and (settings.get("masterPageItemExternalReference") or {}).get("externalReferenceCode") != layout["masterPage"]:
            problems.append(f"specification '{erc}' does not use master page '{layout['masterPage']}'")
    return problems

def save_image(liferay, space, erc, file_path, where):
    """Saves a local image as a document of the Space under a fixed ERC (unchanged files are kept, changed files
    get a new version) and lets guests see it. Verified on 2026.Q4: guests need VIEW and DOWNLOAD on the document."""
    content = file_path.read_bytes()
    documents = f"{DOCUMENTS}/asset-libraries/{space['id']}/documents/by-external-reference-code/{urllib.parse.quote(erc)}"
    status, stored = liferay.request("GET", f"{documents}?nestedFields=contentValue")
    if status != 200 or base64.b64decode((stored or {}).get("contentValue") or "") != content:
        status, stored = liferay.upload("PUT", documents, file_path.name, content, {"title": file_path.name})
        if status not in (200, 201) or not isinstance(stored, dict):
            sys.exit(f"Error: {where}: cannot save image {file_path} in Space '{space.get('externalReferenceCode')}' (HTTP {status}): {stored}")
        print(f"Image {file_path.name} saved as document '{erc}'.")
    share_document(liferay, stored["id"], erc)


def share_document(liferay, document_id, erc):
    """Pages are public, so their images must be too."""
    permissions_path = f"{DOCUMENTS}/documents/{document_id}/permissions"
    status, data = liferay.request("GET", permissions_path)
    if status != 200:
        sys.exit(f"Error: cannot read the permissions of document '{erc}' (HTTP {status}).")
    permissions = {p["roleName"]: set(p.get("actionIds") or []) for p in data.get("items", [])}
    if not {"VIEW", "DOWNLOAD"} <= permissions.get("Guest", set()):
        permissions.setdefault("Guest", set()).update({"VIEW", "DOWNLOAD"})
        status, data = liferay.request("PUT", permissions_path,
                                       [{"roleName": role, "actionIds": sorted(actions)} for role, actions in permissions.items()])
        if status != 200:
            sys.exit(f"Error: cannot let guests see document '{erc}' (HTTP {status}).")

# --------------------------------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Deploy one Liferay page from a layout file.")
    parser.add_argument("layout", help="Path to the layout file (e.g. liferay/specs/pages/home.layout.json)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Resolve references against Liferay and print the request without sending it")
    mode.add_argument("--check", action="store_true", help="Validate the layout file offline")
    args = parser.parse_args()

    try:
        layout = json.loads(Path(args.layout).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        sys.exit(f"Error: cannot read layout file {args.layout}: {error}")
    if not isinstance(layout, dict):
        sys.exit("Error: the layout file must contain a JSON object")

    liferay = None if args.check else Liferay()
    assembler = Assembler(layout, liferay, Path(args.layout).resolve().parent)
    body = assembler.build()
    for warning in assembler.warnings:
        print(f"Warning: {warning}")
    if assembler.errors or body is None:
        print(f"Layout {args.layout} has {len(assembler.errors)} problem(s):")
        for problem in assembler.errors:
            print(f"  - {problem}")
        sys.exit(1)

    page_type = layout.get("type", "ContentPage")
    kind = {"MasterPage": "Master page", "DisplayPageTemplate": "Display page template"}.get(page_type, "Page")
    if args.check:
        print(f"OK: {args.layout} is a valid {page_type} layout ({assembler.element_count} elements). References to Liferay were not checked.")
        return
    endpoint = {"MasterPage": "master-pages", "DisplayPageTemplate": "display-page-templates"}.get(page_type, "site-pages")
    path = f"{API}/sites/{urllib.parse.quote(layout['site'])}/{endpoint}/{urllib.parse.quote(layout['page'])}"
    if args.dry_run:
        print(json.dumps(body, indent=2, ensure_ascii=False))
        for (erc, space), (_, file_path) in assembler.uploads.items():
            print(f"Dry run: image {file_path} would be saved as document '{erc}' in Space '{space}'.")
        print(f"\nDry run: PUT {path} ({assembler.element_count} elements) was not sent.")
        return

    for (erc, space), (where, file_path) in assembler.uploads.items():
        save_image(liferay, liferay.space(space), erc, file_path, where)
    for (erc, space), where in assembler.shared_documents.items():
        status, stored = liferay.request("GET", f"{DOCUMENTS}/asset-libraries/{liferay.space(space)['id']}/documents/by-external-reference-code/{urllib.parse.quote(erc)}")
        if status != 200:
            sys.exit(f"Error: {where}: cannot read document '{erc}' (HTTP {status}).")
        share_document(liferay, stored["id"], erc)
    status, data = liferay.request("PUT", path, body)
    if status not in (200, 201):
        detail = data.get("title") if isinstance(data, dict) else str(data)[:500]
        sys.exit(f"Error: Liferay rejected the page (HTTP {status}): {detail}")
    problems = verify(liferay, path, layout, assembler.element_count, assembler.widget_configs)
    if problems:
        print(f"Error: {kind} '{layout['page']}' was sent but does not match the layout:")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    print(f"{kind} '{layout['page']}' deployed and published ({assembler.element_count} elements).")
    site_url = f"{liferay.host}/web{assembler.site.get('friendlyUrlPath', '')}"
    if page_type == "ContentPage":
        url = assembler.i18n("friendlyUrl", layout["friendlyUrl"])[assembler.language]
        print(f"URL: {site_url}{url}")
    elif page_type == "DisplayPageTemplate" and assembler.display_type.get("friendlyURLSeparator"):
        # Verified on 2026.Q4 (2026-11-30): CMS items live in their Space's group, so their URL
        # names the Space; object entries (site- or company-scoped) are found by URL title alone.
        separator = assembler.display_type["friendlyURLSeparator"]
        item = "<space friendly URL>/<item URL title>" if assembler.display_type.get("scope") == "depot" else "<entry URL title>"
        print(f"Items open at: {site_url}/{separator}/{item} (visitors need view permission on the item)")

if __name__ == "__main__":
    main()
