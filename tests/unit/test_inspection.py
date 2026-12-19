"""Unit tests for the read-only inspect script (lib/lda/inspection.py, scripts/inspect_state.py, #407).

A fake client answers GET requests from recorded responses (shapes as Liferay 2026.q4 returns them) and fails on
anything else, so the tests also prove that the script only reads.
"""

import subprocess
import sys
from pathlib import Path

import pytest

from lda import inspection

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "inspect_state.py"

SITES = "/o/headless-admin-site/v1.0/sites"
SPACES = "/o/headless-asset-library/v1.0/asset-libraries"
OBJECTS = "/o/object-admin/v1.0/object-definitions"

HERO = {
    "type": "BasicFragment",
    "fragmentInstance": {"fragmentReference": {"externalReferenceCode": "acme-hero", "fragmentReferenceType": "x"}},
}
HEADING = {
    "type": "BasicFragment",
    "fragmentInstance": {"fragmentReference": {"defaultFragmentKey": "BASIC_COMPONENT-heading"}},
}
MENU = {
    "type": "Widget",
    "widgetInstance": {"widgetName": "com_liferay_site_navigation_menu_web_portlet_SiteNavigationMenuPortlet"},
}
HOME = {
    "externalReferenceCode": "acme-home",
    "name_i18n": {"en_US": "Home"},
    "friendlyUrlPath_i18n": {"en_US": "/home"},
    "type": "ContentPage",
    "dateModified": "2026-12-18T10:00:00Z",
    "pageSpecifications": [
        {
            "externalReferenceCode": "acme-home",
            "status": "Approved",
            "settings": {"masterPageItemExternalReference": {"externalReferenceCode": "acme-master"}},
            "pageExperiences": [
                {
                    "pageElements": [
                        {
                            "externalReferenceCode": "c1",
                            "pageElementDefinition": {"type": "Container"},
                            "pageElements": [
                                {"externalReferenceCode": "hero", "pageElementDefinition": HERO},
                                {"externalReferenceCode": "title", "pageElementDefinition": HEADING},
                            ],
                        },
                        {"externalReferenceCode": "menu", "pageElementDefinition": MENU},
                    ]
                }
            ],
        },
        {"externalReferenceCode": "acme-home-draft", "status": "Draft", "pageExperiences": []},
    ],
}

RESPONSES = {
    f"{SITES}/ACME": {"id": 1, "name": "Acme", "friendlyUrlPath": "/acme", "externalReferenceCode": "ACME"},
    f"{SITES}/ACME/site-pages?pageSize=500": {"items": [HOME], "totalCount": 1},
    f"{SITES}/ACME/master-pages?pageSize=500": {"items": [{"externalReferenceCode": "acme-master"}], "totalCount": 1},
    f"{SITES}/ACME/site-pages/acme-home": HOME,
    f"{SITES}/ACME/site-pages/acme-home?nestedFields=pageSpecifications": HOME,
    f"{SPACES}?pageSize=500": {
        "items": [
            {"externalReferenceCode": "ACME_NEWS", "name": "News", "type": "Space"},
            {"externalReferenceCode": "ACME_DESIGN", "name": "Design", "type": "DesignLibrary"},
        ]
    },
    f"{SPACES}/ACME_NEWS/connected-sites?pageSize=500": {"items": [{"externalReferenceCode": "ACME"}]},
    f"{SPACES}/ACME_DESIGN/connected-sites?pageSize=500": {"items": [{"externalReferenceCode": "ACME"}]},
    f"{SPACES}/ACME_NEWS": {"id": 7, "name": "News", "type": "Space", "externalReferenceCode": "ACME_NEWS"},
    f"{SPACES}/ACME_DESIGN": {"id": 8, "siteId": 9, "name": "Design", "type": "DesignLibrary"},
    f"{OBJECTS}?filter=objectFolderExternalReferenceCode%20eq%20%27L_CMS_CONTENT_STRUCTURES%27&pageSize=500": {
        "items": [
            {"externalReferenceCode": "ACME_ARTICLE", "name": "Article", "restContextPath": "/o/c/articles"},
            {"externalReferenceCode": "L_BASIC", "name": "Basic", "restContextPath": "/o/c/basic", "system": True},
        ]
    },
    "/o/c/articles/scopes/ACME_NEWS?pageSize=1": {"items": [{}], "totalCount": 3},
    "/o/headless-admin-taxonomy/v1.0/asset-libraries/7/taxonomy-vocabularies?pageSize=500": {
        "items": [{"name": "Topics"}]
    },
    f"{OBJECTS}/by-external-reference-code/ACME_ARTICLE": {
        "externalReferenceCode": "ACME_ARTICLE",
        "name": "Article",
        "status": {"label": "approved"},
        "scope": "company",
        "restContextPath": "/o/c/articles",
    },
    "/o/c/articles?pageSize=1": {"items": [{}], "totalCount": 12},
    "/o/headless-admin-fragment/v1.0/design-libraries/ACME_DESIGN/fragment-sets?pageSize=500": {
        "items": [{"key": "acme", "name": "Acme"}]
    },
    "/o/headless-admin-site/v1.0/design-libraries/ACME_DESIGN/style-books?pageSize=500": {"items": [{"key": "acme"}]},
    "/o/headless-admin-site/v1.0/design-libraries/ACME_DESIGN/display-page-templates?pageSize=500": {"items": []},
    "/o/headless-admin-user/v1.0/user-accounts?filter=emailAddress%20eq%20%27ann%40acme.example%27&pageSize=2": {
        "items": [
            {
                "id": 5,
                "name": "Ann Lee",
                "emailAddress": "ann@acme.example",
                "alternateName": "ann",
                "roleBriefs": [{"name": "Editor"}],
                "siteBriefs": [{"name": "Acme"}],
            }
        ]
    },
}

