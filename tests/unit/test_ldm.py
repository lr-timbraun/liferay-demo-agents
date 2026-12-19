"""Unit tests for lib/lda/ldm.py: the LDM project's meta file, its host and its admin (#71)."""

import json
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "lib"))
from lda import ldm  # noqa: E402


@pytest.mark.parametrize(
    "url, expected",
    [
        ("https://test.demo", "https://test.demo"),
        ("  https://test.demo/ ", "https://test.demo"),
        ("test.demo:8443", "https://test.demo:8443"),
    ],
)
def test_https_host_normalizes(url, expected):
    assert ldm.https_host(url) == expected


def test_https_host_refuses_plain_http(capsys):
    with pytest.raises(SystemExit) as stop:
        ldm.https_host("http://test.demo")
    assert stop.value.code == 1
    assert "https://" in capsys.readouterr().out


def test_read_meta_reads_json(tmp_path, monkeypatch):
    meta = {"host_name": "test.demo", "ssl": True}
    (tmp_path / "meta").write_text(json.dumps(meta), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert ldm.read_meta() == meta


def test_read_meta_reads_key_value_lines(tmp_path, monkeypatch):
    (tmp_path / "meta").write_text(
        "host_name=\"test.demo\"\nssl = true\nadmin_password='pa=ss'\n\nno separator\n", encoding="utf-8"
    )
    monkeypatch.chdir(tmp_path)
    assert ldm.read_meta() == {"host_name": "test.demo", "ssl": "true", "admin_password": "pa=ss"}


def test_read_meta_stops_outside_an_ldm_project(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as stop:
        ldm.read_meta()
    assert stop.value.code == 1
    assert "meta" in capsys.readouterr().out


@pytest.mark.parametrize(
    "meta, expected",
    [
        ({"ssl": True, "host_name": "test.demo"}, "https://test.demo"),
        ({"ssl": "true", "host_name": "test.demo", "ssl_port": "443"}, "https://test.demo"),
        ({"ssl": "True", "host_name": "test.demo", "ssl_port": 8443}, "https://test.demo:8443"),
        ({"ssl": "true"}, "https://localhost"),
    ],
)
def test_get_host_builds_the_https_url(meta, expected):
    assert ldm.get_host(meta) == expected


@pytest.mark.parametrize("meta", [{}, {"ssl": "false", "host_name": "test.demo"}, {"ssl": False}])
def test_get_host_refuses_a_project_without_ssl(meta):
    with pytest.raises(SystemExit):
        ldm.get_host(meta)


def test_the_admin_comes_from_the_json_credentials():
    meta = {
        "credentials": [
            {"type": "database", "email": "db@example.com", "password": "db"},
            {"type": "admin", "email": "admin@example.com", "password": "secret"},
        ]
    }
    assert ldm.get_default_admin(meta) == ("admin@example.com", "secret")


def test_json_credentials_without_an_admin_fall_back_to_the_portal_default():
    assert ldm.get_default_admin({"credentials": [{"type": "database"}, "not a dict"]}) == ("test@liferay.com", "test")


@pytest.mark.xfail(strict=True, reason="#460: a key=value meta has no credentials list, so its admin is ignored")
def test_the_admin_comes_from_the_key_value_prefix_and_password():
    meta = {"admin_prefix": "demo", "admin_password": "secret"}
    assert ldm.get_default_admin(meta) == ("demo@liferay.com", "secret")
