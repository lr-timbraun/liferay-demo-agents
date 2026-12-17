"""Unit tests for the spec-creation skill's check_site_copy_specs.py (#61): a complete scenario passes, and each kind
of problem is reported with its file and line."""

import importlib.util
import pathlib
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "skills/spec-creation/scripts/check_site_copy_specs.py"
SPEC = importlib.util.spec_from_file_location("check_site_copy_specs", SCRIPT)
check = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(check)

FOOTER = """## Demo Requirements
*   None

---

## Additional Instructions

## History
| Revision | Date | Author | Description of Changes |
| :--- | :--- | :--- | :--- |
| **v1.0** | 2026-12-14T10:00:00Z | Site Copy Agent | Initial specification draft |
"""


def front(spec_id, spec_type, title):
    return f"""---
id: {spec_id}
title: {title}
type: {spec_type}
status: Drafted
last_updated: 2026-12-14T10:00:00Z
---

# Specification: {title}

"""


def fragment(key, editable):
    return (
        front(f"SPEC-ACME-FRAGMENT-{key.upper()}", "fragment", key)
        + f"""## Build Target
*   **Output:** `liferay/fragments/acme-copy/{key}/`
*   **Depends on:** design library `ACME_DESIGN`, Style Book `acme-style`

## 1. Identity
*   **Fragment Set:** acme-copy (Acme Copy; description: Copied sections; design library: ACME_DESIGN)
*   **Fragment Key:** {key}
*   **Display Name:** {key}

## 2. Design
*   **Layout:** the literal source markup below, unchanged.
*   **Styling:** the literal source CSS, unchanged.
*   **Visual Reference:** https://www.example.com/

```html
<section class="acme-{key}"><h2 data-lfr-editable-id="{editable}" data-lfr-editable-type="text">Hi</h2></section>
<!-- TODO in the source markup is not a placeholder; neither is [data-x] or see the spec -->
```

## 3. Editables
| Editable ID | Type | Shows | Default Content (site's default language) |
| :--- | :--- | :--- | :--- |
| {editable} | text | Headline | Fresh coffee every morning |

*   **Drop Zones:** None

## 4. Configuration
None

## 5. Data
*   **Source:** None

## 6. Behavior
*   None

"""
        + FOOTER
    )


CONTENT = (
    front("SPEC-ACME-CONTENT-SERVICE", "content-structure", "Acme Service")
    + """## Build Target
*   **Output:** `liferay/content/ACME_SERVICE/`
*   **Depends on:** Space `ACME_SPACE`

## 1. Structure Identity
*   **Structure Name:** Acme Service
*   **Structure ERC:** ACME_SERVICE
*   **Space ERC:** ACME_SPACE, connected to ACME_SITE
*   **URL Separator:** services

## 2. Fields
| Field Name | Label | Type | Required | Translated | Title |
| :--- | :--- | :--- | :--- | :--- | :--- |
| name | Name | text | yes | yes | yes |

## 3. Content Items
| Item ERC | name | Categories / Tags |
| :--- | :--- | :--- |
| ACME_SERVICE_CUPPING | Cupping class | - |

*   **Image Files:** None

## 4. Visibility
*   **Guest View:** yes

"""
    + FOOTER
)

DESIGN = (
    front("SPEC-ACME-SITE-DESIGN", "site-design", "Acme Design")
    + """## Build Target
*   **Output:** `liferay/stylebooks/acme-style/`
*   **Depends on:** ACME_SITE

## 1. Target and Deliverables
*   **Target Site:** Acme (ACME_SITE)
*   **Style Book:** acme-style (Acme Style; design library: ACME_DESIGN)
*   **Global CSS / JS Extensions:** None
*   **Brand Files:** None
*   **Sourced Branding Assets:** liferay/input/branding/

## 2. Extracted Original Brand Assets
| Asset Name | Extracted Value | Description |
| :--- | :--- | :--- |
| Primary | #1d3557 | Buttons and links |

## 3. Design Brief
*   **Aesthetic & Archetype Brief:**
    Strict Copy Mode.
*   **Audience:**
    Coffee lovers.

## 4. Required Coverage
*   **Token Groups:** brand colors
*   **UI Overrides:** None
*   **Constraints:** keep every extracted value

"""
    + FOOTER
)