JSONWS = {
    "fragment.fragmentcollection/get-fragment-collections": [
        {"fragmentCollectionKey": "acme", "fragmentCollectionId": 11}
    ],
    "fragment.fragmententry/get-fragment-entries": [
        {"fragmentEntryKey": "acme-hero"},
        {"fragmentEntryKey": "acme-card"},
    ],
}


class FakeLiferay:
    def __init__(self, responses=RESPONSES):
        self.responses = responses
        self.paths = []

    def get(self, path):
        self.paths.append(path)
        if path in self.responses:
            return 200, self.responses[path]
        return 404, {"status": "NOT_FOUND"}

    def request(self, method, path, *args, **kwargs):  # pragma: no cover - fails the test if reached
        raise AssertionError(f"inspect must only read, but sent {method} {path}")


def call(method, **params):
    return JSONWS.get(method, [])


def test_site_lists_pages_masters_and_connections():
    text = "\n".join(inspection.site(FakeLiferay(), "ACME"))
    assert "site ACME: id 1, 'Acme', /web/acme" in text
    assert "/home  acme-home  ContentPage  'Home'" in text
    assert "master pages: acme-master" in text
    assert "connected Space: ACME_NEWS" in text and "connected design library: ACME_DESIGN" in text


def test_a_missing_item_is_an_answer():
    assert inspection.site(FakeLiferay(), "NOPE") == ["site NOPE: not found (HTTP 404)"]


@pytest.mark.parametrize("ref", ["acme-home", "/home", "home"])
def test_page_by_erc_or_friendly_url(ref):
    lines = inspection.page(FakeLiferay(), "ACME", ref)
    text = "\n".join(lines)
    assert lines[0].startswith("content page acme-home in site ACME: 'Home', /home")
    assert "master page: acme-master" in text
    assert "BasicFragment acme-hero (ERC hero)" in text
    assert "BasicFragment BASIC_COMPONENT-heading (ERC title)" in text
    assert "Widget SiteNavigationMenuPortlet (ERC menu)" in text
    assert "acme-home-draft" not in text  # the draft is left out
    assert "Container" not in text  # layout elements are not listed


def test_utility_page():
    login = {"name": "Sign In", "type": "Login", "markedAsDefault": True, "pageSpecifications": []}
    responses = {**RESPONSES, f"{SITES}/ACME/utility-pages/acme-login?nestedFields=pageSpecifications": login}
    line = inspection.page(FakeLiferay(responses), "ACME", "acme-login")[0]
    assert line.startswith("utility page acme-login in site ACME: 'Sign In' (Login, the default)")


def test_unknown_page():
    assert "not found" in inspection.page(FakeLiferay(), "ACME", "/nowhere")[0]


def test_space_counts_items_per_structure_and_skips_system_ones():
    text = "\n".join(inspection.space(FakeLiferay(), "ACME_NEWS"))
    assert "structure ACME_ARTICLE 'Article': 3 items" in text
    assert "L_BASIC" not in text
    assert "vocabularies: 'Topics'" in text


def test_object_counts_entries():
    text = "\n".join(inspection.object_definition(FakeLiferay(), "ACME_ARTICLE"))
    assert "approved, scope company" in text and "entries: 12" in text


def test_library_lists_fragment_keys_and_style_books():
    text = "\n".join(inspection.library(FakeLiferay(), "ACME_DESIGN", call))
    assert "fragment set acme 'Acme': acme-hero, acme-card" in text
    assert "Style Books: acme" in text


def test_fragment_found_and_missing():
    assert (
        "deployed in design library ACME_DESIGN"
        in inspection.fragment(FakeLiferay(), "ACME_DESIGN", "acme-hero", call)[0]
    )
    assert "not found" in inspection.fragment(FakeLiferay(), "ACME_DESIGN", "acme-footer", call)[0]


def test_user_by_email():
    text = "\n".join(inspection.user(FakeLiferay(), "ann@acme.example"))
    assert "user 5: Ann Lee <ann@acme.example>, screen name ann" in text
    assert "roles: Editor" in text and "sites: Acme" in text


