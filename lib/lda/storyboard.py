"""Reads the presenter storyboard liferay/specs/DEMO_PLAN.md (structure: skills/demo-planning/templates/
DEMO_PLAN.template.md). The presenter page (demo-planning's build_storyboard_page.py) and the scene test drafts
(browser-use's draft_tests.py) both read it with parse(), so they always agree on what a step is.
"""

import json
import re
from pathlib import Path

PLAN = Path("liferay/specs/DEMO_PLAN.md")
GUEST = re.compile(r"^(guest|gast|anonymous|visitor|invité|invitado)$", re.I)


def cells(line):
    """The cells of a markdown table row; '\\|' is a literal pipe."""
    parts = re.split(r"(?<!\\)\|", line.strip().strip("|"))
    return [p.strip().replace("\\|", "|") for p in parts]


def sections(text):
    """{number: (title, body)} for the '## N. Title' sections."""
    found = {}
    for match in re.finditer(r"^## (\d+)\.\s*(.+?)\s*$(.*?)(?=^## \d+\.|\Z)", text, re.M | re.S):
        found[int(match.group(1))] = (match.group(2), match.group(3))
    return found


def tables(body):
    """Every table in a section as [(header cells, [row cells])], with the line before it."""
    result, lines, i = [], body.splitlines(), 0
    while i < len(lines):
        if lines[i].lstrip().startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|[\s:|-]+\|\s*$", lines[i + 1]):
            header, rows, j = cells(lines[i]), [], i + 2
            while j < len(lines) and lines[j].lstrip().startswith("|"):
                rows.append(cells(lines[j]))
                j += 1
            result.append((i, header, rows))
            i = j
        else:
            i += 1
    return result


def column(header, *words):
    for index, name in enumerate(header):
        if all(w.lower() in name.lower() for w in words):
            return index
    return None


def split_br(value):
    return [p.strip() for p in re.split(r"<br\s*/?>", value or "") if p.strip()]


def placeholder(value):
    return bool(re.search(r"\[[^\]]*\]", value or "")) and not re.search(r"\]\(", value or "")