def page(erc, page_type, structure_rows, dynamic_rows):
    return (
        front(f"SPEC-ACME-PAGE-{erc.upper()}", "page-assembly", erc)
        + f"""## Build Target
*   **Output:** `liferay/specs/pages/{erc}.layout.json`
*   **Depends on:** master page `acme-master`, Style Book `acme-style`

## 1. Page Identity
*   **Page Type:** {page_type}
*   **Site ERC:** ACME_SITE
*   **Page ERC:** {erc}
*   **Page Name:** en-US: {erc}
*   **Master Page ERC:** acme-master
*   **Style Book Key:** acme-style
*   **Global CSS / JS:** None
*   **View Permissions:** everyone

## 2. Page Structure
| Section | Building Blocks (top to bottom) | Content & Styling |
| :--- | :--- | :--- |
{structure_rows}

## 3. Dynamic Content
| Section | Content Structure or Object ERC | Space ERC (CMS content) | Item ERC (single item only) | Fields Shown | Items / Columns |
| :--- | :--- | :--- | :--- | :--- | :--- |
{dynamic_rows}

## 4. Forms
None

"""
        + FOOTER
    )


MASTER = page(
    "acme-master",
    "Master Page",
    "| Header | `acme-header` | Logo |\n| Content | Drop Zone | Page content |\n| Footer | `acme-footer` | Copyright |",
    "| None | - | - | - | - | - |",
)
HOME = page(
    "acme-home",
    "Content Page",
    "| Hero | `acme-hero`, then `BASIC_COMPONENT-separator` | Headline |\n"
    "| Services | Collection Display of `ACME_SERVICE`, card `acme-card` | name -> title |",
    "| Services | ACME_SERVICE | ACME_SPACE | - | name | 3 / 3 columns |",
)

INPUT = (
    front("SPEC-SITE-COPY-ACME", "site-copy", "Acme copy")
    + """## Build Target
*   **Output:** `liferay/specs/site-copy/acme/`
*   **Depends on:** site `ACME_SITE`

## 3. Copy Scope
| Source URL | Target Page ERC | Page Name (per language) | Target Friendly URL |
| :--- | :--- | :--- | :--- |
| https://www.example.com/ | acme-home | en-US: Home | /home |

## 4. Naming
*   **Fragment Set:** acme-copy (Acme Copy)
*   **Master Page ERC:** acme-master
*   **Style Book Key:** acme-style
*   **Spec ID Prefix:** SPEC-ACME-
"""
)


def scenario(tmp_path, **changes):
    """Writes a complete scenario (and its site copy spec next to it); `changes` maps a relative path to new text
    (None deletes the file)."""
    folder = tmp_path / "site-copy" / "acme"
    files = {
        "fragments/acme-header-spec.md": fragment("acme-header", "logo"),
        "fragments/acme-footer-spec.md": fragment("acme-footer", "copyright"),
        "fragments/acme-hero-spec.md": fragment("acme-hero", "title"),
        "fragments/acme-card-spec.md": fragment("acme-card", "title"),
        "content/ACME_SERVICE-spec.md": CONTENT,
        "site-design-spec.md": DESIGN,
        "pages/acme-master-spec.md": MASTER,
        "pages/acme-home-spec.md": HOME,
        "../acme-spec.md": INPUT,
    }
    files.update(changes)
    for name, text in files.items():
        if text is not None:
            path = folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
    return folder


def problems(tmp_path, **changes):
    found, _, _ = check.check(scenario(tmp_path, **changes))
    return found


def line_of(text, needle):
    return next(i for i, line in enumerate(text.splitlines(), 1) if needle in line)


def assert_reported(found, file, line, message):
    expected = f"{file}:{line}: " if line else f"{file}: "
    assert any(p.endswith(message) or message in p for p in found if expected in p), (expected, message, found)


def test_complete_scenario_passes(tmp_path):
    found, drafted, input_doc = check.check(scenario(tmp_path))
    assert found == []
    assert len(drafted) == 8
    assert input_doc is not None and input_doc.path.name == "acme-spec.md"


def test_cli_ok_and_error(tmp_path):
    folder = scenario(tmp_path)
    ok = subprocess.run([sys.executable, str(SCRIPT), str(folder)], capture_output=True, text=True, encoding="utf-8")
    assert ok.returncode == 0, ok.stdout
    assert ok.stdout.startswith("OK: ")
    (folder / "site-design-spec.md").unlink()
    bad = subprocess.run([sys.executable, str(SCRIPT), str(folder)], capture_output=True, text=True, encoding="utf-8")
    assert bad.returncode == 1
    assert "problem(s):" in bad.stdout
    assert "site-design-spec.md: missing" in bad.stdout


