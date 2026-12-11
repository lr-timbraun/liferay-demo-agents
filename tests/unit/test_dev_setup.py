"""Unit tests for scripts/dev-setup.py, the developer setup (#75)."""

import importlib.util
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("dev_setup", ROOT / "scripts" / "dev-setup.py")
ds = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ds)


def test_merge_settings_adds_marketplace_and_plugin():
    merged = ds.merge_settings({}, pathlib.Path("/clone"))
    assert merged["extraKnownMarketplaces"]["liferay-demo-agents"]["source"]["source"] == "directory"
    assert merged["enabledPlugins"] == {"lda@liferay-demo-agents": True}


def test_merge_settings_keeps_existing_keys():
    settings = {
        "permissions": {"allow": ["Bash(ls)"]},
        "enabledPlugins": {"lda@liferay-demo-agents": False, "other@x": True},
    }
    merged = ds.merge_settings(settings, pathlib.Path("/clone"))
    assert merged["permissions"] == {"allow": ["Bash(ls)"]}
    assert merged["enabledPlugins"] == {"lda@liferay-demo-agents": False, "other@x": True}
    assert settings == {
        "permissions": {"allow": ["Bash(ls)"]},
        "enabledPlugins": {"lda@liferay-demo-agents": False, "other@x": True},
    }


def test_merge_settings_is_idempotent():
    once = ds.merge_settings({}, pathlib.Path("/clone"))
    assert ds.merge_settings(once, pathlib.Path("/clone")) == once


def test_installed_copies_only_inside_the_plugin_cache():
    inside = ds.CACHE / "1.0.0-dev.5"
    installed = {
        "version": 2,
        "plugins": {
            "lda@liferay-demo-agents": [
                {"scope": "user", "installPath": str(inside)},
                {"scope": "project", "installPath": str(inside)},
                {"scope": "user", "installPath": str(pathlib.Path.home())},
            ],
            "other@liferay-demo-agents": [{"installPath": str(ds.CACHE / "x")}],
        },
    }
    assert ds.installed_copies(installed) == [inside]


def test_marketplace_must_be_this_clone():
    assert ds.marketplace_is_clone({"liferay-demo-agents": {"source": {"source": "directory", "path": str(ROOT)}}})
    assert not ds.marketplace_is_clone({"liferay-demo-agents": {"source": {"source": "github", "repo": "x/y"}}})
    assert not ds.marketplace_is_clone(
        {"liferay-demo-agents": {"source": {"source": "directory", "path": str(ROOT.parent)}}}
    )
    assert not ds.marketplace_is_clone({})


def test_copy_clone_replaces_the_folder(tmp_path):
    target = tmp_path / "1.0.0-dev.5"
    target.mkdir()
    (target / "stale.txt").write_text("old", encoding="utf-8")
    ds.copy_clone(["AGENTS.md", "scripts/dev-setup.py"], target)
    assert sorted(p.relative_to(target).as_posix() for p in target.rglob("*") if p.is_file()) == [
        "AGENTS.md",
        "scripts/dev-setup.py",
    ]
    assert not (tmp_path / "1.0.0-dev.5.lda-sync").exists()


def test_copy_clone_failure_leaves_the_installed_copy(tmp_path):
    target = tmp_path / "1.0.0-dev.5"
    target.mkdir()
    (target / "kept.txt").write_text("installed", encoding="utf-8")
    with pytest.raises(SystemExit, match="is unchanged"):
        ds.copy_clone(["AGENTS.md", "no/such/file.md"], target)
    assert (target / "kept.txt").read_text(encoding="utf-8") == "installed"
    assert not (tmp_path / "1.0.0-dev.5.lda-sync").exists()
