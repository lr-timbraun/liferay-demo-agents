#!/usr/bin/env python3
"""
Drafts the scene test files from the storyboard: one liferay/tests/scene-NN.json per scene of
liferay/specs/DEMO_PLAN.md, for a test-agent to complete (references/SCENE_TESTS.md).

  python <skill_dir>/scripts/draft_tests.py                 Draft every scene that has no file yet.
  python <skill_dir>/scripts/draft_tests.py --scene 2 --force   Draft scene 2 again, replacing its file.
  python <skill_dir>/scripts/draft_tests.py --check         Which scene files are missing or out of date; write nothing.

Run it from the workspace root. A draft takes each step's persona, its inputs (Label = value becomes fill, select:
becomes select, file: becomes upload, a password becomes {password} through sign_in), the bold UI labels of its
click path as clicks, the bold, italic or quoted texts of its expected outcome as expectations, and its screenshot
name. Every step keeps a todo until an agent has run it and confirmed it. Existing files are never overwritten
without --force: they hold the agent's work. A file whose storyboard rows changed since it was drafted is reported
as out of date. Exit code 0 when every scene has an up-to-date file (with --check) or the drafts were written, 1
otherwise.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import scene as sc
from lda import storyboard


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--scene", type=int, action="append", help="only this scene (repeatable)")
    parser.add_argument("--force", action="store_true", help="replace existing scene files")
    parser.add_argument("--check", action="store_true", help="report missing and out-of-date files; write nothing")
    args = parser.parse_args()
    try:
        text = storyboard.PLAN.read_text(encoding="utf-8")
    except OSError:
        sys.exit(f"Error: {storyboard.PLAN.as_posix()} is missing; run this from the workspace root")
    problems, warnings = [], []
    data = storyboard.parse(text, problems, warnings)
    if problems:
        print(f"Error: {storyboard.PLAN.as_posix()} has {len(problems)} problem(s) (build_storyboard_page.py --check):")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    scenes = [s for s in data["scenes"] if not args.scene or s["number"] in args.scene]
    if args.scene and len(scenes) != len(set(args.scene)):
        sys.exit(f"Error: the storyboard has scenes 1 to {len(data['scenes'])}")
    open_items = 0
    for scene in scenes:
        path = sc.scene_path(scene["number"])
        name = path.as_posix()
        if path.exists() and not args.force:
            existing, _ = sc.load(path)
            if existing is not None and existing.get("storyboard") != sc.fingerprint(scene):
                print(
                    f"OUT OF DATE {name}: scene {scene['number']}'s storyboard rows changed since it was drafted; "
                    f"draft it again with --scene {scene['number']} --force and have it completed again"
                )
                open_items += 1
            else:
                print(f"kept {name}")
            continue
        if args.check:
            print(f"MISSING {name} (scene {scene['number']}: {scene['name']})")
            open_items += 1
            continue
        draft = sc.draft_scene(data, scene)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(draft, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        steps = [s["step"] for s in draft["steps"]]
        print(
            f"drafted {name}: scene {scene['number']} ({scene['name']}), steps {steps[0]}-{steps[-1]}, "
            f"{len(sc.todos(draft))} todo(s)"
        )
    if args.check:
        print("OK: every scene has an up-to-date file." if not open_items else f"{open_items} scene file(s) to draft.")
        sys.exit(1 if open_items else 0)
    sys.exit(1 if open_items else 0)


if __name__ == "__main__":
    main()