def test_missing_section_reported_where_it_belongs(tmp_path):
    text = fragment("acme-hero", "title").replace("## 6. Behavior\n*   None\n\n", "")
    found = problems(tmp_path, **{"fragments/acme-hero-spec.md": text})
    assert_reported(
        found,
        "fragments/acme-hero-spec.md",
        line_of(text, "## Demo Requirements"),
        "missing section '## 6. Behavior' (from fragment-spec.template.md)",
    )


def test_empty_section(tmp_path):
    text = DESIGN.replace("| Primary | #1d3557 | Buttons and links |\n", "").replace(
        "| Asset Name | Extracted Value | Description |\n| :--- | :--- | :--- |\n", ""
    )
    found = problems(tmp_path, **{"site-design-spec.md": text})
    line = line_of(text, "## 2. Extracted")
    assert_reported(found, "site-design-spec.md", line, "section '## 2. Extracted Original Brand Assets' is empty")


def test_empty_additional_instructions_is_fine(tmp_path):
    assert "Additional Instructions" not in "\n".join(problems(tmp_path))


def test_section_order(tmp_path):
    text = CONTENT.replace("## 4. Visibility\n*   **Guest View:** yes\n\n", "").replace(
        "## 2. Fields", "## 4. Visibility\n*   **Guest View:** yes\n\n## 2. Fields"
    )
    found = problems(tmp_path, **{"content/ACME_SERVICE-spec.md": text})
    assert_reported(found, "content/ACME_SERVICE-spec.md", line_of(text, "## 4. Visibility"), "must come after")


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        (
            "*   **Layout:** the literal source markup below, unchanged.",
            "*   **Layout:** [Structure per viewport]",
            "[Structure per viewport]",
        ),
        ("last_updated: 2026-12-14T10:00:00Z", "last_updated: YYYY-MM-DDTHH:MM:SSZ", "YYYY-MM-DD"),
        ("*   **Source:** None", "*   **Source:** TBD", "TBD"),
    ],
)
def test_placeholders(tmp_path, old, new, message):
    text = fragment("acme-hero", "title").replace(old, new, 1)
    found = problems(tmp_path, **{"fragments/acme-hero-spec.md": text})
    assert_reported(found, "fragments/acme-hero-spec.md", line_of(text, new), f"template placeholder {message}")


def test_template_row_left(tmp_path):
    text = DESIGN.replace(
        "| Primary | #1d3557 | Buttons and links |", "| [Asset Name] | [Extracted Value] | [Description] |"
    )
    found = problems(tmp_path, **{"site-design-spec.md": text})
    assert_reported(found, "site-design-spec.md", line_of(text, "[Asset Name]"), "not replaced")


@pytest.mark.parametrize(
    "reference",
    [
        "Show the texts from DEMO_PLAN.md.",
        "As in IMPLEMENTATION_PLAN, step 4.",
        "Matches storyboard step 3.",
        "See the hero spec for the texts.",
        "The card follows [the card spec](../fragments/acme-card-spec.md).",
        "Same headline as SPEC-ACME-PAGE-ACME-HOME.",
    ],
)
def test_references_to_other_documents(tmp_path, reference):
    text = fragment("acme-hero", "title").replace("*   None\n\n## Demo", f"*   {reference}\n\n## Demo")
    found = problems(tmp_path, **{"fragments/acme-hero-spec.md": text})
    assert_reported(found, "fragments/acme-hero-spec.md", line_of(text, reference), "a spec is self-contained")


def test_fenced_code_is_not_checked(tmp_path):
    # The fragments carry 'TODO', '[data-x]' and 'see the spec' inside their fenced source markup.
    assert problems(tmp_path) == []


def test_missing_fragment_spec(tmp_path):
    found = problems(tmp_path, **{"fragments/acme-card-spec.md": None})
    assert_reported(
        found,
        "pages/acme-home-spec.md",
        line_of(HOME, "Collection Display"),
        "fragment 'acme-card', which has no fragment spec",
    )


def test_fragment_key_without_backticks(tmp_path):
    text = HOME.replace("| Hero | `acme-hero`, then `BASIC_COMPONENT-separator` |", "| Hero | acme-hero |")
    found = problems(tmp_path, **{"pages/acme-home-spec.md": text})
    assert_reported(found, "pages/acme-home-spec.md", line_of(text, "| Hero |"), "names no fragment key in backticks")


