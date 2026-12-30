#!/usr/bin/env python3
"""
Deploys one Liferay page (content page or master page) from a layout file.

  python <skill_dir>/scripts/page_assembly_api.py <layout.json>             Deploy and verify the page.
  python <skill_dir>/scripts/page_assembly_api.py <layout.json> --dry-run   Resolve every reference against Liferay,
                                                                            print the request, send nothing.
  python <skill_dir>/scripts/page_assembly_api.py <layout.json> --check     Validate the file offline (no Liferay).
  python <skill_dir>/scripts/page_assembly_api.py <layout.json> --verify    Compare the deployed page with the file,
                                                                            write nothing.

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
from html import unescape
from pathlib import Path

# Locate the extension's shared library (lib/lda) from wherever this script lives
sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import client_extensions, design_libraries, liferay_version, names, page_catalog, personas, roles
from lda import rest as lda_rest
from lda.languages import by_language_id, language_code, language_id

API = "/o/headless-admin-site/v1.0"
VIEWPORTS = ["Desktop", "Tablet", "LandscapeMobile", "PortraitMobile"]


def share_of_row(per_row, position):
    """The width (of 12) of the module at this position when per_row modules share a row equally.

    When 12 is not divisible by per_row, the last modules of each row get one column more (5 per row: 2, 2, 2, 3, 3).
    """
    base, extra = divmod(12, per_row)
    return base + 1 if position % per_row >= per_row - extra else base


STYLE_PROPERTIES = {
    "backgroundColor",
    "borderColor",
    "borderRadius",
    "borderWidth",
    "fontFamily",
    "fontSize",
    "fontWeight",
    "height",
    "hidden",
    "marginBottom",
    "marginLeft",
    "marginRight",
    "marginTop",
    "maxHeight",
    "maxWidth",
    "minHeight",
    "minWidth",
    "opacity",
    "overflow",
    "paddingBottom",
    "paddingLeft",
    "paddingRight",
    "paddingTop",
    "shadow",
    "textAlign",
    "textColor",
    "width",
}
# Spacing is always a Style Book spacer step: the Style Book (tokens spacer0 ... spacer10) sets the actual sizes
SPACING_PROPERTIES = {
    "marginBottom",
    "marginLeft",
    "marginRight",
    "marginTop",
    "paddingBottom",
    "paddingLeft",
    "paddingRight",
    "paddingTop",
}
SPACER_STEPS = [str(n) for n in range(11)]
LAYOUT_CLASS = "com.liferay.portal.kernel.model.Layout"
FILE_ENTRY_CLASS = "com.liferay.portal.kernel.repository.model.FileEntry"
SPACES = "/o/headless-asset-library/v1.0/asset-libraries"
DOCUMENTS = "/o/headless-delivery/v1.0"
EXTERNAL_LINK = re.compile(r"^(https?://|mailto:|tel:|#)")
COLOR_PROPERTIES = {"backgroundColor", "borderColor", "textColor"}
# Color tokens of the Classic theme (a name that is not one renders nothing, e.g. "gray100" instead of "gray100Color")
COLOR_TOKENS = set(
    json.loads((page_catalog.SKILL_DIR / "data" / "style-tokens.json").read_text(encoding="utf-8"))["colors"]
)
HEX_COLOR = re.compile(r"^#([0-9A-Fa-f]{3}|[0-9A-Fa-f]{6}|[0-9A-Fa-f]{8})$")
DECORATION_KEY = "portletSetupPortletDecoratorId"
# Classic theme settings (liferay-look-and-feel.xml) a master page sends in settings.themeSettings
THEME_HEADER = "lfr-theme:regular:show-header"
THEME_FOOTER = "lfr-theme:regular:show-footer"
DECORATIONS = ["barebone", "borderless", "decorate"]
# Utility page types of the Page Management API (2026.Q4.3)
UTILITY_TYPES = (
    "Login",
    "CreateAccount",
    "ForgotPassword",
    "Error",
    "ErrorCode404",
    "ErrorCode500",
    "ErrorCode503",
    "CookiePolicy",
    "TermsOfUse",
)
# Prefix of an object's widget; the code after '#' in the definition's className follows it
OBJECT_WIDGET = "com_liferay_object_web_internal_object_definitions_portlet_ObjectDefinitionsPortlet"
LINK_KEYS = {
    "page",
    "site",
    "content",
    "document",
    "file",
    "space",
    "field",
    "urlField",
    "object",
    "entry",
    "href",
    "target",
}
HTML_TAGS = ["Article", "Aside", "Div", "Footer", "Header", "Nav", "Section"]
LAYOUT_OPTIONS = {
    "contentDisplay": ["Block", "FlexColumn", "FlexRow"],
    "align": ["Baseline", "Center", "End", "None", "Start", "Stretch"],
    "justify": ["Center", "End", "None", "SpaceAround", "SpaceBetween", "Start"],
    "flexWrap": ["NoWrap", "Wrap", "WrapReverse"],
}
CONFIG_TYPES = {
    "select": "Select",
    "text": "Text",
    "checkbox": "Checkbox",
    "colorPicker": "ColorPicker",
    "length": "Length",
    "colorPalette": "ColorPalette",
    "url": "URL",
    "navigationMenuSelector": "NavigationMenu",
}
ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
LANGUAGE_PATTERN = re.compile(r"^[a-z]{2,3}(-[A-Za-z0-9]+)+$")
OBJECT_CLASS_PREFIX = "com.liferay.object.model.ObjectDefinition#"
# A display page template for commerce products: "displays": PRODUCT_DISPLAY. The fields are those of Liferay's
# product mapping form (CPDefinitionInfoItemFormProvider in commerce-product-content-web), each rendered on 2026.Q4.3.
# Left out: shippable, freeShipping and the dimensions, which the form reads from the product while orders and the
# product configuration API use its configuration entry, so they show stale values; userName is the product's creator.
# Product images, options, Add to Cart and specifications are not fields: the product fragments show them
# (page_catalog.PRODUCT_FRAGMENTS).
PRODUCT_DISPLAY = page_catalog.PRODUCT_DISPLAY
# The Product Details widget hard-codes the product name as an h2 (product_detail/render/view.jsp), which repeats the
# template's H1, and its tier price table header fails WCAG AA contrast (4.33:1, Classic theme on 2026.Q4.3).
PRODUCT_DETAILS_WIDGET = "com_liferay_commerce_product_content_web_internal_portlet_CPContentPortlet"
PRODUCT_CLASS = "com.liferay.commerce.product.model.CPDefinition"
PRODUCT_FIELDS = (
    "name",
    "shortDescription",
    "description",
    "finalPrice",
    "sku",
    "availabilityStatus",
    "inventory",
    "productTypeName",
    "categories",
    "displayDate",
    "expirationDate",
)
# A form fragment's fieldKey names the object field with this prefix. Liferay also stores a bare field name without
# an error, but the form then ignores the input on submit (verified on 2026.Q4.2).
OBJECT_FIELD_KEY = "ObjectField_"
FORM_FRAGMENT_KEYS = {"field", "label", "helpText", "required"}
# Form fragments that fill no field: the captcha protects the form against spam (verified on 2026.Q4.2)
FORM_FIELDLESS = {"captcha"}
# The resource that holds a role's permission to add entries of an object (add-entry permission shows a form)
OBJECT_ADD_RESOURCE = "com.liferay.object#{}"
SYSTEM_PROVIDER = "com.liferay.object.internal.system.info.collection.provider.SystemObjectEntrySingleFormVariationInfoCollectionProvider"
SCRIPT_LOCATIONS = {"head", "bottom"}  # BaseDynamicInclude renders a global JS binding only at these
LOAD_TYPES = {"default", "async", "defer"}
# Liferay registers a client extension deployed from a workspace as LXC:<id>; a page binding to the bare id is stored
# but renders nothing ("No CET found" in Liferay's log)
WORKSPACE_CET_PREFIX = "LXC:"
CLIENT_EXTENSION_WIDGET = "com_liferay_client_extension_web_internal_portlet_ClientExtensionEntryPortlet"
DATA_SET_RENDERER = "com.liferay.frontend.data.set.fragment.web.internal.fragment.renderer.FDSFragmentRenderer"
# Before 2026.Q2 (the 2026.Q1 LTS) the Data Set fragment has another key and renders only while the Data Set Manager
# flag is on (lib/lda/requirements.py, RELEASE_FLAGS). The Page Management API stores an unknown key without an error
# and the page shows an empty block, so the key follows the workspace's release (#507).
DATA_SET_RENDERER_BEFORE_Q2 = (
    "com.liferay.frontend.data.set.admin.web.internal.fragment.renderer.FDSAdminFragmentRenderer"
)


def data_set_renderer(release):
    """The Data Set fragment's key on `release` (a liferay_version.Version, or None for the current key)."""
    return DATA_SET_RENDERER_BEFORE_Q2 if release is not None and release.quarterly < (2026, 2) else DATA_SET_RENDERER


# The renderer's own configuration (fds/configuration.json in Liferay). For renderer fragments the Page
# Management API reads the field definitions from the request; without them it drops every value.
DATA_SET_CONFIGURATION = json.dumps(
    {
        "fieldSets": [
            {
                "fields": [
                    {
                        "label": "data-set-view",
                        "name": "itemSelector",
                        "type": "itemSelector",
                        "typeOptions": {"itemType": "FDSView"},
                    },
                    {"name": "apiURLTokenMappings", "type": "text"},
                ],
                "label": "data-set-options",
            }
        ]
    }
)
MENU_RENDERER = "com.liferay.fragment.renderer.menu.display.internal.MenuDisplayFragmentRenderer"
MENU_SUBLEVELS = ["-1"] + [str(n) for n in range(0, 21) if n != 16]
# The Menu Display renderer's configuration (its dependencies/configuration.json in Liferay).
MENU_CONFIGURATION = json.dumps(
    {
        "fieldSets": [
            {
                "fields": [
                    {"label": "source", "name": "source", "type": "navigationMenuSelector"},
                    {
                        "defaultValue": "horizontal",
                        "label": "display-style",
                        "name": "displayStyle",
                        "type": "select",
                        "typeOptions": {"validValues": [{"value": "horizontal"}, {"value": "stacked"}]},
                    },
                    {
                        "defaultValue": "-1",
                        "label": "sublevels",
                        "name": "sublevels",
                        "type": "select",
                        "typeOptions": {"validValues": [{"value": v} for v in MENU_SUBLEVELS]},
                    },
                ],
                "label": "menu-display-options",
            },
            {
                "configurationRole": "style",
                "fields": [
                    {"label": "hovered-item-color", "name": "hoveredItemColor", "type": "colorPicker"},
                    {"label": "selected-item-color", "name": "selectedItemColor", "type": "colorPicker"},
                ],
                "label": "menu-display-options",
            },
        ]
    }
)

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
        head = (
            f'--{boundary}{crlf}Content-Disposition: form-data; name="document"{crlf}Content-Type: application/json{crlf}{crlf}'
            f"{json.dumps(document)}{crlf}--{boundary}{crlf}"
            f'Content-Disposition: form-data; name="file"; filename="{file_name}"{crlf}Content-Type: application/octet-stream{crlf}{crlf}'
        )
        data = head.encode("utf-8") + content + f"{crlf}--{boundary}--{crlf}".encode()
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

    def design_libraries(self, site_erc):
        """The design libraries connected to a site, as [(group id, library ERC)]. On a Liferay without design
        libraries (the 2026.Q1 LTS) the Global site, which holds the fragments there (#506)."""

        def load():
            found = []
            if not design_libraries.available(lambda path: self.request("GET", path)):
                site = design_libraries.global_site(lambda path: self.request("GET", path))
                return [(site["id"], site["erc"])] if site else []
            status, data = self.request("GET", f"{SPACES}?pageSize=500")
            for library in (data or {}).get("items", []) if status == 200 else []:
                if library.get("type") != "DesignLibrary":
                    continue
                erc = library["externalReferenceCode"]
                status, sites = self.request("GET", f"{SPACES}/{urllib.parse.quote(erc)}/connected-sites?pageSize=500")
                if status == 200 and any(c.get("externalReferenceCode") == site_erc for c in sites.get("items", [])):
                    group = self.site(erc)  # the library's group, which holds its fragments
                    if group:
                        found.append((group["id"], erc))
            return found

        return self.cached(("design-libraries", site_erc), load)

    def fragment_index(self, groups):
        """Maps fragment keys to (external reference code, scope ERC) for the given [(group id, scope ERC)]."""

        def load():
            index = {}
            for group_id, site_erc in groups:
                for collection in (
                    self.jsonws("/fragment.fragmentcollection/get-fragment-collections", groupId=group_id) or []
                ):
                    entries = self.jsonws(
                        "/fragment.fragmententry/get-fragment-entries",
                        fragmentCollectionId=collection["fragmentCollectionId"],
                    )
                    for entry in entries or []:
                        if str(entry.get("status")) == "0":
                            index.setdefault(entry["fragmentEntryKey"], (entry["externalReferenceCode"], site_erc))
            return index

        return self.cached("fragments", load)

    def style_books(self, site_erc):
        """Maps style book keys to (ERC, scope ERC) for the design libraries connected to a site. On a Liferay without
        design libraries (the 2026.Q1 LTS) the Style Books are in the site itself (#511): the Global site doesn't work
        for them, and the Style Book REST endpoints are unimplemented there, so they are read over JSON-WS."""

        def load():
            found = {}
            if not design_libraries.available(lambda path: self.request("GET", path)):
                site = self.site(site_erc)
                for book in (
                    self.jsonws(
                        "/stylebook.stylebookentry/get-style-book-entries",
                        groupId=site["id"],
                        start=-1,
                        end=-1,
                        **{"-orderByComparator": ""},  # JSON-WS: a leading '-' sends null
                    )
                    if site
                    else None
                ) or []:
                    found.setdefault(book["styleBookEntryKey"], (book["externalReferenceCode"], site_erc))
                return found
            for _, library in self.design_libraries(site_erc):
                status, data = self.request(
                    "GET", f"{API}/design-libraries/{urllib.parse.quote(library)}/style-books?pageSize=500"
                )
                for book in (data or {}).get("items", []) if status == 200 else []:
                    found.setdefault(book["key"], (book["externalReferenceCode"], library))
            return found

        return self.cached(("stylebooks", site_erc), load)

    def object_definition(self, erc):
        def load():
            status, data = self.request(
                "GET", f"/o/object-admin/v1.0/object-definitions/by-external-reference-code/{urllib.parse.quote(erc)}"
            )
            return data if status == 200 else None

        return self.cached(("object", erc), load)

    def definition_by_class(self, class_name):
        """The object definition (CMS content structure or object) with the given class name, or None."""

        def load():
            found, page = {}, 1
            while True:
                status, data = self.request("GET", f"/o/object-admin/v1.0/object-definitions?pageSize=500&page={page}")
                if status != 200:
                    return found
                for definition in data.get("items") or []:
                    found[definition.get("className")] = definition
                if page >= (data.get("lastPage") or 1):
                    return found
                page += 1

        return self.cached("definitions-by-class", load).get(class_name)

    def exists(self, path):
        return self.cached(("exists", path), lambda: self.request("GET", path)[0] == 200)


