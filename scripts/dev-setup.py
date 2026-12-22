#!/usr/bin/env python3
"""
Sets up a clone of LDA for development (#75). Run it from anywhere in the clone; every step is idempotent and says
whether it changed anything, so running it again is safe.

  python scripts/dev-setup.py                      Check the tools, enable the Git hooks, install the dev tools.
  python scripts/dev-setup.py --workspace <name>   Also create test-projects/<name>/ with the clone as its plugin.
  python scripts/dev-setup.py --skip-install       Don't run pip (for example without network access).

Which files Claude Code runs (#419, verified on Claude Code 2.1.352 on Windows): it loads a plugin from a `directory`
marketplace in place, from the folder registered for the marketplace on this machine, not from the copy in its plugin
cache. That holds in every workspace, inside the clone or outside it, with or without a project-scope install entry.
So every LDA session on the machine runs whatever that folder has checked out, and an edit there needs no copy step,
only a new session. A workspace setting can't point the marketplace at another folder: the machine's registration of
the name in .claude-plugin/marketplace.json wins. To test another checkout (an issue worktree) without switching the
registered clone, start a session with `claude --plugin-dir <checkout>`: it loads that checkout for this session only.
The script reports which folder Claude Code loads and prints that command when it isn't this checkout.
"""

import argparse
import json
import os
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
    # Contributors need 3.11 (Pillow 13 in requirements-dev.txt); demo users still run LDA's scripts on 3.10.
    if sys.version_info < (3, 11):
        print(f"  Python {sys.version.split()[0]}: too old, LDA development needs 3.11 or newer")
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


def registered_marketplace(known):
    """The folder registered for the marketplace in known_marketplaces.json, or None when it isn't a directory."""
    source = known.get(MARKETPLACE, {}).get("source", {})
    path = source.get("path")
    return Path(path) if source.get("source") == "directory" and path else None


def plugin_source_lines(registered, checkout):
    """What Claude Code loads for lda@liferay-demo-agents, and how to test `checkout` when that isn't it."""
    if registered is not None and registered.resolve() == checkout.resolve():
        return [
            f"Claude Code: sessions load {PLUGIN} from this checkout in place; a new session sees its current files.",
            "  Every LDA session on this machine runs the branch checked out here.",
        ]
    hint = f'  To test this checkout, start Claude Code in the test workspace with: claude --plugin-dir "{checkout}"'
    if registered is None:
        return [
            f"Claude Code: no local folder is registered for the marketplace '{MARKETPLACE}' yet; trusting it in a "
            "test workspace registers the folder that workspace names.",
            hint,
        ]
    return [f"Claude Code: sessions load {PLUGIN} from {registered}, not from this checkout.", hint]


def report_plugin_source():
    known_file = CLAUDE_PLUGINS / "known_marketplaces.json"
    try:
        known = json.loads(known_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        known = {}
    for line in plugin_source_lines(registered_marketplace(known), ROOT):
        print(line)


def main(argv):
    parser = argparse.ArgumentParser(description="Set up a clone of LDA for development.")
    parser.add_argument("--workspace", metavar="NAME", help="create test-projects/NAME with the clone as its plugin")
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
    report_plugin_source()
    print(
        "Done. Before a pull request: python tests/dry_run_audit.py --strict, ruff check ., python -m pytest tests/unit"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
