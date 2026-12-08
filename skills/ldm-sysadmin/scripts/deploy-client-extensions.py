#!/usr/bin/env python3
"""
Builds and hot-deploys the frontend client extensions of an LDM workspace (custom elements, global CSS, global JS
and other frontend or configuration-only types), then verifies each one.

  python <skill_dir>/scripts/deploy-client-extensions.py                 Every frontend project in liferay/client-extensions/.
  python <skill_dir>/scripts/deploy-client-extensions.py <project> ...   Only these projects (folder names).
  python <skill_dir>/scripts/deploy-client-extensions.py --dry-run       List what would be deployed; build nothing.

Each zip goes into LDM's hot deploy folder `deploy/`; Liferay picks it up and serves the files itself, so no
container and no `ldm deploy` are needed. The script waits until Liferay has started the extension and its files
answer 200. Microservice projects (with a Dockerfile) are skipped: deploy them with the liferay-microservices
skill's deploy_microservice.py.

Run it from the LDM project root (the folder with `meta`). Packaging rules: references/DEPLOYMENT_GUIDE.md.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import client_extensions as cx
from lda import ldm

for _stream in (sys.stdout, sys.stderr):  # UTF-8 console output, also on Windows
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")


def fail(message):
    print(f"Error: {message}", file=sys.stderr)
    sys.exit(1)


def frontend_projects(workspace, names):
    root = workspace / "liferay" / "client-extensions"
    if not root.is_dir():
        fail("no liferay/client-extensions/ folder: run this from the LDM project root")
    projects, skipped = [], []
    for folder in sorted(p for p in root.iterdir() if (p / "client-extension.yaml").is_file()):
        if names and folder.name not in names:
            continue
        (skipped if (folder / "Dockerfile").is_file() else projects).append(folder)
    unknown = sorted(set(names or []) - {p.name for p in projects + skipped})
    if unknown:
        fail(f"no client extension project named {', '.join(unknown)} in {root}")
    return projects, skipped


def main():
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n\n", 1)[0], formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("projects", nargs="*", help="project folder names in liferay/client-extensions/ (default: all)")
    parser.add_argument("--dry-run", action="store_true", help="list the projects that would be deployed")
    args = parser.parse_args()

    workspace = Path.cwd()
    projects, skipped = frontend_projects(workspace, args.projects)
    for folder in skipped:
        print(f"skip  {folder.name}: microservice (deploy it with liferay-microservices' deploy_microservice.py)")
    if not projects:
        print("No frontend client extension projects to deploy.")
        return
    print(f"Projects: {', '.join(p.name for p in projects)}")
    if args.dry_run:
        print("[DRY RUN] Nothing built or deployed.")
        return

    meta = ldm.read_meta()
    host = ldm.get_host(meta)
    container = meta.get("liferay_container_name") or meta.get("container_name")

    print("Building ...")
    try:
        zips = cx.build(workspace, projects)
    except cx.ClientExtensionError as error:
        fail(str(error))

    failures = []
    for folder, built in zips.items():
        entries = cx.read_config(built)
        groups = {cx.group_of(e["type"]) for e in entries} - {"configuration"}
        if groups - {"frontend"}:
            failures.append(
                f"{folder.name}: contains {', '.join(sorted(groups))} entries; this script deploys frontend ones"
            )
            continue
        problems = cx.zip_problems(built)
        if problems:
            failures.append(f"{folder.name}: " + "; ".join(problems))
            continue
        for path in cx.remove_stale_copies(workspace, folder.name):
            print(f"      removed the old copy {path.relative_to(workspace)}")
        project_id = entries[0]["projectId"]
        before = cx.started_marker(container, project_id)
        cx.hot_deploy(workspace, built)
        if not cx.wait_started(container, project_id, before):
            failures.append(
                f"{folder.name}: Liferay did not log 'STARTED {project_id}_' within 3 minutes (docker logs {container})"
            )
            continue
        problems = cx.verify_assets(host, entries)
        if problems:
            failures.append(f"{folder.name}: " + "; ".join(problems))
            continue
        print(f"ok    {folder.name}: " + ", ".join(f"{e['erc']} ({e['type']})" for e in entries))

    if failures:
        for failure in failures:
            print(f"FAIL  {failure}", file=sys.stderr)
        sys.exit(1)
    print(f"Deployed and verified {len(zips)} client extension project(s).")


if __name__ == "__main__":
    main()
