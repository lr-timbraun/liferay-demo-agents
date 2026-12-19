"""The skills' templates and the test fixtures each form one ACME demo (#468).

Two sets are checked on their own:
- skills/*/templates/: the scaffolds and small examples agents read. Their names agree across
  skills, so an agent that reads several examples sees one demo.
- tests/fixtures/: the full-featured files the unit tests read and the test suites deploy together.

In each set, every name a file refers to must be defined by a file of the same set (or be
Liferay's own, or be on the short list below), and every file a file names must exist. A value
under `erc` or `externalReferenceCode`, and the `page` of a layout file, defines a name; every
other string written like an ERC, and every page reference, refers to one.
"""

import copy
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

ERC = re.compile(r"^[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+$")
DEFINING_KEYS = {"erc", "externalReferenceCode"}
PAGE_KEYS = {"page", "masterPage", "categoryDisplayPage", "productDisplayPage", "styleBook"}

# Files that hold no demo items: client extension settings, style book token values.
SKIPPED = {"package.json", "LCP.json", "frontend-tokens-values.json", "configuration.json", "fragment.json"}

# Names a file may use without another file of its set defining them. Keep this list short.
ALLOWED = {
    # Permission action names in role files.
    "ADD_OBJECT_ENTRY",
    "VIEW_CONTROL_PANEL",
    # The site example connects this Space with "create": false, to show connecting a Space that
    # already exists (the fixtures create it in brand-assets.site.json).
    "ACME_BRAND_ASSETS",
    # The style book's key is its folder name (style-book-creation enforces it), not a file value.
    "acme-style",
}


SETS = {"templates": "skills/*/templates/**/*.json", "fixtures": "tests/fixtures/**/*.json"}


def templates(pattern=SETS["templates"]):
    for path in sorted(ROOT.glob(pattern)):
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


@pytest.mark.parametrize("pattern", SETS.values(), ids=SETS.keys())
def test_every_reference_is_defined_in_its_set(pattern):
    assert undefined(list(templates(pattern))) == {}


FILE = re.compile(r"^[\w./-]+\.(?:png|jpe?g|svg|gif|webp|pdf|docx?|json)$", re.IGNORECASE)


def missing_files(documents):
    """Files a template names (images, documents) that are not next to it."""
    missing = []
    for path, data in documents:
        for _key, value in walk(data):
            if FILE.match(value) and "://" not in value and not (path.parent / value).is_file():
                missing.append(f"{path.relative_to(ROOT).as_posix()}: {value}")
    return missing


@pytest.mark.parametrize("pattern", SETS.values(), ids=SETS.keys())
def test_every_file_named_exists(pattern):
    assert missing_files(list(templates(pattern))) == []


def test_a_missing_file_is_found():
    documents = [(path, copy.deepcopy(data)) for path, data in templates(SETS["fixtures"])]
    users = next(data for path, data in documents if path.name == "users.json")
    users["users"][0]["image"] = "nobody.jpg"
    assert missing_files(documents) == ["tests/fixtures/user-permission-management/users.json: nobody.jpg"]


def test_a_reference_to_an_undefined_item_is_found():
    documents = [(path, copy.deepcopy(data)) for path, data in templates(SETS["fixtures"])]
    menu = next(data for path, data in documents if path.name == "navigation-menu.json")
    menu["items"].append({"type": "product", "product": "ACME_PROD_MISSING"})
    menu["items"].append({"type": "page", "page": "acme-missing"})
    found = undefined(documents)
    assert set(found) == {"ACME_PROD_MISSING", "acme-missing"}
    assert found["acme-missing"] == ["tests/fixtures/space-site-management/navigation-menu.json"]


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
