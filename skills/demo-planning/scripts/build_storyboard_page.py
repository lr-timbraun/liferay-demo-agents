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

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda.storyboard import PLAN, parse, passwords

SKILL = Path(__file__).resolve().parents[1]
TEMPLATE = SKILL / "templates" / "DEMO_STORYBOARD.template.html"
OUT = Path("liferay/specs/DEMO_STORYBOARD.html")
SHARE = Path("liferay/specs/DEMO_STORYBOARD.share.html")
# Paths are printed with forward slashes on every OS
PLAN_NAME, OUT_NAME, SHARE_NAME = PLAN.as_posix(), OUT.as_posix(), SHARE.as_posix()
DEFAULT_BRAND = "#0b5fff"
SECRET_LABEL = re.compile(r"pass(word|wort)?|kennwort|pin\b|mot de passe|contrase", re.I)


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


def escape(text):
    """Text for an HTML element or a double-quoted attribute."""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def search_description(data):
    """The page's search description: plain sentences on what the page is, from the title and the counts only,
    so it names no persona or customer that the page does not already show in its title."""
    scenes = len(data["scenes"])
    steps = sum(len(s["steps"]) for s in data["scenes"])
    # The page title is "<demo> · Storyboard" (lda.storyboard.parse); the sentence names the demo once
    title = re.sub(r"\s*·\s*Storyboard$", "", " ".join(data["title"].split()))
    return (
        f"Presenter storyboard of the Liferay demo {title}. "
        f"It walks through {scenes} scene{'s' if scenes != 1 else ''} in {steps} click-by-click "
        f"step{'s' if steps != 1 else ''}, each with the inputs to copy and the talking points. "
        "The presenter keeps it open on a second screen during the demo."
    )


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
        ("{{TITLE}}", escape(data["title"])),
        ("{{SEARCH}}", escape(search_description(data))),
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
