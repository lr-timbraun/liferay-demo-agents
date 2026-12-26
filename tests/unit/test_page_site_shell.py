"""A master page's header and footer are custom fragments, never Liferay's navigation bars or footers (#497)."""

import importlib.util
import json
import pathlib
import shutil
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "page_assembly_api", ROOT / "skills/page-creation/scripts/page_assembly_api.py"
)
api = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(api)

FRAGMENTS = ROOT / "tests/fixtures/create-fragment/acme-components"
MASTER_PAGES = [
    ROOT / "tests/fixtures/page-creation/master-page.layout.json",
    ROOT / "skills/page-creation/templates/master-page.layout.json",
]


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    """A workspace holding the fixture's header and footer fragments."""
    shutil.copytree(FRAGMENTS, tmp_path / "liferay" / "fragments" / FRAGMENTS.name)
    monkeypatch.chdir(tmp_path)
    return tmp_path


def master_page(fragment):
    return {
        "type": "MasterPage",
        "site": "ACME_SITE",
        "page": "acme-master",
        "name": "Acme Master",
        "elements": [
            {"id": "header", "fragment": fragment},
            {"id": "content", "type": "DropZone"},
        ],
    }


@pytest.mark.parametrize(
    "key",
    [
        "NAVIGATION_BARS-header-dark",
        "NAVIGATION_BARS-header-light",
        "FOOTERS-footer-nav-dark",
        "FOOTERS-footer-nav-light",
    ],
)
def test_the_built_in_navigation_bars_and_footers_are_refused(key, workspace):
    assembler = api.Assembler(master_page(key), None)
    assembler.build()
    assert any(e.split(": ", 1)[-1].startswith("[page-creation.custom-header-footer]") for e in assembler.errors), (
        assembler.errors
    )


def test_every_navigation_bar_and_footer_is_covered():
    """New fragments of these collections in a refreshed catalog are refused too."""
    keys = [k for k in api.page_catalog.load_fragments() if k.split("-", 1)[0] in {"NAVIGATION_BARS", "FOOTERS"}]
    assert keys
    assert all(api.page_catalog.site_shell(k) for k in keys)


def test_the_catalog_leaves_them_out():
    markdown = api.page_catalog.render_markdown()
    assert "NAVIGATION_BARS-" not in markdown
    assert "FOOTERS-" not in markdown


def test_a_custom_header_is_accepted(workspace):
    assembler = api.Assembler(master_page("acme-header"), None)
    assembler.build()
    assert assembler.errors == []


@pytest.mark.parametrize("path", MASTER_PAGES, ids=lambda p: p.relative_to(ROOT).as_posix())
def test_the_master_page_examples_use_the_custom_header_and_footer(path, workspace):
    layout = json.loads(path.read_text(encoding="utf-8"))
    assembler = api.Assembler(layout, None, base_dir=path.parent)
    assembler.build()
    assert assembler.errors == []
    fragments = {e.get("fragment") for e in walk(layout["elements"])} - {None}
    assert {"acme-header", "acme-footer"} <= fragments  # the example's own header and footer, whatever else it adds


def walk(elements):
    for element in elements:
        yield element
        yield from walk(element.get("elements") or [])


def test_the_fixture_fragments_pass_the_fragment_check():
    result = subprocess.run(
        [sys.executable, str(ROOT / "skills/create-fragment/scripts/deploy_fragments.py"), str(FRAGMENTS), "--check"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