# --------------------------------------------------------------------------------------------------
# Workspace lookups (custom fragments and client extensions)
# --------------------------------------------------------------------------------------------------


def product_display_type():
    """What a display page template for commerce products displays, shaped like an object definition."""
    return {
        "className": PRODUCT_CLASS,
        "name": "commerce product",
        "objectFields": [{"name": field} for field in PRODUCT_FIELDS],
        "friendlyURLSeparator": "p",
        "scope": "product",
    }


def menu_source(erc):
    """The value of a navigationMenuSelector configuration field: a site navigation menu by its ERC."""
    return {"navigationMenuType": "SiteMenu", "navigationMenuItemExternalReference": {"externalReferenceCode": erc}}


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

        def read(key, default, folder=folder, meta=meta):
            path = folder / meta.get(key, default)
            return path.read_text(encoding="utf-8") if path.is_file() else ""

        html = read("htmlPath", "index.html")
        configuration = read("configurationPath", "configuration.json")
        editables, background_images, drop_zones = page_catalog.parse_fragment_html(html)
        fragments[folder.name] = {
            "html": html,
            "css": read("cssPath", "index.css"),
            "js": read("jsPath", "index.js"),
            "configuration": configuration,
            "editables": editables,
            "dropZones": drop_zones,
            "path": folder.as_posix(),
        }
        if meta.get("type") == "input":
            # A custom form fragment (deploy_fragments.py checks its fieldTypes)
            fragments[folder.name]["fieldTypes"] = meta.get("fieldTypes") or []
    return fragments


def workspace_client_extensions():
    """Returns {id: entry} of the client extensions defined in ./liferay/client-extensions/."""
    entries = {}
    for yaml_path in Path("liferay/client-extensions").glob("*/client-extension.yaml"):
        text = yaml_path.read_text(encoding="utf-8")
        try:
            parsed = client_extensions.read_descriptor(text)
        except ValueError:
            # a descriptor the minimal reader does not handle: find the entries' types line by line
            parsed, current = {}, None
            for line in text.splitlines():
                top = re.match(r"^([A-Za-z0-9_.-]+):\s*$", line)
                if top:
                    current = top.group(1)
                kind = re.match(r"^\s+type:\s*(\w+)\s*$", line)
                if current and kind:
                    parsed[current] = {"type": kind.group(1)}
        for erc, entry in parsed.items():
            if erc != "assemble" and isinstance(entry, dict) and entry.get("type"):
                entries[erc] = entry
    return entries


# --------------------------------------------------------------------------------------------------
# Layout file -> Page Management API request
# --------------------------------------------------------------------------------------------------


