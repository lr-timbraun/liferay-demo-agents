#!/usr/bin/env python3
"""
Moves an LDA demo workspace to a newer Liferay DXP version, checks the demo afterwards, and rolls back from the
snapshot it took first.

  python <skill_dir>/scripts/upgrade_workspace.py --status                  Version, supported list, recommended target.
  python <skill_dir>/scripts/upgrade_workspace.py --to <version> --check    Validate the upgrade; change nothing.
  python <skill_dir>/scripts/upgrade_workspace.py --to <version>            Upgrade, then verify.
  python <skill_dir>/scripts/upgrade_workspace.py --verify                  Only the checks after an upgrade.
  python <skill_dir>/scripts/upgrade_workspace.py --rollback <snapshot>     Back to the snapshot and its version.

Run it from the workspace root (the folder with LDM's meta). <version> takes any spelling: 2026.q4.2, dxp-2026.q4.2,
2026.Q4.2. A version LDA does not support needs --allow-unsupported (after the user confirmed it). Downgrades and the
current version are refused.

The upgrade: (1) checks; (2) Liferay stops (the database keeps running) and LDM takes a snapshot named after the
source version (pre_upgrade_<version>_<time>), which must include the database; (3) the scaffold's settings (feature flags, OSGi configs) and the Blade workspace's product version; (4) the project stops, and LDM boots
the new image and runs Liferay's database upgrade; (5) the preflight and read-only checks: every component file in
liferay/ (sites, style books, fragment sets, taxonomy, roles, users, objects, workflows, entries, content,
Collections, data sets, catalogs, microservices, navigation menus, the instance) is compared with Liferay by its deploy script's
--verify, in dependency order, one line each: matches, differs (with the differences), fails its script's checks (not
compared) or not verified (the script has no --verify mode); Liferay serves every deployed frontend client extension (their zips in osgi/modules/ survive the
image change and are not rebuilt: they hold static files, nothing compiled against a Liferay version; microservices
run in their own containers, which the preflight checks), every page matches its layout file
and exists, content pages and the storyboard's start URL answer. Nothing in the demo is redeployed or changed; a
difference fails the check. (6) A summary. Exit code 0 when every step and check passed, 1 otherwise; on a failure after the snapshot
the summary names the rollback command.
"""

import argparse
import datetime
import functools
import json
import re
import shutil
import sys
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import client_extensions, liferay_version
from lda.ldm import command as ldm_command
from lda.snapshots import (
    BOOT_TIMEOUT,
    Report,
    capture,
    guest_status,
    restore,
    run,
    section,
    take_snapshot,
    wait_reachable,
)

EXTENSION = Path(__file__).resolve().parents[3]
SKILLS = EXTENSION / "skills"
GRADLE_PROPERTIES = Path("liferay/gradle.properties")
PRODUCT_KEY = "liferay.workspace.product"
SNAPSHOT_RE = re.compile(r"^pre_upgrade_(\d{4})_q([1-4])_(\d+)(_lts)?_\d{8}_\d{6}$")

# Client extension type -> the skill script that builds, deploys and verifies its project (named as the repair)
CX_SCRIPTS = {
    "customElement": SKILLS / "create-custom-element" / "scripts" / "deploy_custom_element.py",
    "globalCSS": SKILLS / "global-css-creation" / "scripts" / "deploy_global_css.py",
    "globalJS": SKILLS / "global-js-creation" / "scripts" / "deploy_global_js.py",
}
MICROSERVICE_SCRIPT = SKILLS / "liferay-microservices" / "scripts" / "deploy_microservice.py"
PAGE_SCRIPT = SKILLS / "page-creation" / "scripts" / "page_assembly_api.py"
PREFLIGHT = EXTENSION / "scripts" / "preflight.py"
SCAFFOLD = EXTENSION / "scripts" / "scaffold-workspace.py"
FOLDER = "folder:"
PAGE_ENDPOINTS = {"MasterPage": "master-pages", "DisplayPageTemplate": "display-page-templates"}

