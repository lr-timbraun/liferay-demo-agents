#!/usr/bin/env python3
"""
Answers, read-only, the state questions of the orchestrator in short summaries, never whole API responses (#407).

  python "<extension_root>/scripts/inspect_state.py" task <N or spec id>        Is the item a plan task builds deployed?
  python "<extension_root>/scripts/inspect_state.py" site <site ERC>            Its pages, master pages, Spaces, library.
  python "<extension_root>/scripts/inspect_state.py" page <site ERC> <page ERC or friendly URL>
                                                                                 Status, master page, fragments, widgets.
  python "<extension_root>/scripts/inspect_state.py" space <Space ERC>          Structures with item counts, vocabularies.
  python "<extension_root>/scripts/inspect_state.py" object <object ERC>        Status and entry count.
  python "<extension_root>/scripts/inspect_state.py" library <library ERC>      Fragment sets and keys, Style Books, DPTs.
  python "<extension_root>/scripts/inspect_state.py" user <email, screen name or id>
  python "<extension_root>/scripts/inspect_state.py" microservice <project name>
                                                                                 Container state; runs the current code?
  python "<extension_root>/scripts/inspect_state.py" refs <ERC, key or spec id>  Specs, change files, scenes that name it.

A friendly URL may be given without its leading slash (Git Bash rewrites /path arguments into file paths).
Run it from the workspace root. It changes nothing: what it can't answer goes to the sub-agent of the component.
Exit code 0: answered (also when the item does not exist). Exit code 1: the question could not be asked.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import inspection


def client():
    from lda.rest import Liferay

    return Liferay()


def jsonws(liferay):
    def call(method, **params):
        status, data = liferay.jsonws(method, **params)
        return data if status == 200 and isinstance(data, list) else []

    return call


def microservice(name):
    from lda import ldm, microservices

    project = Path("liferay/client-extensions") / name
    if not project.is_dir():
        return [f"microservice {name}: no project at {project.as_posix()}"]
    meta = ldm.read_meta() if Path("meta").exists() else {}
    if not meta:
        return [f"microservice {name}: not an LDM project (no meta file), so no container to inspect"]
    ldm_project = meta.get("project_name") or Path.cwd().name
    stale, notices = microservices.code_problems(Path.cwd(), ldm_project, project)
    broken = microservices.container_problems(Path.cwd(), ldm_project, project)
    lines = [f"microservice {name}: " + ("; ".join(broken) if broken else "container running")]
    lines.append("  code: " + ("; ".join(stale) if stale else "the deployed build is the project's current source"))
    lines += [f"  {notice}" for notice in notices]
    return lines


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0].strip())
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("task").add_argument("ref")
    sub.add_parser("site").add_argument("erc")
    page = sub.add_parser("page")
    page.add_argument("site")
    page.add_argument("ref")
    for name in ("space", "object", "library"):
        sub.add_parser(name).add_argument("erc")
    sub.add_parser("user").add_argument("ref")
    sub.add_parser("microservice").add_argument("name")
    sub.add_parser("refs").add_argument("term")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        if args.command == "refs":
            lines = inspection.refs(Path.cwd(), args.term)
        elif args.command == "microservice":
            lines = microservice(args.name)
        else:
            if args.command == "task" and not (Path.cwd() / inspection.PLAN).is_file():
                raise inspection.InspectError(f"no {inspection.PLAN.as_posix()} here; run this from the workspace root")
            liferay = client()
            lines = {
                "task": lambda: inspection.task(liferay, Path.cwd(), args.ref, jsonws(liferay)),
                "site": lambda: inspection.site(liferay, args.erc),
                "page": lambda: inspection.page(liferay, args.site, args.ref),
                "space": lambda: inspection.space(liferay, args.erc),
                "object": lambda: inspection.object_definition(liferay, args.erc),
                "library": lambda: inspection.library(liferay, args.erc, jsonws(liferay)),
                "user": lambda: inspection.user(liferay, args.ref),
            }[args.command]()
    except inspection.InspectError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
