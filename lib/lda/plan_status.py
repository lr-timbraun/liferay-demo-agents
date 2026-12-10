"""Status updates for liferay/specs/IMPLEMENTATION_PLAN.md (#62).

The plan's format comes from skills/demo-planning/templates/IMPLEMENTATION_PLAN.template.md: every task is a
checkbox line `- [ ] **Task <n>:** <title>` followed by indented field lines, among them `*Spec:* `<spec id>``
and `*Status:* <status>`. update() changes the status of one or more tasks, ticks their checkbox when they are
completed, appends a line to the "Execution Log" section and recomputes the "Swarm Execution HUD" block. Every
function works on the text; the caller reads and writes the file.
"""

import datetime
import re

STATUSES = ("Planned", "In Progress", "Completed", "Blocked", "Failed")
LOG_HEADING = "## Execution Log"
GAUGE_WIDTH = 40

TASK_RE = re.compile(r"^(?P<indent>\s*)- \[(?P<box>[ xX])\] \*\*Task (?P<id>[\w.-]+):\*\*(?P<title>.*)$")
STATUS_RE = re.compile(r"^(?P<head>\s*\*\s+\*Status:\*\s*)(?P<value>.*?)\s*$")
SPEC_RE = re.compile(r"^\s*\*\s+\*Spec:\*\s*`(?P<spec>[^`]+)`")
# A task's block ends at the next task, heading or horizontal rule
BLOCK_END_RE = re.compile(r"^(\s*- \[[ xX]\] \*\*Task |#|---\s*$)")
HUD_RE = re.compile(r"(## Swarm Execution HUD\s*\n```[^\n]*\n)(.*?)(\n```)", re.S)


class PlanError(ValueError):
    """The plan or the requested update is invalid; the file must stay unchanged."""


def normalize_status(value):
    """The canonical spelling of a status, case and spacing ignored."""
    key = re.sub(r"[\s_-]+", " ", value.strip()).lower()
    for status in STATUSES:
        if status.lower() == key:
            return status
    raise PlanError(f"unknown status '{value}'; use one of: {', '.join(STATUSES)}")


def current_status(value):
    """The status a status field starts with, or None. Plans written by hand often carry notes after the
    status ('Completed (deployed and verified)'); the next update moves such a note into the log."""
    for status in STATUSES:
        if re.match(rf"{status.replace(' ', '[ _-]?')}(?!\w)", value.strip(), re.I):
            return status
    return None


def parse(text):
    """The plan's tasks in order: dicts with id, title, spec, status, task_line and status_line (line indexes)."""
    lines = text.split("\n")
    tasks, current = [], None
    for index, line in enumerate(lines):
        match = TASK_RE.match(line)
        if match:
            current = {
                "id": match.group("id"),
                "title": match.group("title").strip(),
                "spec": None,
                "status": None,
                "task_line": index,
                "status_line": None,
            }
            tasks.append(current)
            continue
        if current is None:
            continue
        if BLOCK_END_RE.match(line):
            current = None
            continue
        status = STATUS_RE.match(line)
        if status and current["status_line"] is None:
            current["status"], current["status_line"] = status.group("value"), index
        spec = SPEC_RE.match(line)
        if spec and current["spec"] is None:
            current["spec"] = spec.group("spec").strip()
    return tasks


def problems(tasks, statuses=True):
    """Format problems of the plan; with statuses=False only those that make updates impossible."""
    found = []
    if not tasks:
        found.append("no tasks found; every task is a line like '- [ ] **Task 1:** <title>' (see the template)")
    seen = set()
    for task in tasks:
        name = f"Task {task['id']}"
        if task["id"] in seen:
            found.append(f"{name} appears more than once")
        seen.add(task["id"])
        if task["status_line"] is None:
            found.append(f"{name} has no '*Status:*' line")
        elif statuses:
            try:
                normalize_status(task["status"])
            except PlanError:
                found.append(f"{name} has the unknown status '{task['status']}'; use one of: {', '.join(STATUSES)}")
    return found


def find(tasks, ref):
    """The task a reference names: its number ('3', 'Task 3') or its spec id."""
    key = ref.strip()
    number = re.sub(r"^task\s*", "", key, flags=re.I)
    for task in tasks:
        if task["id"].lower() == number.lower():
            return task
    # A spec can serve several tasks, e.g. a content task run again after its taxonomy
    matches = [t for t in tasks if t["spec"] and t["spec"].lower() == key.lower()]
    if len(matches) == 1:
        return matches[0]
    if matches:
        numbers = ", ".join(t["id"] for t in matches)
        raise PlanError(f"spec {matches[0]['spec']} belongs to tasks {numbers}; give the task number")
    ids = [t["id"] for t in tasks]
    known = ", ".join(ids) if len(ids) <= 12 else ", ".join(ids[:5]) + ", ..., " + ", ".join(ids[-3:])
    raise PlanError(f"unknown task '{ref}'; give a task number ({known}) or a task's spec id")


