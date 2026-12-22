"""Unit tests for lib/lda/global_css.py (#139, #122): descriptor rules, CSS scoping rules and --new."""

import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "lib"))
from lda import global_css as gc  # noqa: E402

TEMPLATE = pathlib.Path(__file__).resolve().parents[2] / "skills/global-css-creation/templates/global-css"


@pytest.fixture
def project(tmp_path):
    target = tmp_path / "liferay" / "client-extensions" / "acme-global-css"
    gc.scaffold(TEMPLATE, target, "acme-global-css", "ACME Global CSS")
    return target


def edit(path, old, new):
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")


def test_template_passes_its_own_check(project):
    assert gc.project_problems(project) == ([], [], "acme-global-css")


def test_scaffold_renames(project):
    text = "\n".join(p.read_text(encoding="utf-8") for p in project.rglob("*") if p.is_file())
    assert "global-css-template" not in text and "Global CSS Template" not in text and "gct-" not in text
    assert "name: ACME Global CSS" in text and ".agc-lift" in text


@pytest.mark.parametrize("name", ["Acme", "acme_css", "-acme"])
def test_scaffold_refuses_bad_names(tmp_path, name):
    with pytest.raises(ValueError):
        gc.scaffold(TEMPLATE, tmp_path / name, name)


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ("    url: global.*.css", "    urls:\n        -   global.*.css", "one 'url', not a list"),
        ("    name: ACME", "    nmae: ACME", "did you mean 'name'"),
        ("    url: global.*.css", "    url: global.css", "hashify renames global.css"),
        ("    url: global.*.css", "    url: other.*.css", "must match exactly one hashed file"),
        ("        hashify: global.css\n", "", "no hashify in assemble"),
        ("    url: global.*.css", "    url: static/global.*.css", "without folders"),
        ("    type: globalCSS", "    type: globalCSS\n    scope: site", "scope 'site'"),
        ("        into: static", "        into: assets", "assemble block"),
    ],
)
def test_descriptor_rules(project, old, new, expected):
    edit(project / "client-extension.yaml", old, new)
    problems, _, _ = gc.project_problems(project)
    assert any(expected in p for p in problems), problems


def test_company_scope_warns(project):
    edit(project / "client-extension.yaml", "    type: globalCSS", "    scope: company\n    type: globalCSS")
    problems, warnings, _ = gc.project_problems(project)
    assert problems == [] and any("Control Panel" in w for w in warnings)


def test_second_entry_is_refused(project):
    text = (project / "client-extension.yaml").read_text(encoding="utf-8")
    (project / "client-extension.yaml").write_text(
        text + "acme-more:\n    name: More\n    type: globalCSS\n    url: x.css\n", encoding="utf-8"
    )
    problems, _, _ = gc.project_problems(project)
    assert any("exactly one globalCSS" in p for p in problems)


def test_missing_css_file(project):
    (project / "assets" / "global.css").unlink()
    problems, _, _ = gc.project_problems(project)
    assert any("no .css file in assets/" in p for p in problems)


@pytest.mark.parametrize(
    ("css", "expected"),
    [
        ("#wrapper a { color: var(--primary); }", "styles Liferay's page or UI"),
        ("body { margin: 0; }", "styles Liferay's page or UI"),
        (":root { --primary: red; }", "styles Liferay's page or UI"),
        (".lfr-nav { color: var(--primary); }", "styles Liferay's page or UI"),
        (".acme-hero { color: var(--primary); }", "must start with :where(#wrapper)"),
        (":where(#wrapper) a { color: var(--primary); }", "restyles every a"),
        (":where(#wrapper) h2 { color: var(--primary); }", "restyles every h2"),
        (":where(#wrapper) .btn { color: var(--primary); }", "restyles every .btn"),
        (":where(#wrapper) .x { color: var(--primary) !important; }", "!important"),
        ("@import url('https://fonts.example/x.css');", "remote @import"),
        (":where(#wrapper) .x { color: var(--primary);", "never closed"),
        (":where(#wrapper) .x { color: var(--primary); } }", "without a matching"),
    ],
)
def test_css_rules(css, expected):
    problems, _ = gc.css_problems(css)
    assert any(expected in p for p in problems), problems


@pytest.mark.parametrize(
    "css",
    [
        ":where(#wrapper) .acme-hero, :where(#wrapper) .acme-hero > .title { color: var(--primary); }",
        "@media (min-width: 768px) { :where(#wrapper) .acme-hero { padding: var(--spacer-5); } }",
        "@layer acme { .acme-hero { color: var(--primary); } }",
        "@keyframes acme-fade { from { opacity: 0; } to { opacity: 1; } }",
        "/* body { } */ :where(#wrapper) .acme-body-text { color: var(--body-color); }",
        "@font-face { font-family: Acme; src: url(acme.woff2); }",
    ],
)
def test_css_allowed(css):
    assert gc.css_problems(css)[0] == []


def test_css_warnings():
    problems, warnings = gc.css_problems(":where(#wrapper) .x { color: #ff0000; transition: opacity 1s; }")
    assert problems == []
    assert any("hard-coded color '#ff0000'" in w for w in warnings)
    assert any("prefers-reduced-motion" in w for w in warnings)


@pytest.mark.parametrize(
    "css",
    [
        ":where(#wrapper) .acme-prose :is(h1, h2, h3) { line-height: 1.15; }",
        ":where(#wrapper) .acme-prose a:not(.btn, .nav-link) { text-decoration: underline; }",
        ":where(#wrapper) .acme-card:has(img, video) { padding: 0; }",
        ":where(#wrapper) .acme-a :where(h1, h2), :where(#wrapper) .acme-b [data-x='a,b'] { color: var(--primary); }",
    ],
)
def test_css_commas_inside_brackets_are_not_separators(css):
    """#459: a comma inside :is(), :not(), :has(), :where() or an attribute value does not split the selector list."""
    assert gc.css_problems(css)[0] == []


@pytest.mark.parametrize(
    ("css", "expected"),
    [
        (":where(#wrapper) .acme-prose :is(h1, h2), h2 { color: var(--primary); }", "'h2' must start with :where"),
        (":where(#wrapper) :is(h1, h2) { color: var(--primary); }", "restyles every"),
    ],
)
def test_css_top_level_selectors_still_checked(css, expected):
    problems, _ = gc.css_problems(css)
    assert any(expected in p for p in problems), problems
