#!/usr/bin/env python3
"""
Creates, checks, builds, deploys and verifies one custom element client extension.

  python <skill_dir>/scripts/deploy_custom_element.py --new <name> [--title "<Name>"]   New project from the template.
  python <skill_dir>/scripts/deploy_custom_element.py <project> --check                Validate and build; no deploy.
  python <skill_dir>/scripts/deploy_custom_element.py <project> --dry-run              Validate only; build nothing.
  python <skill_dir>/scripts/deploy_custom_element.py <project>                        Build, deploy and verify.

<project> is the folder name in liferay/client-extensions/ (or its path). The zip goes into LDM's hot deploy folder
`deploy/`; Liferay serves the files itself, so no container is needed. The script waits until Liferay has started
the extension, its files answer 200 with a JavaScript or CSS type, and the served JavaScript defines the element.

Run it from the LDM project root (the folder with `meta`). Rules: references/CUSTOM_ELEMENT_GUIDE.md.
"""

import argparse
import ssl
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import client_extensions as cx
from lda import custom_elements as ce
from lda import ldm

for _stream in (sys.stdout, sys.stderr):  # UTF-8 console output, also on Windows
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

TEMPLATE = Path(__file__).resolve().parents[1] / "templates" / "react-custom-element"
CONTENT_TYPES = {".js": "javascript", ".css": "css"}


def fail(message, problems=()):
    print(f"Error: {message}", file=sys.stderr)
    for problem in problems:
        print(f"  - {problem}", file=sys.stderr)
    sys.exit(1)


def project_dir(workspace, value):
    path = Path(value)
    if not path.is_dir():
        path = workspace / "liferay" / "client-extensions" / value
    if not path.is_dir():
        fail(f"no client extension project '{value}' in {workspace / 'liferay' / 'client-extensions'}")
    return path.resolve()


def served(host, path):
    """(status, content type, body) of a GET; LDM's local certificates are self-signed."""
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    try:
        with urllib.request.urlopen(host + path, context=context, timeout=20) as response:
            return response.status, response.headers.get("Content-Type", ""), response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        return error.code, "", ""
    except (urllib.error.URLError, OSError):
        return None, "", ""


def new_project(workspace, name, title):
    target = workspace / "liferay" / "client-extensions" / name
    try:
        ce.scaffold(TEMPLATE, target, name, title)
    except ValueError as error:
        fail(str(error))
    problems, _ = ce.project_problems(target)
    if problems:
        fail("the new project does not pass its own check (a template bug):", problems)
    print(f"Created {target.relative_to(workspace)} (ERC and element name '{name}').")
    print("Next: implement the spec in src/, then run this script with --check, then without it to deploy.")


def main():
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n\n", 1)[0], formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("project", nargs="?", help="folder name in liferay/client-extensions/ (or its path)")
    parser.add_argument("--new", metavar="NAME", help="create liferay/client-extensions/NAME from the template")
    parser.add_argument("--title", help="with --new: the display name (default: from NAME)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="validate and build, but don't deploy")
    mode.add_argument("--dry-run", action="store_true", help="validate the sources only; build and deploy nothing")
    args = parser.parse_args()

    workspace = Path.cwd()
    if args.new:
        new_project(workspace, args.new, args.title)
        return
    if not args.project:
        parser.error("name a project, or use --new <name>")

    project = project_dir(workspace, args.project)
    name = project.name
    problems, entries = ce.project_problems(project)
    if problems:
        fail(f"{name} has problems:", problems)
    print(f"ok    {name}: client-extension.yaml and src/ pass the checks ({', '.join(entries)})")
    if args.dry_run:
        built = project / "dist" / f"{name}.zip"
        newest = max((p.stat().st_mtime for p in (project / "src").rglob("*") if p.is_file()), default=0)
        state = "current" if built.is_file() and built.stat().st_mtime >= newest else "missing or older than src/"
        print(f"[DRY RUN] Nothing built or deployed. The last build ({built.name}) is {state}.")
        return

    print(f"Building {name} ...")
    try:
        built = cx.build(workspace, [project])[project]
    except cx.ClientExtensionError as error:
        fail(str(error))
    problems = cx.zip_problems(built) + ce.bundle_problems(built, entries)
    if problems:
        fail(f"the built {built.name} has problems:", problems)
    deployed = cx.read_config(built)
    print(f"ok    {built.name}: layout, named files and bundle pass the checks")
    if args.check:
        print(f"Checked {name}: ready to deploy (run the same command without --check).")
        return

    meta = ldm.read_meta()
    host = ldm.get_host(meta)
    container = meta.get("liferay_container_name") or meta.get("container_name")
    for path in cx.remove_stale_copies(workspace, name):
        print(f"      removed the old copy {path.relative_to(workspace)}")
    project_id = deployed[0]["projectId"]
    before = cx.started_marker(container, project_id)
    cx.hot_deploy(workspace, built)
    print(f"Deployed {built.name} to {workspace.name}/deploy; waiting for Liferay ...")
    if not cx.wait_started(container, project_id, before):
        fail(f"Liferay did not log 'STARTED {project_id}_' within 3 minutes; check `docker logs {container}`")
    problems = cx.verify_assets(host, deployed)
    scripts = ""
    for path in cx.asset_paths(deployed):
        status, content_type, body = served(host, path)
        wanted = CONTENT_TYPES.get(Path(path).suffix)
        if status == 200 and wanted and wanted not in content_type:
            problems.append(f"{host}{path} is served as '{content_type}', not {wanted}")
        if path.endswith(".js"):
            scripts += body
    for entry in entries.values():
        if scripts and entry["htmlElementName"] not in scripts:
            problems.append(f"the served JavaScript does not define '{entry['htmlElementName']}'")
    if problems:
        fail(f"{name} was deployed but does not verify:", problems)
    for erc, entry in entries.items():
        print(f"ok    {erc}: <{entry['htmlElementName']}> served from /o/{name}/")
    print(
        f"Custom element '{name}' deployed and verified. Place it on a page with page-creation "
        f"(clientExtension: {', '.join(entries)})."
    )


if __name__ == "__main__":
    main()
