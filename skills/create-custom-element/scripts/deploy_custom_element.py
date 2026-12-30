#!/usr/bin/env python3
"""
Creates, checks, builds, deploys and verifies one custom element client extension.

  python <skill_dir>/scripts/deploy_custom_element.py --new <name> [--title "<Name>"]   New project from the template.
         [--commerce]                                                                  ... with src/commerce.js.
  python <skill_dir>/scripts/deploy_custom_element.py <project> --check                Validate and build; no deploy.
  python <skill_dir>/scripts/deploy_custom_element.py <project> --dry-run              Validate only; build nothing.
  python <skill_dir>/scripts/deploy_custom_element.py <project>                        Build, deploy and verify.
  python <skill_dir>/scripts/deploy_custom_element.py <project> --verify               Compare with Liferay; write nothing.

<project> is the folder name in liferay/client-extensions/ (or its path). The zip goes into LDM's hot deploy folder
`deploy/`; Liferay serves the files itself, so no container is needed. The script waits until Liferay has started
the extension, its files answer 200 with a JavaScript or CSS type, and the served JavaScript defines the element.

Run it from the LDM project root (the folder with `meta`). Rules: references/CUSTOM_ELEMENT_GUIDE.md.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import client_extensions as cx
from lda import custom_elements as ce

for _stream in (sys.stdout, sys.stderr):  # UTF-8 console output, also on Windows
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

TEMPLATE = Path(__file__).resolve().parents[1] / "templates" / "react-custom-element"
# The commerce module (references/COMMERCE_CART_RECIPE.md). The script copies it: agents cannot read-copy plugin files.
COMMERCE_MODULE = Path(__file__).resolve().parents[1] / "templates" / "commerce" / "commerce.js"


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


def new_project(workspace, name, title, commerce=False):
    target = workspace / "liferay" / "client-extensions" / name
    try:
        ce.scaffold(TEMPLATE, target, name, title)
    except ValueError as error:
        fail(str(error))
    if commerce:
        (target / "src" / "commerce.js").write_bytes(COMMERCE_MODULE.read_bytes())
    problems, _ = ce.project_problems(target)
    if problems:
        fail("the new project does not pass its own check (a template bug):", problems)
    print(f"Created {target.relative_to(workspace)} (ERC and element name '{name}').")
    if commerce:
        print("Added src/commerce.js, the commerce module: import from './commerce' (COMMERCE_CART_RECIPE.md).")
    print("Next: implement the spec in src/, then run this script with --check, then without it to deploy.")


def verify(project, name):
    """--verify: Liferay must serve the current build of the project, file for file. Writes nothing."""
    problems = cx.verify_deployed(project)
    if problems:
        fail(f"Custom element '{name}' differs from the project in {len(problems)} point(s):", problems)  # builder-only
    print(
        f"Custom element '{name}' matches the project: Liferay serves every file of its current build. Nothing was changed."
    )


def main():
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n\n", 1)[0], formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("project", nargs="?", help="folder name in liferay/client-extensions/ (or its path)")
    parser.add_argument("--new", metavar="NAME", help="create liferay/client-extensions/NAME from the template")
    parser.add_argument("--title", help="with --new: the display name (default: from NAME)")
    parser.add_argument("--commerce", action="store_true", help="with --new: add the commerce module src/commerce.js")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="validate and build, but don't deploy")
    mode.add_argument("--dry-run", action="store_true", help="validate the sources only; build and deploy nothing")
    mode.add_argument(
        "--verify", action="store_true", help="compare what Liferay serves with the last build; write nothing"
    )
    args = parser.parse_args()

    workspace = Path.cwd()
    if args.new:
        new_project(workspace, args.new, args.title, args.commerce)
        return
    if not args.project:
        parser.error("name a project, or use --new <name>")

    project = project_dir(workspace, args.project)
    name = project.name
    problems, entries = ce.project_problems(project)
    if problems:
        fail(f"{name} has problems:", problems)
    print(f"ok    {name}: client-extension.yaml and src/ pass the checks ({', '.join(entries)})")
    for warning in (
        ce.direct_call_warnings(workspace, project)
        + ce.upload_warnings(project)
        + ce.cms_scope_warnings(workspace, project)
    ):
        print(f"warn  {warning}")
    if args.verify:
        verify(project, name)
        return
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
    print(f"ok    {built.name}: layout, named files and bundle pass the checks")
    if args.check:
        print(f"Checked {name}: ready to deploy (run the same command without --check).")
        return

    problems, bodies = cx.deploy_and_verify(workspace, built)
    scripts = "".join(body for path, body in bodies.items() if path.endswith(".js"))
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
