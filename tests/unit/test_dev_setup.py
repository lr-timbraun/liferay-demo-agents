"""Unit tests for scripts/dev-setup.py, the developer setup (#75, #419)."""

import importlib.util
import pathlib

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


def test_registered_marketplace_only_for_a_directory_source():
    assert ds.registered_marketplace(
        {"liferay-demo-agents": {"source": {"source": "directory", "path": str(ROOT)}}}
    ) == pathlib.Path(ROOT)
    assert ds.registered_marketplace({"liferay-demo-agents": {"source": {"source": "github", "repo": "x/y"}}}) is None
    assert ds.registered_marketplace({"other": {"source": {"source": "directory", "path": str(ROOT)}}}) is None
    assert ds.registered_marketplace({}) is None


def test_plugin_source_this_checkout_needs_no_plugin_dir():
    lines = ds.plugin_source_lines(ROOT, ROOT)
    assert "from this checkout in place" in lines[0]
    assert not any("--plugin-dir" in line for line in lines)


def test_plugin_source_other_checkout_prints_plugin_dir():
    worktree = ROOT.parent / "wt-1"
    lines = ds.plugin_source_lines(ROOT, worktree)
    assert f"from {ROOT}, not from this checkout" in lines[0]
    assert f'claude --plugin-dir "{worktree}"' in lines[1]


def test_plugin_source_nothing_registered_prints_plugin_dir():
    lines = ds.plugin_source_lines(None, ROOT)
    assert "no local folder is registered" in lines[0]
    assert f'claude --plugin-dir "{ROOT}"' in lines[1]
