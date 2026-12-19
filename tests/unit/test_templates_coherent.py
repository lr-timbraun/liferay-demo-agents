"""The example files in skills/*/templates/ form one demo that deploys as a whole (#468).

Agents copy these files, and the version and agent test suites deploy them together, so every
name one template refers to must be defined by another template (or be Liferay's own). The check
walks every JSON template: a value under `erc` or `externalReferenceCode`, and the `page` of a
layout file, defines a name; every other string written like an ERC, and every page reference,
refers to one.
"""

import copy
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

ERC = re.compile(r"^[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+$")
DEFINING_KEYS = {"erc", "externalReferenceCode"}
PAGE_KEYS = {"page", "masterPage", "categoryDisplayPage", "productDisplayPage", "styleBook"}

# Files that hold no demo items: client extension settings, style book token values.
SKIPPED = {"package.json", "LCP.json", "frontend-tokens-values.json", "configuration.json", "fragment.json"}

# Names a template may use without another template defining them. Keep this list short: every
# entry is something the test suites must deploy before the templates.
ALLOWED = {
    # Permission action names in role files.
    "ADD_OBJECT_ENTRY",
    "VIEW_CONTROL_PANEL",
    # The site template connects this Space with "create": false, to show connecting a Space that
    # already exists; the suites create it first.
    "ACME_BRAND_ASSETS",
    # The style book's key is its folder name (style-book-creation enforces it), not a file value.
    "acme-style",
}


def templates():
    for path in sorted(ROOT.glob("skills/*/templates/**/*.json")):
        if path.name not in SKIPPED and "node_modules" not in path.parts:
            yield path, json.loads(path.read_text(encoding="utf-8"))


def walk(node, key=None):
    """Yield (key, string value) for every string in a JSON document, with the key that holds it."""
    if isinstance(node, dict):
        for k, v in node.items():
            yield from walk(v, k)
    elif isinstance(node, list):
        for item in node:
            yield from walk(item, key)
    elif isinstance(node, str):
        yield key, node


def names(documents):
    """The names the documents define and the names they refer to, with the files that refer to each."""
    defined, referred = set(), {}
    for path, data in documents:
        if path.name.endswith(".layout.json") and isinstance(data.get("page"), str):
            defined.add(data["page"])
        for key, value in walk(data):
            if key in DEFINING_KEYS:
                defined.add(value)
            elif ERC.match(value) or key in PAGE_KEYS:
                referred.setdefault(value, set()).add(path.relative_to(ROOT).as_posix())
    # A layout file's own page is a definition, not a reference to itself.
    for path, data in documents:
        if path.name.endswith(".layout.json") and isinstance(data.get("page"), str):
            referred.get(data["page"], set()).discard(path.relative_to(ROOT).as_posix())
    return defined, {name: files for name, files in referred.items() if files}


def undefined(documents):
    defined, referred = names(documents)
    return {
        name: sorted(files)
        for name, files in referred.items()
        if name not in defined and name not in ALLOWED and not name.startswith("L_")
    }


def test_every_template_reference_is_defined_by_a_template():
    assert undefined(list(templates())) == {}


FILE = re.compile(r"^[\w./-]+\.(?:png|jpe?g|svg|gif|webp|pdf|docx?|json)$", re.IGNORECASE)


def missing_files(documents):
    """Files a template names (images, documents) that are not next to it."""
    missing = []
    for path, data in documents:
        for _key, value in walk(data):
            if FILE.match(value) and "://" not in value and not (path.parent / value).is_file():
                missing.append(f"{path.relative_to(ROOT).as_posix()}: {value}")
    return missing


def test_every_file_a_template_names_exists():
    assert missing_files(list(templates())) == []


def test_a_missing_file_is_found():
    documents = [(path, copy.deepcopy(data)) for path, data in templates()]
    users = next(data for path, data in documents if path.name == "users.json")
    users["users"][0]["image"] = "nobody.jpg"
    assert missing_files(documents) == ["skills/user-permission-management/templates/users.json: nobody.jpg"]


def test_a_reference_to_an_undefined_item_is_found():
    documents = [(path, copy.deepcopy(data)) for path, data in templates()]
    menu = next(data for path, data in documents if path.name == "navigation-menu.json")
    menu["items"].append({"type": "product", "product": "ACME_PROD_MISSING"})
    menu["items"].append({"type": "page", "page": "acme-missing"})
    found = undefined(documents)
    assert set(found) == {"ACME_PROD_MISSING", "acme-missing"}
    assert found["acme-missing"] == ["skills/space-site-management/templates/navigation-menu.json"]


def test_the_check_reads_the_templates_it_should():
    files = {path.relative_to(ROOT).as_posix() for path, _ in templates()}
    for expected in (
        "skills/space-site-management/templates/site.json",
        "skills/liferay-objects/templates/definition.json",
        "skills/catalog-management/templates/catalog.json",
        "skills/page-creation/templates/content-page.layout.json",
        "skills/liferay-microservices/templates/python-microservice/object-actions.json",
    ):
        assert expected in files