class Assembler:
    def __init__(self, layout, liferay, base_dir=Path(".")):
        self.layout = layout
        self.liferay = liferay  # None in --check mode
        self.base_dir = base_dir  # image files are relative to the layout file's folder
        self.uploads = {}  # (document ERC, Space ERC) -> (where, file path), uploaded before the page
        self.shared_documents = {}  # (document ERC, Space ERC) -> where: existing documents guests must see
        self.errors = []
        self.warnings = []
        self.ids = set()
        self.element_count = 0
        self.builtin_fragments = page_catalog.load_fragments()
        self.builtin_widgets = page_catalog.load_widgets()
        self.custom_fragments = workspace_fragments()
        self.client_extensions = workspace_client_extensions()
        self.language = "en-US"
        self.languages = ["en-US"]  # languages every text value must cover
        self.inherits_locales = False
        self.site = None
        self.widget_configs = {}  # widget instance id -> (where, expected widgetConfig)
        self.empty_messages = {}  # Collection Display element ERC -> (where, expected emptyCollectionConfig)
        self.single_widgets = {}  # name of a widget that is not instanceable -> where it is on this page
        self.global_bindings = {}  # settings.global*ClientExtensions sent with the page
        self.display_type = None  # object definition a DisplayPageTemplate displays
        self.form = None  # while building a FormContainer's elements: its object and the fields mapped so far
        self.forms = []  # (where, object definition, mapped fields) of every FormContainer, for the access report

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
                self.error(
                    where,
                    f"site '{self.layout.get('site')}' inherits its languages from the instance and the API does not "
                    f"report the real default language, so translations must cover every site language: missing {missing}",
                )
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
            for key in sorted(COLOR_PROPERTIES & set(values)):
                color = str(values[key])
                if color not in COLOR_TOKENS and not HEX_COLOR.match(color):
                    close = sorted(t for t in COLOR_TOKENS if t.lower().startswith(color.lower()[:4]))[:6]
                    self.error(
                        where,
                        f"'{key}' must be a Style Book color token or a hex color, got {color!r}"
                        + (f" (tokens starting alike: {close})" if close else "")
                        + "; the color tokens are listed in data/style-tokens.json",
                    )
            for key in sorted(SPACING_PROPERTIES & set(values)):
                if str(values[key]) not in SPACER_STEPS:
                    self.error(
                        where,
                        f"[page-creation.spacer-steps] '{key}' must be a Style Book spacer step '0' ... '10', got {values[key]!r}; "
                        "change the sizes in the Style Book's spacer tokens (spacer0 ... spacer10), not on the page",
                    )
            viewports.append(
                {
                    "id": viewport,
                    "fragmentViewportStyle": {k: (v if isinstance(v, bool) else str(v)) for k, v in values.items()},
                }
            )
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
                self.error(
                    where,
                    "{'field': ...} only works inside a CollectionDisplay 'item' or on a DisplayPageTemplate; elsewhere, add 'object' and 'entry'",
                )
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
            self.error(
                where,
                f"object '{value['object']}' is a system object; single entries of system objects cannot be referenced (use a CollectionDisplay)",
            )
            return None, None
        entry, space = value.get("entry"), value.get("space")
        if not isinstance(entry, str):
            self.error(where, "'entry' must be the entry's external reference code")
            return None, None
        if space is not None and not isinstance(space, str):
            self.error(where, "'space' must be the Space's external reference code")
            return None, None
        if self.liferay and definition.get("scope") == "depot" and space is None:
            self.error(
                where,
                f"'{value['object']}' is CMS content stored in a Space; add 'space' with the Space's external reference code",
            )
            return None, None
        if self.liferay and definition.get("scope") != "depot" and space is not None:
            self.error(where, f"'{value['object']}' is not CMS content; remove 'space'")
            return None, None
        reference = {
            "type": "ItemExternalReference",
            "className": definition.get("className", "CHECK"),
            "externalReferenceCode": entry,
        }
        path = f"{definition.get('restContextPath')}/by-external-reference-code/{urllib.parse.quote(entry)}"
        if space is not None:
            path = f"{definition.get('restContextPath')}/scopes/{urllib.parse.quote(space)}/by-external-reference-code/{urllib.parse.quote(entry)}"
            reference["scope"] = {"externalReferenceCode": space, "type": "AssetLibrary"}
        if self.liferay and not self.liferay.exists(path):
            where_text = f" in Space '{space}'" if space else ""
            self.error(where, f"object '{value['object']}' has no entry '{entry}'{where_text}")
        return reference, definition

    def link(self, where, value, context):
        """A FragmentLink from exactly one target: 'page', 'content', 'document' (download) or 'href' (external)."""
        targets = [k for k in ("page", "content", "document", "file", "field", "urlField", "href") if k in value]
        if len(targets) != 1:
            self.error(  # builder-only
                where,
                "a link needs exactly one target: 'page' (page ERC), 'content' (a CMS item or object entry), "
                "'document'/'file' (a download), 'field' (the file of a file field), 'urlField' (a text field "
                "that holds a URL) or 'href' (external URL)",
            )
            return None
        self.check_keys(where, value, LINK_KEYS)
        if "site" in value and "page" not in value:
            self.error(where, "'site' only goes with 'page': the site of a page in another site")  # builder-only
        target = value.get("target", "Self")
        if target not in ("Self", "Blank"):
            self.error(where, "link 'target' must be 'Self' or 'Blank'")
        if "page" in value:
            # Mapped to the page itself: the link follows the page when its friendly URL changes
            reference = self.page_reference(where, value["page"], value.get("site"))
            link_value = {"type": "FragmentMappedValue", "mapping": {"itemReference": reference}} if reference else None
        elif "content" in value:
            link_value = self.content_link(where, value["content"], context)
        elif "field" in value:
            # The file of an image or file field of a CMS item or object entry. '#downloadURL' is the file's download
            # URL for any file type (2026.Q4.3: PNG and PDF); '#fileURL' is filled only for images
            # (ObjectEntryInfoItemValuesProviderUtil returns null unless the MIME type is image/*), so a link to a PDF
            # mapped to it rendered with an empty href.
            mapped = self.mapped_file(
                where,
                {k: value[k] for k in ("field", "object", "space", "entry") if k in value},
                context,
                "downloadURL",
            )
            link_value = dict(mapped, type="FragmentMappedValue") if mapped else None
        elif "urlField" in value:
            link_value = self.url_field_link(where, value, context)
        elif "document" in value or "file" in value:
            link_value = self.download_link(where, value)
        else:
            hrefs = self.i18n(where, value["href"])
            ok = all(self.check_external(where, href, "link 'href'") for href in hrefs.values())
            link_value = {"type": "FragmentInlineValue", "value_i18n": hrefs} if ok else None
        if link_value is None:
            return None
        return {"target": target, "value": link_value}

    def url_field_link(self, where, value, context):
        """A link to the URL a text field of a CMS item or object entry holds. The page editor maps such a link
        to the bare field name, like a text editable; verified on 2026.Q4.3 for object entries and CMS items
        that the rendered href is the field's value."""
        field = value["urlField"]
        if "object" in value or "entry" in value or "space" in value:
            reference, definition = self.entry_reference(where, value)
        else:
            reference, definition = self.context_reference(context)
            if reference is None:
                self.error(  # builder-only
                    where,
                    "{'urlField': ...} only works inside a CollectionDisplay 'item' or on a DisplayPageTemplate; "
                    "elsewhere, add 'object' and 'entry'",
                )
        if reference is None:
            return None
        fields = definition.get("objectFields")
        if fields is not None:
            match = next((f for f in fields if f["name"] == field), None)
            if match is None:
                self.check_field(where, definition, field)
                return None
            if match.get("businessType") != "Text":
                self.error(
                    where,
                    f"[page-creation.url-field-text] 'urlField' needs a Text field that holds a full URL; "
                    f"'{field}' is a {match.get('businessType')} field",
                )
                return None
        return {"type": "FragmentMappedValue", "mapping": {"fieldKey": field, "itemReference": reference}}

    def download_link(self, where, value):
        """A link that downloads a document of a Space: an existing 'document' ERC or a local 'file' the script uploads."""
        reference = self.document_reference(where, {k: value[k] for k in ("document", "file", "space") if k in value})
        if reference is None:
            return None
        return {
            "type": "FragmentMappedValue",
            "mapping": {"fieldKey": "downloadURL", "itemReference": dict(reference, type="ItemExternalReference")},
        }

    def content_link(self, where, content, context):
        """Link to the display page of a CMS item or object entry: {"object", ["space",] "entry"}, or "current"
        for the current collection item (or the item a display page template shows)."""
        if content == "current":
            reference, _ = self.context_reference(context)
            if reference is None:
                self.error(
                    where,
                    "'content': 'current' only works inside a CollectionDisplay 'item' or on a DisplayPageTemplate",
                )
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
            self.error(
                where,
                f"[page-creation.link-by-reference] {what} '{url}' points into this Liferay; reference the target instead of a URL "
                "(links: 'page', 'content' or 'document'/'file'; images: 'file' or 'document')",
            )
            return False
        return True

    def page_reference(self, where, page, site=None):
        """A content page by ERC: of this layout's site, or of another site when 'site' names it. The reference
        carries the page's site as its scope; verified on 2026.Q4.3 that a link to a page of another site renders
        its URL and follows a change of its friendly URL."""
        if not isinstance(page, str) or not ID_PATTERN.match(page):
            self.error(where, "'page' must be the external reference code of a content page")
            return None
        if site is None:
            site = self.layout.get("site", "")
        elif not isinstance(site, str) or not ID_PATTERN.match(site):
            self.error(where, "'site' must be the external reference code of a site")  # builder-only
            return None
        elif self.liferay and self.liferay.site(site) is None:
            self.error(where, f"site '{site}' does not exist")  # builder-only
            return None
        if self.liferay and not self.liferay.exists(
            f"{API}/sites/{urllib.parse.quote(site)}/site-pages/{urllib.parse.quote(page)}"
        ):
            # Verified on 2026.Q4: Liferay keeps the ERC and resolves it when rendering, so pages can link to
            # each other in any order; the link points to '#' until the page exists.
            self.warnings.append(
                f"{where}: page '{page}' does not exist in site '{site}' yet; the link works once it is deployed"
            )
        return {
            "type": "ItemExternalReference",
            "className": LAYOUT_CLASS,
            "externalReferenceCode": page,
            "scope": {"externalReferenceCode": site, "type": "Site"},
        }

    def page_url(self, where, page):
        """The current friendly URL of a content page of this site (for settings that only take a URL)."""
        if not isinstance(page, str) or not ID_PATTERN.match(page):
            self.error(where, "'page' must be the external reference code of a content page")
            return ""
        if self.liferay is None:
            return "/CHECK"
        site = self.layout.get("site", "")
        status, data = self.liferay.request(
            "GET", f"{API}/sites/{urllib.parse.quote(site)}/site-pages/{urllib.parse.quote(page)}"
        )
        if status != 200:
            self.error(where, f"page '{page}' does not exist in site '{site}'; this setting needs it deployed first")
            return ""
        urls = by_language_id(data.get("friendlyUrlPath_i18n"))
        return urls.get(language_id(self.language)) or next(iter(urls.values()), "")

    def image_value(self, where, value, allow_alt, context=None):
        """An ImageValue: a document of a Space ('document' ERC, or a local 'file' the script uploads) or an external URL."""
        if isinstance(value, str):
            value = {"url": value}
        if isinstance(value, dict) and "field" in value:
            # An image field of a CMS item or object entry
            self.check_keys(where, value, {"field", "object", "space", "entry"} | ({"alt"} if allow_alt else set()))
            mapped = self.mapped_file(where, {k: v for k, v in value.items() if k != "alt"}, context, "fileURL")
            return {"type": "Mapped", "fragmentMappedValue": mapped} if mapped else None
        if not isinstance(value, dict) or len({"url", "document", "file"} & set(value)) != 1:
            self.error(
                where,
                "an image needs exactly one of 'file' (a local image), 'document' (a document ERC), 'field' (an image field) or 'url' (external only)",
            )
            return None
        self.check_keys(where, value, {"url", "document", "file", "space"} | ({"alt"} if allow_alt else set()))
        if "url" in value:
            if self.check_external(where, value["url"], "image URL"):
                return {"type": "URL", "url": value["url"]}
            return None
        reference = self.document_reference(where, {k: value[k] for k in ("document", "file", "space") if k in value})
        return {"type": "Item", "itemExternalReference": reference} if reference else None

    def document_reference(self, where, value):
        """A document of a Space: {"document": ERC} or {"file": path} (uploaded before the page), with an optional
        "space" (default: the page's 'documentSpace'). Guests get access, because pages are public."""
        space = value.get("space", self.layout.get("documentSpace"))
        if not isinstance(space, str):
            self.error(
                where, "a document needs 'space' (or the page's 'documentSpace'): the ERC of the Space that stores it"
            )
            return None
        if self.liferay and self.liferay.space(space) is None:
            self.error(where, f"Space '{space}' does not exist")
            return None
        if "document" in value:
            erc = value["document"]
            if self.liferay and not self.liferay.exists(
                f"{DOCUMENTS}/asset-libraries/{self.liferay.space(space)['id']}/documents/by-external-reference-code/{urllib.parse.quote(str(erc))}"
            ):
                self.error(where, f"Space '{space}' has no document '{erc}'")
            self.shared_documents[(erc, space)] = where
        else:
            path = (self.base_dir / str(value["file"])).resolve()
            if not path.is_file():
                self.error(where, f"file '{value['file']}' not found (paths are relative to the layout file: {path})")
                return None
            # One document per file and Space, shared by every page that uses the file
            relative = Path(str(value["file"])).as_posix()
            erc = "page-file-" + re.sub(r"[^a-z0-9]+", "-", relative.lower()).strip("-")
            self.uploads[(erc, space)] = (where, path)
        return {
            "className": FILE_ENTRY_CLASS,
            "externalReferenceCode": erc,
            "scope": {"externalReferenceCode": space, "type": "AssetLibrary"},
        }

    def text_value(self, where, value, context):
        if isinstance(value, dict) and "field" in value:
            return self.mapped(where, value, context)
        return {"type": "Inline", "fragmentInlineValue": {"value_i18n": self.i18n(where, value)}}

    def editable(self, where, editable_type, value, context):
        if editable_type == "text":
            return {
                "type": "Text",
                "fragmentLinkTextValue": {"textFragmentValue": self.text_value(where, value, context)},
            }
        if editable_type == "rich-text":
            return {"type": "RichText", "htmlFragmentValue": self.text_value(where, value, context)}
        if editable_type == "html":
            return {"type": "HTML", "htmlFragmentValue": self.text_value(where, value, context)}
        if editable_type == "link":
            if not isinstance(value, dict):
                self.error(
                    where,
                    "a link editable needs {'text': ..., a target ('page', 'content', 'document' or 'href'), 'target': 'Self'|'Blank'}",
                )
                return None
            self.check_keys(where, value, {"text"} | LINK_KEYS)
            fragment_link = self.link(where, {k: v for k, v in value.items() if k != "text"}, context)
            if fragment_link is None:
                return None
            text_value = {
                "fragmentEditableElementValueFragmentLink": {"fragmentLink": fragment_link},
            }
            # Without text Liferay keeps the fragment's own link content (an icon and a label); an empty text would
            # empty the link. A text replaces the whole content, icons included (verified on 2026.Q4.3, #311)
            if "text" in value:
                text_value["textFragmentValue"] = self.text_value(where, value["text"], context)
            return {"type": "Link", "fragmentLinkTextValue": text_value}
        if editable_type == "image":
            if isinstance(value, dict) and set(value) == {"alt"}:
                # Verified on 2026.Q4.3: an image editable with only description_i18n is dropped from the page
                # (nothing stored, the default image renders with alt=""), so alt text needs an image of the page
                self.error(
                    where,
                    "[page-creation.alt-needs-image] alt text needs an image: Liferay keeps no alt text for the "
                    "fragment's default image; set 'file', 'document', 'field' or 'url' together with 'alt'",
                )
                return None
            image_value = self.image_value(where, value, allow_alt=True, context=context)
            if image_value is None:
                return None
            if image_value["type"] == "Mapped":
                image = {"fragmentImageValue": image_value}
            else:
                image = {
                    "fragmentImageValue": {
                        "type": "Direct",
                        "value_i18n": {lang: image_value for lang in self.languages},
                    }
                }
            if isinstance(value, dict) and "alt" in value:
                image["description_i18n"] = self.i18n(where, value["alt"])
            return {"type": "Image", "fragmentImage": image}
        if editable_type == "date-time":
            # Verified on 2026.Q4: a date editable shows a mapped date field, formatted with a Java date pattern
            if not isinstance(value, dict) or "field" not in value:
                self.error(
                    where,
                    "a date editable needs a mapped field: {'field': ..., 'format': 'dd.MM.yyyy'} (plus 'object', 'space', 'entry' outside a collection item or display page template)",
                )
                return None
            date_format = value.get("format", "dd.MM.yyyy")
            mapped = self.mapped(where, {k: v for k, v in value.items() if k != "format"}, context)
            if mapped is None:
                return None
            return {
                "type": "Date",
                "date": mapped["fragmentMappedValue"],
                "dateFormat": {"value_i18n": self.i18n(where, date_format)},
            }
        self.error(where, f"[page-creation.no-action-editables] editables of type '{editable_type}' are not supported")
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
                if isinstance(value, dict) and "page" in value and set(value) <= {"page", "site"}:
                    reference = self.page_reference(f"{where} > {name}", value["page"], value.get("site"))
                    if reference:
                        entry["value"] = {
                            "urlType": "SitePage",
                            "sitePageItemExternalReference": {
                                "externalReferenceCode": reference["externalReferenceCode"],
                                "scope": reference["scope"],
                            },
                        }
                elif self.check_external(f"{where} > {name}", value, "URL"):
                    entry["value"] = {"urlType": "Href", "href": str(value)}
            elif api_type == "NavigationMenu":
                menu = value.get("menu") if isinstance(value, dict) and set(value) == {"menu"} else None
                if not isinstance(menu, str) or not ID_PATTERN.match(menu):
                    self.error(where, f'\'{name}\' takes {{"menu": "<navigation menu ERC>"}}, got {value!r}')
                    continue
                self.check_menu(where, menu)
                entry["value"] = menu_source(menu)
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
            return {
                "className": OBJECT_CLASS_PREFIX + "CHECK",
                "name": erc,
                "objectFields": None,
                "restContextPath": "",
            }
        definition = self.liferay.object_definition(erc)
        if definition is None:
            self.error(where, f"object definition '{erc}' does not exist")
        return definition

    def object_widget(self, where, erc):
        """The widget of an object with "Show widget in page builder" (portlet: true). Liferay registers it per
        object definition: its name ends with the code after '#' in the definition's className
        (ObjectDefinition#Y2V5 -> ..._ObjectDefinitionsPortlet_Y2V5), which differs per environment, so it can only
        be resolved from the live definition (verified on 2026.Q4.3; a name with the numeric id renders nothing)."""
        self.warnings.append(
            f"{where}: the object widget is only for specs that ask for it explicitly; lists, tables and forms of "
            "entries use a data set, a Form Container, a Collection Display or a custom element"
        )
        definition = self.object(where, erc)
        if definition is None:
            return None
        if self.liferay is None:
            return f"{OBJECT_WIDGET}_CHECK"
        if not definition["className"].startswith(OBJECT_CLASS_PREFIX):
            self.error(where, f"'{erc}' is a system object; only custom objects have an object widget")  # builder-only
            return None
        if not definition.get("portlet"):
            self.error(
                where,
                f"[page-creation.object-widget-enabled] object '{erc}' has no widget: its definition does not show "
                "the widget in the page builder (portlet: false)",
            )
            return None
        return f"{OBJECT_WIDGET}_{definition['className'].split('#', 1)[1]}"

    def check_field(self, where, definition, field):
        fields = definition.get("objectFields")
        if fields is not None and field not in {f["name"] for f in fields}:
            self.error(
                where,
                f"object '{definition['name']}' has no field '{field}' (fields: {sorted(f['name'] for f in fields)})",
            )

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
        elif "widget" in item or "clientExtension" in item or "objectWidget" in item:
            definition, children = self.widget(item, erc, where), []
        elif "dataSet" in item:
            definition, children = self.data_set(item, where), []
        elif "menu" in item:
            definition, children = self.menu(item, where), []
        else:
            kind = item.get("type")
            builders = {
                "Container": self.container,
                "Grid": self.grid,
                "DropZone": self.drop_zone,
                "CollectionDisplay": self.collection_display,
                "FormContainer": self.form_container,
            }
            if kind not in builders:
                self.error(
                    where,
                    "an element needs 'fragment', 'widget', 'clientExtension', 'dataSet', 'menu' or a 'type' of Container, Grid, DropZone, CollectionDisplay or FormContainer",
                )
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
        self.check_keys(
            where,
            item,
            {"id", "type", "tag", "width", "layout", "backgroundImage", "link", "style", "cssClasses", "elements"},
        )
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
            image_value = self.image_value(
                f"{where} > backgroundImage", item["backgroundImage"], allow_alt=False, context=context
            )
            if image_value and image_value["type"] == "Mapped":
                definition["backgroundImageValue"] = image_value
            elif image_value:
                definition["backgroundImageValue"] = {"type": "Direct", "imageValue": image_value}
        if "link" in item:
            # The whole container becomes a link (Liferay's way to make a card or teaser clickable)
            if not isinstance(item["link"], dict):
                self.error(
                    f"{where} > link",
                    "'link' must be an object with one target ('page', 'content', 'document', 'file' or 'href')",
                )
            else:
                fragment_link = self.link(f"{where} > link", item["link"], context)
                if fragment_link:
                    definition["fragmentLink"] = fragment_link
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
        definition = {
            "type": "Grid",
            "indexed": True,
            "numberOfModules": len(modules),
            "gutters": bool(item.get("gutters", True)),
        }
        if "columnsPerRow" in item:
            definition["gridViewports"] = self.per_viewport(
                where,
                item["columnsPerRow"],
                lambda vp, n: {"id": vp, "gridViewportDefinition": {"modulesPerRow": int(n)}},
            )
        if item.get("cssClasses"):
            definition["cssClasses"] = list(item["cssClasses"])
        # Liferay stores a module without size as full width (Desktop size 12), so the script gives each
        # module without 'size' its share of the row, per viewport that 'columnsPerRow' names.
        per_row = item.get("columnsPerRow", len(modules))
        if not isinstance(per_row, dict):
            per_row = {"Desktop": per_row}
        per_row = {vp: n for vp, n in per_row.items() if vp in VIEWPORTS and isinstance(n, int) and 1 <= n <= 12}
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
            size = module.get("size")
            if size is None:
                size = {vp: share_of_row(n, position) for vp, n in per_row.items()}
            if size:
                module_definition["moduleViewports"] = self.per_viewport(
                    module_where, size, lambda vp, n: {"id": vp, "moduleViewportDefinition": {"size": int(n)}}
                )
            grandchildren = self.elements(module.get("elements", []), module_erc, context, module_where)
            children.append(self.page_element(module_erc, position, erc, module_definition, grandchildren))
        return definition, children

    def drop_zone(self, item, erc, context, where):
        self.check_keys(where, item, {"id", "type"})
        if self.layout.get("type") != "MasterPage":
            self.error(
                where,
                "[page-creation.one-drop-zone] a DropZone is only allowed on a MasterPage (it marks where pages place their content)",
            )
        self.drop_zones += 1
        return {"type": "DropZone", "addNewFragmentEntries": True, "allowedFragmentReferences": []}, []

    def collection_display(self, item, erc, context, where):
        self.check_keys(
            where,
            item,
            {
                "id",
                "type",
                "collection",
                "filter",
                "listStyle",
                "columns",
                "gutters",
                "maxItems",
                "pagination",
                "itemsPerPage",
                "emptyMessage",
                "item",
            },
        )
        collection = item.get("collection")
        if isinstance(collection, dict) and set(collection) == {"object"}:
            definition_object = self.object(where, collection["object"])
            if definition_object is None:
                return None, []
            if definition_object.get("scope") == "depot":
                # Liferay lists a structure over all Spaces connected to the site and ORs one permission filter per
                # Space; the "no restriction" of a Space where the user may view the items is dropped from that OR,
                # so one connected Space without such a grant (the site's design library, always) leaves guests and
                # most personas an empty list. A Collection checks each item and shows them (verified on 2026.Q4.3, #499).
                self.error(
                    where,
                    f"[page-creation.cms-lists-via-collection] '{collection['object']}' is a CMS content structure: "
                    "Liferay shows its items over {'object': ...} only to administrators, guests and most users see "
                    "an empty list. Show a Collection of it instead: {'collection': '<Collection ERC>'} "
                    "(collection-creation skill, with the structure, its Spaces and any filters)",
                )
                return None, []
            provider = self.collection_provider(where, definition_object) if self.liferay else "CHECK"
            reference = {"collectionType": "CollectionProvider", "className": provider}
            config = self.collection_filter(f"{where} > filter", item.get("filter"), definition_object)
        elif isinstance(collection, dict) and "collection" in collection and set(collection) <= {"collection", "space"}:
            if "filter" in item:
                self.error(
                    where,
                    "[page-creation.collection-filters-in-collection] 'filter' only narrows a CollectionDisplay over an object; "
                    "a Collection's own filters choose its items (collection file)",
                )
            reference, definition_object = self.saved_collection(where, collection)
            if reference is None:
                return None, []
            config = {}
        else:
            self.error(  # builder-only
                where,
                "'collection' must be {'object': '<structure or object ERC>'} or "
                "{'collection': '<Collection ERC>'} (plus 'space' for a Collection stored in a Space)",
            )
            return None, []
        list_style = item.get("listStyle", "Grid")
        if list_style not in ("Grid", "FlexColumn", "FlexRow"):
            self.error(where, "'listStyle' must be 'Grid', 'FlexColumn' or 'FlexRow'")
        pagination = item.get("pagination", "None")
        if pagination not in ("None", "Numeric", "Simple"):
            self.error(where, "'pagination' must be 'None', 'Numeric' or 'Simple'")
        definition = {
            "type": "CollectionDisplay",
            "collectionSettings": {
                "collectionReference": reference,
                "collectionConfig": config,
            },
            "collectionDisplayListStyle": {
                "collectionDisplayListStyleType": "ListStyle",
                "listStyleType": list_style,
                "listStyleDefinition": {"gutters": bool(item.get("gutters", True))},
            },
            "numberOfItems": int(item.get("maxItems", 20)),
            "paginationType": pagination,
            "displayAllItems": False,
            "displayAllPages": False,
        }
        if "itemsPerPage" in item:
            definition["numberOfItemsPerPage"] = int(item["itemsPerPage"])
        if "columns" in item:
            definition["collectionDisplayViewports"] = self.per_viewport(
                where,
                item["columns"],
                lambda vp, n: {"id": vp, "collectionDisplayViewportDefinition": {"numberOfColumns": int(n)}},
            )
        if "emptyMessage" in item:
            definition["emptyCollectionConfig"] = {
                "displayMessage": True,
                "message_i18n": empty_message_keys(self.i18n(where, item["emptyMessage"])),
            }
            self.empty_messages[erc] = (where, definition["emptyCollectionConfig"])
        if not item.get("item"):
            self.error(where, "a CollectionDisplay needs an 'item' list: the elements repeated for every entry")
            return None, []
        item_erc = f"{erc}-item"
        item_children = self.elements(item["item"], item_erc, definition_object, f"{where} > item")
        item_element = self.page_element(
            item_erc, 0, erc, {"type": "CollectionItem", "collectionItemConfig": {}}, item_children
        )
        return definition, [item_element]

    def saved_collection(self, where, value):
        """A Collection deployed by the collection-creation skill, in the page's site or in a Space. Returns the
        collection reference and the definition of the items it lists (for {"field": ...} in the item). Liferay stores
        a reference to a Collection that does not exist without an error, and the display stays empty (seen on
        2026.Q4.3), so the Collection must exist."""
        erc, space = value.get("collection"), value.get("space")
        if not isinstance(erc, str) or not erc or (space is not None and not isinstance(space, str)):
            self.error(where, "'collection' and 'space' must be external reference codes")  # builder-only
            return None, None
        reference = {"collectionType": "Collection", "externalReferenceCode": erc}
        if space:
            reference["scope"] = {"type": "AssetLibrary", "externalReferenceCode": space}
        if self.liferay is None:
            return reference, {"className": OBJECT_CLASS_PREFIX + "CHECK", "name": erc, "objectFields": None}
        if space:
            library = self.liferay.space(space)
            if library is None:
                self.error(where, f"the Collection's Space '{space}' does not exist")  # builder-only
                return None, None
            group_id, place = library["siteId"], f"Space '{space}'"
        else:
            group_id, place = self.site["id"], f"site '{self.layout['site']}'"
        stored = self.liferay.jsonws(
            "/assetlist.assetlistentry/fetch-asset-list-entry-by-external-reference-code",
            externalReferenceCode=erc,
            groupId=group_id,
        )
        if not isinstance(stored, dict) or not stored.get("assetListEntryId"):
            self.error(  # builder-only
                where,
                f"Collection '{erc}' does not exist in {place}; deploy it first (collection-creation skill)"
                + ("" if space else ", or add 'space' if it is stored in a Space"),
            )
            return None, None
        definition = self.liferay.definition_by_class(stored.get("assetEntryType"))
        if definition is None:
            self.error(  # builder-only
                where,
                f"Collection '{erc}' lists items of type '{stored.get('assetEntryType')}', which is not a CMS content structure "
                "or object; redeploy it with its collection file",
            )
            return None, None
        return reference, definition

    def collection_filter(self, where, value, definition):
        """The provider's filter (verified against Liferay's source and on 2026.Q4): boolean and picklist fields
        by value, tags by name. Categories, sorting and limiting to one Space are not possible."""
        if not value:
            return {}
        if not isinstance(value, dict):
            self.error(where, "'filter' must be an object with 'fields' and/or 'tags'")  # builder-only
            return {}
        self.check_keys(where, value, {"fields", "categories", "tags"})
        config = {}
        fields = {f["name"]: f for f in (definition.get("objectFields") or [])}
        for name, wanted in (value.get("fields") or {}).items():
            field = fields.get(name)
            if self.liferay and field is None:
                self.error(where, f"object '{definition['name']}' has no field '{name}'")
                continue
            if field is not None and field.get("businessType") not in ("Boolean", "Picklist"):
                self.error(
                    where,
                    f"[page-creation.collection-display-limits] field '{name}' is a {field.get('businessType')} field; only boolean and picklist fields can filter a collection",
                )
                continue
            config[name] = str(wanted).lower() if isinstance(wanted, bool) else str(wanted)
        if "categories" in value:
            # Liferay stores a category filter for vocabularies of the CMS group, where all CMS taxonomy lives (#291),
            # but does not apply it: the Collection Display keeps listing every item (verified on 2026.Q4.3; a
            # Collection's categories rule does filter them).
            self.error(
                where,
                "[page-creation.collection-display-limits] a Collection Display cannot filter by categories: "
                "show a Collection with a 'categories' rule instead (collection-creation)",
            )
        tags = value.get("tags")
        if tags is not None:
            if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
                self.error(where, "'tags' must be a list of tag names")
            else:
                config["assetTagNames"] = tags
        return config

    def attachment_key(self, where, definition, field, suffix):
        """Mapping key of a file property of an attachment field, e.g. ObjectField_40012#fileURL: Liferay names
        these by the field's numeric id (verified on 2026.Q4; the plain field name gives the file entry id)."""
        fields = definition.get("objectFields")
        if fields is None:
            return f"ObjectField_CHECK#{suffix}"
        match = next((f for f in fields if f["name"] == field), None)
        if match is None:
            self.error(
                where,
                f"object '{definition['name']}' has no field '{field}' (fields: {sorted(f['name'] for f in fields)})",
            )
            return None
        if match.get("businessType") != "Attachment":
            self.error(where, f"field '{field}' is a {match.get('businessType')} field, not an image or file field")
            return None
        return f"ObjectField_{match['id']}#{suffix}"

    def mapped_file(self, where, value, context, suffix):
        """A mapping to a file property of an attachment field: 'fileURL' (images only) or 'downloadURL' (any file)."""
        if "object" in value or "entry" in value or "space" in value:
            reference, definition = self.entry_reference(where, value)
        else:
            reference, definition = self.context_reference(context)
            if reference is None:
                self.error(
                    where,
                    "{'field': ...} only works inside a CollectionDisplay 'item' or on a DisplayPageTemplate; elsewhere, add 'object' and 'entry'",
                )
        if reference is None:
            return None
        key = self.attachment_key(where, definition, value.get("field"), suffix)
        return {"mapping": {"fieldKey": key, "itemReference": reference}} if key else None

    def product_template(self):
        return self.layout.get("type") == "DisplayPageTemplate" and self.layout.get("displays") == PRODUCT_DISPLAY

    def fragment(self, item, erc, context, where):
        self.check_keys(
            where,
            item,
            {"id", "fragment", "editables", "config", "dropZones", "style", "cssClasses"} | FORM_FRAGMENT_KEYS,
        )
        key = item["fragment"]
        instance = {}
        if page_catalog.site_shell(key):
            self.error(
                where,
                f"[page-creation.custom-header-footer] '{key}' is one of Liferay's navigation bar or footer fragments: "
                'its links are static (signed-in users still see "Sign In", and there is no sign-out). Build the '
                'site\'s header and footer as custom fragments (create-fragment skill, "The Site Header") and place '
                "those on the master page",
            )
            return None, []
        if key in self.builtin_fragments:
            source = self.builtin_fragments[key]
            if source.get("displays") and not self.product_template():
                self.error(
                    where,
                    f"[page-creation.product-fragments] product fragment '{key}' shows the product of a display page "
                    f'template with "displays": "{PRODUCT_DISPLAY}"; it renders nothing elsewhere',
                )
                return None, []
            if source.get("displays") and item.get("config"):
                self.error(
                    where, f"product fragment '{key}' has no configuration a layout file can set"
                )  # builder-only
                return None, []
            instance["fragmentReference"] = {
                "fragmentReferenceType": "DefaultFragmentReference",
                "defaultFragmentKey": key,
            }
            if source.get("configuration"):
                instance["configuration"] = source["configuration"]
        elif key in self.custom_fragments:
            source = self.custom_fragments[key]
            reference = {"fragmentReferenceType": "FragmentItemExternalReference", "externalReferenceCode": "CHECK"}
            if self.liferay:
                # Custom fragments live in the design libraries connected to the page's site (fragment-agent)
                found = self.liferay.fragment_index(self.liferay.design_libraries(self.layout["site"])).get(key)
                if found is None:
                    self.error(
                        where,
                        f"custom fragment '{key}' exists in {source['path']} but is not in a design library connected "
                        f"to site '{self.layout['site']}' (or the Global site, on a Liferay without design libraries); "
                        "deploy the fragments first (deploy_fragments.py)",  # builder-only
                    )
                else:
                    reference = {
                        "fragmentReferenceType": "FragmentItemExternalReference",
                        "externalReferenceCode": found[0],
                        # A design library is an AssetLibrary scope; the Global site (no design libraries) a Site
                        "scope": {
                            "externalReferenceCode": found[1],
                            "type": "Site" if found[1] == design_libraries.GLOBAL_ERC else "AssetLibrary",
                        },
                    }
            instance["fragmentReference"] = reference
            # Liferay renders the copy of the fragment code stored on the page. The copy starts as the fragment's
            # current code; later fragment deploys update it on every page (propagateChanges, set by the scaffold),
            # so a changed fragment never needs its pages redeployed.
            instance.update(
                html=source["html"], css=source["css"], js=source["js"], configuration=source["configuration"]
            )
        else:
            self.error(
                where,
                f"unknown fragment '{key}': not a built-in fragment (see BUILTIN_CATALOG.md) and not in ./liferay/fragments/",
            )
            return None, []

        editables = []
        for editable_id, value in (item.get("editables") or {}).items():
            editable_type = page_catalog.find_editable(source["editables"], editable_id)
            if editable_type is None:
                self.error(
                    where,
                    f"fragment '{key}' has no editable '{editable_id}' (editables: {sorted(source['editables'])})",
                )
                continue
            built = self.editable(f"{where} > {editable_id}", editable_type, value, context)
            if built:
                editables.append({"id": editable_id, "fragmentEditableElementValue": built})
        if editables:
            instance["fragmentEditableElements"] = editables
        if item.get("config"):
            instance["fragmentConfigurationFieldValues"] = self.configuration_values(
                where, source.get("configuration"), item["config"]
            )
        viewports = self.style(where, item.get("style"))
        if viewports:
            instance["fragmentViewports"] = viewports
        if item.get("cssClasses"):
            instance["cssClasses"] = list(item["cssClasses"])

        field_types = source.get("fieldTypes")
        if field_types is not None:
            return self.form_fragment(item, where, key, field_types, instance), []
        extra = sorted(FORM_FRAGMENT_KEYS & item.keys())
        if extra:
            self.error(where, f"{extra} only apply to form fragments; '{key}' is not one")

        children = []
        zone_ids = source.get("dropZones", [])
        for position, (zone_id, zone_items) in enumerate((item.get("dropZones") or {}).items()):
            if not any(
                z == zone_id or ("${" in z and page_catalog.editable_pattern(z).match(zone_id)) for z in zone_ids
            ):
                self.error(where, f"fragment '{key}' has no drop zone '{zone_id}' (drop zones: {zone_ids})")
                continue
            zone_erc = f"{erc}-zone-{zone_id}"
            zone_children = self.elements(zone_items, zone_erc, context, f"{where} > drop zone {zone_id}")
            children.append(
                self.page_element(
                    zone_erc,
                    position,
                    erc,
                    {"type": "FragmentDropZone", "fragmentDropZoneId": str(zone_id)},
                    zone_children,
                )
            )
        return {"type": "BasicFragment", "fragmentInstance": instance}, children

    def form_fragment(self, item, where, key, field_types, instance):
        """A form fragment inside a FormContainer: an input mapped to one of the form object's fields, the submit
        button, or the captcha."""
        form = self.form
        if form is None:
            self.error(where, f"form fragment '{key}' only works inside a FormContainer element")
            return None
        if page_catalog.FORM_BUTTON in field_types or FORM_FIELDLESS & set(field_types):
            extra = sorted(FORM_FRAGMENT_KEYS & item.keys())
            if extra:
                self.error(where, f"{extra} do not apply to '{key}': it fills no field")
            if page_catalog.FORM_BUTTON in field_types:
                form["buttons"] += 1
                return {"type": "BasicFragment", "fragmentInstance": instance}
            return {"type": "FormFragment", "fragmentInstance": instance}

        definition = {"type": "FormFragment", "fragmentInstance": instance}
        field = item.get("field")
        if not isinstance(field, str) or not field:
            self.error(where, f"form fragment '{key}' needs 'field': the name of the object field it fills")
            return None
        if field in form["fields"]:
            self.error(where, f"field '{field}' already has an input in this form")
        form["fields"].add(field)
        fields = form["definition"].get("objectFields")
        if fields is not None:
            stored = next((f for f in fields if f["name"] == field), None)
            fillable = sorted(
                f["name"]
                for f in fields
                if not f.get("system") and f.get("businessType") in page_catalog.OBJECT_FIELD_TYPES
            )
            business = (stored or {}).get("businessType")
            info_type = page_catalog.OBJECT_FIELD_TYPES.get(business)
            if stored is None:
                self.error(
                    where,
                    f"object '{form['definition']['name']}' has no field '{field}' (fields a form can fill: {fillable})",
                )
            elif stored.get("system") or info_type is None:
                self.error(
                    where,
                    f"field '{field}' ({business}) is set by Liferay, a form cannot fill it (fields a form can fill: {fillable})",
                )
            elif info_type not in field_types:
                fits = sorted(k for k, f in self.builtin_fragments.items() if info_type in f.get("fieldTypes", []))
                self.error(where, f"'{key}' cannot fill the {business} field '{field}'; use one of {fits}")
            elif business == "Attachment":
                source = next(
                    (s.get("value") for s in stored.get("objectFieldSettings") or [] if s.get("name") == "fileSource"),
                    None,
                )
                if source == "documentsAndMedia":
                    self.warnings.append(
                        f"{where}: attachment field '{field}' takes files from Documents and Media, so visitors "
                        "pick an existing file instead of uploading one; for uploads the field's fileSource must be "
                        "'userComputerToDocumentsAndMedia'"
                    )
        definition["fieldKey"] = OBJECT_FIELD_KEY + field
        if "label" in item:
            definition["label_i18n"] = self.i18n(f"{where} > label", item["label"])
        if "helpText" in item:
            definition["helpText_i18n"] = self.i18n(f"{where} > helpText", item["helpText"])
            definition["showHelpText"] = True
        if "required" in item:
            if not isinstance(item["required"], bool):
                self.error(where, "'required' must be true or false")
            # Fields the object marks as required are required in every form; this makes an optional one required
            definition["markAsRequired"] = item["required"] is True
        return definition

    def form_container(self, item, erc, context, where):
        """A form that creates an entry of a custom object: form fragments mapped to its fields and a submit button."""
        self.check_keys(where, item, {"id", "type", "object", "success", "style", "cssClasses", "elements"})
        if self.form is not None:
            self.error(where, "a FormContainer cannot contain another FormContainer")
            return None, []
        definition = self.object(f"{where} > object", item.get("object"))
        if definition is None:
            return None, []
        if not definition["className"].startswith(OBJECT_CLASS_PREFIX):
            self.error(
                where,
                f"[page-creation.form-custom-object-only] '{item['object']}' is not a custom object; forms create entries of custom objects",
            )
            return None, []
        config = {
            "formContainerType": "Simple",
            # Liferay 2026.Q4.2 answers a form without numberOfSteps with HTTP 500 (NullPointerException), also
            # for a simple form, which has no steps (#248)
            "numberOfSteps": 1,
            "formContainerReference": {
                "type": "FormContainerClassSubtypeReference",
                "className": definition["className"],
            },
            "successFormContainerSubmissionResult": self.form_success(f"{where} > success", item.get("success")),
        }
        self.form = {"definition": definition, "fields": set(), "buttons": 0}
        try:
            children = self.elements(item.get("elements", []), erc, context, where)
        finally:
            form, self.form = self.form, None
        if not form["buttons"]:
            self.error(where, "a form needs a submit button: add an element with fragment 'INPUTS-submit-button'")
        if definition.get("objectFields") is not None:
            missing = sorted(
                f["name"]
                for f in definition["objectFields"]
                if f.get("required") and not f.get("system") and f["name"] not in form["fields"]
            )
            if missing:
                self.error(
                    where,
                    f"[page-creation.form-required-inputs] object '{definition['name']}' requires {missing}; without an input for each, every submit fails",
                )
        self.forms.append((where, definition, form["fields"]))
        element = {"type": "FormContainer", "indexed": True, "formContainerConfig": config}
        viewports = self.style(where, item.get("style"))
        if viewports:
            element["fragmentViewports"] = viewports
        if item.get("cssClasses"):
            element["cssClasses"] = list(item["cssClasses"])
        return element, children

    def form_success(self, where, success):
        """What visitors see after a successful submit: a message on the same page (default), another page of the
        site, an external URL, or a message that replaces the form."""
        notification = {"showNotification": True}
        if success is None:
            return {"type": "StayInPage", "successNotificationMessage": notification}
        if not isinstance(success, dict):
            self.error(
                where,
                "'success' must be an object: {'message': ...}, {'page': ...}, {'url': ...} or {'embeddedMessage': ...}",
            )
            return None
        self.check_keys(where, success, {"message", "page", "url", "embeddedMessage"})
        targets = [k for k in ("page", "url", "embeddedMessage") if k in success]
        if len(targets) > 1:
            self.error(where, f"choose one of 'page', 'url' and 'embeddedMessage', not {targets}")
            return None
        if "message" in success:
            notification["message"] = {"value_i18n": self.i18n(f"{where} > message", success["message"])}
            if targets and targets[0] != "page":
                self.error(where, f"'message' only goes with 'page' or alone, not with '{targets[0]}'")
        if "page" in success:
            reference = self.page_reference(f"{where} > page", success["page"])
            if reference is None:
                return None
            # This reference has no 'type': Liferay refuses the property here (2026.Q4.2)
            reference = {k: v for k, v in reference.items() if k != "type"}
            return {"type": "SitePage", "itemExternalReference": reference, "successNotificationMessage": notification}
        if "url" in success:
            if self.check_external(f"{where} > url", success["url"], "'url'"):
                return {"type": "Url", "url": {"value_i18n": self.i18n(f"{where} > url", success["url"])}}
            return None
        if "embeddedMessage" in success:
            message = self.i18n(f"{where} > embeddedMessage", success["embeddedMessage"])
            return {"type": "EmbeddedMessage", "message": {"value_i18n": message}}
        return {"type": "StayInPage", "successNotificationMessage": notification}

    def widget(self, item, erc, where):
        self.check_keys(
            where,
            item,
            {
                "id",
                "widget",
                "clientExtension",
                "objectWidget",
                "config",
                "decoration",
                "properties",
                "style",
                "cssClasses",
            },
        )
        if "objectWidget" in item:
            name = self.object_widget(where, item["objectWidget"])
            if name is None:
                return None
        elif "widget" in item:
            name = item["widget"]
            if name not in self.builtin_widgets:
                self.error(where, f"unknown widget '{name}' (see BUILTIN_CATALOG.md)")
                return None
            if name == PRODUCT_DETAILS_WIDGET and self.product_template():
                self.error(
                    where,
                    "[page-creation.product-fragments] a product display page template shows images, price, options, "
                    "Add to Cart and specifications with the product fragments (BUILTIN_CATALOG.md, Product Fragments), "
                    "not the Product Details widget: its product name heading repeats the page's H1 and its price "
                    "table fails the contrast check",
                )
                return None
        else:
            extension = item["clientExtension"]
            if self.client_extension_type(extension) != "customElement":
                self.error(
                    where, f"client extension '{extension}' is not a customElement in ./liferay/client-extensions/"
                )
                return None
            company = self.liferay.company_id() if self.liferay else "CHECK"
            name = f"{CLIENT_EXTENSION_WIDGET}_{company}_LXC_{re.sub(r'[^A-Za-z0-9]', '_', extension)}"
        config = item.get("config") or {}
        if not isinstance(config, dict):
            self.error(where, "'config' must be a map of preference name -> string value")
            return None
        # Portlet preferences are strings; Liferay stores them as sent and the read-back compares them.
        resolved = {}
        for key, value in config.items():
            if isinstance(value, dict) and set(value) == {"page"}:
                # Widget preferences are strings (e.g. the Search Bar's 'destination'), so a page reference is
                # resolved to the page's current friendly URL; redeploy this page if that URL changes.
                resolved[key] = self.page_url(f"{where} > config > {key}", value["page"])
            elif isinstance(value, str) and key == "destination":
                self.error(f"{where} > config > destination", "use {'page': '<page ERC>'} instead of a URL")
            else:
                resolved[key] = str(value).lower() if isinstance(value, bool) else str(value)
        config = resolved
        known_keys = (self.builtin_widgets.get(item.get("widget")) or {}).get("configKeys")
        if config and known_keys:
            unknown = sorted(set(config) - set(known_keys))
            if unknown:
                self.warnings.append(
                    f"{where}: config keys {unknown} are not in the verified list for this widget {sorted(known_keys)}; "
                    "Liferay stores any key, but a misspelled one has no effect"
                )
        elif config:
            self.warnings.append(
                f"{where}: no verified config keys are listed for this widget; the configuration is passed through unchecked"
            )
        if "properties" in item:
            # A custom element's per-instance properties: the 'properties' preference in Java properties format,
            # merged over the extension's defaults and rendered as attributes of the element
            props = item["properties"]
            if "clientExtension" not in item:
                self.error(where, "'properties' only applies to client extension widgets")
            elif not isinstance(props, dict) or not all(
                isinstance(k, str) and re.fullmatch(r"[A-Za-z0-9_.-]+", k) for k in props
            ):
                self.error(where, "'properties' must be a map of property name -> value")
            else:
                config["properties"] = "\n".join(
                    f"{k}={str(v).lower() if isinstance(v, bool) else v}" for k, v in props.items()
                )
        if "decoration" in item:
            if item["decoration"] not in DECORATIONS:
                self.error(where, f"'decoration' must be one of {DECORATIONS}")
            else:
                config[DECORATION_KEY] = item["decoration"]
        # Liferay applies widgetConfig only when the widget instance is new: a redeploy that keeps the
        # instance id leaves the widget with empty preferences, and they stay empty on later deploys
        # (verified on 2026.Q4.0, 2026-11-26; Liferay bug LPD-117832, LDA #48). A configured widget therefore
        # gets a fresh instance id on every deploy; verify() reads the configuration back to catch a regression.
        salt = f"|{time.time_ns()}" if config else ""
        instance_id = hashlib.sha1(f"{erc}{salt}".encode()).hexdigest()[:12]
        if config:
            self.widget_configs[erc] = (where, config)
        widget_instance = {"widgetName": name, "widgetInstanceId": instance_id, "widgetConfig": config}
        if (self.builtin_widgets.get(item.get("widget")) or {}).get("instanceable") is False:
            # Liferay renders a widget that is not instanceable (Sign In, Language Selector, ...) under its bare
            # name and reads its preferences there; with an instance id the configuration and decoration were
            # stored under the instance and never shown (verified on 2026.Q4.3, #307). Sent without one, they
            # are stored under the bare name, also on a redeploy. One such widget per page.
            del widget_instance["widgetInstanceId"]
            if name in self.single_widgets:
                self.error(  # builder-only
                    where,
                    f"widget '{name}' is already on this page ({self.single_widgets[name]}); Liferay shows it once "
                    "per page",
                )
            self.single_widgets[name] = where
        definition = {"type": "Widget", "widgetInstance": widget_instance}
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
            if not self.liferay.exists(
                f"/o/data-set-admin/data-sets/by-external-reference-code/{urllib.parse.quote(erc)}"
            ):
                self.error(where, f"data set '{erc}' does not exist; deploy it first (data-set-creation skill)")
        instance = {
            "fragmentReference": {
                "fragmentReferenceType": "DefaultFragmentReference",
                "defaultFragmentKey": data_set_renderer(liferay_version.workspace_version()[0]),
            },
            "configuration": DATA_SET_CONFIGURATION,
            "fragmentConfigurationFieldValues": {
                "itemSelector": {
                    "type": "Item",
                    "value": {"itemExternalReference": {"className": class_name, "externalReferenceCode": erc}},
                }
            },
        }
        viewports = self.style(where, item.get("style"))
        if viewports:
            instance["fragmentViewports"] = viewports
        if item.get("cssClasses"):
            instance["cssClasses"] = list(item["cssClasses"])
        return {"type": "BasicFragment", "fragmentInstance": instance}

    def check_menu(self, where, erc):
        """Warns when the site navigation menu does not exist yet: Liferay resolves it by ERC when the page renders,
        so it may be deployed after the page."""
        if self.liferay and not self.liferay.exists(
            f"{API}/sites/{urllib.parse.quote(self.layout['site'])}/navigation-menus/{urllib.parse.quote(erc)}"
        ):
            self.warnings.append(
                f"{where}: navigation menu '{erc}' does not exist yet; the page shows it once it is deployed"
            )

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
        self.check_menu(where, erc)
        source = menu_source(erc)
        instance = {
            "fragmentReference": {
                "fragmentReferenceType": "DefaultFragmentReference",
                "defaultFragmentKey": MENU_RENDERER,
            },
            "configuration": MENU_CONFIGURATION,
            "fragmentConfigurationFieldValues": {
                "source": {"type": "NavigationMenu", "value": source},
                "displayStyle": {"type": "Select", "value": style},
                "sublevels": {"type": "Select", "value": sublevels},
            },
        }
        viewports = self.style(where, item.get("style"))
        if viewports:
            instance["fragmentViewports"] = viewports
        if item.get("cssClasses"):
            instance["cssClasses"] = list(item["cssClasses"])
        return {"type": "BasicFragment", "fragmentInstance": instance}

    def client_extension_type(self, erc):
        entry = self.client_extensions.get(erc) if isinstance(erc, str) else None
        return entry.get("type") if entry else None

    def global_client_extensions(self):
        """
        settings.globalCSSClientExtensions / globalJSClientExtensions for a master page's globalCSS and globalJS. The
        public API cannot bind them to the site itself, so the site's master page carries them for every page using
        it. Liferay replaces the bindings with these lists on every deploy, so a page without them loses its own.
        """
        settings = {}
        css = self.layout.get("globalCSS", [])
        if not isinstance(css, list):
            self.error("globalCSS", "must be a list of global CSS client extension ids")
            css = []
        bindings = []
        for index, erc in enumerate(css):
            where = f"globalCSS[{index}]"
            if not isinstance(erc, str) or self.client_extension_type(erc) != "globalCSS":
                self.error(where, f"'{erc}' is not a globalCSS client extension in ./liferay/client-extensions/")
                continue
            bindings.append({"externalReferenceCode": WORKSPACE_CET_PREFIX + erc})
        if "globalCSS" in self.layout:
            settings["globalCSSClientExtensions"] = bindings

        scripts = self.layout.get("globalJS", [])
        if not isinstance(scripts, list):
            self.error("globalJS", 'must be a list of global JS client extension ids or {"id": ...} maps')
            scripts = []
        bindings = []
        for index, item in enumerate(scripts):
            where = f"globalJS[{index}]"
            if isinstance(item, str):
                item = {"id": item}
            if not isinstance(item, dict):
                self.error(
                    where, 'must be a client extension id or {"id": ..., "scriptLocation": ..., "loadType": ...}'
                )
                continue
            self.check_keys(where, item, {"id", "scriptLocation", "loadType"})
            erc = item.get("id")
            if not isinstance(erc, str) or self.client_extension_type(erc) != "globalJS":
                self.error(where, f"'{erc}' is not a globalJS client extension in ./liferay/client-extensions/")
                continue
            # Liferay renders a script binding only with scriptLocation head or bottom; the descriptor's is the default
            location = item.get("scriptLocation", self.client_extensions[erc].get("scriptLocation", "head"))
            if location not in SCRIPT_LOCATIONS:
                self.error(where, f"scriptLocation '{location}' must be one of {sorted(SCRIPT_LOCATIONS)}")
                continue
            load_type = item.get("loadType", "default")
            if load_type not in LOAD_TYPES:
                self.error(where, f"loadType '{load_type}' must be one of {sorted(LOAD_TYPES)}")
                continue
            bindings.append(
                {
                    "externalReferenceCode": WORKSPACE_CET_PREFIX + erc,
                    "clientExtensionConfig": {"loadType": load_type, "scriptLocation": location},
                }
            )
        if "globalJS" in self.layout:
            settings["globalJSClientExtensions"] = bindings
        return settings

    # ---- page ------------------------------------------------------------------------------------

    def build(self):
        layout = self.layout
        page_type = layout.get("type", "ContentPage")
        allowed = {
            "site",
            "type",
            "page",
            "name",
            "elements",
            "styleBook",
            "documentSpace",
            "permissions",
            "globalCSS",  # master pages only; other pages get the error below
            "globalJS",
            "themeHeader",
            "themeFooter",
        }
        if page_type != "MasterPage":
            for key in ("globalCSS", "globalJS", "themeHeader", "themeFooter"):
                if key in layout:
                    self.error(
                        key,
                        "[page-creation.global-css-js-master-only] belongs on the site's master page: set it once in the MasterPage layout file, and every "
                        "page that uses that master gets it",
                    )
        if page_type in ("ContentPage", "DisplayPageTemplate", "UtilityPage") and not layout.get("masterPage"):
            # Liferay's blank master has no header, footer or the site's global CSS and JS
            self.error(
                "masterPage",
                "[page-creation.master-page-required] is required: name the site's master page (deploy it first); Liferay's blank master has none of the "
                "site's header, footer, global CSS and JS",
            )
        if page_type == "ContentPage":
            allowed |= {"friendlyUrl", "parentPage", "hiddenFromNavigation", "masterPage", "priority", "checkAs"}
            for problem in personas.validate(layout.get("checkAs")):
                self.error(*problem.split(": ", 1))
        elif page_type == "DisplayPageTemplate":
            allowed |= {"displays", "default", "masterPage"}
            if "displays" not in layout:
                self.error(  # builder-only
                    "layout",
                    f"a DisplayPageTemplate needs 'displays': the ERC of the object or CMS content structure it displays, or '{PRODUCT_DISPLAY}' for commerce products",
                )
        elif page_type == "MasterPage":
            allowed |= {"default"}
        elif page_type == "UtilityPage":
            allowed |= {"utilityType", "default", "masterPage", "friendlyUrl"}
            if layout.get("utilityType") not in UTILITY_TYPES:
                self.error(  # builder-only
                    "utilityType", f"a UtilityPage needs 'utilityType', one of {list(UTILITY_TYPES)}"
                )
        else:
            self.error(
                "layout", "'type' must be 'ContentPage', 'MasterPage', 'DisplayPageTemplate' or 'UtilityPage'"
            )  # builder-only
        self.check_keys("layout", layout, allowed)
        for key in ("themeHeader", "themeFooter"):
            if key in layout and not isinstance(layout[key], bool):
                self.error(key, "must be true or false")
        if "default" in layout and not isinstance(layout["default"], bool):
            self.error("default", "must be true or false")
        if "priority" in layout and (
            not isinstance(layout["priority"], int) or isinstance(layout["priority"], bool) or layout["priority"] < 0
        ):
            self.error(
                "priority", "must be a whole number from 0 (first; a top-level page with 0 is the site's home page)"
            )
        self.check_permissions(layout.get("permissions"))
        for key in ("site", "page", "name", "elements"):
            if key not in layout:
                self.error("layout", f"'{key}' is required")
        page = layout.get("page", "")
        if page and not ID_PATTERN.match(page):
            self.error(
                "layout", "[page-creation.page-erc-format] 'page' must contain only letters, digits, '-' and '_'"
            )
        if page_type == "ContentPage" and "friendlyUrl" not in layout:
            self.error("layout", "a ContentPage needs a 'friendlyUrl'")

        settings = {}
        if self.liferay:
            self.site = self.liferay.site(layout.get("site", ""))
            if self.site is None:
                self.error("layout", f"site '{layout.get('site')}' does not exist")
                return None
            self.language = language_code(self.site.get("defaultLanguageId", "en_US"))
            self.languages = [self.language]
            if self.site.get("inheritLocales"):
                self.inherits_locales = True
                self.languages = list(dict.fromkeys([self.language, *(self.site.get("locales") or [])]))
            if layout.get("masterPage") and not self.liferay.exists(
                f"{API}/sites/{layout['site']}/master-pages/{layout['masterPage']}"
            ):
                self.error(
                    "layout",
                    f"master page '{layout['masterPage']}' does not exist yet; it must be deployed before this page",
                )
            if layout.get("parentPage") and not self.liferay.exists(
                f"{API}/sites/{layout['site']}/site-pages/{layout['parentPage']}"
            ):
                self.error("layout", f"parent page '{layout['parentPage']}' does not exist yet")
            if layout.get("styleBook"):
                # Style books live in the design libraries connected to the site (site-design-agent)
                style_books = self.liferay.style_books(layout["site"])
                if layout["styleBook"] not in style_books:
                    self.error(
                        "layout",
                        f"style book '{layout['styleBook']}' is not in a design library connected to site "
                        f"'{layout['site']}' (found: {sorted(style_books)}); deploy the style book first",
                    )
                else:
                    erc, scope = style_books[layout["styleBook"]]
                    # In the page's own site (no design libraries, #511) the reference needs no scope
                    settings["styleBookItemExternalReference"] = (
                        {"externalReferenceCode": erc}
                        if scope == layout["site"]
                        else {
                            "externalReferenceCode": erc,
                            "scope": {"externalReferenceCode": scope, "type": "AssetLibrary"},
                        }
                    )
        if layout.get("masterPage"):
            settings["masterPageItemExternalReference"] = {"externalReferenceCode": layout["masterPage"]}

        if page_type == "MasterPage":
            self.global_bindings = self.global_client_extensions()
            settings.update(self.global_bindings)
            settings["themeSettings"] = theme_settings(layout)

        if page_type == "DisplayPageTemplate" and layout.get("displays") == PRODUCT_DISPLAY:
            self.display_type = product_display_type()
        elif page_type == "DisplayPageTemplate" and "displays" in layout:
            self.display_type = self.object("displays", layout["displays"])

        self.drop_zones = 0
        elements = self.elements(layout.get("elements", []), None, None, "elements")
        if page_type == "MasterPage" and self.drop_zones != 1:
            self.error(
                "layout",
                f"[page-creation.one-drop-zone] a MasterPage needs exactly one DropZone element, found {self.drop_zones}",
            )

        name = self.i18n("name", layout.get("name", ""))
        specifications = specifications_for(page, elements, settings, self.languages)
        plain_name = name[self.language] if self.language in name else next(iter(name.values()), "")
        if page_type == "MasterPage":
            # markedAsDefault: new pages created in the page editor start with this master page
            return {
                "externalReferenceCode": page,
                "name": plain_name,
                "markedAsDefault": bool(layout.get("default", False)),
                "pageSpecifications": specifications,
            }
        if page_type == "UtilityPage":
            # Verified on 2026.Q4.3: a POST with both specifications creates the page with this script's
            # specification ERCs, published, and can mark it default; a PUT updates it.
            body = {
                "externalReferenceCode": page,
                "name": plain_name,
                "type": layout.get("utilityType"),
                "markedAsDefault": bool(layout.get("default", False)),
                "pageSpecifications": specifications,
            }
            if "friendlyUrl" in layout:
                body["friendlyUrlPath_i18n"] = self.i18n("friendlyUrl", layout["friendlyUrl"])
                self.check_friendly_urls(body["friendlyUrlPath_i18n"])
            self.check_page_names({self.language: plain_name})
            return body
        if page_type == "DisplayPageTemplate":
            if self.display_type is None:
                return None
            return {
                "externalReferenceCode": page,
                "name": plain_name,
                "contentTypeReference": {"className": self.display_type["className"]},
                "markedAsDefault": bool(layout.get("default", False)),
                "pageSpecifications": specifications,
            }
        body = {
            "externalReferenceCode": page,
            "type": "ContentPage",
            "name_i18n": name,
            "friendlyUrlPath_i18n": self.i18n("friendlyUrl", layout.get("friendlyUrl", "")),
            # priority: filled in by main() from the page's current position when the layout leaves it out,
            # because a PUT without it moves the page to the end (and the old first page loses the home page)
            "pageSettings": {
                "type": "ContentPageSettings",
                "hiddenFromNavigation": bool(layout.get("hiddenFromNavigation", False)),
            },
            "pageSpecifications": specifications,
        }
        self.check_friendly_urls(body["friendlyUrlPath_i18n"])
        self.check_page_names(name)
        if layout.get("parentPage"):
            body["parentSitePageExternalReferenceCode"] = layout["parentPage"]
        if "priority" in layout:
            body["pageSettings"]["priority"] = layout["priority"]
        return body

    def check_friendly_urls(self, urls):
        """Liferay's friendly URL rules (lda.names); the page API answers a broken one with a bare HTTP 500."""
        for language, url in urls.items():
            if not url.startswith("/"):
                self.error("friendlyUrl", f"[page-creation.friendly-url-slash] '{url}' must start with '/'")
                continue
            problem = names.friendly_url_problem(url)
            if problem:
                self.error(f"friendlyUrl[{language}]", f"[page-creation.friendly-url-rules] '{url}' {problem}")

    def check_page_names(self, page_names):
        """Liferay's page name rules (lda.names)."""
        for language, text in page_names.items():
            problem = names.page_name_problem(text) if text else None  # a missing name is refused above
            if problem:
                self.error(f"name[{language}]", f"[page-creation.page-name-rules] '{text[:80]}' {problem}")

    def check_permissions(self, permissions):
        """{"<role name>": ["VIEW", ...]}: each listed role gets exactly these actions; other roles keep theirs."""
        if permissions is None:
            return
        if not isinstance(permissions, dict) or not permissions:
            self.error(
                "permissions",
                'must be a map of role name -> list of action ids, e.g. {"Guest": [], "Site Member": ["VIEW"]}',
            )
            return
        for role, actions in permissions.items():
            if not isinstance(actions, list) or not all(
                isinstance(a, str) and re.fullmatch(r"[A-Z_]+", a) for a in actions
            ):
                self.error(
                    "permissions",
                    f'\'{role}\': actions must be a list of action ids such as "VIEW" or "UPDATE" ([] removes all)',
                )


