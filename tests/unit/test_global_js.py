"""Unit tests for lib/lda/global_js.py (#140): descriptor rules, script rules and --new."""

import pathlib
import shutil
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "lib"))
from lda import global_js as gj  # noqa: E402

TEMPLATE = pathlib.Path(__file__).resolve().parents[2] / "skills/global-js-creation/templates/global-js"
HAS_NODE = shutil.which("node") is not None
GOOD = """(function () {
	function init() {}
	if (document.readyState === 'loading') { document.addEventListener('DOMContentLoaded', init); } else { init(); }
	Liferay.on('endNavigate', init);
})();
"""


@pytest.fixture
def project(tmp_path):
    target = tmp_path / "liferay" / "client-extensions" / "acme-global-js"
    gj.scaffold(TEMPLATE, target, "acme-global-js", "ACME Global JS")
    return target


def edit(path, old, new):
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")


def test_template_passes_its_own_check(project):
    problems, warnings, erc = gj.project_problems(project)
    assert (problems, erc) == ([], "acme-global-js")
    assert warnings == ([] if HAS_NODE else warnings)


def test_scaffold_renames(project):
    text = "\n".join(p.read_text(encoding="utf-8") for p in project.rglob("*") if p.is_file())
    assert "global-js-template" not in text and "Global JS Template" not in text and "gjt" not in text
    assert "name: ACME Global JS" in text and ".agj-reveal" in text and "agjLoaded" in text


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ("    url: global.*.js", "    urls:\n        -   global.*.js", "one 'url', not a list"),
        ("    type: globalJS", "    type: globalJS\n    scriptLocaton: bottom", "did you mean 'scriptLocation'"),
        ("    type: globalJS", "    type: globalJS\n    scriptLocation: footer", "scriptLocation 'footer'"),
        ("    url: global.*.js", "    url: global.js", "hashify renames global.js"),
        (
            "    scriptElementAttributes:\n        data-senna-track: permanent\n",
            "    scriptElementAttributes: permanent\n",
            "must be a map",
        ),
        ("        into: static", "        into: assets", "assemble block"),
    ],
)
def test_descriptor_rules(project, old, new, expected):
    edit(project / "client-extension.yaml", old, new)
    problems, _, _ = gj.project_problems(project)
    assert any(expected in p for p in problems), problems


def test_async_attribute_warns(project):
    edit(
        project / "client-extension.yaml",
        "        data-senna-track: permanent",
        "        data-senna-track: permanent\n        async: true",
    )
    problems, warnings, _ = gj.project_problems(project)
    assert problems == [] and any("dropped by Liferay" in w for w in warnings)


def test_missing_script(project):
    (project / "assets" / "global.js").unlink()
    problems, _, _ = gj.project_problems(project)
    assert any("no .js file in assets/" in p for p in problems)


PERMANENT = {"data-senna-track": "permanent"}


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("var counter = 0;\n" + GOOD, "top-level declarations"),
        ("function init() {}\n" + GOOD, "top-level declarations"),
        (GOOD.replace("function init() {}", "function init() { fetch('/o/c/claims'); }"), "Liferay.Util.fetch"),
        (GOOD.replace("function init() {}", "function init() { Liferay.Service('/api/jsonws/x'); }"), "/api/jsonws"),
        (GOOD.replace("function init() {}", "function init() { alert('hi'); }"), "alert blocks"),
        (GOOD.replace("Liferay.on('endNavigate', init);", ""), "endNavigate"),
    ],
)
def test_script_rules(code, expected):
    problems, _ = gj.js_problems(code, "global.js", PERMANENT)
    assert any(expected in p for p in problems), problems


def test_module_may_declare_at_top_level():
    code = "const init = () => {};\ndocument.addEventListener('DOMContentLoaded', init);\n"
    assert gj.js_problems(code, "global.js", {"type": "module"})[0] == []


def test_waiting_for_the_page_warns():
    _, warnings = gj.js_problems("(function () { document.title = 'x'; })();", "global.js", {})
    assert any("wait for the page" in w for w in warnings)


@pytest.mark.skipif(not HAS_NODE, reason="Node is not installed")
def test_syntax_error_is_reported():
    problems, _ = gj.js_problems("(function () { if ( })();", "global.js", {})
    assert any("does not parse" in p for p in problems)