def counts(tasks):
    """{status: number of tasks}, every status listed; a status field it cannot read counts as Planned."""
    result = dict.fromkeys(STATUSES, 0)
    for task in tasks:
        result[current_status(task["status"] or "") or "Planned"] += 1
    return result


def hud(tasks, last_event):
    """The body of the Swarm Execution HUD block."""
    total, numbers = len(tasks), counts(tasks)
    done, active = numbers["Completed"], numbers["In Progress"]
    filled = round(GAUGE_WIDTH * done / total) if total else 0
    percent = round(100 * done / total) if total else 0
    nodes = ", ".join(f"Task {t['id']}" for t in tasks if current_status(t["status"] or "") == "In Progress")
    blocked = numbers["Blocked"] + numbers["Failed"]
    pending = total - done - active
    metrics = f"{done} / {total} Completed | {active} Active | {pending} Pending"
    if blocked:
        metrics += f" ({numbers['Blocked']} Blocked, {numbers['Failed']} Failed)"
    return "\n".join(
        [
            f"Progress Gauge: [{'#' * filled}{'-' * (GAUGE_WIDTH - filled)}] {percent}%",
            f"Task Metrics:   {metrics}",
            f"Active Nodes:   {nodes or 'None'}",
            f"Last Event:     {last_event}",
        ]
    )


def append_log(text, entries):
    """The text with the entries appended to the Execution Log section, which is created if missing."""
    block = "\n".join(entries)
    match = re.search(r"^## (?:\d+\.\s*)?Execution Log[ \t]*$", text, re.M)
    if match:
        # The section ends at the next heading or horizontal rule
        rest = text[match.end() :]
        end = re.search(r"^(#|---\s*$)", rest, re.M)
        cut = match.end() + (end.start() if end else len(rest))
        body = text[match.end() : cut].strip()
        after = text[cut:]
        section = text[: match.end()] + "\n\n" + (body + "\n" if body else "") + block + "\n"
        return section + ("\n" + after if after else "")
    section = f"{LOG_HEADING}\n\n{block}\n"
    # Before the closing "*Ledger Status: ...*" footer of the template, if the plan kept it
    footer = re.search(r"\n---\s*\n\*Ledger Status", text)
    if footer:
        return text[: footer.start()].rstrip() + "\n\n---\n\n" + section + text[footer.start() :]
    return text.rstrip() + "\n\n---\n\n" + section


def update(text, refs, status, message="", now=None):
    """Sets the status of the named tasks; returns (new text, [(task, old status)]). Raises PlanError."""
    status = normalize_status(status)
    tasks = parse(text)
    # Status fields with notes or unknown values do not block an update: the update replaces them
    found = problems(tasks, statuses=False)
    if found:
        raise PlanError("the plan cannot be updated:\n  " + "\n  ".join(found))
    chosen = []
    for ref in refs:
        task = find(tasks, ref)
        if task not in chosen:
            chosen.append(task)
    if not chosen:
        raise PlanError("name at least one task")
    lines = text.split("\n")
    stamp = (now or datetime.datetime.now()).strftime("%Y-%m-%d %H:%M")
    changes, entries = [], []
    for task in chosen:
        raw = task["status"].strip()
        old = current_status(raw) or raw
        note = "" if raw == old else f" (was: {raw})"
        match = STATUS_RE.match(lines[task["status_line"]])
        lines[task["status_line"]] = match.group("head") + status
        box = "x" if status == "Completed" else " "
        lines[task["task_line"]] = re.sub(r"- \[[ xX]\]", f"- [{box}]", lines[task["task_line"]], count=1)
        task["status"] = status
        changes.append((task, old))
        spec = f" ({task['spec']})" if task["spec"] else ""
        entry = f"- {stamp} Task {task['id']}{spec}: {old} -> {status}"
        entries.append(entry + (f": {message.strip()}" if message.strip() else "") + note)
    text = "\n".join(lines)
    names = ", ".join(f"Task {t['id']}" for t in chosen)
    event = f"{names} {status}" + (f": {message.strip()}" if message.strip() else "")
    text = HUD_RE.sub(lambda m: m.group(1) + hud(tasks, event) + m.group(3), text, count=1)
    return append_log(text, entries), changes


def summary(tasks):
    """One line with the number of tasks per status, e.g. '3 / 10 Completed, 2 In Progress, 5 Planned'."""
    numbers = counts(tasks)
    parts = [f"{numbers['Completed']} / {len(tasks)} Completed"]
    parts += [f"{n} {s}" for s, n in numbers.items() if s != "Completed" and n]
    return ", ".join(parts)
