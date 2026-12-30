"""Unit tests for lib/lda/client_extensions.py (#133, #39): zip checks, config parsing, asset paths."""

import json
import pathlib
import sys
import zipfile

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "lib"))
from lda import client_extensions as cx  # noqa: E402

CONFIG = {
    "com.liferay.client.extension.type.configuration.CETConfiguration~acme-global-css": {
        "baseURL": "${portalURL}/o/acme-global-css",
        "name": "ACME Global CSS",
        "projectId": "acmeglobalcss",
        "projectName": "acme-global-css",
        "type": "globalCSS",
        "typeSettings": ["url=global.abc123.css"],
        "webContextPath": "/acme-global-css",
    }
}


def make_zip(path, members, config=CONFIG, directories=True):
    with zipfile.ZipFile(path, "w") as archive:
        if config is not None:
            archive.writestr("acme-global-css.client-extension-config.json", json.dumps(config))
        folders = set()
        for name in members:
            parts = name.split("/")[:-1]
            for depth in range(1, len(parts) + 1):
                folders.add("/".join(parts[:depth]) + "/")
        if directories:
            for folder in sorted(folders):
                archive.writestr(folder, "")
        for name in members:
            archive.writestr(name, "x")
    return path


def test_read_config(tmp_path):
    entries = cx.read_config(make_zip(tmp_path / "a.zip", ["static/global.abc123.css"]))
    assert entries == [
        {
            "erc": "acme-global-css",
            "type": "globalCSS",
            "name": "ACME Global CSS",
            "projectId": "acmeglobalcss",
            "projectName": "acme-global-css",
            "webContextPath": "/acme-global-css",
            "settings": {"url": ["global.abc123.css"]},
        }
    ]


def test_good_zip_has_no_problems(tmp_path):
    assert cx.zip_problems(make_zip(tmp_path / "a.zip", ["static/global.abc123.css", "WEB-INF/x.properties"])) == []


def test_missing_directory_entries(tmp_path):
    problems = cx.zip_problems(make_zip(tmp_path / "a.zip", ["static/global.abc123.css"], directories=False))
    assert any("static/" in p and "NoSuchFileException" in p for p in problems)


def test_backslash_paths(tmp_path):
    path = make_zip(tmp_path / "a.zip", ["static/global.abc123.css"])
    with zipfile.ZipFile(path, "a") as archive:
        info = zipfile.ZipInfo("static/x.css")
        info.filename = r"static\css\x.css"  # zipfile normalises separators on Windows; other tools don't
        archive.writestr(info, "x")
    assert any("backslashes" in p for p in cx.zip_problems(path))


def test_named_file_missing(tmp_path):
    problems = cx.zip_problems(make_zip(tmp_path / "a.zip", ["static/other.css"]))
    assert any("global.abc123.css" in p for p in problems)


def test_no_config(tmp_path):
    assert cx.zip_problems(make_zip(tmp_path / "a.zip", ["static/a.css"], config=None)) == [
        "no *.client-extension-config.json at the zip root"
    ]


def test_asset_paths_cover_every_url_setting():
    entries = [
        {
            "type": "customElement",
            "webContextPath": "/acme-element",
            "settings": {
                "urls": ["index.1.js"],
                "cssURLs": ["index.2.css?v=1"],
                "htmlElementName": ["acme-x"],
            },
        },
        {"type": "oAuthApplicationUserAgent", "webContextPath": "/acme-element", "settings": {"url": ["x"]}},
        {"type": "globalJS", "webContextPath": "/g", "settings": {"url": ["https://cdn.example/x.js"]}},
    ]
    assert cx.asset_paths(entries) == ["/o/acme-element/index.1.js", "/o/acme-element/index.2.css"]


@pytest.mark.parametrize(
    ("entry_type", "group"),
    [
        ("globalCSS", "frontend"),
        ("oAuthApplicationUserAgent", "configuration"),
        ("objectAction", "microservice"),
        ("batch", "batch"),
        ("nope", "unknown"),
    ],
)
def test_group_of(entry_type, group):
    assert cx.group_of(entry_type) == group


def test_gradle_project_path(tmp_path):
    project = tmp_path / "liferay" / "client-extensions" / "acme-global-css"
    project.mkdir(parents=True)
    assert cx.gradle_project_path(tmp_path, project) == ":client-extensions:acme-global-css"


def test_remove_stale_copies(tmp_path):
    (tmp_path / "client-extensions" / "acme").mkdir(parents=True)
    (tmp_path / "client-extensions" / "acme.zip").write_text("x")
    (tmp_path / "osgi" / "client-extensions").mkdir(parents=True)
    (tmp_path / "osgi" / "client-extensions" / "acme.zip").write_text("x")
    (tmp_path / "osgi" / "client-extensions" / "other.zip").write_text("x")
    removed = cx.remove_stale_copies(tmp_path, "acme")
    assert len(removed) == 3
    assert (tmp_path / "osgi" / "client-extensions" / "other.zip").exists()


