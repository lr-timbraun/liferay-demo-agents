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
