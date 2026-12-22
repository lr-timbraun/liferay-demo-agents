"""Unit tests for refusing configuration names a fragment does not define in deploy_fragments.py (#242)."""

import importlib.util
import json
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "deploy_fragments", ROOT / "skills/create-fragment/scripts/deploy_fragments.py"
)
api = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(api)

DEFINED = {"title", "showBadge", "menu"}


@pytest.mark.parametrize(
    "html",
    [
        "<h2>${configuration.title}</h2>",
        "[#if configuration.showBadge]<b>New</b>[/#if]",
        "<h2>${configuration.missing!'Our services'}</h2>",
        "<h2>${configuration.missing!}</h2>",
        "[#if (configuration.missing)!false]x[/#if]",
        "[#if configuration.missing??]x[/#if]",
        "[#if configuration.missing?has_content]x[/#if]",
        "${configuration.missing?default('x')}",
        "<p>configuration.missing in plain text is not FreeMarker</p>",
        "<script>const c = configuration.missing;</script>",
    ],
)
def test_accepted(html):
    assert api.undefined_configuration(html, DEFINED) == []


@pytest.mark.parametrize(
    ("html", "expected"),
    [
        ("<h2>${configuration.titel}</h2>", ["titel"]),
        ("[#if configuration.showbadge]x[/#if]", ["showbadge"]),
        ('[#if configuration.missing != "a"]x[/#if]', ["missing"]),
        ("${(configuration.missing)}", ["missing"]),
        ("${configuration.a.b} ${configuration.a} ${configuration.c}", ["a", "c"]),
    ],
)
def test_refused(html, expected):
    assert api.undefined_configuration(html, DEFINED) == expected


def fragment(tmp_path, html, configuration):
    folder = tmp_path / "acme-set" / "acme-card"
    folder.mkdir(parents=True)
    (folder.parent / "collection.json").write_text(
        json.dumps({"name": "Acme", "designLibrary": "ACME_DESIGN"}), encoding="utf-8"
    )
    (folder / "fragment.json").write_text(json.dumps({"name": "Acme Card"}), encoding="utf-8")
    (folder / "index.html").write_text(html, encoding="utf-8")
    if configuration is not None:
        (folder / "configuration.json").write_text(json.dumps(configuration), encoding="utf-8")
    return folder


def test_load_refuses_an_undefined_name(tmp_path):
    configuration = {"fieldSets": [{"fields": [{"name": "title", "label": "Title", "type": "text"}]}]}
    folder = fragment(tmp_path, "<h2>${configuration.titel}</h2>", configuration)
    problems = []
    api.load_fragment(folder, problems)
    assert len(problems) == 1
    assert (
        "reads configuration ['titel'], which configuration.json does not define (fields: ['title'])" in (problems[0])
    )


def test_load_without_configuration_file(tmp_path):
    problems = []
    api.load_fragment(fragment(tmp_path, "<h2>${configuration.title}</h2>", None), problems)
    assert "(fields: none)" in problems[0]
    problems = []
    api.load_fragment(fragment(tmp_path / "b", "<h2>${configuration.title!'Hi'}</h2>", None), problems)
    assert problems == []


def test_unreadable_configuration_reports_only_that(tmp_path):
    problems = []
    api.load_fragment(fragment(tmp_path, "<h2>${configuration.title}</h2>", {"fields": []}), problems)
    assert problems == [
        f"{(tmp_path / 'acme-set' / 'acme-card').as_posix()}: configuration.json needs a 'fieldSets' list"
    ]