def theme_settings(layout):
    """The Classic theme settings of a master page. The master page's header and footer fragments replace
    Classic's own header (site name, sign-in, navigation) and footer, so both are off unless the layout file sets
    themeHeader or themeFooter to true. Pages using the master page inherit them (verified on 2026.Q4.2)."""
    return {
        THEME_HEADER: str(bool(layout.get("themeHeader", False))).lower(),
        THEME_FOOTER: str(bool(layout.get("themeFooter", False))).lower(),
    }


def specifications_for(page, elements, settings, languages):
    """The published and the draft specification. Liferay requires both when updating a page."""

    def specification(erc, draft_of=None):
        spec = {
            "type": "ContentPageSpecification",
            "externalReferenceCode": erc,
            "status": "Approved",
            "pageExperiences": [
                {
                    "externalReferenceCode": f"{erc}-default",
                    "key": "DEFAULT",
                    "name_i18n": {language: "Default" for language in languages},
                    "pageElements": elements,
                }
            ],
        }
        if draft_of:
            spec["draftContentPageSpecificationExternalReferenceCode"] = draft_of
        if settings:
            spec["settings"] = settings
        return spec

    return [specification(page, f"{page}-draft"), specification(f"{page}-draft")]


def send_utility_page(liferay, path, layout, body):
    """Creates or updates a utility page (PUT by ERC) and marks it default when the layout says so. Returns
    (status, response, ERC of its published specification when it is not the page's). Verified on 2026.Q4.3:
    a PUT creates the page with this script's specification ERCs and marks it default. A page created elsewhere
    (the page editor, a POST without specifications) has generated specification ERCs, and a PUT with others is
    refused ('The published page specification's external reference code does not match'), so it reuses them."""
    spec_erc = generated_specification(liferay, path, layout)
    if spec_erc:
        body = dict(body, pageSpecifications=rename_specifications(body["pageSpecifications"], spec_erc))
    status, data = liferay.request("PUT", path, body)
    if status in (200, 201) and layout.get("default") and not (data or {}).get("markedAsDefault"):
        # Liferay marks a page default only once it is published: a PATCH after the PUT covers a page that was not
        liferay.request("PATCH", path, {"markedAsDefault": True})
    return status, data, spec_erc