PLAN = """# Implementation Plan

## Tasks

- [x] **Task 1:** Home page
  * *Spec:* `SPEC-PAGE-HOME` (`liferay/specs/pages/home.md`)
  * *Status:* Completed
- [ ] **Task 2:** Article structure
  * *Spec:* `SPEC-CONTENT-ARTICLE`
  * *Status:* Planned
- [ ] **Task 3:** Hero fragment
  * *Spec:* `SPEC-FRAGMENT-HERO` (`liferay/specs/fragments/hero.md`)
  * *Status:* Planned
- [ ] **Task 4:** Approval workflow
  * *Spec:* `SPEC-WORKFLOW-APPROVAL` (`liferay/specs/workflows/approval.md`)
  * *Status:* Planned
"""

SPEC_FILES = {
    "pages/home.md": "---\nid: SPEC-PAGE-HOME\n---\n## 1. Page Identity\n*   **Site ERC:** ACME\n*   **Page ERC:** acme-home\n",
    "content/article.md": "---\nid: SPEC-CONTENT-ARTICLE\n---\n*   **Structure ERC:** `ACME_ARTICLE`\n*   **Space ERC:** ACME_NEWS, connected to ACME\n",
    "fragments/hero.md": "# SPEC-FRAGMENT-HERO\n*   **Fragment Set:** acme (Acme; design library: ACME_DESIGN)\n*   **Fragment Key:** `acme-hero`\n",
    "workflows/approval.md": "---\nid: SPEC-WORKFLOW-APPROVAL\n---\n*   **ERC:** ACME_APPROVAL\n",
}


@pytest.fixture
def workspace(tmp_path):
    specs = tmp_path / "liferay" / "specs"
    for name, text in SPEC_FILES.items():
        (specs / name).parent.mkdir(parents=True, exist_ok=True)
        (specs / name).write_text(text, encoding="utf-8")
    (specs / "IMPLEMENTATION_PLAN.md").write_text(PLAN, encoding="utf-8")
    (specs / "changes").mkdir()
    (specs / "changes" / "SPEC-FRAGMENT-HERO-01.md").write_text("Component: acme-hero\n", encoding="utf-8")
    tests = tmp_path / "liferay" / "tests"
    tests.mkdir()
    (tests / "scene-01.json").write_text('{"steps": [{"target": "acme-hero button"}]}\n', encoding="utf-8")
    return tmp_path


def test_task_answers_whether_its_page_is_deployed(workspace):
    lines = inspection.task(FakeLiferay(), workspace, "1", call)
    assert lines[0] == "Task 1: Home page [Completed], spec SPEC-PAGE-HOME"
    assert "  spec file: liferay/specs/pages/home.md" in lines
    assert any(line.startswith("  content page acme-home in site ACME") for line in lines)


def test_task_finds_a_spec_without_a_path_in_the_plan(workspace):
    text = "\n".join(inspection.task(FakeLiferay(), workspace, "SPEC-CONTENT-ARTICLE", call))
    assert "spec file: liferay/specs/content/article.md" in text
    assert "object ACME_ARTICLE" in text and "items in Space ACME_NEWS: 3" in text


def test_task_for_a_fragment(workspace):
    text = "\n".join(inspection.task(FakeLiferay(), workspace, "Task 3", call))
    assert "fragment acme-hero: deployed in design library ACME_DESIGN" in text


def test_task_without_a_live_check_names_its_identifiers(workspace):
    text = "\n".join(inspection.task(FakeLiferay(), workspace, "4", call))
    assert "no live check for this kind of spec" in text and "erc: ACME_APPROVAL" in text


def test_unknown_task(workspace):
    with pytest.raises(inspection.InspectError, match="unknown task"):
        inspection.task(FakeLiferay(), workspace, "9", call)


def test_refs_finds_specs_change_files_and_scenes(workspace):
    lines = inspection.refs(workspace, "acme-hero")
    assert lines[0] == "acme-hero: 3 mentions in 3 files"
    assert "liferay/specs/fragments/hero.md:3: *   **Fragment Key:** `acme-hero`" in lines
    assert any(line.startswith("liferay/specs/changes/SPEC-FRAGMENT-HERO-01.md:1:") for line in lines)
    assert any(line.startswith("liferay/tests/scene-01.json:1:") for line in lines)


def test_refs_matches_whole_identifiers_only(workspace):
    assert inspection.refs(workspace, "acme")[0].startswith("acme: ")  # the set name in hero.md
    assert "mentioned in no spec" in inspection.refs(workspace, "acme-her")[0]


def test_refs_runs_without_liferay(workspace):
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "refs", "ACME_NEWS"],
        cwd=workspace,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert "liferay/specs/content/article.md:5:" in result.stdout


def test_task_outside_a_workspace_fails_clearly(tmp_path):
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "task", "1"], cwd=tmp_path, capture_output=True, text=True, timeout=60
    )
    assert result.returncode == 1 and "IMPLEMENTATION_PLAN.md" in result.stderr