def parse(text, problems, warnings):
    """The storyboard as data: title, people, personas (name, role or first name -> index into people), scenes with
    their steps, and the preparation list. Appends structural problems and warnings to the given lists."""
    found = sections(text)
    title_match = re.search(r"^# (?:Presenter Storyboard:\s*)?(.+?)\s*$", text, re.M)
    title = title_match.group(1) if title_match else "Demo"
    if placeholder(title):
        problems.append("the title still has a template placeholder")
    status = re.search(r"\*Status:\s*([^*]+)\*", text)
    if status and "locked" not in status.group(1).lower():
        warnings.append(f"the storyboard is not locked yet (status: {status.group(1).strip()})")

    people, personas = [], {}
    for _, header, rows in tables(found.get(2, ("", ""))[1]):
        c_role, c_name, c_email = column(header, "persona"), column(header, "name"), column(header, "email")
        if c_role is None or c_name is None:
            continue
        for row in rows:
            role, name = row[c_role], row[c_name]
            email = row[c_email].strip("` ") if c_email is not None and c_email < len(row) else ""
            if placeholder(role + name + email):
                problems.append(f"persona row '{role}' still has template placeholders")
                continue
            index = len(people)
            people.append({"name": name, "role": role, "user": email})
            for key in (role, name, name.split()[0] if name else ""):
                if key:
                    personas.setdefault(key, index)
    if not people:
        problems.append("section 2 has no persona table (Persona / Role, Full Name, Email Address)")

    scenes, numbers = [], set()
    body = found.get(3, ("", ""))[1]
    headings = [(m.start(), m.group(1)) for m in re.finditer(r"^### (.+?)\s*$", body, re.M)]
    if not headings:
        problems.append("section 3 has no '### Scene N: <title> (~N min)' headings")
    for h_index, (start, heading) in enumerate(headings):
        end = headings[h_index + 1][0] if h_index + 1 < len(headings) else len(body)
        minutes = re.search(r"\(([^()]*min[^()]*)\)\s*$", heading)
        scene_title = heading[: minutes.start()].strip() if minutes else heading
        scene_title = re.sub(r"^Scene\s+\d+\s*[:–-]\s*", "", scene_title)
        scene = {
            "title": f"Scene {len(scenes) + 1} – {scene_title}",
            "number": len(scenes) + 1,
            "name": scene_title,
            "minutes": minutes.group(1) if minutes else "",
            "steps": [],
        }
        for _, header, rows in tables(body[start:end]):
            cols = {
                "step": column(header, "step"),
                "who": column(header, "persona"),
                "act": column(header, "action"),
                "ins": column(header, "input"),
                "tips": column(header, "talking"),
                "exp": column(header, "expected"),
                "receipt": column(header, "receipt"),
            }
            if cols["step"] is None or cols["act"] is None:
                problems.append(
                    f"{heading}: the table needs at least the columns Step and Presenter Click-path / Action"
                )
                continue
            if cols["ins"] is None:
                problems.append(f"{heading}: the table has no Inputs column (see templates/DEMO_PLAN.template.md)")
            for row in rows:

                def get(key, row=row, cols=cols):
                    return row[cols[key]] if cols[key] is not None and cols[key] < len(row) else ""

                number = re.search(r"\d+", get("step"))
                where = f"{heading}, row '{get('step')}'"
                if not number:
                    problems.append(f"{where}: no step number")
                    continue
                n = int(number.group())
                if n in numbers:
                    problems.append(f"step {n} appears twice")
                numbers.add(n)
                if placeholder(get("act") + get("who") + get("ins")):
                    problems.append(f"step {n} still has template placeholders")
                inputs = []
                for item in split_br(get("ins")):
                    item = item.strip()
                    if item.startswith("`") and item.endswith("`"):
                        item = item[1:-1]
                    if item.lower() in ("none", "-", "—"):
                        continue
                    if item.lower().startswith("select:"):
                        inputs.append({"select": item[7:].strip()})
                    elif item.lower().startswith("file:"):
                        inputs.append({"file": item[5:].strip()})
                    elif "=" in item:
                        label, value = item.split("=", 1)
                        inputs.append({"label": label.strip(), "value": value.strip()})
                    else:
                        problems.append(
                            f"step {n}: input {item!r} must be `Label = value`, `select: option` or `file: <path>`"
                        )
                who = get("who").strip("* ")
                if who and who not in personas and not GUEST.match(who):
                    warnings.append(f"step {n}: persona '{who}' is not in the persona table (shown without a colour)")
                tips = [re.sub(r"^[*-]\s*", "", t) for t in split_br(get("tips"))]
                scene["steps"].append(
                    {
                        "n": n,
                        "who": who or "Guest",
                        "act": get("act"),
                        "ins": inputs,
                        "tips": [t for t in tips if t],
                        "exp": get("exp"),
                        "receipt": get("receipt").strip("` "),
                        "notes": [],
                    }
                )
        if not scene["steps"]:
            problems.append(f"{heading}: no steps")
        scenes.append(scene)
    ordered = sorted(numbers)
    if ordered and ordered != list(range(1, len(ordered) + 1)):
        warnings.append("step numbers are not 1, 2, 3, ... without gaps")

    prep = []
    for line in found.get(4, ("", ""))[1].splitlines():
        item = re.match(r"^\s*(?:\d+\.|[*-])\s+(.+)$", line)
        if item and not placeholder(item.group(1)):
            commands = re.findall(r"`([^`]+)`", item.group(1))
            # Commands get a copy chip; shown once, not also inline
            text = re.sub(r"\s*`[^`]+`", "", item.group(1)).strip() if commands else item.group(1)
            prep.append({"text": text, "commands": commands})

    steps = {s["n"]: s for sc in scenes for s in sc["steps"]}
    for _, header, rows in tables(found.get(5, ("", ""))[1]):
        c_step, c_note = column(header, "step"), column(header, "note")
        if c_step is None or c_note is None:
            continue
        for row in rows:
            number = re.fullmatch(r"\D*(\d+)\D*", row[c_step]) if c_step < len(row) else None
            if not number or placeholder(row[c_note]):
                continue
            if int(number.group(1)) not in steps:
                problems.append(f"section 5: there is no step {number.group(1)}")
                continue
            steps[int(number.group(1))]["notes"].append(row[c_note])
    return {"title": f"{title} · Storyboard", "people": people, "personas": personas, "scenes": scenes, "prep": prep}


def persona_user(data, who):
    """The email address of a step's Active Persona ('guest' for a visitor), or None when it is not in the table."""
    if GUEST.match(who or "Guest"):
        return "guest"
    index = data["personas"].get(who)
    return data["people"][index]["user"] if index is not None else None


def passwords(root="."):
    """Email -> demo password from the users files."""
    found = {}
    for path in sorted(Path(root, "liferay/users").glob("*/users.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for user in data.get("users", []) or []:
            if isinstance(user, dict) and user.get("email") and data.get("password"):
                found[user["email"].lower()] = data["password"]
    return found
