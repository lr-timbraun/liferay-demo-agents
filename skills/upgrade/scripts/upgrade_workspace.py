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
the new image and runs Liferay's database upgrade; (5) the preflight and read-only checks: Liferay serves every
deployed frontend client extension (their zips in osgi/modules/ survive the image change and are not rebuilt: they
hold static files, nothing compiled against a Liferay version; microservices run in their own containers, which the
preflight checks), every page layout resolves against Liferay, every page exists, content pages and the storyboard's
start URL answer. Nothing in the demo is redeployed or changed. (6) A summary. Exit code 0 when every step and check passed, 1 otherwise; on a failure after the snapshot
the summary names the rollback command.
"""

import argparse
import datetime
import json
import re
import shutil
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import client_extensions, liferay_version

EXTENSION = Path(__file__).resolve().parents[3]
SKILLS = EXTENSION / "skills"
GRADLE_PROPERTIES = Path("liferay/gradle.properties")
PRODUCT_KEY = "liferay.workspace.product"
SNAPSHOT_RE = re.compile(r"^pre_upgrade_(\d{4})_q([1-4])_(\d+)(_lts)?_\d{8}_\d{6}$")
BOOT_TIMEOUT = 3600  # the database upgrade of a large demo can take a long time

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
PAGE_ENDPOINTS = {"MasterPage": "master-pages", "DisplayPageTemplate": "display-page-templates"}


class Report:
    def __init__(self):
        self.results = []

    def add(self, ok, step, detail=""):
        self.results.append((ok, step, detail))
        print(f"  {'ok  ' if ok else 'FAIL'}  {step}{': ' + detail if detail else ''}", flush=True)
        return ok

    def note(self, step, detail):
        self.results.append((None, step, detail))
        print(f"  info  {step}: {detail}", flush=True)

    @property
    def failed(self):
        return [r for r in self.results if r[0] is False]

    def summary(self, title, rollback=None):
        passed = sum(1 for r in self.results if r[0])
        print(f"\n{title}: {passed} passed, {len(self.failed)} failed")
        for _, step, detail in self.failed:
            print(f"  - {step}{': ' + detail if detail else ''}")
        if self.failed and rollback:
            print(f'To undo the upgrade: python "{Path(__file__).resolve()}" --rollback {rollback}')


def section(title):
    print(f"\n== {title}", flush=True)


def run(command, timeout=600):
    """Runs a command, streaming its output; True when it exits with 0."""
    print("  $ " + " ".join(str(part) for part in command), flush=True)
    try:
        result = subprocess.run([str(part) for part in command], timeout=timeout)
    except subprocess.TimeoutExpired:
        print(f"  timed out after {timeout} s")
        return False
    except OSError as error:
        print(f"  cannot run {command[0]}: {error}")
        return False
    return result.returncode == 0


def capture(command, timeout=600):
    """Runs a command and returns (exit code, combined output)."""
    try:
        result = subprocess.run(
            [str(part) for part in command],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except (OSError, subprocess.SubprocessError) as error:
        return 1, str(error)
    return result.returncode, (result.stdout or "") + (result.stderr or "")


def python_script(script, *args):
    return [sys.executable, script, *args]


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


def ldm_services(meta):
    """(project, Liferay service, database service) of the LDM project, from its meta."""
    project = meta.get("project_name") or Path.cwd().name
    return project, "liferay", meta.get("db_container_name") or f"{project}-db"


def snapshot_meta(name, root=Path("snapshots")):
    """The meta of the LDM snapshot with this name, or None. LDM keeps each snapshot in snapshots/<time>/."""
    for path in sorted(root.glob("*/meta"), reverse=True):
        try:
            meta = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if meta.get("name") == name:
            return meta
    return None


def snapshot_problem(meta):
    """Why a snapshot cannot bring the demo back (None when it can). LDM skips the database dump when the database
    container is not running and still reports success (LDM 2.27, #186), so the meta must say it includes the database."""
    if meta is None:
        return "LDM reported no snapshot folder with this name"
    if str(meta.get("includes_database")).lower() != "true":
        return "the snapshot does not include the database"
    return None


def take_snapshot(report, name):
    """Stops Liferay, keeps the database running, and takes a snapshot that includes the database. Liferay is
    stopped so that the database, the document library and the search index are copied in one consistent state."""
    project, liferay, database = ldm_services(read_meta())
    if not report.add(run(["ldm", "stop", project, liferay, "-y"]), "Liferay stopped"):
        return False
    if not report.add(run(["ldm", "start", project, database, "-y"]), "database running"):
        return False
    if not report.add(run(["ldm", "snapshot", "-y", "--name", name]), f"ldm snapshot {name}"):
        return False
    problem = snapshot_problem(snapshot_meta(name))
    return report.add(problem is None, "snapshot includes the database", problem or "")


def read_meta():
    try:
        return json.loads(Path("meta").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def snapshot_name(version, now=None):
    stamp = (now or datetime.datetime.now()).strftime("%Y%m%d_%H%M%S")
    return f"pre_upgrade_{version.tag.replace('.', '_').replace('-', '_')}_{stamp}"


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
            report.note(f"client extension {project.name}", "microservice: checked by the preflight")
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


def guest_status(url):
    request = urllib.request.Request(url, headers={"User-Agent": "lda-upgrade-check"})
    try:
        with urllib.request.urlopen(request, timeout=60, context=ssl._create_unverified_context()) as response:
            return response.status
    except urllib.error.HTTPError as error:
        return error.code
    except (urllib.error.URLError, OSError):
        return None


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
        code, output = capture(python_script(PAGE_SCRIPT, str(path), "--dry-run"))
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
        if endpoint != "site-pages":
            report.add(True, f"page {path.name}", "references resolve, the page exists")
            continue
        if site not in site_paths:
            site_status, site_data = liferay.get(f"/o/headless-admin-site/v1.0/sites/{urllib.parse.quote(site)}")
            site_paths[site] = (site_data or {}).get("friendlyUrlPath") if site_status == 200 else None
        url = page_url(liferay.host, site_paths[site], data if isinstance(data, dict) else {})
        if not url:
            report.add(True, f"page {path.name}", "references resolve, the page exists (no URL to open)")
            continue
        code = guest_status(url)
        if code == 200:
            report.add(True, f"page {path.name}", f"references resolve, {url} answers")
        elif code in (401, 403, 404):
            report.add(True, f"page {path.name}", f"references resolve, the page exists (HTTP {code} as guest)")
        else:
            report.add(False, f"page {path.name}", f"{url} answered HTTP {code}")


def verify(report):
    from lda.rest import Liferay

    section("Preflight")
    report.add(run(python_script(PREFLIGHT), timeout=600), "preflight")
    liferay = Liferay()
    section("Client extensions")
    check_client_extensions(report, liferay.host)
    section("Pages")
    verify_pages(report, liferay)
    section("Storyboard start URL")
    urls = start_urls(liferay.host)
    if not urls:
        report.note("start URL", "liferay/specs/DEMO_PLAN.md names no URL on this host")
    for url in urls:
        code = guest_status(url)
        report.add(code == 200, f"start URL {url}", f"HTTP {code}")


def wait_reachable(report, timeout=900):
    """Waits until the home page answers through LDM's proxy. `ldm run` reports Liferay ready before the container's
    health check passes, and the proxy routes to it only after that, so the first requests can get the proxy's 404
    for a few minutes (seen after the database upgrade)."""
    from lda import env

    url = env.get_host().rstrip("/") + "/"
    start = time.time()
    status = guest_status(url)
    while status != 200 and time.time() - start < timeout:
        time.sleep(10)
        status = guest_status(url)
    waited = int(time.time() - start)
    return report.add(
        status == 200,
        f"Liferay reachable at {url}",
        f"after {waited} s" if status == 200 else f"HTTP {status} after {waited} s",
    )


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
        print(f"  1. stop Liferay and take the LDM snapshot {snapshot} (with the database)")
        print(f"  2. refresh the scaffold's settings and set {PRODUCT_KEY}={target.blade}")
        print(f"  3. run ldm run --tag {target.tag} --upgrade-db (Liferay's database upgrade)")
        print("  4. run the preflight and check the client extensions, every page and the storyboard's start URL")
        return 0

    report = Report()
    section(f"1. Snapshot of Liferay {current.label}")
    if not take_snapshot(report, snapshot):
        report.summary("Upgrade stopped before any change (start Liferay again with `ldm run`)")
        return 1

    section("2. Workspace settings")
    report.add(run(python_script(SCAFFOLD, "--mode", "activate")), "scaffold settings (flags, OSGi configs)")
    previous = read_product()
    changed = write_product(target)
    report.add(True, str(GRADLE_PROPERTIES), f"{previous} -> {target.blade}" if changed else "already set")

    section(f"3. Liferay {target.label} with database upgrade")
    # LDM changes the image only of a stopped project; the snapshot of step 1 replaces its own backup
    report.add(run(["ldm", "stop", "-y"]), "project stopped")
    command = ["ldm", "run", "--tag", target.tag, "--upgrade-db", "--no-backup-on-upgrade", "-y"]
    if not report.add(run(command, timeout=BOOT_TIMEOUT), f"ldm run --tag {target.tag} --upgrade-db"):
        report.summary("Upgrade failed", rollback=snapshot)
        return 1
    check_running(report, target)
    if not wait_reachable(report):
        report.summary("Upgrade failed", rollback=snapshot)
        return 1

    verify(report)
    report.summary(f"Upgrade {current.label} -> {target.label}", rollback=snapshot)
    return 1 if report.failed else 0


PROBE_RE = re.compile(r"cannot answer a search:\s*(.+)")
ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def probed_indexes(output):
    """The indexes `ldm restore` says cannot answer a search, when that is its only error and the database came
    back; otherwise None. LDM 2.27 probes them before the restored shards are ready and fails on healthy indexes
    (#187)."""
    text = ANSI_RE.sub("", output)
    if "Database restored successfully" not in text:
        return None
    errors = [line for line in text.splitlines() if "\u274c" in line or line.lstrip().startswith(("Error", "ERROR"))]
    if not errors or not all("cannot answer a search" in line for line in errors):
        return None
    match = PROBE_RE.search(text)
    if not match:
        return None
    names = [name.strip().rstrip(".") for name in match.group(1).split(",")]
    return [name for name in names if name] or None


def search_container(meta):
    """The running Elasticsearch container of the project: LDM's shared one, or the project's own."""
    project = meta.get("project_name") or Path.cwd().name
    for name in ("liferay-search-global", f"{project}-search", f"{project}-es"):
        code, output = capture(["docker", "inspect", name, "--format", "{{.State.Running}}"], timeout=20)
        if code == 0 and output.strip() == "true":
            return name
    return None


def index_answers(container, index):
    command = ["docker", "exec", container, "curl", "-s", "-o", "/dev/null", "-w", "%{http_code}"]
    code, output = capture([*command, f"http://localhost:9200/{index}/_search?size=0"], timeout=30)
    return code == 0 and output.strip() == "200"


def indexes_answer(indexes, container, timeout=120):
    """The indexes that still do not answer a search after waiting up to `timeout` seconds (empty when all do)."""
    deadline = time.time() + timeout
    waiting = list(indexes)
    while True:
        waiting = [index for index in waiting if not index_answers(container, index)]
        if not waiting or time.time() >= deadline:
            return waiting
        time.sleep(5)


def restore(report, name):
    """`ldm restore`, accepting LDM's false search-probe failure (#187) once every named index answers."""
    print(f"  $ ldm restore -y --name {name}", flush=True)
    code, output = capture(["ldm", "restore", "-y", "--name", name], timeout=BOOT_TIMEOUT)
    print(output, flush=True)
    if code == 0:
        return report.add(True, "ldm restore")
    indexes = probed_indexes(output)
    if not indexes:
        return report.add(False, "ldm restore", f"exit code {code}")
    container = search_container(read_meta())
    if container is None:
        return report.add(False, "ldm restore", "LDM's search probe failed and no search container runs to recheck")
    silent = indexes_answer(indexes, container)
    if silent:
        return report.add(False, "ldm restore", f"these indexes do not answer a search: {', '.join(silent)}")
    report.note("ldm restore", f"LDM's search probe failed on {len(indexes)} index(es) that answer a search (#187)")
    return report.add(True, "ldm restore (database and search restored)")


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
    report.add(run(["ldm", "stop", "-y"]), "project stopped")
    if not restore(report, args.rollback):
        report.summary("Rollback failed")
        return 1
    section(f"3. Liferay {source.label}")
    run(["ldm", "stop", "-y"])  # restore may leave containers running; the image changes only when stopped
    command = ["ldm", "run", "--tag", source.tag, "--no-upgrade-db", "-y"]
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