def generated_specification(liferay, path, layout):
    """The ERC of a utility page's published specification when Liferay generated it (a page created in the page
    editor or by a POST without specifications), else None. A read: it changes nothing."""
    status, stored = liferay.request("GET", f"{path}/page-specifications")
    if status != 200:
        return None
    ercs = [s.get("externalReferenceCode", "") for s in stored.get("items") or []]
    published = next((e for e in ercs if not e.endswith("-draft")), None)
    return published if published and published != layout["page"] else None


UNPUBLISHED_DRAFT = re.compile(r"^specification '[^']+' has status Draft, expected Approved$")


def send_and_verify(send, check, sleep=time.sleep):
    """(response, problems): sends the page, reads it back and compares.

    A first deploy can read back a specification still in Draft for a moment (P8), so a mismatch is checked again
    after 5 seconds. The first master page created in a fresh instance keeps its draft specification in Draft,
    although both specifications were sent Approved: it stays so for minutes, until the page is sent again
    (#529, 2026.Q4.3, reproduced on fresh instances only). So when the read-back still finds an unpublished draft,
    the page is sent once more and checked again; any other mismatch is reported as it is."""
    data = send()
    problems = check()
    if problems:
        sleep(5)
        problems = check()
    if any(UNPUBLISHED_DRAFT.match(problem) for problem in problems):
        print("The page's draft was not published (first master page of a new instance, #529): sending it again.")
        data = send()
        problems = check()
    return data, problems


