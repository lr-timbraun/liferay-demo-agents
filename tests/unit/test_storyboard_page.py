"""Unit tests for skills/demo-planning/scripts/build_storyboard_page.py (#284): both pages carry the
claude:search meta tag right after <title>, escaped, and a rebuild keeps it."""

import os
import pathlib
import re
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "skills" / "demo-planning" / "scripts" / "build_storyboard_page.py"
PLAN = ROOT / "tests" / "unit" / "fixtures" / "DEMO_PLAN.md"
sys.path.insert(0, str(SCRIPT.parent))
import build_storyboard_page as page  # noqa: E402

META = re.compile(r'<title>[^<]*</title>\n<meta name="claude:search" content="([^"]+)">')


def build(workspace):
    specs = workspace / "liferay" / "specs"
    specs.mkdir(parents=True, exist_ok=True)
    shutil.copy(PLAN, specs / "DEMO_PLAN.md")
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    result = subprocess.run(
        [sys.executable, str(SCRIPT)], cwd=workspace, capture_output=True, text=True, encoding="utf-8", env=env
    )
    assert result.returncode == 0, result.stdout + result.stderr
    return [
        (specs / name).read_text(encoding="utf-8") for name in ("DEMO_STORYBOARD.html", "DEMO_STORYBOARD.share.html")
    ]


def test_both_pages_carry_the_search_meta_after_the_title(tmp_path):
    for html in build(tmp_path):
        match = META.search(html)
        assert match, "no claude:search meta right after <title>"
        assert match.group(1).startswith("Presenter storyboard of the Liferay demo Acme Industries Claims. ")
        assert "2 scenes in 5 click-by-click steps" in match.group(1)


def test_rebuild_keeps_the_search_meta(tmp_path):
    first = build(tmp_path)
    second = build(tmp_path)
    assert [META.search(h).group(1) for h in first] == [META.search(h).group(1) for h in second]


def test_search_description_is_escaped_and_plain():
    data = {"title": 'Claims & "Quotes" <Demo>', "scenes": [{"steps": [{}]}]}
    text = page.escape(page.search_description(data))
    assert "&amp;" in text and "&quot;" in text and "&lt;" in text
    assert '"' not in text and "<" not in text
    assert "1 scene in 1 click-by-click step," in page.search_description(data)