# Component files and folders in dependency order, each compared with Liferay by its deploy script's read-only
# --verify. A folder component is named by the file that marks it, with FOLDER: its script takes the folder. Navigation menus and the instance point at pages, so
# they run after the pages (LATE_COMPONENTS). Microservices are compared with the client extensions.
COMPONENTS = [
    ("site", "liferay/sites/*/site.json", "space-site-management/scripts/deploy_site.py"),
    ("style book", FOLDER + "liferay/stylebooks/*/style-book.json", "style-book-creation/scripts/deploy_style_book.py"),
    ("fragment set", FOLDER + "liferay/fragments/*/collection.json", "create-fragment/scripts/deploy_fragments.py"),
    ("taxonomy", "liferay/taxonomy/*/taxonomy.json", "liferay-content/scripts/deploy_taxonomy.py"),
    ("role", "liferay/roles/*/role.json", "user-permission-management/scripts/deploy_role.py"),
    ("users", "liferay/users/*/users.json", "user-permission-management/scripts/deploy_users.py"),
    ("object", "liferay/objects/*/definition.json", "liferay-objects/scripts/create-object-definition.py"),
    ("workflow", FOLDER + "liferay/workflows/*/workflow.json", "liferay-workflows/scripts/deploy_workflow.py"),
    ("object entries", "liferay/objects/*/entries.json", "liferay-objects/scripts/deploy_entries.py"),
    ("content", "liferay/content/*/content.json", "liferay-content/scripts/deploy_content.py"),
    ("collection", "liferay/collections/*/collection.json", "collection-creation/scripts/deploy_collection.py"),
    ("data set", "liferay/data-sets/*/data-set.json", "data-set-creation/scripts/deploy_data_set.py"),
    (
        "product categories",
        "liferay/commerce/*/categories.json",
        "catalog-management/scripts/deploy_product_categories.py",
    ),
    ("catalog", "liferay/commerce/*/catalog.json", "catalog-management/scripts/deploy_catalog.py"),
]
LATE_COMPONENTS = [
    (
        "navigation menu",
        "liferay/navigation/*/navigation-menu.json",
        "space-site-management/scripts/deploy_navigation_menu.py",
    ),
    ("instance", "liferay/instance.json", "space-site-management/scripts/deploy_instance_settings.py"),
]
MAX_DIFFERENCES = 10
RULE_ID = re.compile(r"\[[a-z0-9-]+\.[a-z0-9-]+\]")  # the id a refusal that enforces a skill rule starts with


def rollback_hint(snapshot):
    return f'To undo the upgrade: python "{Path(__file__).resolve()}" --rollback {snapshot}'


def python_script(script, *args):
    return [sys.executable, script, *args]


def has_verify(script):
    """True when the script has a read-only --verify mode."""
    try:
        return '"--verify"' in Path(script).read_text(encoding="utf-8")
    except OSError:
        return False


# ---------------------------------------------------------------- versions and checks


def read_product():
    if not GRADLE_PROPERTIES.exists():
        return None
    for line in GRADLE_PROPERTIES.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.partition("=")
        if sep and key.strip() == PRODUCT_KEY:
            return value.strip()
    return None


def write_product(version):
    """Sets liferay.workspace.product in liferay/gradle.properties; True when the file changed."""
    lines = GRADLE_PROPERTIES.read_text(encoding="utf-8").splitlines()
    wanted = f"{PRODUCT_KEY}={version.blade}"
    index = next((i for i, line in enumerate(lines) if line.partition("=")[0].strip() == PRODUCT_KEY), None)
    if index is None:
        lines.append(wanted)
    elif lines[index].strip() == wanted:
        return False
    else:
        lines[index] = wanted
    GRADLE_PROPERTIES.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return True


def snapshot_name(version, now=None):
    stamp = (now or datetime.datetime.now()).strftime("%Y%m%d_%H%M%S")
    return f"pre_upgrade_{version.tag.replace('.', '_').replace('-', '_')}_{stamp}"  # not a language key


def snapshot_version(name):
    """The source version a pre_upgrade snapshot was taken on, or None."""
    match = SNAPSHOT_RE.match(name or "")
    if not match:
        return None
    year, quarter, patch, lts = match.groups()
    return liferay_version.Version(int(year), int(quarter), int(patch), bool(lts))


