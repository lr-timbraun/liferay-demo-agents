"""Unit tests for the source hash a microservice deployment records (#300)."""

import pathlib
import sys
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "lib"))
from lda import microservices as ms  # noqa: E402


def project(tmp_path):
    root = tmp_path / "acme-actions"
    (root / "src").mkdir(parents=True)
    (root / "app.py").write_text("print('v1')\n", encoding="utf-8")
    (root / "src" / "Main.java").write_text("class Main {}\n", encoding="utf-8")
    return root


def test_hash_changes_with_the_code(tmp_path):
    root = project(tmp_path)
    before = ms.source_hash(root)
    assert ms.source_hash(root) == before
    (root / "app.py").write_text("print('v2')\n", encoding="utf-8")
    assert ms.source_hash(root) != before


def test_hash_ignores_build_output_and_line_endings(tmp_path):
    root = project(tmp_path)
    before = ms.source_hash(root)
    for folder in ("build", "dist", ".gradle", "bin", "__pycache__", "node_modules"):
        (root / folder).mkdir()
        (root / folder / "x.bin").write_bytes(b"output")
    (root / ms.SOURCE_HASH_FILE).write_text("old\n", encoding="utf-8")
    assert ms.source_hash(root) == before
    (root / "app.py").write_bytes(b"print('v1')\r\n")
    assert ms.source_hash(root) == before


def test_hash_sees_a_renamed_file(tmp_path):
    root = project(tmp_path)
    before = ms.source_hash(root)
    (root / "app.py").rename(root / "main.py")
    assert ms.source_hash(root) != before


def test_add_source_hash_writes_and_replaces(tmp_path):
    built = tmp_path / "a.zip"
    with zipfile.ZipFile(built, "w") as archive:
        archive.writestr("static/", "")
        archive.writestr("Dockerfile", "FROM x")
    ms.add_source_hash(built, "aaa")
    assert ms.zip_source_hash(built) == "aaa"
    ms.add_source_hash(built, "bbb")
    assert ms.zip_source_hash(built) == "bbb"
    with zipfile.ZipFile(built) as archive:
        assert sorted(archive.namelist()) == ["Dockerfile", ms.SOURCE_HASH_FILE, "static/"]


def test_zip_without_a_hash(tmp_path):
    built = tmp_path / "a.zip"
    with zipfile.ZipFile(built, "w") as archive:
        archive.writestr("Dockerfile", "FROM x")
    assert ms.zip_source_hash(built) is None
    assert ms.zip_source_hash(tmp_path / "missing.zip") is None


def test_current_deployment_passes():
    assert ms.compare_sources("h1", {"container": "h1", "ldm": "h1", "liferay": "h1"}) == ([], [])


def test_container_older_than_the_source():
    problems, notices = ms.compare_sources("h2", {"container": "h1", "ldm": "h1", "liferay": "h1"})
    assert len(problems) == 1
    assert "the running container" in problems[0] and "older than the project's source" in problems[0]
    assert notices == []


def test_only_liferay_copy_is_older():
    problems, _ = ms.compare_sources("h2", {"container": "h2", "ldm": "h2", "liferay": "h1"})
    assert problems == ["Liferay's copy (osgi/client-extensions/) holds code older than the project's source"]


def test_container_built_before_the_hash_was_recorded():
    problems, _ = ms.compare_sources("h1", {"container": "", "ldm": "h1", "liferay": "h1"})
    assert "built before the source hash was recorded" in problems[0]


def test_stopped_container_is_not_compared():
    assert ms.compare_sources("h1", {"container": None, "ldm": "h1", "liferay": "h1"}) == ([], [])


def test_deployment_without_any_hash_gives_a_notice():
    problems, notices = ms.compare_sources("h1", {"container": "", "ldm": None, "liferay": None})
    assert problems == []
    assert "no source hash recorded" in notices[0]


def test_code_problems_after_a_restore(tmp_path, monkeypatch):
    """A restore brings back LDM's build folder and the container of an older build: the check names it."""
    workspace = tmp_path / "ws"
    root = workspace / "liferay" / "client-extensions" / "acme-actions"
    root.mkdir(parents=True)
    (root / "app.py").write_text("v2", encoding="utf-8")
    context = workspace / "client-extensions" / "acme-actions"
    context.mkdir(parents=True)
    (context / "LCP.json").write_text('{"id": "acmeactions"}', encoding="utf-8")
    (context / ms.SOURCE_HASH_FILE).write_text("old\n", encoding="utf-8")
    seen = []
    monkeypatch.setattr(ms, "container_source_hash", lambda service: seen.append(service) or "old")
    problems, notices = ms.code_problems(workspace, "demo", root)
    assert seen == ["demo-acmeactions"]
    assert len(problems) == 1 and "the running container and LDM's build folder" in problems[0]


def test_code_problems_of_a_project_that_is_not_deployed(tmp_path):
    root = tmp_path / "liferay" / "client-extensions" / "acme-actions"
    root.mkdir(parents=True)
    assert ms.code_problems(tmp_path, "demo", root) == ([], [])
