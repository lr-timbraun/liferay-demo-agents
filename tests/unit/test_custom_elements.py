"""Unit tests for lib/lda/custom_elements.py and the descriptor reader (#32): --check rules and --new."""

import pathlib
import sys
import zipfile

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "lib"))
from lda import client_extensions as cx  # noqa: E402
from lda import custom_elements as ce  # noqa: E402

TEMPLATE = pathlib.Path(__file__).resolve().parents[2] / "skills/create-custom-element/templates/react-custom-element"


@pytest.fixture
def project(tmp_path):
    target = tmp_path / "liferay" / "client-extensions" / "acme-claim-tracker"
    ce.scaffold(TEMPLATE, target, "acme-claim-tracker", "ACME Claim Tracker")
    return target


def edit(path, old, new):
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")


def test_template_passes_its_own_check(project):
    problems, entries = ce.project_problems(project)
    assert problems == []
    assert list(entries) == ["acme-claim-tracker"]


def test_scaffold_replaces_every_template_name(project):
    text = "\n".join(p.read_text(encoding="utf-8") for p in project.rglob("*") if p.is_file())
    assert "custom-element-template" not in text
    assert "Custom Element Template" not in text
    assert "class AcmeClaimTracker extends HTMLElement" in text
    assert "name: ACME Claim Tracker" in text


@pytest.mark.parametrize("name", ["tracker", "Acme-Tracker", "acme_tracker", "acme--x", "-acme"])
def test_scaffold_refuses_bad_names(tmp_path, name):
    with pytest.raises(ValueError):
        ce.scaffold(TEMPLATE, tmp_path / name, name)


def test_scaffold_refuses_an_existing_project(project):
    with pytest.raises(ValueError, match="already exists"):
        ce.scaffold(TEMPLATE, project, "acme-claim-tracker")


def test_wrong_yaml_key_is_named_with_a_suggestion(project):
    edit(project / "client-extension.yaml", "    cssURLs:", "    cssUrls:")
    problems, _ = ce.project_problems(project)
    assert any("unknown key 'cssUrls'" in p and "did you mean 'cssURLs'" in p for p in problems)


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ("        -   index.*.js", "        -   static/index.*.js", "without the 'static/' prefix"),
        ("    htmlElementName: acme-claim-tracker", "    htmlElementName: tracker", "htmlElementName 'tracker'"),
        ("    useESM: true", "    useESM: false", "useESM: true"),
        ("    properties:\n        heading:", "    properties:\n        -   heading=", "'properties' must be a map"),
        ("    name: ACME Claim Tracker\n", "", "'name' is required"),
        ("    portletCategoryName:", "    panelAppOrder: 700\n    portletCategoryName:", "only take effect together"),
        ("        into: static", "        into: assets", "assemble block"),
        ("acme-claim-tracker:\n", "Acme_Claim:\n", "the ERC"),
    ],
)
def test_yaml_rules(project, old, new, expected):
    edit(project / "client-extension.yaml", old, new)
    problems, _ = ce.project_problems(project)
    assert any(expected in p for p in problems), problems


def test_mixed_group_is_refused(project):
    (project / "client-extension.yaml").write_text(
        (project / "client-extension.yaml").read_text(encoding="utf-8")
        + "acme-action:\n    resourcePath: /x\n    type: objectAction\n",
        encoding="utf-8",
    )
    problems, _ = ce.project_problems(project)
    assert any("can't share a project" in p for p in problems)


def test_missing_files(project):
    (project / "package.json").unlink()
    (project / "src" / "index.jsx").unlink()
    problems, _ = ce.project_problems(project)
    assert any("package.json is missing" in p for p in problems)
    assert any("customElements.define" in p for p in problems)


@pytest.mark.parametrize(
    ("file", "old", "new", "expected"),
    [
        ("src/App.jsx", "Liferay.Util.fetch('/o/", "fetch('/o/", "use Liferay.Util.fetch"),
        ("src/index.jsx", "this.root.unmount();", "", "unmount the React root"),
        (
            "src/index.jsx",
            "const ELEMENT_NAME = 'acme-claim-tracker';",
            "const ELEMENT_NAME = 'x-y';",
            "does not appear",
        ),
        ("src/index.jsx", "const ATTRIBUTES = ['heading'];", "const ATTRIBUTES = [];", "property 'heading'"),
        # whatever esbuild version the template pins (#627): react-scripts goes in before it
        ("package.json", '"esbuild": ', '"react-scripts": "5.0.1",\n    "esbuild": ', "react-scripts"),
    ],
)
def test_source_rules(project, file, old, new, expected):
    edit(project / file, old, new)
    if "heading" in expected:
        edit(project / "src" / "App.jsx", "{heading}", "{title}")
        edit(project / "src" / "App.jsx", "heading ||", "title ||")
        edit(project / "src" / "App.jsx", "t('heading')", "t('title')")
    problems, _ = ce.project_problems(project)
    assert any(expected in p for p in problems), problems


