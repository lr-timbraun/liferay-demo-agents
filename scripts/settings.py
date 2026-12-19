#!/usr/bin/env python3
"""
Shows, checks and changes the settings of an LDA workspace (/lda:settings). Run it from the workspace root.

  python "<extension_root>/scripts/settings.py" show                  Every setting, its value and where it lives.
  python "<extension_root>/scripts/settings.py" check [group]         Check all settings, or one group:
                                                                      connection, liferay, images or orchestrator.
  python "<extension_root>/scripts/settings.py" set <key> <value>     Change one workspace setting and read it back.
  python "<extension_root>/scripts/settings.py" set --global <key> <value>
                                                                      The same for every workspace on this machine
                                                                      (~/.lda/settings.properties, or $LDA_HOME).

Choices and image API keys cascade: the workspace (lda-settings.properties, .env) overrides the global file, which
overrides system environment variables (keys) or the default (choices). `show` names where each value comes from.

Secret values (passwords, API keys) are only ever shown as set / not set, and `set` refuses them: the user adds them
to .env in the workspace root (or to the global file), so they never pass through the chat. `check images` lists the image providers that
work (it generates nothing, so it costs nothing). Exit code 1 when a check fails or a value cannot be set.

orchestrator.compact_window is also written into the workspace's .claude/settings.local.json as autoCompactWindow
(removed for `auto`), the one key LDA owns in that user-owned file; `check orchestrator` compares the two.
"""

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import claude_settings, env, images, settings
from lda.requirements import REQUIRED_FLAGS


def show():
    print(f"LDA settings of {Path.cwd()}")
    for group in settings.GROUPS:
        print(f"\n[{group}]")
        for setting in (s for s in settings.REGISTRY if s.group == group):
            value, home = settings.display_value(setting)
            mode = (
                "you add it"
                if setting.person_only
                else "managed by LDA"
                if setting.read_only
                else ("secret: you add it" if setting.secret else "settable")
            )
            choices = f"; one of {', '.join(setting.choices)}" if setting.choices else ""
            print(f"  {setting.key:<20} {value:<36} {home}  ({mode}{choices})")
    return 0


def check_connection():
    problems = []
    if not env.get_env_path():
        return ["no .env in this folder or above: run this from the workspace root (/lda:init writes it)"]
    host = settings.env_value("LIFERAY_HOST")
    if not host:
        return ["LIFERAY_HOST is missing in .env: run /lda:resume, which refreshes it"]
    from lda.rest import Liferay

    status, me = Liferay().get("/o/headless-admin-user/v1.0/my-user-account")
    if status == 200:
        print(f"  ok    admin login on {host} ({me.get('emailAddress')})")
    else:
        problems.append(
            f"admin login on {host} answered HTTP {status}: is Liferay up (`ldm status`)? /lda:resume refreshes "
            "the credentials in .env"
        )
    return problems


def check_liferay():
    problems = []
    missing = settings.missing_flags()
    if missing:
        problems.append(
            f"{settings.PROPERTIES} lacks the required flag(s) {', '.join(missing)}: run /lda:resume (the scaffold "
            "writes them), then restart Liferay"
        )
    else:
        print(f"  ok    all {len(REQUIRED_FLAGS)} required feature flags written in {settings.PROPERTIES}")
    for name, key, value, current in settings.wrong_osgi():
        problems.append(
            f"{settings.OSGI_DIR / name}: {key} should be {value} (now {current or 'missing'}): run /lda:resume"
        )
    if not settings.wrong_osgi():
        print(f"  ok    required OSGi configurations written in {settings.OSGI_DIR}")
    print("  info  whether the flags are active in the running Liferay: run scripts/preflight.py")
    return problems


def check_images():
    problems = []
    results = images.check_all()
    for name, (state, message) in results.items():
        kind = images.PROVIDERS[name].kind
        print(f"  {state if state != 'failed' else 'FAIL':<8}{name:<10} {kind:<10} {message}")
        if state == "failed":
            problems.append(f"image provider {name}: {message}")
    working = [name for name, (state, _) in results.items() if state == "ok"]
    generators = [name for name in working if name in images.GENERATORS]
    try:
        import PIL  # noqa: F401
    except ImportError:
        problems.append("Pillow is not installed; the image script needs it: python -m pip install Pillow")
    current = images.chosen()
    print(
        f"  info  working generators: {', '.join(generators) or 'none'}; working stock sources: "
        f"{', '.join(n for n in working if n in images.STOCK) or 'none'}"
    )
    if not current:
        print("  info  no image provider chosen yet (images.provider): stock photos are used until one is set")
    elif current not in working:
        problems.append(
            f"the chosen image provider {current} does not work (see above): fix its key or choose another one "
            "with `settings.py set images.provider <name>`"
        )
    else:
        origin = settings.choice("images.provider")[1]
        where = "this workspace" if origin == "workspace" else "the global settings"
        print(f"  ok    chosen image provider: {current} (from {where})")
    return problems


