#!/usr/bin/env python3
"""
Moves the demo's date fields relative to today, so "decided today", "due tomorrow" and "last 7 days" are true on
demo day.

  python <skill_dir>/scripts/demo_day.py                                  Every liferay/objects/*/demo-day.json.
  python <skill_dir>/scripts/demo_day.py liferay/objects/<erc>/demo-day.json
  python <skill_dir>/scripts/demo_day.py --check                          Validate the files offline.
  python <skill_dir>/scripts/demo_day.py --verify                         Compare with today, write nothing.

Run it from the workspace root before the demo (it is listed in the storyboard's "Before the Demo"). Each object
that has time-relative entries has a demo-day file:

  {"object": "ACME_SUPPORT_TICKET",
   "entries": [{"erc": "TICKET_0042", "dates": {"dueDate": "today+1", "closedAt": "today-2 14:30"}}]}

A value is "today", "today+N" or "today-N" (days), and for DateTime fields optionally a local time "HH:MM".
The script changes only the listed date fields of the listed entries, then reads them back. It also checks that
the update left each entry's workflow status as it was. This is not a reset: to restore a demo, use an LDM
snapshot.
"""

import argparse
import datetime
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import objects
from lda.rest import Liferay, error_text, quote

DEFINITIONS = "/o/object-admin/v1.0/object-definitions/by-external-reference-code"
VALUE = re.compile(r"^today(?:([+-])(\d{1,4}))?(?: ([01]\d|2[0-3]):([0-5]\d))?$")
ERC = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")


def load(path):
    problems, where = [], Path(path).as_posix()
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        return None, [f"{where}: cannot read it ({error})"]
    if not isinstance(data, dict) or set(data) - {"object", "entries"}:
        return None, [f'{where}: must be {{"object": "<object ERC>", "entries": [...]}}']
    if not isinstance(data.get("object"), str) or not ERC.match(data["object"]):
        problems.append(f"{where}: 'object' must be the object definition's ERC")
    entries = data.get("entries")
    if not isinstance(entries, list) or not entries:
        problems.append(f"{where}: 'entries' must list at least one entry")
        entries = []
    seen = set()
    for index, entry in enumerate(entries):
        e_where = f"{where}: entries[{index}]"
        if not isinstance(entry, dict) or set(entry) - {"erc", "dates"}:
            problems.append(f'{e_where} must be {{"erc": "...", "dates": {{"<field>": "today+1"}}}}')
            continue
        if not isinstance(entry.get("erc"), str) or not ERC.match(entry["erc"]):
            problems.append(f"{e_where}: 'erc' must be the entry's external reference code")
        elif entry["erc"] in seen:
            problems.append(f"{e_where}: entry '{entry['erc']}' is listed twice")
        seen.add(entry.get("erc"))
        dates = entry.get("dates")
        if not isinstance(dates, dict) or not dates:
            problems.append(f"{e_where}: 'dates' must name at least one date field")
            continue
        for field, value in dates.items():
            if not isinstance(value, str) or not VALUE.match(value):
                problems.append(
                    f"{e_where}: [liferay-objects.demo-day-values] '{field}' must be 'today', 'today+N' or 'today-N', optionally with ' HH:MM', not {value!r}"
                )
    return data, problems