def rename_specifications(specifications, base):
    """The published and draft specification with the ERCs '<base>' and '<base>-draft' (a page created outside
    this script has generated ones, and Liferay refuses a PUT with others)."""
    published, draft = json.loads(json.dumps(specifications))
    published["externalReferenceCode"] = base
    published["draftContentPageSpecificationExternalReferenceCode"] = f"{base}-draft"
    draft["externalReferenceCode"] = f"{base}-draft"
    for spec in (published, draft):
        for experience in spec.get("pageExperiences") or []:
            experience["externalReferenceCode"] = f"{spec['externalReferenceCode']}-default"
    return [published, draft]


# --------------------------------------------------------------------------------------------------
# Verification
# --------------------------------------------------------------------------------------------------


def empty_message_keys(messages):
    """emptyCollectionConfig.message_i18n keyed by Java locale (en_US), not language tag (en-US): Liferay stores the
    keys as sent, and the page looks the message up by locale, so with en-US keys it shows its own "No Results Found"
    (verified on 2026.Q4.3, LayoutStructureRenderer._renderEmptyState)."""
    return by_language_id(messages)


def stored_empty_messages(elements):
    """Maps the ERCs of Collection Displays in the element tree to the emptyCollectionConfig Liferay stored."""
    found = {}
    for element in elements:
        definition = element.get("pageElementDefinition") or {}
        if definition.get("type") == "CollectionDisplay":
            found[element.get("externalReferenceCode")] = definition.get("emptyCollectionConfig")
        found.update(stored_empty_messages(element.get("pageElements") or []))
    return found


def empty_message_problems(label, elements, empty_messages):
    """A Collection Display whose stored empty message differs from the one sent shows Liferay's own text."""
    stored = stored_empty_messages(elements)
    problems = []
    for element_erc, (where, config) in (empty_messages or {}).items():
        kept = stored.get(element_erc) or {}
        if kept.get("displayMessage") is not True or kept.get("message_i18n") != config["message_i18n"]:
            problems.append(  # builder-only
                f"{label}: {where} lost its emptyMessage (sent {json.dumps(config, sort_keys=True)}, "
                f"Liferay stored {json.dumps(kept, sort_keys=True)})"
            )
    return problems


def count_elements(elements):
    return sum(1 + count_elements(e.get("pageElements", [])) for e in elements)


def widget_instances(elements):
    """Maps element ERCs to their widgetConfig, for every widget in the element tree. (The read-back has no
    widgetInstanceId on 2026.Q4.1, but keeps the element ERCs.)"""
    found = {}
    for element in elements:
        definition = element.get("pageElementDefinition") or {}
        widget = definition.get("widgetInstance")
        if widget:
            found[element.get("externalReferenceCode")] = widget.get("widgetConfig") or {}
        for embedded in (definition.get("fragmentInstance") or {}).get("widgetInstances") or []:
            # A widget embedded in a fragment (e.g. the header's navigation)
            found[element.get("externalReferenceCode")] = embedded.get("widgetConfig") or {}
        found.update(widget_instances(element.get("pageElements") or []))
    return found


# Keys of a page element definition that element_differences() leaves to another check or doesn't compare
NOT_COMPARED = {
    # The copy of the fragment code stored on the page: fragment deploys update it on every page (propagateChanges)
    "html",
    "css",
    "js",
    "configuration",
    "widgetConfig",  # compared in verify(): some widgets don't report the decoration they render
    # A configured widget gets a fresh instance id on every deploy (LPD-117832, see widget()), so the id the file
    # would send never matches the stored one; the configuration is compared in verify()
    "widgetInstanceId",
    "emptyCollectionConfig",  # empty_message_problems()
}
LOCALE_KEY = re.compile(r"^[a-z]{2,3}([_-][A-Za-z0-9]+)+$")


def normal_key(key):
    """A language key as a tag (en_US and en-US are one key): Liferay may answer either form."""
    return language_code(key) if isinstance(key, str) and LOCALE_KEY.match(key) else key


def normal_text(value):
    """A scalar as text, compared without HTML entities and whitespace differences (Liferay may escape or re-indent
    editable HTML), and with booleans and numbers as Liferay may return them as text."""
    if isinstance(value, bool):
        return str(value).lower()
    return " ".join(unescape(str(value)).split())