def test_hot_deploy_places_zip_atomically(tmp_path):
    source = make_zip(tmp_path / "acme.zip", ["static/global.abc123.css"])
    target = cx.hot_deploy(tmp_path / "ws", source)
    assert target == tmp_path / "ws" / "deploy" / "acme.zip"
    assert target.read_bytes() == source.read_bytes()
    assert not list((tmp_path / "ws").glob(".*.part"))


def test_rewrite_config_changes_only_the_config(tmp_path):
    path = make_zip(tmp_path / "a.zip", ["static/global.abc123.css", "WEB-INF/x.properties"])
    with zipfile.ZipFile(path) as archive:
        before = {i.filename: archive.read(i) for i in archive.infolist()}

    def change(config):
        for entry in config.values():
            entry["typeSettings"] = ["url=global.def456.css"]

    cx.rewrite_config(path, change)
    with zipfile.ZipFile(path) as archive:
        after = {i.filename: archive.read(i) for i in archive.infolist()}
    assert list(after) == list(before)
    assert cx.read_config(path)[0]["settings"] == {"url": ["global.def456.css"]}
    assert {k: v for k, v in after.items() if "config" not in k} == {
        k: v for k, v in before.items() if "config" not in k
    }
    assert not list(tmp_path.glob(".*.part"))


# Build lock (#286): builds in one workspace run one at a time


def test_build_lock_is_created_and_removed(tmp_path):
    lock = tmp_path / cx.BUILD_LOCK
    with cx.build_lock(tmp_path, "the build of a", log=lambda m: None):
        holder = json.loads(lock.read_text(encoding="utf-8"))
        assert holder["pid"] == __import__("os").getpid()
        assert holder["what"] == "the build of a"
    assert not lock.exists()


def test_build_lock_is_removed_when_the_build_fails(tmp_path):
    with pytest.raises(RuntimeError):
        with cx.build_lock(tmp_path, "the build of a", log=lambda m: None):
            raise RuntimeError("Gradle failed")
    assert not (tmp_path / cx.BUILD_LOCK).exists()


def test_second_build_waits_for_the_first(tmp_path):
    import threading

    order, messages = [], []
    first_holds = threading.Event()

    def first():
        with cx.build_lock(tmp_path, "the build of a", log=lambda m: None):
            first_holds.set()
            __import__("time").sleep(0.5)
            order.append("a done")

    thread = threading.Thread(target=first)
    thread.start()
    first_holds.wait(5)
    with cx.build_lock(tmp_path, "the build of b", poll=0.05, log=messages.append):
        order.append("b runs")
    thread.join()
    assert order == ["a done", "b runs"]
    assert any("Waiting for the build of a" in m for m in messages)
    assert any(m.startswith("Waited ") for m in messages)


def test_build_lock_times_out_naming_the_holder(tmp_path):
    with cx.build_lock(tmp_path, "the build of a", log=lambda m: None):
        with pytest.raises(cx.ClientExtensionError, match="the build of a .* still holds the build lock"):
            with cx.build_lock(tmp_path, "the build of b", timeout=0.2, poll=0.05, log=lambda m: None):
                pass
        assert (tmp_path / cx.BUILD_LOCK).exists()  # the waiter never removes a lock it does not hold


def test_lock_of_an_ended_process_is_taken_over(tmp_path, monkeypatch):
    lock = tmp_path / cx.BUILD_LOCK
    lock.write_text(json.dumps({"pid": 999999, "what": "the build of old", "started": 0}), encoding="utf-8")
    monkeypatch.setattr(cx.locks, "_process_alive", lambda pid: False)
    messages = []
    with cx.build_lock(tmp_path, "the build of b", poll=0.05, log=messages.append):
        assert json.loads(lock.read_text(encoding="utf-8"))["what"] == "the build of b"
    assert any("no longer runs" in m for m in messages)
    assert not lock.exists()


def test_old_lock_is_taken_over_even_if_its_process_seems_to_run(tmp_path, monkeypatch):
    import os

    lock = tmp_path / cx.BUILD_LOCK
    lock.write_text(json.dumps({"pid": 1, "what": "the build of old", "started": 0}), encoding="utf-8")
    old = __import__("time").time() - cx.BUILD_LOCK_STALE - 10
    os.utime(lock, (old, old))
    monkeypatch.setattr(cx.locks, "_process_alive", lambda pid: True)
    with cx.build_lock(tmp_path, "the build of b", timeout=1, poll=0.05, log=lambda m: None):
        pass


def test_process_alive():
    import os

    assert cx.locks._process_alive(os.getpid())
    assert not cx.locks._process_alive(None)
    assert not cx.locks._process_alive(0)