def check_orchestrator():
    problems = []
    value, origin = settings.choice(settings.COMPACT_WINDOW)
    try:
        window = settings.compact_window_value(value)
    except ValueError as error:
        return [f"{settings.COMPACT_WINDOW}={value} ({origin}): {error}; change it with `settings.py set`"]
    try:
        written = claude_settings.read_compact_window()
    except claude_settings.SettingsFileError as error:
        return [str(error)]
    target = claude_settings.LOCAL_SETTINGS.as_posix()
    if written != window:
        now = f"autoCompactWindow={written}" if written is not None else "no autoCompactWindow"
        wanted = f"autoCompactWindow={window}" if window is not None else "no autoCompactWindow (auto)"
        problems.append(
            f"{target} has {now}, but {settings.COMPACT_WINDOW} is {value} ({origin}), which needs {wanted}: run "
            f"`settings.py set {settings.COMPACT_WINDOW} {value}` or /lda:resume"
        )
    else:
        shown = f"autoCompactWindow={window}" if window is not None else "no autoCompactWindow (Claude Code's default)"
        print(f"  ok    {target} has {shown}, as {settings.COMPACT_WINDOW}={value} ({origin}) needs")
    override = os.environ.get("CLAUDE_CODE_AUTO_COMPACT_WINDOW", "").strip()
    if override:
        print(f"  info  the environment variable CLAUDE_CODE_AUTO_COMPACT_WINDOW={override} overrides the file")
    return problems


# Model settings are checked against their provider before they are kept (when the provider has a key).
MODEL_SETTINGS = {"images.gemini-model": "gemini", "images.openai-model": "openai"}

CHECKS = {
    "connection": check_connection,
    "liferay": check_liferay,
    "images": check_images,
    "orchestrator": check_orchestrator,
}


def check(group):
    problems = []
    for name in [group] if group else settings.GROUPS:
        print(f"[{name}]")
        problems += CHECKS[name]()
    if problems:
        print(f"{len(problems)} problem(s):")
        for problem in problems:
            print(f"  - {problem}")
        return 1
    print("All checked settings are in place.")
    return 0


def set_value(key, value, globally=False):
    reason = settings.validate_set(key, value)
    if reason:
        print(f"Error: {reason}")
        return 1
    path = settings.global_file() if globally else settings.WORKSPACE_FILE
    header = settings.GLOBAL_HEADER if globally else settings.WORKSPACE_HEADER
    compact = key == settings.COMPACT_WINDOW
    if compact:
        window = settings.compact_window_value(value)
        value = "auto" if window is None else str(window)
        # The workspace's Claude Code settings file must be readable before anything is changed
        if not globally or settings.WORKSPACE_FILE.exists():
            try:
                claude_settings.load()
            except claude_settings.SettingsFileError as error:
                print(f"Error: {error}; nothing changed")
                return 1
    if key == "images.provider":
        state, message = images.PROVIDERS[value].check()
        if state != "ok":
            print(f"Error: image provider {value} does not work ({message}); nothing changed")
            return 1
    note = ""
    provider = MODEL_SETTINGS.get(key)
    if provider:
        if images.PROVIDERS[provider].configured():
            state, message = images.PROVIDERS[provider].check(model=value)
            if state != "ok":
                print(f"Error: {provider} does not work with {value} ({message}); nothing changed")
                return 1
        else:
            note = f" (not checked: {provider} has no key)"
    if settings.ensure_file(path, header):
        print(f"Created {path}")
    settings.write_file(path, key, value, header)
    stored = settings.read_file(path).get(key)
    if stored != value:
        print(f"Error: {path} holds {key}={stored!r} after writing {value!r}")
        return 1
    print(f"Set {key}={value} in {path}{note}")
    if globally:
        current, origin = settings.choice(key)
        if origin == "workspace":
            print(f"Note: this workspace overrides it with {key}={current} in {settings.WORKSPACE_FILE}")
    if compact and (not globally or settings.WORKSPACE_FILE.exists()):
        return write_compact_window()
    return 0


def write_compact_window():
    """Writes the resolved orchestrator.compact_window into .claude/settings.local.json and reads it back."""
    target = claude_settings.LOCAL_SETTINGS.as_posix()
    try:
        value, origin, result = settings.sync_compact_window()
        written = claude_settings.read_compact_window()
    except (ValueError, claude_settings.SettingsFileError) as error:
        print(f"Error: {error}")
        return 1
    window = settings.compact_window_value(value)
    if written != window:
        print(f"Error: {target} holds autoCompactWindow={written!r} after writing {window!r}")
        return 1
    if result == "unchanged":
        print(f"{target} already matches ({settings.COMPACT_WINDOW}={value}, {origin})")
    elif window is None:
        print(f"Removed autoCompactWindow from {target}: Claude Code's default threshold applies")
    else:
        print(f"Wrote autoCompactWindow={window} into {target}")
    print(f"  {COMPACT_WINDOW_NOTE}")
    return 0


# Whether a running session picks up a changed threshold (checked live, #404)
COMPACT_WINDOW_NOTE = "Claude Code reads it when a session starts: it applies from the next session on."


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("show", help="every setting, its value and where it lives")
    check_parser = commands.add_parser("check", help="check all settings or one group")
    check_parser.add_argument("group", nargs="?", choices=settings.GROUPS)
    set_parser = commands.add_parser("set", help="change one workspace setting (or, with --global, a global one)")
    set_parser.add_argument("key")
    set_parser.add_argument("value")
    set_parser.add_argument(
        "--global",
        dest="globally",
        action="store_true",
        help="set it for every workspace, in ~/.lda/settings.properties",
    )
    args = parser.parse_args()
    if args.command == "show":
        sys.exit(show())
    if args.command == "check":
        sys.exit(check(args.group))
    sys.exit(set_value(args.key, args.value, args.globally))


if __name__ == "__main__":
    main()