def transitions(path):
    """entry ERC -> the workflow steps the entries file next to the demo-day file lists for it."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {
        e["erc"]: e["transitions"]
        for e in data.get("entries") or []
        if isinstance(e, dict) and isinstance(e.get("erc"), str) and isinstance(e.get("transitions"), list)
    }


def resolve(value, business_type, time_storage, today):
    """The API value for a relative date: Date fields get a date, DateTime fields a UTC timestamp."""
    sign, days, hour, minute = VALUE.match(value).groups()
    day = today + datetime.timedelta(days=(-1 if sign == "-" else 1) * int(days or 0))
    if business_type == "Date":
        return day.isoformat(), day.isoformat()
    local = datetime.datetime(day.year, day.month, day.day, int(hour or 9), int(minute or 0))
    if time_storage == "useInputAsEntered":
        moment = local  # stored as entered, shown as entered
    else:
        moment = local.astimezone().astimezone(datetime.timezone.utc).replace(tzinfo=None)
    text = moment.strftime("%Y-%m-%dT%H:%M:%SZ")
    return text, text[:16]


def apply(liferay, data, today, write=True):
    """Updates one object's entries (with write=False only compares them). Returns (changed count, problems)."""
    problems = []
    status, definition = liferay.get(f"{DEFINITIONS}/{quote(data['object'])}")
    if status != 200:
        return 0, [f"object '{data['object']}' does not exist (HTTP {status})"]
    fields = {}
    for field in definition.get("objectFields") or []:
        storage = next(
            (s.get("value") for s in field.get("objectFieldSettings") or [] if s.get("name") == "timeStorage"), None
        )
        fields[field["name"]] = (field.get("businessType"), storage)
    base = definition["restContextPath"]
    changed = 0
    for entry in data["entries"]:
        erc = entry["erc"]
        body, expected = {}, {}
        for name, value in entry["dates"].items():
            business_type, storage = fields.get(name, (None, None))
            if business_type not in ("Date", "DateTime"):
                problems.append(
                    f"{data['object']}: '{name}' is not a Date or DateTime field"
                    if business_type
                    else f"{data['object']}: there is no field '{name}'"
                )
                continue
            if business_type == "Date" and " " in value:
                problems.append(
                    f"{erc}: [liferay-objects.demo-day-values] '{name}' is a Date field; leave out the time"
                )
                continue
            body[name], expected[name] = resolve(value, business_type, storage, today)
        if not body:
            continue
        path = f"{base}/by-external-reference-code/{quote(erc)}"
        status, before = liferay.get(path)
        if status != 200:
            problems.append(f"entry '{erc}' of '{data['object']}' does not exist (HTTP {status})")
            continue
        if not write:
            for name, value in expected.items():
                if not str(before.get(name) or "").startswith(value):
                    problems.append(f"entry '{erc}': {name} is {before.get(name)}, expected {value}")
            continue
        status, saved = liferay.request("PATCH", path, body)
        if status != 200:
            problems.append(f"entry '{erc}': Liferay rejected the dates (HTTP {status}): {error_text(saved)}")
            continue
        status, after = liferay.get(path)
        if status != 200:
            problems.append(f"entry '{erc}' cannot be read back")
            continue
        for name, value in expected.items():
            if not str(after.get(name) or "").startswith(value):
                problems.append(f"entry '{erc}': {name} is {after.get(name)}, expected {value}")
        was, now = (before.get("status") or {}).get("label"), (after.get("status") or {}).get("label")
        if was != now:
            # Every update of an entry restarts its workflow: take the steps its entries file lists again
            transitions = data.get("transitions", {}).get(erc, [])
            try:
                for transition in transitions:
                    print(objects.take_transition(liferay, erc, after["id"], transition))
            except objects.WorkflowError as error:
                problems.append(str(error))
                continue
            if transitions:
                status, after = liferay.get(path)
                now = (after.get("status") or {}).get("label")
        if was != now:
            problems.append(
                f"entry '{erc}': the update restarted its workflow ({was} -> {now}); list the workflow steps of the "
                "entry as 'transitions' in the entries file next to the demo-day file, or restore the LDM snapshot"
            )
        changed += 1
    return changed, problems


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("files", nargs="*", help="demo-day files (default: liferay/objects/*/demo-day.json)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="validate the files offline, without Liferay")
    mode.add_argument("--verify", action="store_true", help="compare the dates with today and write nothing")
    args = parser.parse_args()
    paths = [Path(f) for f in args.files] or sorted(Path("liferay/objects").glob("*/demo-day.json"))
    if not paths:
        print("Nothing to do: no liferay/objects/*/demo-day.json in this workspace.")
        return
    loaded, problems = [], []
    for path in paths:
        data, found = load(path)
        problems += found
        if data:
            data["transitions"] = transitions(Path(path).parent / "entries.json")
            loaded.append(data)
    if problems:
        print(f"Error: {len(problems)} problem(s):")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    count = sum(len(d["entries"]) for d in loaded)
    if args.check:
        print(f"OK: {len(loaded)} demo-day file(s), {count} entries. Liferay was not contacted.")
        return
    liferay, today, total = Liferay(), datetime.date.today(), 0
    for data in loaded:
        changed, found = apply(liferay, data, today, write=not args.verify)
        total += changed
        problems += found
        if not args.verify:
            print(
                f"Object '{data['object']}': {changed} of {len(data['entries'])} entries moved to {today.isoformat()}."
            )
    if problems:
        print(f"Error: {len(problems)} problem(s):")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    if args.verify:
        print(f"All {count} entries have their dates relative to {today.isoformat()}. Nothing was changed.")
        return
    print(f"Demo day ready: {total} entries now have dates relative to {today.isoformat()}.")


if __name__ == "__main__":
    main()