def keyed(items):
    """A list of objects that each name themselves ('id' or 'name') as a map, else None."""
    for key in ("id", "name"):
        if items and all(isinstance(i, dict) and key in i for i in items):
            return {str(i[key]): i for i in items}
    return None


def editable_text(value):
    """An editable's value with its text in one place. Liferay answers a rich-text or HTML editable (sent as
    htmlFragmentValue, type RichText or HTML) as fragmentLinkTextValue.textFragmentValue with type Text (2026.Q4.3),
    so the text is compared wherever it sits and the type is not."""
    text = value.get("htmlFragmentValue") or (value.get("fragmentLinkTextValue") or {}).get("textFragmentValue")
    if text is None:
        return value
    rest = {k: v for k, v in value.items() if k not in ("htmlFragmentValue", "fragmentLinkTextValue", "type")}
    link = {k: v for k, v in (value.get("fragmentLinkTextValue") or {}).items() if k != "textFragmentValue"}
    return dict(rest, text=text, **({"link": link} if link else {}))


def field_key(key):
    """A mapping's field key without the class prefix Liferay answers it with (CPDefinition_name -> name)."""
    prefix, sep, rest = key.partition("_")
    return rest if sep and rest and re.fullmatch(r"[A-Z][A-Za-z]*", prefix) else key


def value_differences(found, expected, field=""):
    """[(field, found, expected)] where what Liferay stored does not hold what the file sets.

    Only what the request sets is compared, and only where Liferay reports it: a key Liferay leaves out of its
    answer is not compared, keys it adds are ignored. Items of a list that name themselves ('id', e.g. editables and
    viewports) are matched by name and reported when missing; a list of plain values is compared as a set."""
    if isinstance(expected, dict):
        if isinstance(found, str):
            try:
                found = json.loads(found)
            except ValueError:
                return [(field, found, expected)]
        if isinstance(found, list):
            found = keyed(found)
        if not isinstance(found, dict):
            return [(field, found, expected)]
        if (
            "fragmentReferenceType" in expected
            and found.get("fragmentReferenceType", expected["fragmentReferenceType"])
            != expected["fragmentReferenceType"]
        ):
            return []  # Liferay may answer a built-in fragment by another kind of reference
        if field.endswith("fragmentEditableElementValue"):
            found, expected = editable_text(found), editable_text(expected)
        stored = {normal_key(k): v for k, v in found.items()}
        problems = []
        for key, value in expected.items():
            if key in NOT_COMPARED or normal_key(key) not in stored:
                continue
            problems += value_differences(stored[normal_key(key)], value, f"{field}.{key}" if field else key)
        return problems
    if isinstance(expected, list):
        if not expected:
            return []
        if not isinstance(found, list):
            return [(field, found, expected)]
        named = keyed(expected) if all("id" in i for i in expected if isinstance(i, dict)) else None
        if named is not None:
            stored = keyed(found) or {}
            problems = []
            for name, item in named.items():
                if name in stored:
                    problems += value_differences(stored[name], item, f"{field}[{name}]")
                else:
                    problems.append((f"{field}[{name}]", None, item))
            return problems
        if all(not isinstance(i, (dict, list)) for i in expected):
            if sorted(map(normal_text, found)) != sorted(map(normal_text, expected)):
                return [(field, found, expected)]
            return []
        problems = []
        for index, item in enumerate(expected):
            if index < len(found):
                problems += value_differences(found[index], item, f"{field}[{index}]")
            else:
                problems.append((f"{field}[{index}]", None, item))
        return problems
    if found in (None, "") and expected in (None, ""):
        return []
    if field.endswith("fieldKey") and isinstance(found, str) and isinstance(expected, str):
        # Liferay answers a mapped field with the prefix of its class, e.g. ObjectField_<name>, ObjectEntry_displayPageURL,
        # CPDefinition_name, and accepts the plain name (2026.Q4.3)
        if field_key(found) == field_key(expected):
            return []
    if isinstance(found, (dict, list)) or normal_text(found) != normal_text(expected):
        return [(field, found, expected)]
    return []


def shown(value):
    """A value as one short line for a difference."""
    if value is None:
        return "missing"
    text = json.dumps(value, ensure_ascii=False, sort_keys=True)
    return text if len(text) <= 200 else text[:197] + "..."


def tree(elements, parent=None):
    """{element ERC: (parent ERC, position, element)} for every element of an element tree."""
    found = {}
    for index, element in enumerate(elements or []):
        erc = element.get("externalReferenceCode")
        found[erc] = (parent, element.get("position", index), element)
        found.update(tree(element.get("pageElements"), erc))
    return found


def element_differences(where, page, stored_elements, sent_elements):
    """What differs between the element tree sent (from the layout file) and the one Liferay stored: elements
    missing or added, moved to another parent or position, and every value of an element's definition the file sets
    (fragment, editables, configuration, style, links, mappings, widget, collection, form). Element ERCs are
    '<page>-<id>', so a difference names the element by the id in the layout file."""

    def name(erc):
        return erc[len(page) + 1 :] if isinstance(erc, str) and erc.startswith(f"{page}-") else erc

    stored, sent = tree(stored_elements), tree(sent_elements)
    problems = []
    for erc, (parent, position, element) in sent.items():
        item = f"{where}: element '{name(erc)}'"
        if erc not in stored:
            problems.append(f"{item} is missing")  # builder-only
            continue
        found_parent, found_position, found = stored[erc]
        if found_parent != parent:
            problems.append(  # builder-only
                f"{item} is in {f'element {name(found_parent)!r}' if found_parent else 'the page top level'}, "
                f"expected in {f'element {name(parent)!r}' if parent else 'the page top level'}"
            )
        elif normal_text(found_position) != normal_text(position):
            problems.append(f"{item} is at position {found_position}, expected {position}")  # builder-only
        for field, value, wanted in value_differences(
            found.get("pageElementDefinition") or {}, element.get("pageElementDefinition") or {}
        ):
            problems.append(f"{item}: {field} is {shown(value)}, expected {shown(wanted)}")  # builder-only
    for erc in stored:
        if erc not in sent:
            problems.append(f"{where}: element '{name(erc)}' is not in the layout file")  # builder-only
    return problems


def page_differences(stored, body):
    """What differs between the page's own fields (name, friendly URL, parent page, hidden from navigation, the
    type a display page template shows) and those the request sets. The specifications, the default flag and the
    position are compared in verify()."""
    wanted = {k: v for k, v in body.items() if k not in ("pageSpecifications", "markedAsDefault", "type")}
    if "pageSettings" in wanted:
        wanted["pageSettings"] = {k: v for k, v in wanted["pageSettings"].items() if k != "priority"}
    return [
        f"the page's {field} is {shown(value)}, expected {shown(expected)}"  # builder-only
        for field, value, expected in value_differences(stored, wanted)
    ]


def binding_problems(where, sent, stored):
    """Differences between the global CSS/JS bindings sent and those Liferay stored in a specification's settings."""
    problems = []
    for key, label in (("globalCSSClientExtensions", "global CSS"), ("globalJSClientExtensions", "global JS")):
        if key not in sent:
            continue
        kept = {b.get("externalReferenceCode"): b.get("clientExtensionConfig") or {} for b in stored.get(key) or []}
        wanted = {b["externalReferenceCode"]: b.get("clientExtensionConfig") or {} for b in sent[key]}
        if set(kept) != set(wanted):
            problems.append(f"{where} has {label} {sorted(kept)}, expected {sorted(wanted)}")
            continue
        for erc, config in wanted.items():
            changed = {k: v for k, v in config.items() if k in kept[erc] and str(kept[erc][k]) != v}
            if changed:
                problems.append(f"{where}: {label} '{erc}' stored {kept[erc]}, expected {config}")
    return problems


def theme_problems(where, layout, stored):
    """Differences between a master page's theme settings and those Liferay stored in a specification's settings."""
    wanted = theme_settings(layout)
    kept = {key: str((stored.get("themeSettings") or {}).get(key)).lower() for key in wanted}
    return [] if kept == wanted else [f"{where} has theme settings {kept}, expected {wanted}"]


def verify(
    liferay,
    path,
    layout,
    expected,
    widget_configs,
    global_bindings=None,
    site_id=None,
    spec_erc=None,
    empty_messages=None,
    body=None,
):
    """The read-back of the deploy run and of --verify: what differs between the page Liferay stores and the layout
    file (`body` is the request built from it), one line per difference; empty when they match. Reads only."""
    status, data = liferay.request("GET", f"{path}?nestedFields=pageSpecifications")
    if status == 404:
        return [f"the page does not exist in site '{layout.get('site')}'"]  # builder-only
    if status != 200:
        return [f"could not read the page back (HTTP {status})"]
    problems = page_differences(data, body) if body else []
    sent_elements = []
    if body:
        experiences = body["pageSpecifications"][0].get("pageExperiences") or []
        sent_elements = experiences[0].get("pageElements", []) if experiences else []
    if layout.get("type") == "UtilityPage":
        if data.get("type") != layout.get("utilityType"):
            problems.append(
                f"the utility page has type {data.get('type')}, expected {layout.get('utilityType')}"
            )  # builder-only
        if layout.get("default") and not data.get("markedAsDefault"):
            problems.append(
                f"the utility page is not the site's default {layout.get('utilityType')} page"
            )  # builder-only
    specs = {s.get("externalReferenceCode"): s for s in data.get("pageSpecifications") or []}
    page = spec_erc or layout["page"]
    for erc in (page, f"{page}-draft"):
        spec = specs.get(erc)
        if spec is None:
            problems.append(f"specification '{erc}' is missing")
            continue
        if spec.get("status") != "Approved":
            problems.append(f"specification '{erc}' has status {spec.get('status')}, expected Approved")
        experiences = spec.get("pageExperiences") or []
        found = count_elements(experiences[0].get("pageElements", [])) if experiences else 0
        if found != expected and not body:  # with the request, element_differences() names the elements
            problems.append(f"specification '{erc}' has {found} elements, expected {expected}")
        stored = widget_instances(experiences[0].get("pageElements", [])) if experiences else {}
        for element_erc, (where, config) in widget_configs.items():
            if element_erc not in stored:
                if not body:  # with the request, element_differences() reports the element
                    problems.append(f"specification '{erc}': widget {where} is missing")
                continue
            kept = {k: str(v) for k, v in stored[element_erc].items()}
            # Some widgets do not report the decoration in the read-back although it renders (seen on 2026.Q4.1)
            sent = {k: v for k, v in config.items() if k != DECORATION_KEY or DECORATION_KEY in kept}
            if {k: kept.get(k) for k in sent} != sent:
                problems.append(
                    f"specification '{erc}': widget {where} lost its configuration "
                    f"(sent {json.dumps(config, sort_keys=True)}, Liferay stored {json.dumps(stored[element_erc], sort_keys=True)})"
                )
        if experiences:
            problems += empty_message_problems(
                f"specification '{erc}'", experiences[0].get("pageElements", []), empty_messages
            )
        if body:
            problems += element_differences(
                f"specification '{erc}'",
                layout["page"],
                experiences[0].get("pageElements", []) if experiences else [],
                sent_elements,
            )
        settings = spec.get("settings") or {}
        style_book = (settings.get("styleBookItemExternalReference") or {}).get("externalReferenceCode")
        wanted_book = (
            ((body["pageSpecifications"][0].get("settings") or {}).get("styleBookItemExternalReference") or {}).get(
                "externalReferenceCode"
            )
            if body
            else None
        )
        if layout.get("styleBook") and not style_book:
            problems.append(f"specification '{erc}' has no style book, expected '{layout['styleBook']}'")
        elif wanted_book and style_book != wanted_book:
            problems.append(  # builder-only
                f"specification '{erc}' uses style book '{style_book}', expected '{layout['styleBook']}' ({wanted_book})"
            )
        if (
            layout.get("masterPage")
            and (settings.get("masterPageItemExternalReference") or {}).get("externalReferenceCode")
            != layout["masterPage"]
        ):
            problems.append(f"specification '{erc}' does not use master page '{layout['masterPage']}'")
        problems += binding_problems(f"specification '{erc}'", global_bindings or {}, settings)
        if layout.get("type") == "MasterPage":
            problems += theme_problems(f"specification '{erc}'", layout, settings)
    if "priority" in layout and (data.get("pageSettings") or {}).get("priority") != layout["priority"]:
        problems.append(
            f"priority is {(data.get('pageSettings') or {}).get('priority')}, expected {layout['priority']}"
        )
    if (
        "default" in layout
        and data.get("markedAsDefault") is not None
        and data.get("markedAsDefault") != layout["default"]
    ):
        problems.append(f"markedAsDefault is {data.get('markedAsDefault')}, expected {layout['default']}")
    if layout.get("permissions"):
        status, stored = liferay.request("GET", f"{path}/permissions")
        if status != 200:
            problems.append(f"could not read the page's permissions back (HTTP {status})")
        else:
            current = listed_actions(stored)
            mismatched = [r for r, a in layout["permissions"].items() if current.get(r, set()) != set(a)]
            held = roles_page_actions(liferay, mismatched, site_id) if mismatched else {}
            problems += permission_problems(current, layout["permissions"], held)
    return problems


# Page permissions (#305). GET .../permissions lists, per role, what the role may do on the page: its grants on
# this page (individual scope) merged with what it may do on every page through its own permissions (company
# scope, site scope for this site, and "own" scope of a site role: the role file or Liferay's defaults). A PUT
# only changes grants on this page. Verified on 2026.Q4.3: a site role with own-scope VIEW on Layout is listed
# on every page and sees every page of the sites where a user holds it; Liferay's Design Library roles are
# listed with UPDATE from their company scope; and a role left out of the PUT keeps a row with no actions, which
# grants nothing and which the list omits.
LAYOUT_RESOURCE = "com.liferay.portal.kernel.model.Layout"
ROLE_SCOPES = {1: "company", 2: "site", 3: "own"}


def listed_actions(stored):
    """{role name: actions} from a permissions list; roles without actions grant nothing and are left out."""
    actions = {p["roleName"]: set(p.get("actionIds") or []) for p in (stored or {}).get("items", [])}
    return {role: found for role, found in actions.items() if found}


def inherited_actions(role, site_id):
    """{action: scope name} that a role (as roles.find() returns it) holds on every page of the site through its
    own permissions, not through a grant on one page."""
    held = {}
    for permission in role.get("rolePermissions") or []:
        scope = int(permission.get("scope", 0))
        if permission.get("resourceName") != LAYOUT_RESOURCE or scope not in ROLE_SCOPES:
            continue
        if scope == 2 and str(permission.get("primaryKey")) != str(site_id):
            continue  # site scope of another site
        for action in permission.get("actionIds") or []:
            held.setdefault(action, ROLE_SCOPES[scope])
    return held


def roles_page_actions(liferay, names, site_id):
    """{role name: inherited_actions()} for the named roles, read in one pass over all roles (with their
    permissions); a role that cannot be read counts as holding nothing."""
    names, held, page = set(names), {}, 1
    while names - set(held):
        status, data = liferay.request("GET", f"{roles.ROLES}?pageSize=500&page={page}")
        if status != 200:
            break
        for role in data.get("items") or []:
            if role.get("name") in names:
                held[role["name"]] = inherited_actions(role, site_id)
        if page >= (data.get("lastPage") or 1):
            break
        page += 1
    return {name: held.get(name, {}) for name in names}


