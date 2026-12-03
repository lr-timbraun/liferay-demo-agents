#!/usr/bin/env python3
"""
Collects the feedback files agents wrote into liferay/feedback/ and writes one shareable report.

  python "<extension_root>/scripts/feedback-report.py"            Write liferay/feedback/LDA_FEEDBACK_REPORT.md.
  python "<extension_root>/scripts/feedback-report.py" --check    Only list the entries and format problems.

Run it from the workspace root. Each feedback file describes one issue with the plugin (see the
"Record Plugin Feedback" rule): a header block between '---' lines with type, area, agent, impact and title,
then the sections What happened, Workaround and Suggestion. The report numbers every entry with a unique id,
adds the LDA, Liferay and LDM versions, and replaces the host, credentials, e-mail addresses, tokens and
local paths with placeholders, so it can be sent to the plugin maintainer after the user has read it.
"""
import argparse
import json
import os
import platform
import re
import sys
from datetime import datetime
from pathlib import Path

FEEDBACK_DIR = Path("liferay/feedback")
REPORT = FEEDBACK_DIR / "LDA_FEEDBACK_REPORT.md"
TYPES = ["bug", "tool-gap", "knowledge-gap", "quirk", "process", "scriptable"]
SCRIPTABLE = "scriptable"
IMPACTS = ["blocker", "high", "medium", "low"]
FIELDS = ["type", "area", "agent", "impact", "title"]
SECTIONS = ["What happened", "Workaround", "Suggestion"]
EXTENSION_ROOT = Path(__file__).resolve().parents[1]


def parse(path):
    """Returns (entry, problems) for one feedback file."""
    text = path.read_text(encoding="utf-8", errors="replace").lstrip("﻿")
    problems = []
    header, body = {}, text
    match = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", text, re.S)
    if match:
        for line in match.group(1).splitlines():
            if ":" in line:
                key, value = line.split(":", 1)
                header[key.strip().lower()] = value.strip()
        body = match.group(2)
    else:
        problems.append("no header block between '---' lines")
    for field in FIELDS:
        if not header.get(field):
            problems.append(f"'{field}' is missing")
    if header.get("type") and header["type"] not in TYPES:
        problems.append(f"type '{header['type']}' is not one of {TYPES}")
    if header.get("impact") and header["impact"] not in IMPACTS:
        problems.append(f"impact '{header['impact']}' is not one of {IMPACTS}")
    sections, current = {}, None
    for line in body.splitlines():
        heading = re.match(r"^#{2,3}\s+(.+?)\s*$", line)
        if heading:
            current = heading.group(1)
            sections[current] = []
        elif current:
            sections[current].append(line)
    sections = {name: "\n".join(lines).strip() for name, lines in sections.items()}
    if not sections.get("What happened"):
        problems.append("the 'What happened' section is missing or empty")
        if not sections and body.strip():
            sections["What happened"] = body.strip()
    entry = {"file": path.name, "modified": path.stat().st_mtime, "sections": sections,
             **{field: header.get(field) or "unknown" for field in FIELDS}}
    if entry["title"] == "unknown":
        entry["title"] = (sections.get("What happened") or path.stem).splitlines()[0][:100]
    return entry, problems


def read_env():
    values = {}
    env = Path(".env")
    if env.exists():
        for line in env.read_text(encoding="utf-8", errors="replace").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip()
    return values