def upgrade_problems(current, target, allow_unsupported):
    """Why the upgrade from `current` to `target` must not run (empty when it may)."""
    problems = []
    if target is None:
        return ["the target is not a Liferay DXP quarterly version (e.g. 2026.q4.2)"]
    if current is None:
        problems.append("the workspace's current Liferay version is unknown")
    elif target.key == current.key:
        problems.append(f"the workspace already runs {current.label}")
    elif target.key < current.key:
        problems.append(f"{target.label} is older than the workspace's {current.label}: downgrades are not supported")
    if not liferay_version.is_supported(target) and not allow_unsupported:
        suggestion = liferay_version.upgrade_target(current)
        hint = f" (recommended: {suggestion.label})" if suggestion else ""
        problems.append(
            f"{target.label} is not a version LDA supports, so it is untested. Supported: "
            f"{liferay_version.supported_labels()}{hint}. Pass --allow-unsupported once the user has confirmed it"
        )
    if not GRADLE_PROPERTIES.exists():
        problems.append(f"{GRADLE_PROPERTIES} is missing: this is not an LDA workspace (run from its root)")
    if not shutil.which("ldm"):
        problems.append("ldm is not on the PATH")
    return problems


def status_report(current, source):
    """What --status prints: the version, whether it is supported, and the recommended upgrade target."""
    target = liferay_version.upgrade_target(current)
    supported = liferay_version.is_supported(current)
    if current is None:
        message = f"The workspace's Liferay version is unknown ({source})."
    elif target and supported:
        message = f"Liferay {target.label}, a newer patch release of {current.label}, is supported."
    elif target:
        message = f"Liferay {current.label} is not supported; recommended upgrade: {target.label}."
    elif not supported:
        message = (
            f"Liferay {current.label} is not supported and no supported version is newer: no upgrade is "
            "recommended (downgrades are not supported)."
        )
    else:
        message = f"Liferay {current.label} is supported and current."
    return {
        "current": current.label if current else None,
        "source": source,
        "supported": [version.label for version in liferay_version.supported()],
        "is_supported": supported,
        "recommended": target.label if target else None,
        "recommended_tag": target.tag if target else None,
        "message": message,
    }


# ---------------------------------------------------------------- steps


