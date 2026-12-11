#!/usr/bin/env python3
"""
Sets up a clone of LDA for development (#75). Run it from anywhere in the clone; every step is idempotent and says
whether it changed anything, so running it again is safe.

  python scripts/dev-setup.py                      Check the tools, enable the Git hooks, install the dev tools.
  python scripts/dev-setup.py --workspace <name>   Also create test-projects/<name>/ with the clone as its plugin.
  python scripts/dev-setup.py --sync-plugin        Copy the clone's current files over Claude Code's installed copy.
  python scripts/dev-setup.py --skip-install       Don't run pip (for example without network access).

Why --sync-plugin: Claude Code installs a copy of the clone into its plugin cache and refreshes it only when the
version in .claude-plugin/plugin.json changes. Issue branches never change the version, so a branch's changes never
reach that copy. `claude --plugin-dir <clone>` loads the clone in place, but the VS Code extension has no such option.
--sync-plugin replaces each installed copy of lda@liferay-demo-agents whose marketplace is this clone with the clone's
current files (tracked, plus untracked files Git doesn't ignore). Reload the window or restart Claude Code afterwards.
`claude plugin update lda@liferay-demo-agents` brings back the published copy. It relies on Claude Code's cache layout
(~/.claude/plugins/installed_plugins.json) and stops with an explanation when that isn't found.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

for _stream in (sys.stdout, sys.stderr):  # UTF-8 console output, also on Windows
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
MARKETPLACE = "liferay-demo-agents"
PLUGIN = f"lda@{MARKETPLACE}"
CLAUDE_PLUGINS = Path.home() / ".claude" / "plugins"
CACHE = CLAUDE_PLUGINS / "cache" / MARKETPLACE / "lda"


def run(*command, cwd=ROOT):
    try:
        return subprocess.run(command, cwd=cwd, capture_output=True, text=True)
    except OSError:
        return None


def first_line(result):
    if result is None or result.returncode != 0:
        return None
    return ((result.stdout or result.stderr).strip().splitlines() or [""])[0]


def check_tools():
    """Prints the tools LDA development uses; returns False when a required one is missing."""
    print("Tools:")
    ok = True
    # The project targets 3.10, but this check is what tells someone on an older Python why setup stops.
    if sys.version_info < (3, 10):  # noqa: UP036
        print(f"  Python {sys.version.split()[0]}: too old, LDA needs 3.10 or newer")
        ok = False
    else:
        print(f"  Python {sys.version.split()[0]}")
    git = first_line(run("git", "--version"))
    print(f"  {git}" if git else "  Git: not found (required)")
    ok = ok and bool(git)
    optional = [
        ("LDM", ("ldm", "--version"), "needed for live checks in a test workspace"),
        ("Docker", ("docker", "--version"), "needed by LDM"),
        ("Node", ("node", "--version"), "needed for the Liferay API proxy (index.js)"),
    ]
    for name, command, why in optional:
        found = first_line(run(*command))
        print(f"  {name}: {found}" if found else f"  {name}: not found ({why})")
    return ok


def enable_hooks():
    current = first_line(run("git", "config", "--get", "core.hooksPath"))
    if current == ".githooks":
        print("Git hooks: already enabled (core.hooksPath .githooks)")
        return
    result = run("git", "config", "core.hooksPath", ".githooks")
    if result is None or result.returncode != 0:
        sys.exit("dev-setup: could not set core.hooksPath")
    print("Git hooks: enabled (core.hooksPath .githooks)")


def install_dev_tools():
    if sys.prefix == sys.base_prefix:
        print("Dev tools: installing into the system Python. A virtual environment keeps them apart:")
        print("  python -m venv .venv, activate it, then run this script again")
    result = subprocess.run(
        [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "-r", "requirements-dev.txt"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        print(result.stdout + result.stderr, file=sys.stderr)
        sys.exit("dev-setup: pip could not install requirements-dev.txt")
    installed = [line for line in result.stdout.splitlines() if line.startswith("Successfully installed")]
    print(f"Dev tools: {installed[0].lower()}" if installed else "Dev tools: already installed")


def merge_settings(settings, clone):
    """The workspace settings with the clone's marketplace and the plugin added; keys already there stay as they are."""
    merged = json.loads(json.dumps(settings))
    marketplaces = merged.setdefault("extraKnownMarketplaces", {})
    marketplaces.setdefault(MARKETPLACE, {"source": {"source": "directory", "path": str(clone)}})
    merged.setdefault("enabledPlugins", {}).setdefault(PLUGIN, True)
    return merged