def test_build_retries_once_on_the_yarn_symlink_race(tmp_path, monkeypatch):
    import subprocess
    import types

    liferay = tmp_path / "liferay"
    project = liferay / "client-extensions" / "acme-element"
    (project / "dist").mkdir(parents=True)
    (project / "dist" / "acme-element.zip").write_bytes(b"zip")
    monkeypatch.setattr(cx, "gradle_wrapper", lambda workspace: (liferay, liferay / "gradlew"))
    results = [
        types.SimpleNamespace(
            returncode=1,
            stdout="",
            stderr="error Error: EEXIST: file already exists, symlink 'x' -> 'liferay/node_modules/x'",
        ),
        types.SimpleNamespace(returncode=0, stdout="", stderr=""),
    ]
    calls = []
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: calls.append(a) or results.pop(0))
    messages = []
    zips = cx.build(tmp_path, [project], log=messages.append)
    assert len(calls) == 2
    assert zips[project].name == "acme-element.zip"
    assert any("retrying once" in m for m in messages)
    assert not (liferay / cx.BUILD_LOCK).exists()


def test_build_does_not_retry_other_failures(tmp_path, monkeypatch):
    import subprocess
    import types

    liferay = tmp_path / "liferay"
    project = liferay / "client-extensions" / "acme-element"
    project.mkdir(parents=True)
    monkeypatch.setattr(cx, "gradle_wrapper", lambda workspace: (liferay, liferay / "gradlew"))
    calls = []
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *a, **k: calls.append(a) or types.SimpleNamespace(returncode=1, stdout="", stderr="compile error"),
    )
    with pytest.raises(cx.ClientExtensionError, match="compile error"):
        cx.build(tmp_path, [project], log=lambda m: None)
    assert len(calls) == 1
    assert not (liferay / cx.BUILD_LOCK).exists()


# ---- read-only --verify (#173, #174, #175) ------------------------------------------------------------------------


def deployed_project(tmp_path, monkeypatch, served):
    """A built project whose zip holds static/global.abc123.css = 'x'; `served` maps URL paths to (status, type, body)."""
    import os

    from lda import ldm

    project = tmp_path / "acme-global-css"
    (project / "assets").mkdir(parents=True)
    (project / "assets" / "global.css").write_text("x")
    (project / "dist").mkdir()
    built = make_zip(project / "dist" / "acme-global-css.zip", ["static/global.abc123.css"])
    old = built.stat().st_mtime - 60
    os.utime(project / "assets" / "global.css", (old, old))
    monkeypatch.setattr(ldm, "read_meta", lambda: {})
    monkeypatch.setattr(ldm, "get_host", lambda meta: "https://h")
    monkeypatch.setattr(cx, "url_status", lambda url, timeout=20: served.get(url[len("https://h") :], (404,))[0])
    monkeypatch.setattr(cx, "fetch_asset", lambda url, timeout=20: served.get(url[len("https://h") :], (404, "", "")))

    def write(*args, **kwargs):
        raise AssertionError("--verify built or deployed")

    for name in ("build", "hot_deploy", "remove_stale_copies", "deploy_and_verify"):
        monkeypatch.setattr(cx, name, write)
    return project


CSS = "/o/acme-global-css/global.abc123.css"


def test_verify_deployed_matches_without_writing(tmp_path, monkeypatch):
    project = deployed_project(tmp_path, monkeypatch, {CSS: (200, "text/css", "x")})
    assert cx.verify_deployed(project, timeout=0) == []


def test_verify_deployed_names_another_build(tmp_path, monkeypatch):
    project = deployed_project(tmp_path, monkeypatch, {CSS: (200, "text/css", "y2")})
    [problem] = cx.verify_deployed(project, timeout=0)
    assert problem.startswith(f"https://h{CSS} is not the built file static/global.abc123.css")


def test_verify_deployed_names_a_file_liferay_does_not_serve(tmp_path, monkeypatch):
    project = deployed_project(tmp_path, monkeypatch, {})
    assert cx.verify_deployed(project, timeout=0) == [
        f"https://h{CSS} answers 404: Liferay runs another build of it, or none; deploy it"
    ]


def test_verify_deployed_names_a_wrong_content_type(tmp_path, monkeypatch):
    project = deployed_project(tmp_path, monkeypatch, {CSS: (200, "text/html", "x")})
    assert cx.verify_deployed(project, timeout=0) == [f"https://h{CSS} is served as 'text/html', expected css"]


def test_verify_deployed_names_sources_newer_than_the_build(tmp_path, monkeypatch):
    project = deployed_project(tmp_path, monkeypatch, {CSS: (200, "text/css", "x")})
    (project / "assets" / "global.css").write_text("changed")
    import os

    new = (project / "dist" / "acme-global-css.zip").stat().st_mtime + 60
    os.utime(project / "assets" / "global.css", (new, new))
    [problem] = cx.verify_deployed(project, timeout=0)
    assert problem.startswith("sources changed after the last build (assets/global.css)")


def test_verify_deployed_without_a_build(tmp_path, monkeypatch):
    project = deployed_project(tmp_path, monkeypatch, {})
    (project / "dist" / "acme-global-css.zip").unlink()
    assert cx.verify_deployed(project, timeout=0) == [
        "dist/acme-global-css.zip does not exist: the project was never built; deploy it"
    ]