def permissions_to_send(current, wanted, held):
    """The PUT body: each listed role gets exactly its actions; a role not listed keeps the actions it has on this
    page only, not those it holds through its own permissions (sending them would turn them into grants on this
    page, which a change of the role file would then no longer remove). Roles without actions are left out."""
    merged = {role: set(actions) - set(held.get(role, {})) for role, actions in current.items() if role not in wanted}
    merged.update({role: set(actions) for role, actions in wanted.items()})
    return [{"roleName": role, "actionIds": sorted(actions)} for role, actions in merged.items() if actions]


def permission_problems(current, wanted, held):
    """Read-back problems, saying where an action that the page's permissions could not remove comes from."""
    problems = []
    for role, actions in wanted.items():
        got, expected = current.get(role, set()), set(actions)
        if got == expected:
            continue
        extra = got - expected
        sources = {held.get(role, {}).get(action) for action in extra}
        if not expected - got and extra and None not in sources:
            scopes = " and ".join(sorted(sources))
            problems.append(
                f"[page-creation.roles-see-every-page] role '{role}' keeps {sorted(extra)} on this page through the role's own permissions on pages "
                f"({LAYOUT_RESOURCE}, {scopes} scope), which apply to every page of the site; the page's "
                "permissions cannot remove them. Change them in the role's file (user-permission-management; "
                f"Liferay's own roles keep theirs), or list the role with {sorted(got)}"
            )
        else:
            problems.append(f"role '{role}' has actions {sorted(got)}, expected {sorted(expected)}")
    return problems


def set_permissions(liferay, path, wanted, site_id):
    """Gives each listed role exactly its actions and keeps the other roles' grants on this page (PUT replaces the
    whole list). Prints the roles that see the page through their own permissions when guests do not."""
    status, data = liferay.request("GET", path)
    if status != 200:
        sys.exit(f"Error: cannot read the page's permissions (HTTP {status}).")
    current = listed_actions(data)
    held = roles_page_actions(liferay, current, site_id)
    status, data = liferay.request("PUT", path, permissions_to_send(current, wanted, held))
    if status != 200:
        detail = data.get("title") if isinstance(data, dict) else str(data)[:300]
        sys.exit(
            f"Error: Liferay rejected the page's permissions (HTTP {status}): {detail}. Role names must match existing roles exactly."
        )
    if "VIEW" not in wanted.get("Guest", ["VIEW"]):
        viewers = sorted(role for role, actions in held.items() if "VIEW" in actions and role not in wanted)
        if viewers:
            print(
                "Note: these roles see every page of the site through their own permissions (role files), "
                f"so they see this page too: {', '.join(viewers)}."
            )


def save_image(liferay, space, erc, file_path, where):
    """Saves a local image as a document of the Space under a fixed ERC (unchanged files are kept, changed files
    get a new version) and lets guests see it. Verified on 2026.Q4: guests need VIEW and DOWNLOAD on the document."""
    content = file_path.read_bytes()
    documents = (
        f"{DOCUMENTS}/asset-libraries/{space['id']}/documents/by-external-reference-code/{urllib.parse.quote(erc)}"
    )
    status, stored = liferay.request("GET", f"{documents}?nestedFields=contentValue")
    if status != 200 or base64.b64decode((stored or {}).get("contentValue") or "") != content:
        status, stored = liferay.upload("PUT", documents, file_path.name, content, {"title": file_path.name})
        if status not in (200, 201) or not isinstance(stored, dict):
            sys.exit(
                f"Error: {where}: cannot save image {file_path} in Space '{space.get('externalReferenceCode')}' (HTTP {status}): {stored}"
            )
        print(f"File {file_path.name} saved as document '{erc}'.")
    share_document(liferay, stored["id"], erc)


def guests_see(permissions):
    """Whether guests may see a document, from {role name: actions}."""
    return {"VIEW", "DOWNLOAD"} <= permissions.get("Guest", set())


def document_problems(liferay, assembler):
    """--verify: the documents the page shows from local files hold those files, and guests may see them and the
    existing documents the page shares. Reads only (the deploy run saves and shares them instead)."""
    problems = []
    documents = [(erc, space, where, file_path) for (erc, space), (where, file_path) in assembler.uploads.items()]
    documents += [(erc, space, where, None) for (erc, space), where in assembler.shared_documents.items()]
    for erc, space, where, file_path in documents:
        path = f"{DOCUMENTS}/asset-libraries/{liferay.space(space)['id']}/documents/by-external-reference-code/{urllib.parse.quote(erc)}"
        status, stored = liferay.request("GET", f"{path}?nestedFields=contentValue" if file_path else path)
        if status != 200 or not isinstance(stored, dict):
            problems.append(f"{where}: document '{erc}' does not exist in Space '{space}'")  # builder-only
            continue
        if file_path and base64.b64decode(stored.get("contentValue") or "") != file_path.read_bytes():
            problems.append(f"{where}: document '{erc}' differs from the file {file_path}")  # builder-only
        status, data = liferay.request("GET", f"{DOCUMENTS}/documents/{stored['id']}/permissions")
        permissions = {p["roleName"]: set(p.get("actionIds") or []) for p in (data or {}).get("items", [])}
        if status != 200 or not guests_see(permissions):
            problems.append(f"{where}: guests may not see document '{erc}' (VIEW and DOWNLOAD)")  # builder-only
    return problems


def share_document(liferay, document_id, erc):
    """Pages are public, so their images must be too."""
    permissions_path = f"{DOCUMENTS}/documents/{document_id}/permissions"
    status, data = liferay.request("GET", permissions_path)
    if status != 200:
        sys.exit(f"Error: cannot read the permissions of document '{erc}' (HTTP {status}).")
    permissions = {p["roleName"]: set(p.get("actionIds") or []) for p in data.get("items", [])}
    if not guests_see(permissions):
        permissions.setdefault("Guest", set()).update({"VIEW", "DOWNLOAD"})
        status, data = liferay.request(
            "PUT",
            permissions_path,
            [{"roleName": role, "actionIds": sorted(actions)} for role, actions in permissions.items()],
        )
        if status != 200:
            sys.exit(f"Error: cannot let guests see document '{erc}' (HTTP {status}).")


# --------------------------------------------------------------------------------------------------


def report_form_access(forms):
    """Liferay shows a form only to users who may add entries of its object, and hides it from everyone else
    without a message (verified on 2026.Q4.2). Says who sees each form."""
    if not forms:
        return
    liferay = lda_rest.Liferay()
    guest = roles.find(liferay, "Guest")
    for where, definition, mapped in forms:
        resource = OBJECT_ADD_RESOURCE.format(definition["id"])
        guests = roles.holds(guest, resource, "ADD_OBJECT_ENTRY")
        if guests:
            # Signed-in users hold the Guest role's permissions too (verified on 2026.Q4.2)
            print(f"Form {where}: everyone sees it: guests may add '{definition['name']}' entries, so every user may.")
        else:
            print(
                f"Form {where}: only users allowed to add '{definition['name']}' entries see it (a role with "
                f"ADD_OBJECT_ENTRY on object:{definition['externalReferenceCode']}); guests do not, unless the "
                'object payload has "guestAdd": true.'
            )
        for field in definition.get("objectFields") or []:
            related = field.get("objectDefinitionExternalReferenceCode1")
            if field["name"] not in mapped or field.get("businessType") != "Relationship" or not related:
                continue
            # The select lists only the related entries the visitor may view (verified on 2026.Q4.2)
            status, other = liferay.get(
                f"/o/object-admin/v1.0/object-definitions/by-external-reference-code/{lda_rest.quote(related)}"
            )
            if guests and status == 200 and not roles.holds(guest, other["className"], "VIEW"):
                print(
                    f"Warning: form {where}: the '{field['name']}' list is empty for guests: they cannot view "
                    f"'{related}' entries (\"guestView\": true in that object's payload)."
                )
            else:
                print(f"Form {where}: '{field['name']}' lists the '{related}' entries each visitor may view.")


def main():
    parser = argparse.ArgumentParser(description="Deploy one Liferay page from a layout file.")
    parser.add_argument("layout", help="Path to the layout file (e.g. liferay/specs/pages/home.layout.json)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--dry-run",
        action="store_true",
        help="Resolve references against Liferay and print the request without sending it",
    )
    mode.add_argument("--check", action="store_true", help="Validate the layout file offline")
    mode.add_argument(
        "--verify",
        action="store_true",
        help="Compare the deployed page with the layout file and write nothing",
    )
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
    kind = {
        "MasterPage": "Master page",
        "DisplayPageTemplate": "Display page template",
        "UtilityPage": "Utility page",
    }.get(page_type, "Page")
    if args.check:
        print(
            f"OK: {args.layout} is a valid {page_type} layout ({assembler.element_count} elements). References to Liferay were not checked."
        )
        return
    endpoint = {
        "MasterPage": "master-pages",
        "DisplayPageTemplate": "display-page-templates",
        "UtilityPage": "utility-pages",
    }.get(page_type, "site-pages")
    path = f"{API}/sites/{urllib.parse.quote(layout['site'])}/{endpoint}/{urllib.parse.quote(layout['page'])}"
    if args.dry_run:
        print(json.dumps(body, indent=2, ensure_ascii=False))
        for (erc, space), (_, file_path) in assembler.uploads.items():
            print(f"Dry run: file {file_path} would be saved as document '{erc}' in Space '{space}'.")
        print(f"\nDry run: PUT {path} ({assembler.element_count} elements) was not sent.")
        return

    def check(spec_erc=None):
        return verify(
            liferay,
            path,
            layout,
            assembler.element_count,
            assembler.widget_configs,
            assembler.global_bindings,
            assembler.site["id"],
            spec_erc,
            assembler.empty_messages,
            body,
        )

    if args.verify:
        # The deploy run's read-back without its writes: no page, document or permission is sent
        spec_erc = generated_specification(liferay, path, layout) if page_type == "UtilityPage" else None
        problems = check(spec_erc) + document_problems(liferay, assembler)
        if problems:
            print(f"Error: {kind} '{layout['page']}' differs from the file in {len(problems)} point(s):")
            for problem in problems:
                print(f"  - {problem}")
            sys.exit(1)
        print(
            f"{kind} '{layout['page']}' in the site '{layout['site']}' ({assembler.element_count} elements) "
            f"matches {args.layout}. Nothing was changed."
        )
        return

    for (erc, space), (where, file_path) in assembler.uploads.items():
        save_image(liferay, liferay.space(space), erc, file_path, where)
    for (erc, space), where in assembler.shared_documents.items():
        status, stored = liferay.request(
            "GET",
            f"{DOCUMENTS}/asset-libraries/{liferay.space(space)['id']}/documents/by-external-reference-code/{urllib.parse.quote(erc)}",
        )
        if status != 200:
            sys.exit(f"Error: {where}: cannot read document '{erc}' (HTTP {status}).")
        share_document(liferay, stored["id"], erc)
    if page_type == "ContentPage" and "priority" not in layout:
        # Keep the page where it is: a PUT without priority moves it to the end (verified on 2026.Q4)
        status, current = liferay.request("GET", path)
        if status == 200 and isinstance((current.get("pageSettings") or {}).get("priority"), int):
            body["pageSettings"]["priority"] = current["pageSettings"]["priority"]
    spec_erc = None

    def send():
        nonlocal spec_erc
        if page_type == "UtilityPage":
            status, data, spec_erc = send_utility_page(liferay, path, layout, body)
        else:
            status, data = liferay.request("PUT", path, body)
        if status not in (200, 201):
            detail = data.get("title") if isinstance(data, dict) else str(data)[:500]
            sys.exit(f"Error: Liferay rejected the page (HTTP {status}): {detail}")
        if layout.get("permissions"):
            set_permissions(liferay, f"{path}/permissions", layout["permissions"], assembler.site["id"])
        return data

    data, problems = send_and_verify(send, lambda: check(spec_erc))
    if problems:
        print(f"Error: {kind} '{layout['page']}' was sent but does not match the layout:")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    # The Page Management API returns no numeric id; the uuid identifies the page in logs and support requests
    page_uuid = data.get("uuid") if isinstance(data, dict) else None
    print(
        f"{kind} '{layout['page']}'"
        + (f" (uuid {page_uuid})" if page_uuid else "")
        # Every page type goes into the site itself, never into a design library (#13): say where
        + f" deployed and published ({assembler.element_count} elements) in the site '{layout['site']}'."
    )
    site_url = f"{liferay.host}/web{assembler.site.get('friendlyUrlPath', '')}"
    if page_type == "ContentPage":
        url = assembler.i18n("friendlyUrl", layout["friendlyUrl"])[assembler.language]
        print(f"URL: {site_url}{url}")
        if layout.get("checkAs"):
            # As the people the demo shows the page to (pages render for guests only; personas use the API)
            probe = personas.page(
                f"/o/headless-delivery/v1.0/sites/{assembler.site['id']}/site-pages{url}",
                f"/web{assembler.site.get('friendlyUrlPath', '')}{url}",
            )
            problems = personas.run(lda_rest.Liferay(), layout["checkAs"], probe, "the page")
            if problems:
                print(f"Error: {kind} '{layout['page']}' is deployed, but not as the demo needs it:")
                for problem in problems:
                    print(f"  - {problem}")
                if any(not p.startswith("cannot check as ") for p in problems):
                    print("  Fix the page's 'permissions' (or the roles), deploy again and check again.")
                else:
                    print(
                        "  The check could not run; the page itself is deployed. Run the deploy again to check again."
                    )
                sys.exit(1)
            print(f"Visibility {personas.report(layout['checkAs'])}.")
        report_form_access(assembler.forms)
    elif page_type == "UtilityPage":
        status, stored = liferay.request("GET", path)
        urls = by_language_id(stored.get("friendlyUrlPath_i18n")) if status == 200 else {}
        url = urls.get(language_id(assembler.language)) or next(iter(urls.values()), "")
        if url:
            print(f"URL: {site_url}{url}")
        if layout.get("default"):
            print(f"It is the site's default {layout['utilityType']} page.")
    elif page_type == "DisplayPageTemplate" and assembler.display_type.get("scope") == "product":
        print(
            f"Products open at: {site_url}/p/<product URL> (the site must be a channel's site; "
            + (
                "this is the site's default template for products"
                if layout.get("default")
                else "set 'default': true to make it the site's default for products"
            )
            + ")"
        )
    elif page_type == "DisplayPageTemplate" and assembler.display_type.get("friendlyURLSeparator"):
        # Verified on 2026.Q4 (2026-11-30): CMS items live in their Space's group, so their URL
        # names the Space; object entries (site- or company-scoped) are found by URL title alone.
        separator = assembler.display_type["friendlyURLSeparator"]
        item = (
            "<space friendly URL>/<item URL title>"
            if assembler.display_type.get("scope") == "depot"
            else "<entry URL title>"
        )
        print(f"Items open at: {site_url}/{separator}/{item} (visitors need view permission on the item)")


if __name__ == "__main__":
    main()
