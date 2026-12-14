#!/usr/bin/env python3
"""
Runs scene test files in a headless browser: every step's actions and expectations, the visual and UX checks, a
screenshot per step, and a test report (references/SCENE_TESTS.md).

  python <skill_dir>/scripts/run_tests.py [scene files] [--receipts tests/receipts/<YYYYMMDD_HHMMSS>]
  python <skill_dir>/scripts/run_tests.py liferay/tests/scene-02.json --draft --until 5 --outline-on-fail
  python <skill_dir>/scripts/run_tests.py --check

Run it from the workspace root. Without files it runs every liferay/tests/scene-*.json in order. Each scene starts
from its "start" state, so one scene runs on its own; after a failed step the rest of its scene is skipped. It
prints one line per step (details only for failures), and writes the screenshots and results.json into the receipts
folder and tests/TEST_REPORT_<receipts folder name>.md (steps, failures, wait times, accepted deviations).

--check only validates the files (and that they match the storyboard), with no browser. Scene files with todos run
only with --draft, the mode a test-agent completes a scene in; --until N stops after step N, --outline-on-fail
prints the page's outline at a failed step, and --draft writes no report. Exit code 0 when every step passed, 1
otherwise.
"""

import argparse
import datetime
import sys
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import env, storyboard
from lda import scene as sc
from lda.browser import Browser, BrowserError


def storyboard_hashes():
    """Scene number -> fingerprint of its storyboard rows, or {} when there is no readable storyboard."""
    try:
        text = storyboard.PLAN.read_text(encoding="utf-8")
    except OSError:
        return {}
    problems, warnings = [], []
    data = storyboard.parse(text, problems, warnings)
    return {} if problems else {s["number"]: sc.fingerprint(s) for s in data["scenes"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("files", nargs="*", help="scene files (default: liferay/tests/scene-*.json)")
    parser.add_argument("--receipts", help="folder for screenshots and results (default tests/receipts/<now>)")
    parser.add_argument("--check", action="store_true", help="only validate the scene files")
    parser.add_argument("--draft", action="store_true", help="run files with todos (completing a scene); no report")
    parser.add_argument("--until", type=int, help="stop after this step number")
    parser.add_argument("--outline-on-fail", action="store_true", help="print the page outline at a failed step")
    args = parser.parse_args()

    files = [Path(f) for f in args.files] or sorted(sc.TESTS_DIR.glob("scene-*.json"))
    if not files:
        sys.exit(f"Error: no scene files in {sc.TESTS_DIR.as_posix()}/; draft them with draft_tests.py")
    hashes = storyboard_hashes()
    scenes, problems, open_todos = [], [], []
    for path in files:
        data, found = sc.load(path)
        problems += found
        if data is None or found:
            continue
        wanted = hashes.get(data["scene"])
        if wanted and data.get("storyboard") != wanted:
            problems.append(
                f"{path.as_posix()}: DEMO_PLAN.md changed since this file was drafted; draft it again "
                f"(draft_tests.py --scene {data['scene']} --force) and have it completed again"
            )
        open_todos += [f"{path.as_posix()}, step {step}: {todo}" for step, todo in sc.todos(data)]
        scenes.append(data)
    for problem in problems:
        print(f"Error: {problem}")
    if problems:
        sys.exit(1)
    if open_todos and not args.draft:
        print(f"{len(open_todos)} open todo(s); complete the scenes first (or run with --draft):")
        for todo in open_todos[:20]:
            print(f"  - {todo}")
        sys.exit(1)
    if args.check:
        print(f"OK: {len(scenes)} scene file(s), {sum(len(s['steps']) for s in scenes)} steps, valid.")
        return

    now = datetime.datetime.now()
    receipts = Path(args.receipts or f"tests/receipts/{now.strftime('%Y%m%d_%H%M%S')}")
    started = now.strftime("%Y-%m-%d %H:%M:%S")
    host = env.get_host()
    try:
        with Browser() as browser:
            runner = sc.Runner(browser, receipts, until=args.until, outline_on_fail=args.outline_on_fail)
            try:
                for data in sorted(scenes, key=lambda s: s["scene"]):
                    runner.run(data)
            finally:
                runner.close()
    except BrowserError as error:
        sys.exit(f"Error: {error}")
    results = runner.results
    sc.write_results(results, receipts, started, host)
    failed = [r for r in results if r["status"] != "passed"]
    summary = f"{len(results) - len(failed)} of {len(results)} steps passed" + (
        f", {sum(1 for r in failed if r['status'] == 'failed')} failed, "
        f"{sum(1 for r in failed if r['status'] == 'skipped')} skipped"
        if failed
        else ""
    )
    if not args.draft and args.until is None:
        path = Path("tests") / f"TEST_REPORT_{receipts.name}.md"
        path.write_text(sc.report(results, receipts, started, host), encoding="utf-8")
        print(f"Report: {path.as_posix()}")
    print(f"Screenshots: {receipts.as_posix()}/")
    print(("FAILED: " if failed else "PASSED: ") + summary)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
