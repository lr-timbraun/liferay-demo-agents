#!/usr/bin/env python3
import argparse
import os
import shutil
import sys

# Locate the extension's shared library (lib/lda) from wherever this script lives
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import claude_settings, compaction, ldm, liferay_version, tomcat, version
from lda import settings as lda_settings
from lda.requirements import OSGI_CONFIGS, RELEASE_FLAGS, required_flags

OWNED_NOTE = (
    "<!-- Owned by the LDA plugin: replaced on every /lda:init, /lda:activate and /lda:resume, so edits here are lost. "
    "Project-specific rules go into ORCHESTRATOR.local.md. -->"
)

LOCAL_RULES = """# Project Rules

**Owned by you.** LDA creates this file once and never changes it. It is loaded after the plugin's rules (`ORCHESTRATOR.md` and `ORCHESTRATOR.<cli>.md`), so the rules here refine or override them. Put what applies only to this demo here, such as the prospect's naming conventions, languages, tone, or things to avoid.
"""


FLAG_HEADER = "# Feature flags required by Liferay Demo Agents (LDA)"


def without_empty_flag_headers(lines):
    """The lines without an LDA flag header that no longer heads a flag (its flags were removed), and without the
    blank line before it."""
    result = []
    for index, line in enumerate(lines):
        following = next((rest for rest in lines[index + 1 :] if rest.strip()), "")
        heads_flags = following.startswith(("# ", "feature.flag.")) and following != FLAG_HEADER
        if line == FLAG_HEADER and not heads_flags:
            if result and not result[-1].strip():
                result.pop()
            continue
        result.append(line)
    return result


def is_label_comment(line, label):
    """True for the comment the scaffold wrote above a release flag: its label, or an earlier label of the same name
    (the text before " ("), e.g. "# Data Set Manager (data sets before 2026.Q3)" for the label that says 2026.Q4."""
    name = label.split(" (")[0]
    return line == f"# {label}" or line.startswith(f"# {name} (")


def ensure_feature_flags(release=None):
    """Makes sure every feature flag the Liferay release needs (requirements.required_flags) is set to true in
    files/portal-ext.properties, and removes the flags only older releases need (requirements.RELEASE_FLAGS) once the
    release no longer needs them, e.g. after an upgrade. `release` is a liferay_version.Version; without one the
    workspace's own (lda.settings.workspace_flags). Other lines (also those LDM merged in from its common properties)
    are kept; a flag set to anything but true is corrected. Returns the flags that changed: they take effect only
    after Liferay restarts."""
    path = "./files/portal-ext.properties"
    required = required_flags(release) if release else lda_settings.workspace_flags()
    # Without a known release no release flag is removed either: the scaffold never guesses
    known = release is not None or liferay_version.workspace_version()[0] is not None
    os.makedirs("./files", exist_ok=True)
    lines = []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    found, changed, removed, kept = set(), [], [], []
    for line in lines:
        key, _, value = line.partition("=")
        flag = key.strip()[len("feature.flag.") :] if key.strip().startswith("feature.flag.") else None
        if known and flag in RELEASE_FLAGS and flag not in required:
            if kept and is_label_comment(kept[-1], RELEASE_FLAGS[flag][0]):
                kept.pop()
            removed.append(flag)
            continue
        if flag in required:
            found.add(flag)
            if value.strip().lower() != "true":
                line = f"feature.flag.{flag}=true"
                changed.append(flag)
        kept.append(line)
    lines = without_empty_flag_headers(kept)
    missing = [flag for flag in required if flag not in found]
    if missing:
        lines.append("")
        lines.append(FLAG_HEADER)
        for flag in missing:
            lines.append(f"# {required[flag]}")
            lines.append(f"feature.flag.{flag}=true")
        changed.extend(missing)
    if changed or removed:
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    if changed:
        print(f"Set required feature flags in {path}: {', '.join(changed)}")
    if removed:
        print(f"Removed feature flags this Liferay release does not need from {path}: {', '.join(removed)}")
    if not changed and not removed:
        print(f"All required feature flags are already set in {path}")
    return changed + removed


def ensure_osgi_configs():
    """Makes sure the OSGi configuration files LDA needs exist in osgi/configs/ with the required values, keeping every
    other setting in them. Returns the files that changed."""
    changed = []
    for name, settings in OSGI_CONFIGS.items():
        path = os.path.join("osgi", "configs", name)
        lines = []
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                lines = f.read().splitlines()
        updated = False
        for key, value in settings.items():
            index = next((i for i, line in enumerate(lines) if line.strip().startswith(f"{key}=")), None)
            if index is None:
                lines.append(f"{key}={value}")
                updated = True
            elif lines[index].strip() != f"{key}={value}":
                lines[index] = f"{key}={value}"
                updated = True
        if updated:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
            changed.append(name)
            print(f"Updated {path}")
    if not changed:
        print("All required OSGi configurations are already in place")
    return changed


