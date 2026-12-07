#!/usr/bin/env python3
"""
Builds the presenter storyboard page from the storyboard.

  python <skill_dir>/scripts/build_storyboard_page.py            Write the pages.
  python <skill_dir>/scripts/build_storyboard_page.py --check    Only check DEMO_PLAN.md.

Run it from the workspace root. It reads liferay/specs/DEMO_PLAN.md (structure: templates/DEMO_PLAN.template.md),
the demo password from liferay/users/*/users.json and the brand colour from the Style Book in liferay/stylebooks/.
It writes two pages:

  liferay/specs/DEMO_STORYBOARD.html          for the presenter, with the personas' passwords
  liferay/specs/DEMO_STORYBOARD.share.html    the same page without passwords, for sharing (e.g. as an artifact)

The page shows one card per step with copy buttons for every input, remembers the current step, and works
offline. The template (templates/DEMO_STORYBOARD.template.html) holds all rendering; this script only fills in
the data.
"""

import argparse
import datetime
import json
import re
import sys
from pathlib import Path

# Storyboards are often not in English: print them on a Windows console too
for stream in (sys.stdout, sys.stderr):
    stream.reconfigure(encoding="utf-8", errors="replace")

SKILL = Path(__file__).resolve().parents[1]
TEMPLATE = SKILL / "templates" / "DEMO_STORYBOARD.template.html"
PLAN = Path("liferay/specs/DEMO_PLAN.md")
OUT = Path("liferay/specs/DEMO_STORYBOARD.html")
SHARE = Path("liferay/specs/DEMO_STORYBOARD.share.html")
# Paths are printed with forward slashes on every OS
PLAN_NAME, OUT_NAME, SHARE_NAME = PLAN.as_posix(), OUT.as_posix(), SHARE.as_posix()
DEFAULT_BRAND = "#0b5fff"
SECRET_LABEL = re.compile(r"pass(word|wort)?|kennwort|pin\b|mot de passe|contrase", re.I)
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


def passwords():
    """Email -> demo password from the users files."""
    found = {}
    for path in sorted(Path("liferay/users").glob("*/users.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for user in data.get("users", []) or []:
            if isinstance(user, dict) and user.get("email") and data.get("password"):
                found[user["email"].lower()] = data["password"]
    return found


def brand(style_book):
    """The brand colour from the Style Book: brandColor1, else primaryColor, as a hex value."""
    folders = [Path("liferay/stylebooks") / style_book] if style_book else sorted(Path("liferay/stylebooks").glob("*"))
    for folder in folders:
        try:
            values = json.loads((folder / "frontend-tokens-values.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for token in ("brandColor1", "primaryColor"):
            value = (values.get(token) or {}).get("value", "") if isinstance(values.get(token), dict) else ""
            if re.fullmatch(r"#[0-9A-Fa-f]{6}|#[0-9A-Fa-f]{3}", value or ""):
                return (value if len(value) == 7 else "#" + "".join(c * 2 for c in value[1:])).lower(), folder.name
    return DEFAULT_BRAND, None


def rgb(hex_value):
    return [int(hex_value[i : i + 2], 16) for i in (1, 3, 5)]


def luminance(hex_value):
    def channel(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(c) for c in rgb(hex_value))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def mix_white(hex_value, share):
    return "#" + "".join(f"{round(c + (255 - c) * share):02x}" for c in rgb(hex_value))


def render(data, colour):
    dark = mix_white(colour, 0.45)
    # White text on the brand bar when it is readable (WCAG 4.5:1), otherwise near-black
    ink = "#ffffff" if (1.05 / (luminance(colour) + 0.05)) >= 4.5 else "#071420"
    html = TEMPLATE.read_text(encoding="utf-8")
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    for key, value in (
        ("{{BRAND}}", colour),
        ("{{BRAND_DARK}}", dark),
        ("{{BRAND_INK}}", ink),
        ("{{TITLE}}", data["title"].replace("&", "&amp;").replace("<", "&lt;")),
        ("{{DATA}}", payload),
    ):
        html = html.replace(key, value)
    leftover = re.findall(r"\{\{[A-Z_]+\}\}", html)
    if leftover:
        sys.exit(f"Error: the template still has {leftover}")
    return html


def without_passwords(data, secrets):
    shared = json.loads(json.dumps(data))
    for person in shared["people"]:
        person.pop("password", None)
    for scene in shared["scenes"]:
        for step in scene["steps"]:
            for item in step["ins"]:
                if "label" in item and (item["value"] in secrets or SECRET_LABEL.search(item["label"])):
                    label = item["label"]
                    item.clear()
                    item["secret"] = label
    text = json.dumps(shared, ensure_ascii=False)
    for secret in secrets:
        text = text.replace(json.dumps(secret)[1:-1], "••••••")
    shared = json.loads(text)
    shared["passwordsLeftOut"] = True
    return shared


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="only check DEMO_PLAN.md; write nothing")
    parser.add_argument(
        "--style-book", help="the Style Book key whose brand colour to use (default: the first with one)"
    )
    args = parser.parse_args()
    try:
        text = PLAN.read_text(encoding="utf-8")
    except OSError:
        sys.exit(f"Error: {PLAN_NAME} is missing; run this from the workspace root")
    problems, warnings = [], []
    data = parse(text, problems, warnings)
    for warning in warnings:
        print(f"Warning: {warning}")
    if problems:
        print(f"Error: {PLAN_NAME} has {len(problems)} problem(s):")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    count = sum(len(s["steps"]) for s in data["scenes"])
    if args.check:
        print(f"OK: {PLAN_NAME} is valid ({len(data['scenes'])} scenes, {count} steps). Nothing was written.")
        return
    known = passwords()
    for person in data["people"]:
        if person["user"].lower() in known:
            person["password"] = known[person["user"].lower()]
        elif person["user"]:
            print(f"Warning: no users file has '{person['user']}', so the page shows no password for {person['name']}")
    colour, source = brand(args.style_book)
    if source is None:
        print(f"Warning: no Style Book with a hex brandColor1 or primaryColor; using {DEFAULT_BRAND}")
    data["storageKey"] = "lda-storyboard-" + re.sub(r"[^a-z0-9]+", "-", data["title"].lower()).strip("-")
    data["generated"] = f"built {datetime.date.today().isoformat()}"
    data["passwordsLeftOut"] = False
    OUT.write_text(render(data, colour), encoding="utf-8")
    SHARE.write_text(render(without_passwords(data, set(known.values())), colour), encoding="utf-8")
    print(
        f"Storyboard page written: {OUT_NAME} (for the presenter) and {SHARE_NAME} (without passwords, for sharing); "
        f"{len(data['scenes'])} scenes, {count} steps, brand colour {colour}"
        + (f" from Style Book '{source}'." if source else ".")
    )


if __name__ == "__main__":
    main()
