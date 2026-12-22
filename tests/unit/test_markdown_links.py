"""Unit tests for lib/lda/markdown_links.py, the audit's "Markdown links" check (#59).

The expected anchors were read from GitHub's rendering of README.md and CONTRIBUTING.md on 2026-12-11.
"""

import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))
from lda import markdown_links as ml  # noqa: E402


@pytest.mark.parametrize(
    ("heading", "anchor"),
    [
        ("Liferay Demo Agent Framework", "liferay-demo-agent-framework"),
        ("ℹ️ About this project", "ℹ️-about-this-project"),  # the emoji is a letter, its selector a mark
        ("🚀 Key Features", "-key-features"),  # this emoji is a symbol: removed, the space stays
        ("🛠️ Project Setup & Prerequisites", "️-project-setup--prerequisites"),
        ("Installation & Linking", "installation--linking"),
        ("1. Verification", "1-verification"),
        ("Phase 2: Implementation (Delegation & Deployment)", "phase-2-implementation-delegation--deployment"),
        ("`code` and **bold** [a link](x.md)", "code-and-bold-a-link"),
        ("snake_case and kebab-case", "snake_case-and-kebab-case"),
        ("Ünïcode Wörds", "ünïcode-wörds"),
    ],
)
def test_slug_follows_github(heading, anchor):
    assert ml.slug(heading) == anchor


def test_anchors_number_repeated_headings_and_include_html_anchors():
    text = '# Title\n\n## Repeat\n\n## Repeat\n\n## Repeat\n\n<a id="Custom-Spot"></a>\n'
    assert ml.anchors(text) == {"title", "repeat", "repeat-1", "repeat-2", "custom-spot"}


def test_anchors_ignore_headings_in_code_fences():
    text = "# Real\n\n```bash\n# a comment, not a heading\n```\n\n~~~\n## Also not\n~~~\n"
    assert ml.anchors(text) == {"real"}


def test_setext_headings_count():
    assert ml.anchors("Title\n=====\n\nSection\n-------\n") == {"title", "section"}


def test_links_skip_code_and_include_reference_definitions():
    text = (
        "See [a](a.md#Part) and ![img](img.png).\n"
        "Not a link: `[x](missing.md)`.\n"
        "```\n[y](missing.md)\n```\n"
        "[ref]: other.md#top\n"
    )
    assert list(ml.links(text)) == [(1, "a.md#Part"), (1, "img.png"), (6, "other.md#top")]


def test_split_target_decodes_and_lowercases_the_anchor():
    assert ml.split_target("guide.md#Some%20Part") == ("guide.md", "some part")
    assert ml.split_target("#local") == ("", "local")
    assert ml.split_target("file.md") == ("file.md", "")


@pytest.mark.parametrize("target", ["https://example.com", "mailto:a@example.com", "http://x"])
def test_external_targets(target):
    assert ml.is_external(target)


def test_relative_targets_are_not_external():
    assert not ml.is_external("docs/guide.md#part")
    assert not ml.is_external("#part")