def ensure_tomcat_proxy():
    """Makes Tomcat take the scheme and port from LDM's proxy (lib/lda/tomcat.py, #522, #558). Returns the files that changed."""
    result = tomcat.ensure_root_context()
    path = tomcat.ROOT_CONTEXT.as_posix()
    if result == "unreadable":
        print(
            f"Warning: {path} has no </Context>, so the RemoteIpValve could not be added. Add this line inside its "
            f"<Context> element: {tomcat.VALVE}"
        )
        return []
    if result is None:
        print(f"{path} already takes the scheme and port from LDM's proxy")
        return []
    print(
        f"{'Created' if result == 'created' else 'Updated'} {path}: Tomcat takes the scheme and port from LDM's proxy"
    )
    return [path]


def copy_plugin_owned(source, target):
    """Copies a plugin-owned file into the workspace, replacing the build note meant for plugin developers with a
    note that says the file is replaced on every run."""
    with open(source, encoding="utf-8") as f:
        lines = [
            line
            for line in f.read().splitlines()
            if not line.startswith("<!-- Generated by") and not line.startswith("Generated by `scripts/")
        ]
    with open(target, "w", encoding="utf-8") as f:
        f.write(OWNED_NOTE + "\n" + "\n".join(lines).lstrip("\n") + "\n")


def update_gitignore(file_path, exclusions):
    """Safely appends exclusions to a gitignore file without duplicating lines."""
    os.makedirs(os.path.dirname(file_path), exist_ok=True)
    existing_lines = set()

    if os.path.exists(file_path):
        with open(file_path, encoding="utf-8") as f:
            for line in f:
                existing_lines.add(line.strip())

    append_lines = []
    for exc in exclusions:
        if exc.strip() and exc.strip() not in existing_lines:
            append_lines.append(f"{exc}\n")

    if append_lines:
        with open(file_path, "a", encoding="utf-8") as f:
            if os.path.exists(file_path) and os.path.getsize(file_path) > 0:
                f.write("\n")
            f.writelines(append_lines)
        print(f"Appended missing exclusions to {file_path}")


def create_workspace_context_files(extension_dir):
    """Writes the workspace's orchestrator context. Plugin-owned files (ORCHESTRATOR.md, ORCHESTRATOR.<cli>.md,
    SWARM_REGISTRY.md) are replaced on every run; ORCHESTRATOR.local.md belongs to the user and is created once.
    CLAUDE.md and GEMINI.md import the plugin's files first and the local rules last, so the local rules win."""
    templates = os.path.join(extension_dir, "templates")
    shutil.copyfile(os.path.join(templates, "ORCHESTRATOR.template.md"), "./ORCHESTRATOR.md")
    print("Refreshed workspace orchestrator ./ORCHESTRATOR.md")
    copy_plugin_owned(os.path.join(templates, "SWARM_REGISTRY.md"), "./SWARM_REGISTRY.md")
    print("Refreshed workspace swarm registry ./SWARM_REGISTRY.md")
    if not os.path.exists("./ORCHESTRATOR.local.md"):
        with open("./ORCHESTRATOR.local.md", "w", encoding="utf-8") as f:
            f.write(LOCAL_RULES)
        print("Created ./ORCHESTRATOR.local.md for project-specific rules")

    for cli, context_path in [("claude", "./CLAUDE.md"), ("gemini", "./GEMINI.md")]:
        addendum = f"ORCHESTRATOR.{cli}.md"
        copy_plugin_owned(os.path.join(templates, addendum), f"./{addendum}")
        print(f"Refreshed workspace orchestrator addendum ./{addendum}")
        imports = ["@ORCHESTRATOR.md", f"@{addendum}", "@ORCHESTRATOR.local.md"]
        if not os.path.exists(context_path):
            content = "\n".join(imports) + "\n"
        else:
            with open(context_path, encoding="utf-8") as f:
                lines = f.read().splitlines()
            # Keep everything the user wrote; put the three imports in order where the first one was, or at the end
            positions = [i for i, line in enumerate(lines) if line.strip() in imports]
            if [lines[i].strip() for i in positions] == imports:
                continue
            at = positions[0] if positions else len(lines)
            rest = [line for line in lines if line.strip() not in imports]
            at = min(at, len(rest))
            content = "\n".join(rest[:at] + imports + rest[at:]) + "\n"
        with open(context_path, "w", encoding="utf-8") as f:
            f.write(content)
        print(f"Wrote workspace context file {context_path}")