def create_workspace(name):
    if not name or Path(name).name != name or name.startswith("."):
        sys.exit(f"dev-setup: '{name}' is not a folder name")
    folder = ROOT / "test-projects" / name
    settings_file = folder / ".claude" / "settings.json"
    settings = json.loads(settings_file.read_text(encoding="utf-8")) if settings_file.is_file() else {}
    merged = merge_settings(settings, ROOT)
    if merged == settings:
        print(f"Test workspace: {folder} already loads this clone")
    else:
        settings_file.parent.mkdir(parents=True, exist_ok=True)
        settings_file.write_text(json.dumps(merged, indent=2) + "\n", encoding="utf-8")
        print(f"Test workspace: {'updated' if settings else 'created'} {settings_file}")
    print(f"  Next: open {folder} in Claude Code, trust the marketplace and run /lda:init there.")


def installed_copies(installed):
    """Install paths of lda@liferay-demo-agents from installed_plugins.json, only inside the plugin cache."""
    entries = installed.get("plugins", installed).get(PLUGIN, [])
    paths = []
    for entry in entries if isinstance(entries, list) else [entries]:
        path = Path(entry.get("installPath", ""))
        if path.parent.resolve() == CACHE.resolve() and path not in paths:
            paths.append(path)
    return paths


def marketplace_is_clone(known):
    source = known.get(MARKETPLACE, {}).get("source", {})
    path = source.get("path")
    return source.get("source") == "directory" and bool(path) and Path(path).resolve() == ROOT.resolve()


def clone_files():
    result = run("git", "ls-files", "--cached", "--others", "--exclude-standard", "-z")
    if result is None or result.returncode != 0:
        sys.exit("dev-setup: git ls-files failed")
    return [name for name in result.stdout.split("\0") if name and (ROOT / name).is_file()]


def _long(path):
    """The path with Windows' long-path prefix, so deep files in a long cache path don't hit the 260-character limit."""
    path = os.path.abspath(path)
    return "\\\\?\\" + path if os.name == "nt" and not path.startswith("\\\\?\\") else path


def copy_clone(files, path):
    """Replaces the folder `path` with the clone's `files`. The copy is built next to it and swapped in only when it
    is complete, so a failure leaves the installed copy as it was."""
    staging = path.with_name(path.name + ".lda-sync")
    if os.path.exists(_long(staging)):
        shutil.rmtree(_long(staging))
    try:
        for name in files:
            target = staging / name
            os.makedirs(_long(target.parent), exist_ok=True)
            shutil.copy2(_long(ROOT / name), _long(target))
    except OSError as error:
        shutil.rmtree(_long(staging), ignore_errors=True)
        sys.exit(f"dev-setup: copying the clone failed, {path} is unchanged: {error}")
    if os.path.exists(_long(path)):
        shutil.rmtree(_long(path))
    os.rename(_long(staging), _long(path))


def sync_plugin():
    installed_file = CLAUDE_PLUGINS / "installed_plugins.json"
    known_file = CLAUDE_PLUGINS / "known_marketplaces.json"
    if not installed_file.is_file() or not known_file.is_file():
        sys.exit(
            f"dev-setup: no Claude Code plugin data in {CLAUDE_PLUGINS}. Install the plugin from this clone first "
            "(README, Installation), or start Claude Code with --plugin-dir."
        )
    known = json.loads(known_file.read_text(encoding="utf-8"))
    if not marketplace_is_clone(known):
        sys.exit(
            f"dev-setup: the marketplace '{MARKETPLACE}' doesn't point to this clone ({ROOT}); --sync-plugin only "
            "replaces copies installed from it."
        )
    paths = installed_copies(json.loads(installed_file.read_text(encoding="utf-8")))
    if not paths:
        sys.exit(f"dev-setup: {PLUGIN} is not installed from this clone; nothing to sync.")
    files = clone_files()
    for path in paths:
        copy_clone(files, path)
        print(f"Plugin copy: replaced {path} with the clone's {len(files)} files")
    branch = first_line(run("git", "branch", "--show-current")) or "a detached HEAD"
    print(f"  It now holds {branch}. Reload the VS Code window or restart Claude Code to load it.")


def main(argv):
    parser = argparse.ArgumentParser(description="Set up a clone of LDA for development.")
    parser.add_argument("--workspace", metavar="NAME", help="create test-projects/NAME with the clone as its plugin")
    parser.add_argument("--sync-plugin", action="store_true", help="copy the clone over Claude Code's installed copy")
    parser.add_argument("--skip-install", action="store_true", help="don't install the dev tools with pip")
    args = parser.parse_args(argv)

    os.chdir(ROOT)
    if not check_tools():
        return 1
    enable_hooks()
    if not args.skip_install:
        install_dev_tools()
    if args.workspace:
        create_workspace(args.workspace)
    if args.sync_plugin:
        sync_plugin()
    print(
        "Done. Before a pull request: python tests/dry_run_audit.py --strict, ruff check ., python -m pytest tests/unit"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
