#!/usr/bin/env python3
"""
Sets the status of tasks in the implementation plan and logs the change.

  python <skill_dir>/scripts/set_status.py <task> <status> ["<message>"]   Update one or more tasks.
  python <skill_dir>/scripts/set_status.py --check                         Validate the plan; print its progress.

Run it from the workspace root. It changes liferay/specs/IMPLEMENTATION_PLAN.md (structure:
templates/IMPLEMENTATION_PLAN.template.md):

  <task>     the task number (3 or "Task 3") or the spec id of the task (SPEC-FRAGMENT-HERO-BANNER); several
             tasks separated by commas (3,4,SPEC-OBJECT-CLAIM) get the same status and message.
  <status>   Planned, In Progress, Completed, Blocked or Failed.
  <message>  optional, one short line for the log, e.g. "deployed and verified" or the reason a task failed.

It sets the task's *Status:* line, ticks its checkbox when it is Completed (and unticks it otherwise), appends one
line per task to the "Execution Log" section (created when missing) and recomputes the "Swarm Execution HUD"
block. An unknown task or status, or a plan it cannot read, changes nothing and exits with an error.
"""

import argparse
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import plan_status as ps  # noqa: E402

# Plans are often not in English: print them on a Windows console too
for stream in (sys.stdout, sys.stderr):
    stream.reconfigure(encoding="utf-8", errors="replace")

PLAN = Path("liferay/specs/IMPLEMENTATION_PLAN.md")


def write(path, text):
    """Replaces the file in one step, so an interrupted run never leaves half a plan."""
    handle, temp = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as out:
            out.write(text)
        os.replace(temp, path)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise


def main():
    parser = argparse.ArgumentParser(description="Set the status of tasks in liferay/specs/IMPLEMENTATION_PLAN.md.")
    parser.add_argument("task", nargs="?", help="task number or spec id; several separated by commas")
    parser.add_argument("status", nargs="?", help=", ".join(ps.STATUSES))
    parser.add_argument("message", nargs="?", default="", help="one short line for the log")
    parser.add_argument("--check", action="store_true", help="validate the plan and print its progress")
    parser.add_argument("--plan", default=str(PLAN), help=argparse.SUPPRESS)
    args = parser.parse_args()

    plan = Path(args.plan)
    if not plan.is_file():
        sys.exit(f"ERROR: {plan.as_posix()} not found; run this from the workspace root.")
    text = plan.read_text(encoding="utf-8")

    if args.check:
        tasks = ps.parse(text)
        found = ps.problems(tasks)
        if found:
            print(f"{plan.as_posix()}: {len(found)} problem(s):", file=sys.stderr)
            for problem in found:
                print(f"  - {problem}", file=sys.stderr)
            sys.exit(1)
        print(f"{plan.as_posix()}: OK, {len(tasks)} tasks: {ps.summary(tasks)}")
        return

    if not args.task or not args.status:
        parser.error("give a task and a status, or --check")
    refs = [ref for ref in args.task.split(",") if ref.strip()]
    try:
        new_text, changes = ps.update(text, refs, args.status, args.message)
    except ps.PlanError as error:
        sys.exit(f"ERROR: {error}\n{plan.as_posix()} is unchanged.")
    write(plan, new_text)
    for task, old in changes:
        spec = f" ({task['spec']})" if task["spec"] else ""
        print(f"Task {task['id']}{spec}: {old} -> {task['status']}")
    print(f"Progress: {ps.summary(ps.parse(new_text))}")


if __name__ == "__main__":
    main()