def apply_compact_window():
    """Writes orchestrator.compact_window as autoCompactWindow into .claude/settings.local.json (Claude Code
    compacts the orchestrator's session there). The file belongs to the user: only that key changes, and a file
    that is not valid JSON is left alone with a warning instead of failing the scaffold."""
    target = claude_settings.LOCAL_SETTINGS.as_posix()
    try:
        value, origin, result = lda_settings.sync_compact_window()
    except (ValueError, claude_settings.SettingsFileError) as error:
        print(f"WARNING: compaction threshold not written: {error}")
        return
    if result == "unchanged":
        print(f"Compaction threshold in {target} is up to date ({lda_settings.COMPACT_WINDOW}={value}, {origin})")
    elif result == "removed":
        print(f"Removed autoCompactWindow from {target} ({lda_settings.COMPACT_WINDOW}=auto)")
    else:
        print(f"Wrote autoCompactWindow={value} into {target} ({lda_settings.COMPACT_WINDOW}, {origin})")


def main():
    parser = argparse.ArgumentParser(description="LDA Workspace Scaffolding and Environment Config Orchestrator.")
    parser.add_argument("--mode", choices=["init", "activate"], required=True, help="Orchestration mode")
    parser.add_argument("--host", help="Liferay Host URL (only required for init mode)")
    parser.add_argument(
        "--liferay",
        help="the Liferay release the flags are for, e.g. 2026.q4.3 (the upgrade's target); default: the workspace's",
    )

    args = parser.parse_args()

    # 1. Resolve LDM meta configurations dynamically
    meta = ldm.read_meta()
    admin_email, admin_password = ldm.get_default_admin(meta)

    # Resolve host based on mode (LDA always runs Liferay over SSL)
    if args.mode == "init":
        if not args.host:
            print("Error: --host parameter is required for init mode.")
            sys.exit(1)
        host = ldm.https_host(args.host)
    else:  # activate
        host = ldm.get_host(meta)
    print(f"Resolved LIFERAY_HOST: {host}")

    # 2. Feature flags, OSGi configurations (lib/lda/requirements.py) and the Tomcat proxy setting
    # (lib/lda/tomcat.py) LDA needs; they apply after a restart
    release = liferay_version.parse(args.liferay) if args.liferay else None
    if args.liferay and release is None:
        print(f"Error: --liferay {args.liferay} is no Liferay release (e.g. 2026.q4.3 or 2026.q1.16-lts).")
        sys.exit(1)
    changed = ensure_feature_flags(release) + ensure_osgi_configs() + ensure_tomcat_proxy()

    # 3. Print resolved administrator credentials
    print(f"Resolved default admin credentials from LDM meta: {admin_email}")

    # 4. Scaffold Folders (Created inside ./liferay so they are version-controlled and shared)
    os.makedirs("./liferay/specs/objects", exist_ok=True)
    os.makedirs("./liferay/specs/fragments", exist_ok=True)
    os.makedirs("./liferay/specs/client-extensions", exist_ok=True)
    os.makedirs("./liferay/specs/stylebooks", exist_ok=True)
    os.makedirs("./liferay/specs/pages", exist_ok=True)
    os.makedirs("./liferay/specs/workflows", exist_ok=True)
    os.makedirs("./liferay/input", exist_ok=True)
    os.makedirs("./liferay/feedback", exist_ok=True)

    # Resolve global extension root directory
    extension_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    create_workspace_context_files(extension_dir)
    # The LDA version that wrote these files: the plugin's hook asks for /lda:resume when a session starts with
    # another version (an update since this run)
    if compaction.write_version_stamp(version.label()):
        print(f"Recorded LDA {version.label()} in ./{compaction.VERSION_STAMP}")

    # Workspace settings (image provider, ...): owned by the user, created once, never overwritten (/lda:settings)
    if lda_settings.ensure_workspace_file():
        print(f"Created ./{lda_settings.WORKSPACE_FILE} for workspace settings (/lda:settings changes them)")
    apply_compact_window()

    # 5. Git Exclusions Setup
    ai_exclusions = [
        "# AI & Agent Workspace Configurations",
        ".env",
        "scripts/",
        "dist/",
        ".claude/",
        ".cursor/",
        ".gemini/",
        ".github/",
        ".windsurf/",
        ".workspace-rules/",
    ]

    # Only update ./liferay/.gitignore, as the root directory is not versioned
    update_gitignore("./liferay/.gitignore", ai_exclusions)

    # 6. Generate local .env File (Only if missing to protect custom configurations on resume)
    env_path = "./.env"
    if not os.path.exists(env_path):
        env_content = f"""LIFERAY_HOST={host}
LIFERAY_ADMIN_EMAIL_ADDRESS={admin_email}
LIFERAY_ADMIN_PASSWORD={admin_password}
"""
        with open(env_path, "w", encoding="utf-8") as f:
            f.write(env_content)
        print(f"Successfully generated local configuration file {env_path}")
    else:
        print(
            f"Local configuration file {env_path} already exists. Skipping generation to protect your active settings."
        )

    if changed:
        print(
            "RESTART REQUIRED: these settings apply when Liferay starts. If Liferay is already running, restart it "
            "(`ldm restart`), then run the preflight to confirm."
        )
    print("Workspace Scaffolding and Scaffolding Orchestration Complete!")


if __name__ == "__main__":
    main()
