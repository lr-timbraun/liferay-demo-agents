#!/usr/bin/env python3
"""
Creates, checks, builds, deploys and verifies one global CSS client extension.

  python <skill_dir>/scripts/deploy_global_css.py --new <name> [--title "<Name>"]   New project from the template.
  python <skill_dir>/scripts/deploy_global_css.py <project> --check                Validate and build; no deploy.
  python <skill_dir>/scripts/deploy_global_css.py <project> --dry-run              Validate only; build nothing.
  python <skill_dir>/scripts/deploy_global_css.py <project>                        Build, deploy and verify.
  python <skill_dir>/scripts/deploy_global_css.py <project> --verify               Compare with Liferay; write nothing.

<project> is the folder name in liferay/client-extensions/ (or its path). The zip goes into LDM's hot deploy folder
`deploy/`; Liferay serves the file itself, so no container is needed. The script waits until Liferay has started the
extension and its stylesheet answers 200 as text/css. With the default scope (layout) the CSS loads only where it is
attached: page-creation attaches it to the master page.

Run it from the LDM project root (the folder with `meta`). Rules: references/GLOBAL_CSS_GUIDE.md.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import client_extensions as cx
from lda import global_css as gc

for _stream in (sys.stdout, sys.stderr):  # UTF-8 console output, also on Windows
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

TEMPLATE = Path(__file__).resolve().parents[1] / "templates" / "global-css"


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


def verify(project, name):
    """--verify: Liferay must serve the current build of the project, file for file. Writes nothing."""
    problems = cx.verify_deployed(project)
    if problems:
        fail(f"Global CSS '{name}' differs from the project in {len(problems)} point(s):", problems)  # builder-only
    print(
        f"Global CSS '{name}' matches the project: Liferay serves every file of its current build. Nothing was changed."
    )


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
    mode.add_argument(
        "--verify", action="store_true", help="compare what Liferay serves with the last build; write nothing"
    )
    args = parser.parse_args()

    workspace = Path.cwd()
    if args.new:
        target = workspace / "liferay" / "client-extensions" / args.new
        try:
            gc.scaffold(TEMPLATE, target, args.new, args.title)
        except ValueError as error:
            fail(str(error))
        problems, _, _ = gc.project_problems(target)
        if problems:
            fail("the new project does not pass its own check (a template bug):", problems)
        print(
            f"Created {target.relative_to(workspace)} (ERC '{args.new}', CSS classes '{gc.class_prefix(args.new)}-*')."
        )
        print("Next: write the spec's rules in assets/global.css, run this script with --check, then without it.")
        return
    if not args.project:
        parser.error("name a project, or use --new <name>")

    project = project_dir(workspace, args.project)
    name = project.name
    problems, warnings, erc = gc.project_problems(project)
    for warning in warnings:
        print(f"warn  {warning}")
    if problems:
        fail(f"{name} has problems:", problems)
    print(f"ok    {name}: client-extension.yaml and the CSS pass the checks ({erc})")
    if args.verify:
        verify(project, name)
        return
    if args.dry_run:
        print("[DRY RUN] Nothing built or deployed.")
        return

    print(f"Building {name} ...")
    try:
        built = cx.build(workspace, [project])[project]
    except cx.ClientExtensionError as error:
        fail(str(error))
    problems = cx.zip_problems(built)
    entries = cx.read_config(built)
    if [e["type"] for e in entries] != ["globalCSS"]:
        problems.append(f"the zip holds {[e['type'] for e in entries]}, expected one globalCSS entry")
    if problems:
        fail(f"the built {built.name} has problems:", problems)
    print(f"ok    {built.name}: layout and named file pass the checks")
    if args.check:
        print(f"Checked {name}: ready to deploy (run the same command without --check).")
        return

    problems, bodies = cx.deploy_and_verify(workspace, built)
    if problems:
        fail(f"{name} was deployed but does not verify:", problems)
    for path in bodies:
        print(f"ok    {erc}: {path} answers 200 (text/css)")
    print(
        f"Global CSS '{name}' deployed and verified. Attach it to the master page with page-creation "
        f"(ERC {erc}); with scope layout it loads nowhere until then."
    )


if __name__ == "__main__":
    main()