def test_bundle_rules(tmp_path):
    entries = {"acme-claim-tracker": {"htmlElementName": "acme-claim-tracker"}}
    good = tmp_path / "good.zip"
    with zipfile.ZipFile(good, "w") as archive:
        archive.writestr("static/index.1.js", "import r from'react';customElements.define('acme-claim-tracker',X)")
    assert ce.bundle_problems(good, entries) == []
    bad = tmp_path / "bad.zip"
    with zipfile.ZipFile(bad, "w") as archive:
        archive.writestr("static/index.1.js", f"var {ce.BUNDLED_REACT}=1;if(process.env.NODE_ENV){{}}")
    problems = ce.bundle_problems(bad, entries)
    assert any("contains React itself" in p for p in problems)
    assert any("process.env" in p for p in problems)
    assert any("doesn't define 'acme-claim-tracker'" in p for p in problems)


def test_read_descriptor_shapes():
    text = """assemble:
    -   from: build/static
        hashify: index.*
        into: static
    -   include:
            -   "*.py"
            -   LCP.json
acme-x:
    # a comment
    name: 'ACME X'
    properties:
        heading: Hello: world
    urls:
        -   index.*.js
    type: customElement
"""
    parsed = cx.read_descriptor(text)
    assert parsed["assemble"] == [
        {"from": "build/static", "hashify": "index.*", "into": "static"},
        {"include": ["*.py", "LCP.json"]},
    ]
    assert parsed["acme-x"] == {
        "name": "ACME X",
        "properties": {"heading": "Hello: world"},
        "urls": ["index.*.js"],
        "type": "customElement",
    }


def test_read_descriptor_rejects_garbage():
    with pytest.raises(ValueError):
        cx.read_descriptor("acme-x:\n    no colon here\n")


# ---- Direct microservice calls need a reason in the spec (#233) ---------------------------------------------------


def element_calling_a_microservice(tmp_path, spec_text=None, spec_name="acme-quote-spec.md"):
    project = tmp_path / "liferay" / "client-extensions" / "acme-quote"
    (project / "src").mkdir(parents=True)
    (project / "src" / "App.jsx").write_text(
        "import {FromUserAgentApplication} from '@liferay/oauth2-provider-web/client';\n", encoding="utf-8"
    )
    if spec_text is not None:
        specs = tmp_path / "liferay" / "specs" / "client-extensions"
        specs.mkdir(parents=True)
        (specs / spec_name).write_text(spec_text, encoding="utf-8")
    return project


def test_direct_call_without_a_spec_warns(tmp_path):
    project = element_calling_a_microservice(tmp_path)
    [warning] = ce.direct_call_warnings(tmp_path, project)
    assert "no spec client-extensions/acme-quote-spec.md" in warning


def test_direct_call_without_a_reason_warns(tmp_path):
    project = element_calling_a_microservice(tmp_path, "### 4. Data and API Calls\nGET /quotes\n")
    [warning] = ce.direct_call_warnings(tmp_path, project)
    assert "acme-quote-spec.md gives no Direct Call Reason" in warning


@pytest.mark.parametrize("spec_name", ["acme-quote-spec.md", "acme-quote.md"])
def test_direct_call_with_a_reason_is_quiet(tmp_path, spec_name):
    text = "*   **Direct Call Reason:** the quote is shown, not stored; pricing rules are confidential.\n"
    project = element_calling_a_microservice(tmp_path, text, spec_name)
    assert ce.direct_call_warnings(tmp_path, project) == []


def test_element_without_a_microservice_call_is_quiet(tmp_path):
    project = tmp_path / "liferay" / "client-extensions" / "acme-board"
    (project / "src").mkdir(parents=True)
    (project / "src" / "App.jsx").write_text("Liferay.Util.fetch('/o/c/tickets');\n", encoding="utf-8")
    assert ce.direct_call_warnings(tmp_path, project) == []