def test_missing_content_structure_spec(tmp_path):
    found = problems(tmp_path, **{"content/ACME_SERVICE-spec.md": None})
    assert_reported(
        found,
        "pages/acme-home-spec.md",
        line_of(HOME, "Collection Display"),
        "'ACME_SERVICE', which has no content spec",
    )
    assert_reported(
        found, "pages/acme-home-spec.md", line_of(HOME, "| ACME_SPACE |"), "Dynamic Content names content structure"
    )


def test_missing_site_design_spec(tmp_path):
    found = problems(tmp_path, **{"site-design-spec.md": None})
    assert_reported(found, "site-design-spec.md", None, "missing: the scenario needs its site design spec")


def test_wrong_style_book_and_master(tmp_path):
    text = HOME.replace("**Style Book Key:** acme-style", "**Style Book Key:** other-style").replace(
        "**Master Page ERC:** acme-master", "**Master Page ERC:** other-master"
    )
    found = problems(tmp_path, **{"pages/acme-home-spec.md": text})
    assert_reported(
        found, "pages/acme-home-spec.md", line_of(text, "other-style"), "is not the site design spec's Style Book"
    )
    assert_reported(found, "pages/acme-home-spec.md", line_of(text, "other-master"), "has no master page spec")


def test_missing_master_page(tmp_path):
    found = problems(tmp_path, **{"pages/acme-master-spec.md": None})
    assert_reported(found, "pages", None, "missing: the scenario needs one master page spec")


def test_copy_scope_and_naming(tmp_path):
    text = INPUT.replace(
        "| https://www.example.com/ | acme-home |",
        "| https://www.example.com/about | acme-about | en-US: About | /about |\n| https://www.example.com/ | acme-home |",
    ).replace("**Fragment Set:** acme-copy", "**Fragment Set:** other-set")
    found = problems(tmp_path, **{"../acme-spec.md": text})
    assert_reported(found, "acme-spec.md", line_of(text, "acme-about"), "Copy Scope page 'acme-about' has no page spec")
    assert_reported(
        found, "fragments/acme-hero-spec.md", line_of(fragment("acme-hero", "t"), "Fragment Set"), "is not 'other-set'"
    )


def test_wrong_folder_and_duplicates(tmp_path):
    found = problems(tmp_path, **{"pages/acme-hero-spec.md": fragment("acme-hero", "title")})
    assert_reported(found, "pages/acme-hero-spec.md", 4, "a fragment spec belongs in fragments/")
    assert_reported(found, "pages/acme-hero-spec.md", 2, "spec id 'SPEC-ACME-FRAGMENT-ACME-HERO' is also defined")


def test_lowercase_item_and_structure_ercs(tmp_path):
    """deploy_content.py --check refuses them, so the agent would rename them away from what pages reference (#295)."""
    text = CONTENT.replace("| ACME_SERVICE_CUPPING |", "| acme-service-cupping |")
    found = problems(tmp_path, **{"content/ACME_SERVICE-spec.md": text})
    assert_reported(
        found,
        "content/ACME_SERVICE-spec.md",
        line_of(text, "| acme-service-cupping |"),
        "Item ERC 'acme-service-cupping'",
    )
    text = CONTENT.replace("**Structure ERC:** ACME_SERVICE", "**Structure ERC:** `Acme_Service`")
    found = problems(tmp_path, **{"content/ACME_SERVICE-spec.md": text})
    assert_reported(
        found, "content/ACME_SERVICE-spec.md", line_of(text, "Structure ERC"), "Structure ERC 'Acme_Service'"
    )


def test_no_front_matter(tmp_path):
    found = problems(tmp_path, **{"fragments/notes.md": "# Notes\n"})
    assert_reported(found, "fragments/notes.md", 1, "has no front matter")


def test_fields_and_columns_exist_in_templates():
    """The labels and table columns the script reads must still be in the spec-creation templates."""
    templates = check.load_templates()
    for spec_type, labels in check.FIELDS.items():
        text = (ROOT / "skills/spec-creation/templates" / templates[spec_type].name).read_text(encoding="utf-8")
        for label in labels:
            assert f"**{label}" in text, (spec_type, label)
    for spec_type, columns in check.COLUMNS.items():
        doc = check.Doc(
            pathlib.Path("t"),
            (ROOT / "skills/spec-creation/templates" / templates[spec_type].name).read_text(encoding="utf-8"),
        )
        for section, column in columns.items():
            assert doc.table(section, column), (spec_type, section, column)
    for spec_type in check.DRAFTED_TYPES | {check.INPUT_TYPE}:
        assert spec_type in templates
