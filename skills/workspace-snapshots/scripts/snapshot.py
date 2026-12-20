#!/usr/bin/env python3
"""
Takes and restores consistent LDM snapshots of the workspace (the database, the document library and the search index
from one moment), with the preflight around them.

  python <skill_dir>/scripts/snapshot.py take [--name <name>]   Preflight, snapshot, wait until Liferay answers, preflight.
  python <skill_dir>/scripts/snapshot.py restore <name>         Restore, boot, wait until Liferay answers, preflight.
  python <skill_dir>/scripts/snapshot.py list                   The workspace's snapshots.

Run it from the workspace root (the folder with LDM's meta). `take` first runs the preflight and takes no snapshot of a
stack that fails it (every restore would bring the problem back). LDM stops Liferay while the snapshot is written (the
database keeps running) and starts it again; `take` refuses a snapshot without the database and runs the preflight
again after the restart. Its name defaults to pre_testing_state_<date>_<time> and is printed at the end. `restore`
refuses a snapshot without the database.
Exit code 0 when every step passed, 1 otherwise.
"""

import argparse
import datetime
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda.ldm import command as ldm_command
from lda.snapshots import (
    BOOT_TIMEOUT,
    Report,
    restore,
    run,
    section,
    snapshot_meta,
    snapshot_problem,
    take_snapshot,
    wait_reachable,
)

PREFLIGHT = Path(__file__).resolve().parents[3] / "scripts" / "preflight.py"
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$")


def default_name(now=None):
    return f"pre_testing_state_{(now or datetime.datetime.now()).strftime('%Y%m%d_%H%M%S')}"


def take(name):
    if not NAME_RE.match(name):
        print(f"'{name}' is not a valid snapshot name (letters, digits, '_', '.', '-').")
        return 1
    if snapshot_meta(name) is not None:
        print(f"A snapshot named {name} exists already; choose another name.")
        return 1
    report = Report()
    section("Preflight")
    if not report.add(run([sys.executable, PREFLIGHT], timeout=600), "preflight before the snapshot"):
        report.summary("No snapshot: fix the preflight's problems first")
        return 1
    section(f"Snapshot {name}")
    taken = take_snapshot(report, name)
    section("Liferay")
    # LDM stopped Liferay for the snapshot and started it again, also when the snapshot failed, without waiting until
    # it is ready: the home page answers long before every API does
    if report.add(
        run(ldm_command("wait", "-y", "--timeout", str(BOOT_TIMEOUT)), timeout=BOOT_TIMEOUT + 60), "Liferay ready"
    ) and wait_reachable(report):
        # The restart is where Liferay can come up before search or drop OAuth scope grants
        section("Preflight")
        if not report.add(run([sys.executable, PREFLIGHT], timeout=600), "preflight after the restart") and taken:
            print(
                f"The snapshot {name} is complete: keep it. Apply the preflight's repair before testing; don't take it again."
            )
    report.summary(f"Snapshot {name}" if taken else "Snapshot failed")
    return 1 if report.failed else 0


def restore_snapshot(name):
    problem = snapshot_problem(snapshot_meta(name))
    if problem:
        print(f"Cannot restore {name}: {problem}. List the snapshots with `snapshot.py list`.")
        return 1
    report = Report()
    section(f"Restore {name}")
    report.add(run(ldm_command("stop", "-y")), "project stopped")
    if not restore(report, name):
        report.summary("Restore failed")
        return 1
    section("Liferay")
    if report.add(run(ldm_command("run", "-y"), timeout=BOOT_TIMEOUT), "ldm run") and wait_reachable(report):
        section("Preflight")
        report.add(run([sys.executable, PREFLIGHT], timeout=600), "preflight")
    report.summary(f"Restore {name}")
    return 1 if report.failed else 0


def list_snapshots(root=Path("snapshots")):
    rows = []
    for path in sorted(root.glob("*/meta")):
        try:
            meta = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        database = "yes" if str(meta.get("includes_database")).lower() == "true" else "NO (cannot be restored)"
        rows.append((meta.get("name", "?"), meta.get("timestamp", path.parent.name), meta.get("tag", "?"), database))
    if not rows:
        print("No snapshots in this workspace.")
        return 0
    print(f"{'Name':<45} {'Taken':<16} {'Liferay':<14} Database")
    for name, taken, tag, database in rows:
        print(f"{name:<45} {taken:<16} {tag:<14} {database}")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    take_parser = commands.add_parser("take", help="take a consistent snapshot")
    take_parser.add_argument("--name", help="snapshot name (default: pre_testing_state_<date>_<time>)")
    restore_parser = commands.add_parser("restore", help="restore a snapshot and boot Liferay")
    restore_parser.add_argument("name")
    commands.add_parser("list", help="list the workspace's snapshots")
    args = parser.parse_args()
    if not Path("meta").exists():
        sys.exit("Error: no LDM meta file here. Run this from the workspace root.")
    if args.command == "take":
        return take(args.name or default_name())
    if args.command == "restore":
        return restore_snapshot(args.name)
    return list_snapshots()


if __name__ == "__main__":
    sys.exit(main())