def cx_script(project):
    """(script, arguments) that rebuild and redeploy a client extension project, or (None, reason)."""
    try:
        descriptor = client_extensions.read_descriptor((project / "client-extension.yaml").read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        return None, f"cannot read client-extension.yaml ({error})"
    types = {entry.get("type") for key, entry in descriptor.items() if key != "assemble" and isinstance(entry, dict)}
    if types & client_extensions.MICROSERVICE_TYPES:
        return MICROSERVICE_SCRIPT, [f"liferay/client-extensions/{project.name}"]
    for entry_type, script in CX_SCRIPTS.items():
        if entry_type in types:
            return script, [project.name]
    return None, f"no LDA script deploys the types {', '.join(sorted(t for t in types if t)) or 'none'}"


def check_client_extensions(report, host, modules=Path("osgi/modules")):
    """Read-only: every frontend client extension project is deployed (its zip in osgi/modules/) and Liferay serves
    every file it names. Microservices are left to the preflight (container state, OAuth scope grants)."""
    root = Path("liferay/client-extensions")
    projects = sorted(p for p in root.iterdir() if (p / "client-extension.yaml").is_file()) if root.is_dir() else []
    if not projects:
        report.note("client extensions", "none in liferay/client-extensions")
    for project in projects:
        script, args = cx_script(project)
        if script == MICROSERVICE_SCRIPT:
            # Read-only since #179, which moved the repair to --repair: a script without --repair still repairs
            # under --verify, so it is not run
            if has_verify(script) and '"--repair"' in script.read_text(encoding="utf-8"):
                verify_component(report, "microservice", args[0], script)
            else:
                report.note(f"client extension {project.name}", "microservice: not verified (the preflight checks it)")
            continue
        if script and has_verify(script):
            verify_component(report, "client extension", project.name, script)
            continue
        repair = f'; redeploy it: python "{script}" {" ".join(args)}' if script else ""
        deployed = modules / f"{project.name}.zip"
        if not deployed.is_file():
            report.add(False, f"client extension {project.name}", f"not deployed (no {deployed}){repair}")
            continue
        try:
            entries = client_extensions.read_config(deployed)
        except (OSError, ValueError, zipfile.BadZipFile) as error:
            report.add(False, f"client extension {project.name}", f"cannot read {deployed} ({error}){repair}")
            continue
        problems = client_extensions.verify_assets(host, entries, timeout=60)
        files = len(client_extensions.asset_paths(entries))
        detail = "; ".join(problems) + repair if problems else f"Liferay serves its {files} file(s)"
        report.add(not problems, f"client extension {project.name}", detail)


def component_targets(components, root=Path(".")):
    """(label, target, script) in the order of `components`; the target is the file, or the folder its marker names."""
    targets = []
    for label, pattern, script in components:
        folder = pattern.startswith(FOLDER)
        for path in sorted(root.glob(pattern.removeprefix(FOLDER))):
            targets.append((label, (path.parent if folder else path).as_posix(), SKILLS / script))
    return targets


def differences(output):
    """The lines of a --verify answer that name what differs: its Error line and the '  - ' lines under it."""
    lines = [line.rstrip() for line in output.splitlines() if line.strip()]
    found = [line.strip() for line in lines if line.startswith("Error") or line.lstrip().startswith("- ")]
    found = found or lines[-3:]
    more = len(found) - MAX_DIFFERENCES
    return found[:MAX_DIFFERENCES] + ([f"(and {more} more)"] if more > 0 else [])


def verify_component(report, label, target, script, *, prefix=()):
    """Runs one deploy script's read-only --verify; one report line: matches, differs, or not verified."""
    step = f"{label} {target}"
    if not has_verify(script):
        report.note(step, f"not verified ({Path(script).name} has no --verify mode)")
        return None
    code, output = capture(python_script(script, *prefix, target, "--verify"))
    if code == 0:
        return report.add(True, step, "matches")
    return report.add(False, step, verdict(output, lambda: capture(python_script(script, *prefix, target, "--check"))))


def verdict(output, check):
    """The report detail of a failed --verify. A file its script refuses (written before a newer skill rule) was not
    compared: its --check fails, or the refusal names the rule it enforces ('[skill.rule]', which a difference never
    carries; rules that need Liferay's answer are only enforced online)."""
    if RULE_ID.search(output):
        return "fails its script's checks: " + " | ".join(differences(output))
    check_code, check_output = check()
    if check_code != 0:
        return "fails its script's checks: " + " | ".join(differences(check_output))
    return "differs: " + " | ".join(differences(output))


def verify_components(report, components):
    targets = component_targets(components)
    for label, target, script in targets:
        verify_component(report, label, target, script)
    return targets


def start_urls(host, plan=Path("liferay/specs/DEMO_PLAN.md")):
    """URLs on this host named in the storyboard's 'Before the Demo' section (the start URL), else its first one."""
    if not plan.exists():
        return []
    text = plan.read_text(encoding="utf-8", errors="replace")
    pattern = re.escape(host.rstrip("/")) + r"[^\s)`'\"<>|*]*"
    before = re.search(r"^## [\d.\s]*Before the Demo\s*$(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    urls = re.findall(pattern, before.group(1)) if before else []
    if not urls:
        urls = re.findall(pattern, text)[:1]
    return list(dict.fromkeys(url.rstrip(".,;:") for url in urls))


def page_url(host, site_path, page):
    """The public URL of a content page from the site-pages API answer, or None."""
    friendly = page.get("friendlyUrlPath") or next(iter((page.get("friendlyUrlPath_i18n") or {}).values()), None)
    return f"{host}/web{site_path}{friendly}" if site_path and friendly else None


def verify_pages(report, liferay):
    layouts = sorted(Path("liferay/specs/pages").glob("*.layout.json"))
    if not layouts:
        report.note("pages", "no layout files in liferay/specs/pages")
    site_paths = {}
    for path in layouts:
        try:
            layout = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            report.add(False, f"page {path.name}", f"cannot read the layout file ({error})")
            continue
        # --verify also resolves the references, as --dry-run does, and compares the deployed page with the file
        mode = "--verify" if has_verify(PAGE_SCRIPT) else "--dry-run"
        code, output = capture(python_script(PAGE_SCRIPT, str(path), mode))
        if code != 0 and mode == "--verify":
            check = functools.partial(capture, python_script(PAGE_SCRIPT, str(path), "--dry-run"))
            report.add(False, f"page {path.name}", verdict(output, check))
            continue
        if code != 0:
            last = [line.strip() for line in output.strip().splitlines() if line.strip()][-3:]
            report.add(False, f"page {path.name} references", " | ".join(last))
            continue
        site, page = layout.get("site", ""), layout.get("page", "")
        endpoint = PAGE_ENDPOINTS.get(layout.get("type"), "site-pages")
        status, data = liferay.get(
            f"/o/headless-admin-site/v1.0/sites/{urllib.parse.quote(site)}/{endpoint}/{urllib.parse.quote(page)}"
        )
        if status != 200:
            report.add(False, f"page {path.name}", f"{endpoint} '{page}' in site '{site}' answered HTTP {status}")
            continue
        resolved = "matches its file" if mode == "--verify" else "references resolve"
        if endpoint != "site-pages":
            report.add(True, f"page {path.name}", f"{resolved}, the page exists")
            continue
        if site not in site_paths:
            site_status, site_data = liferay.get(f"/o/headless-admin-site/v1.0/sites/{urllib.parse.quote(site)}")
            site_paths[site] = (site_data or {}).get("friendlyUrlPath") if site_status == 200 else None
        url = page_url(liferay.host, site_paths[site], data if isinstance(data, dict) else {})
        if not url:
            report.add(True, f"page {path.name}", f"{resolved}, the page exists (no URL to open)")
            continue
        code = guest_status(url)
        if code == 200:
            report.add(True, f"page {path.name}", f"{resolved}, {url} answers")
        elif code in (401, 403, 404):
            report.add(True, f"page {path.name}", f"{resolved}, the page exists (HTTP {code} as guest)")
        else:
            report.add(False, f"page {path.name}", f"{url} answered HTTP {code}")


def verify(report):
    from lda.rest import Liferay

    section("Preflight")
    report.add(run(python_script(PREFLIGHT), timeout=600), "preflight")
    liferay = Liferay()
    section("Components")
    if not verify_components(report, COMPONENTS):
        report.note("components", "no component files in liferay/")
    section("Client extensions")
    check_client_extensions(report, liferay.host)
    section("Pages")
    verify_pages(report, liferay)
    section("Navigation menus and instance")
    if not verify_components(report, LATE_COMPONENTS):
        report.note("navigation menus and instance", "none in liferay/")
    section("Storyboard start URL")
    urls = start_urls(liferay.host)
    if not urls:
        report.note("start URL", "liferay/specs/DEMO_PLAN.md names no URL on this host")
    for url in urls:
        code = guest_status(url)
        report.add(code == 200, f"start URL {url}", f"HTTP {code}")


def check_running(report, expected):
    running, where = liferay_version.workspace_version()
    label = running.label if running else "unknown"
    report.add(running is not None and running.key == expected.key, "running version", f"{label} ({where})")


def upgrade(args):
    current, source = liferay_version.workspace_version()
    target = liferay_version.parse(args.to)
    print(f"Workspace: Liferay {current.label if current else 'unknown'} (from the {source})")
    print(f"Target:    Liferay {target.label if target else args.to}")
    problems = upgrade_problems(current, target, args.allow_unsupported)
    if problems:
        print("Cannot upgrade:")
        for problem in problems:
            print(f"  - {problem}")
        return 1
    snapshot = snapshot_name(current)
    if args.check:
        print("The upgrade can run. It will:")
        print(f"  1. take the LDM snapshot {snapshot} (with the database and the search index)")
        print(f"  2. refresh the scaffold's settings and set {PRODUCT_KEY}={target.blade}")
        print(f"  3. run ldm run --tag {target.tag} --upgrade-db (Liferay's database upgrade)")
        print(
            "  4. run the preflight, compare every component file with Liferay (--verify), and check the client "
            "extensions, every page and the storyboard's start URL"
        )
        return 0

    report = Report()
    section(f"1. Snapshot of Liferay {current.label}")
    # Of the running project: LDM stops Liferay for the copy, and search must run (lib/lda/snapshots.py)
    if not take_snapshot(report, snapshot):
        report.summary("Upgrade stopped before any change (start Liferay again with `ldm run`)")
        return 1

    section("2. Workspace settings")
    # The flags of the target release: some only older releases need (lib/lda/requirements.py, RELEASE_FLAGS)
    scaffold = python_script(SCAFFOLD, "--mode", "activate", "--liferay", target.tag)
    report.add(run(scaffold), "scaffold settings (flags, OSGi configs)")
    previous = read_product()
    changed = write_product(target)
    report.add(True, str(GRADLE_PROPERTIES), f"{previous} -> {target.blade}" if changed else "already set")

    section(f"3. Liferay {target.label} with database upgrade")
    # LDM changes the image only of a stopped project; the snapshot of step 1 replaces its own backup
    report.add(run(ldm_command("stop", "-y")), "project stopped")
    command = ldm_command("run", "--tag", target.tag, "--upgrade-db", "--no-backup-on-upgrade", "-y")
    if not report.add(run(command, timeout=BOOT_TIMEOUT), f"ldm run --tag {target.tag} --upgrade-db"):
        report.summary("Upgrade failed", on_failure=rollback_hint(snapshot))
        return 1
    check_running(report, target)
    if not wait_reachable(report):
        report.summary("Upgrade failed", on_failure=rollback_hint(snapshot))
        return 1

    verify(report)
    report.summary(f"Upgrade {current.label} -> {target.label}", on_failure=rollback_hint(snapshot))
    return 1 if report.failed else 0


def rollback(args):
    source = snapshot_version(args.rollback)
    if source is None:
        print(f"'{args.rollback}' is not a snapshot this script took (pre_upgrade_<version>_<date>_<time>).")
        print("List the snapshots with `ldm restore --list`.")
        return 1
    print(f"Rolling back to snapshot {args.rollback} (Liferay {source.label})")
    report = Report()
    section("1. Workspace settings")
    # Before the restore: LDM reads the product version from the Blade workspace while it restores
    changed = write_product(source)
    report.add(True, str(GRADLE_PROPERTIES), f"{PRODUCT_KEY}={source.blade}" if changed else "already set")
    section("2. Restore")
    report.add(run(ldm_command("stop", "-y")), "project stopped")
    if not restore(report, args.rollback):
        report.summary("Rollback failed")
        return 1
    section(f"3. Liferay {source.label}")
    run(ldm_command("stop", "-y"))  # restore may leave containers running; the image changes only when stopped
    command = ldm_command("run", "--tag", source.tag, "--no-upgrade-db", "-y")
    if not report.add(run(command, timeout=BOOT_TIMEOUT), f"ldm run --tag {source.tag}"):
        report.summary("Rollback failed")
        return 1
    check_running(report, source)
    if not wait_reachable(report):
        report.summary("Rollback failed")
        return 1
    verify(report)
    report.summary(f"Rollback to {source.label}")
    return 1 if report.failed else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--status", action="store_true", help="print the version, the supported list and a target")
    action.add_argument("--to", metavar="VERSION", help="upgrade to this Liferay version")
    action.add_argument("--verify", action="store_true", help="only run the checks after an upgrade")
    action.add_argument("--rollback", metavar="SNAPSHOT", help="restore a pre_upgrade snapshot and its version")
    parser.add_argument("--check", action="store_true", help="with --to: validate only, change nothing")
    parser.add_argument("--allow-unsupported", action="store_true", help="with --to: accept an unsupported version")
    args = parser.parse_args()
    if not Path("meta").exists():
        sys.exit("Error: no LDM meta file here. Run this from the workspace root.")
    if args.status:
        print(json.dumps(status_report(*liferay_version.workspace_version()), indent=2))
        return 0
    if args.to:
        return upgrade(args)
    if args.rollback:
        return rollback(args)
    report = Report()
    verify(report)
    report.summary("Checks")
    return 1 if report.failed else 0


if __name__ == "__main__":
    sys.exit(main())