def read_meta():
    try:
        return json.loads(Path("meta").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def plugin_version():
    for name in (".claude-plugin/plugin.json", "gemini-extension.json"):
        try:
            return json.loads((EXTENSION_ROOT / name).read_text(encoding="utf-8"))["version"]
        except (OSError, ValueError, KeyError):
            continue
    return "unknown"


class Scrubber:
    """Replaces values that identify the user, the project's host or its credentials."""

    def __init__(self, env, meta):
        self.literals = []
        host = env.get("LIFERAY_HOST", "")
        hosts = {re.sub(r"^https?://", "", host).split("/")[0].split(":")[0], meta.get("host_name") or ""}
        for value in sorted(hosts - {""}, key=len, reverse=True):
            self.literals.append((value, "<liferay-host>"))
        for key, value in env.items():
            if key != "LIFERAY_HOST" and len(value) >= 4:
                self.literals.append((value, f"<{key.lower()}>"))
        workspace = str(Path.cwd())
        for form in {workspace, workspace.replace("\\", "/"), workspace.replace("\\", "\\\\")}:
            self.literals.append((form, "<workspace>"))
        self.literals.sort(key=lambda pair: len(pair[0]), reverse=True)
        self.patterns = [
            (re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]{8,}"), r"\1 <token>"),
            (re.compile(r"(?i)(\"?(?:password|passwd|secret|client_secret|access_token|refresh_token)\"?\s*[:=]\s*)\"?[^\s\",}]+\"?"), r"\1<redacted>"),
            (re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"), "<email>"),
            (re.compile(r"(?i)\b([A-Z]:[\\/]+Users[\\/]+|/[a-z]/Users/|/Users/|/home/)[^\\/\s]+"), "<home>"),
        ]

    def __call__(self, text):
        for value, placeholder in self.literals:
            text = text.replace(value, placeholder)
        for pattern, replacement in self.patterns:
            text = pattern.sub(replacement, text)
        return text


def render(entries, env, meta):
    scrub = Scrubber(env, meta)
    order = {impact: i for i, impact in enumerate(IMPACTS)}
    entries.sort(key=lambda e: (e["area"].lower(), order.get(e["impact"], 9), e["modified"]))
    findings = [e for e in entries if e["type"] != SCRIPTABLE]
    scriptable = [e for e in entries if e["type"] == SCRIPTABLE]
    for prefix, group in (("F", findings), ("S", scriptable)):
        for number, entry in enumerate(group, 1):
            entry["id"] = f"{prefix}{number}"
    dates = [datetime.fromtimestamp(e["modified"]).strftime("%Y-%m-%d") for e in entries]
    count = lambda field, value: sum(1 for e in entries if e[field] == value)
    lines = [
        "# LDA Feedback Report",
        "",
        "Issues the Liferay Demo Agents plugin's agents ran into while building a demo, collected from their feedback files"
        " and sent to the plugin maintainer. Host names, credentials, e-mail addresses, tokens and local paths are replaced"
        " with placeholders; read the report before sharing it.",
        "",
        "| | |",
        "| --- | --- |",
        f"| Generated | {datetime.now().strftime('%Y-%m-%d %H:%M')} |",
        f"| Entries recorded | {min(dates)} to {max(dates)} |" if dates else "| Entries recorded | none |",
        f"| LDA version | {plugin_version()} |",
        f"| Liferay | {meta.get('last_run_liferay_version', 'unknown')} |",
        f"| LDM | {meta.get('ldm_version', 'unknown')} |",
        f"| Database / search | {meta.get('db_type', 'unknown')}, Elasticsearch {meta.get('last_run_elasticsearch_major', 'unknown')} |",
        f"| Host system | {platform.system()} {platform.release()}, Python {platform.python_version()} |",
        f"| By impact | " + ", ".join(f"{count('impact', i)} {i}" for i in IMPACTS if count("impact", i)) + " |",
        f"| By type | " + ", ".join(f"{count('type', t)} {t}" for t in TYPES if count("type", t)) + " |",
        "",
        "Types: **bug** a script or doc is wrong; **tool-gap** a script or file format lacks a capability, so the work was done"
        " by hand; **knowledge-gap** information missing from the skill's docs had to be discovered; **quirk** Liferay or LDM"
        " behaviour the skill doesn't warn about; **process** the orchestration protocol got in the way. Work that succeeded but was"
        " done step by step on every run, and could be a script, is listed separately under Could Be Scripted (ids S1, S2, ...).",
        "",
        "## Overview",
        "",
        "| ID | Impact | Type | Area | Title |",
        "| --- | --- | --- | --- | --- |",
    ]
    cell = lambda value: scrub(value).replace("|", "\\|")
    for e in findings + scriptable:
        lines.append(f"| {e['id']} | {e['impact']} | {e['type']} | {cell(e['area'])} | {cell(e['title'])} |")

    def details(group, labels):
        out, area = [], None
        for e in group:
            if e["area"] != area:
                area = e["area"]
                out.extend([f"### {scrub(area)}", ""])
            out.extend([f"#### {e['id']}: {scrub(e['title'])}", "",
                        f"{e['impact']} · {e['type']} · reported by {scrub(e['agent'])}", ""])
            sections = dict(e["sections"])
            for name in SECTIONS + [n for n in sections if n not in SECTIONS]:
                if sections.get(name):
                    out.extend([f"**{labels.get(name, name)}:**", "", scrub(sections[name]), ""])
        return out

    if findings:
        lines += ["", "## Findings by Area", ""] + details(findings, {})
    if scriptable:
        lines += ["", "## Could Be Scripted", "",
                  "Work that succeeded but that agents did step by step, spending turns and tokens on every run."
                  " Impact rates how much a script would save.", ""]
        lines += details(scriptable, {"What happened": "Steps done by hand", "Workaround": "How it was done",
                                      "Suggestion": "Proposed script"})
    return "\n".join(lines).rstrip() + "\n"


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="list the entries and format problems, write nothing")
    args = parser.parse_args()
    if not FEEDBACK_DIR.is_dir():
        sys.exit(f"No feedback yet: {FEEDBACK_DIR}/ does not exist. Run this from the workspace root.")
    files = sorted(p for p in FEEDBACK_DIR.glob("*.md") if p.name != REPORT.name)
    if not files:
        sys.exit(f"No feedback yet: {FEEDBACK_DIR}/ holds no feedback files.")
    entries = []
    for path in files:
        entry, problems = parse(path)
        entries.append(entry)
        status = "; ".join(problems) if problems else "ok"
        print(f"  {path.name}: {entry['impact']} {entry['type']} in {entry['area']} ({status})")
    if args.check:
        print(f"{len(entries)} feedback file(s). Nothing written.")
        return
    REPORT.write_text(render(entries, read_env(), read_meta()), encoding="utf-8")
    print(f"Wrote {REPORT} with {len(entries)} entr{'y' if len(entries) == 1 else 'ies'}. "
          "Read it before sharing: placeholders cover hosts, credentials, e-mails, tokens and local paths, "
          "but not names or details from the demo itself.")


if __name__ == "__main__":
    main()
