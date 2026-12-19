#!/usr/bin/env python3
"""
Sets the status of tasks in the implementation plan and logs the change.

  python <skill_dir>/scripts/set_status.py <task> <status> ["<message>"]   Update one or more tasks.
  python <skill_dir>/scripts/set_status.py --set <task> <status> ["<message>"] --set ...
                                                                           Several changes, each with its own status
                                                                           and message, in one call.
  python <skill_dir>/scripts/set_status.py --check                         Validate the plan; print its progress.
  python <skill_dir>/scripts/set_status.py --phase "<text>" --next "<text>" Set the project state (with or without a
                                                                           task update).
  python <skill_dir>/scripts/set_status.py --note "<text>" | --drop-note <n>   Add or remove a handoff note.
  python <skill_dir>/scripts/set_status.py --state                         Print the project state and progress (and
                                                                           the decisions brief, once it exists).

Run it from the workspace root. It changes liferay/specs/IMPLEMENTATION_PLAN.md (structure:
templates/IMPLEMENTATION_PLAN.template.md):

  <task>     the task number (3 or "Task 3") or the spec id of the task (SPEC-FRAGMENT-HERO-BANNER); several
             tasks separated by commas (3,4,SPEC-OBJECT-CLAIM) get the same status and message. Repeat --set for
             changes with different statuses or messages (two tasks completed, one failed): all of them are checked
             first, and the plan is written once, or not at all when one of them is invalid.
  <status>   Planned, In Progress, Completed, Blocked or Failed.
  <message>  optional, one short line for the log, e.g. "deployed and verified" or the reason a task failed.

It sets the task's *Status:* line, ticks its checkbox when it is Completed (and unticks it otherwise), appends one
line per task to the "Execution Log" section (created when missing) and recomputes the "Swarm Execution HUD"
block. An unknown task or status, or a plan it cannot read, changes nothing and exits with an error.

The plan's "Project State" section (created when missing) holds the phase, the next action /lda:resume proposes and
the handoff notes: decisions and user requests that are in neither a spec nor a task. Every change is logged too.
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
    parser.add_argument(
        "--set",
        dest="sets",
        nargs="+",
        action="append",
        default=[],
        metavar="ARG",
        help="one change: <task> <status> [message]; repeatable, all applied or none",
    )
    parser.add_argument("--check", action="store_true", help="validate the plan and print its progress")
    parser.add_argument("--phase", help="set the project's phase, e.g. 'Phase 2 in progress: build'")
    parser.add_argument("--next", dest="next_action", help="set the next action /lda:resume proposes")
    parser.add_argument("--note", action="append", default=[], help="add a handoff note (repeatable)")
    parser.add_argument("--drop-note", type=int, action="append", default=[], help="remove handoff note <n>")
    parser.add_argument("--state", action="store_true", help="print the project state and progress")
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

    if args.state:
        print_state(text, plan)
        return

    state_change = args.phase is not None or args.next_action is not None or args.note or args.drop_note
    if not (args.task and args.status) and not args.sets and not state_change:
        parser.error(
            "give a task and a status, --set, a state option (--phase, --next, --note, --drop-note), or --check"
        )
    if bool(args.task) != bool(args.status):
        parser.error("a task update needs both a task and a status")
    updates = [(args.task, args.status, args.message)] if args.task else []
    for values in args.sets:
        if len(values) not in (2, 3):
            parser.error(f"--set takes <task> <status> [message], got {len(values)} value(s): {' '.join(values)}")
        updates.append((values[0], values[1], values[2] if len(values) == 3 else ""))
    new_text, changes = text, []
    try:
        named = {}
        for task_refs, status, message in updates:
            refs = [ref for ref in task_refs.split(",") if ref.strip()]
            new_text, done = ps.update(new_text, refs, status, message)
            for task, _ in done:
                if task["id"] in named:
                    raise ps.PlanError(
                        f"Task {task['id']} is changed twice in one call ({named[task['id']]} and {status})"
                    )
                named[task["id"]] = status
            changes += done
        if state_change:
            new_text, _ = ps.set_state(new_text, args.phase, args.next_action, args.note, args.drop_note)
    except ps.PlanError as error:
        sys.exit(f"ERROR: {error}\n{plan.as_posix()} is unchanged.")
    write(plan, new_text)
    for task, old in changes:
        spec = f" ({task['spec']})" if task["spec"] else ""
        print(f"Task {task['id']}{spec}: {old} -> {task['status']}")
    if state_change:
        print_state(new_text, plan)
    else:
        print(f"Progress: {ps.summary(ps.parse(new_text))}")


def print_state(text, plan):
    print(ps.format_state(text))
    brief = plan.parent / "DECISIONS.md"
    if brief.is_file():
        print(f"Decisions brief: {brief.as_posix()} (specs take their decisions from it)")


if __name__ == "__main__":
    main()
