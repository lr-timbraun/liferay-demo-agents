#!/usr/bin/env python3
"""
LDA structural audit.

Checks that the extension is internally consistent and that its scripts can actually run:
manifests, skill/agent definitions, the orchestrator's agent registry, file references in
Markdown, CLI neutrality, Python import health, and linters against their own templates.

Usage:
    python tests/dry_run_audit.py            # exit 1 if any ERROR
    python tests/dry_run_audit.py --strict   # exit 1 if any ERROR or WARN
"""

import argparse
import ast
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

# Locate the extension's shared library (lib/lda) from wherever this script lives
sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import (
    agent_build,
    changelog,
    ldm_version,
    liferay_version,
    markdown_links,
    page_catalog,
    registry,
    requirements,
    skill_rules,
    suite_runs,
)

ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = ROOT / "skills"
AGENTS_DIR = ROOT / "agents-src"  # the generated per-CLI agent files are checked by check_generated_agents
PROFILES_DIR = ROOT / "profiles"
ORCHESTRATOR = ROOT / "templates" / "ORCHESTRATOR.template.md"
REGISTRY = ROOT / "templates" / "SWARM_REGISTRY.md"

# MAJOR.MINOR.PATCH with an optional pre-release such as -dev.231 (https://semver.org)
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+(-[0-9A-Za-z.-]+)?$")
EXCLUDED_DIRS = {".git", "__pycache__", "node_modules", "test-projects", "worktrees", "plan", ".gemini", ".claude"}

# Agent sections that every sub-agent definition is expected to contain.
AGENT_SECTIONS = ["Skills Portfolio", "Core Mindset", "Isolation Mandate", "Delivery Mandate", "Responsibilities"]

# Tool names specific to one CLI. Shared agent/skill/orchestrator text must not use them.
CLI_SPECIFIC_TERMS = [
    # Gemini CLI
    "read_file",
    "write_file",
    "list_directory",
    "activate_skill",
    "invoke_agent",
    "ask_user",
    "run_shell_command",
    "read_many_files",
    "search_file_content",
    "save_memory",
    "google_web_search",
    "web_fetch",
    "${extensionPath}",
    "is_background",
    # Claude Code
    "AskUserQuestion",
    "TodoWrite",
    "WebFetch",
    "WebSearch",
    "NotebookEdit",
    "${CLAUDE_PLUGIN_ROOT}",
]

EMOJI_RE = re.compile(
    "[\U0001f600-\U0001f64f\U0001f300-\U0001f5ff\U0001f680-\U0001f6ff\U0001f1e0-\U0001f1ff"
    "\U00002700-\U000027bf\U00002600-\U000026ff⤴-⤵⬅-⬇⬛-⬜"
    "⭐㊗㊙〽〰⭕↔-↙↩-↪]+"
)

# Paths into a skill or the extension, e.g. `references/GUIDE.md`, `<skill_dir>/scripts/x.py`,
# `skills/demo-planning/templates/DEMO_PLAN.template.md`. The lookbehind skips workspace paths
# such as `liferay/client-extensions/foo/scripts/x`.
PATH_RE = re.compile(
    r"(?<![\w/.-])(<skill_dir>/|<extension_root>/)?"
    r"((?:skills/[\w.-]+/)?(?:references|templates|scripts|assets|lib)/[\w./{}\[\]*<>-]*[\w}\]*>]"
    r"|skills/[\w.-]+/SKILL\.md)"
)
MD_LINK_RE = re.compile(r"\]\(([^)\s]+)\)")

# Every script that uses the shared library must locate it with this exact line (see lib/lda/__init__.py).
LDA_HEADER = (
    'sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))'
)
# Ad-hoc ways of finding shared code that the standard header replaces.
LEGACY_IMPORT_RE = re.compile(r"import env_utils|from scripts import|sys\.path\.(append|insert)\(")
PYTHON_CMD_RE = re.compile(r"\bpython3?\s+(?:-\w+\s+)*\"?([^\s\"`]+\.py)")
PLACEHOLDER_CHARS = set("{}[]*<>")


class Report:
    def __init__(self):
        self.findings = defaultdict(list)
        self.passes = defaultdict(int)

    def _add(self, check, finding):
        if finding not in self.findings[check]:
            self.findings[check].append(finding)

    def error(self, check, where, msg):
        self._add(check, ("ERROR", where, msg))

    def warn(self, check, where, msg):
        self._add(check, ("WARN", where, msg))

    def ok(self, check):
        self.passes[check] += 1

    def count(self, level):
        return sum(1 for items in self.findings.values() for lvl, _, _ in items if lvl == level)

    def print(self, checks):
        for check in checks:
            items = self.findings.get(check, [])
            errors = sum(1 for lvl, _, _ in items if lvl == "ERROR")
            warns = len(items) - errors
            print(f"\n=== {check}: {errors} error(s), {warns} warning(s), {self.passes.get(check, 0)} ok")
            for lvl, where, msg in sorted(items, key=lambda i: (i[0] != "ERROR", str(i[1]))):
                print(f"  [{lvl}] {where}: {msg}")


def rel(path):
    return Path(path).resolve().relative_to(ROOT).as_posix()


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def parse_frontmatter(text):
    """Parses simple YAML frontmatter (scalars and lists). Returns None if absent."""
    lines = text.lstrip("﻿").splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    meta, key = {}, None
    for line in lines[1:]:
        if line.strip() == "---":
            return meta
        item = re.match(r"^\s+-\s+(.*)$", line)
        if item and key:
            if not isinstance(meta[key], list):
                meta[key] = []
            meta[key].append(item.group(1).strip().strip("'\""))
            continue
        kv = re.match(r"^([\w-]+):\s*(.*)$", line)
        if kv:
            key, val = kv.group(1), kv.group(2).strip()
            if val.startswith("[") and val.endswith("]"):
                meta[key] = [v.strip().strip("'\"") for v in val[1:-1].split(",") if v.strip()]
            else:
                meta[key] = val.strip("'\"")
    return None


def skill_names():
    return {p.name for p in SKILLS_DIR.iterdir() if p.is_dir()}


def markdown_files():
    files = (
        [ORCHESTRATOR]
        + sorted(AGENTS_DIR.glob("*.md"))
        + sorted(PROFILES_DIR.rglob("*.md"))
        + sorted(SKILLS_DIR.rglob("*.md"))
    )
    return [f for f in files if f.exists()]


def all_markdown_files():
    """Every Markdown file in the repository, outside the excluded folders."""
    return sorted(p for p in ROOT.rglob("*.md") if not EXCLUDED_DIRS.intersection(p.relative_to(ROOT).parts[:-1]))


def owning_skill_dir(path):
    """Returns the skills/<name> folder a file belongs to, or None."""
    parts = Path(path).resolve().relative_to(ROOT).parts
    if len(parts) >= 2 and parts[0] == "skills":
        return SKILLS_DIR / parts[1]
    return None


def agent_portfolio(path):
    """Skills an agent declares in its 'Skills Portfolio' section (parsed the same way as for the registry)."""
    return registry.read_agent(path)[2]


# --------------------------------------------------------------------------------------------
# Checks
# --------------------------------------------------------------------------------------------


def check_manifests(r):
    check = "Manifests"
    manifests = {}
    for name in ["gemini-extension.json", ".claude-plugin/plugin.json", ".claude-plugin/marketplace.json"]:
        path = ROOT / name
        if not path.exists():
            r.error(check, name, "file missing")
            continue
        try:
            manifests[name] = json.loads(read(path))
            r.ok(check)
        except json.JSONDecodeError as e:
            r.error(check, name, f"invalid JSON: {e}")

    gemini = manifests.get("gemini-extension.json", {})
    plugin = manifests.get(".claude-plugin/plugin.json", {})
    market = manifests.get(".claude-plugin/marketplace.json", {})

    if gemini and plugin:
        # Both CLIs update an installed copy only when the manifest version changes. Both manifests carry the same
        # SemVer version: a release on master, <next release>-dev.<n> on develop (see check_version_policy).
        if gemini.get("version") != plugin.get("version"):
            r.error(
                check,
                ".claude-plugin/plugin.json",
                f"version {plugin.get('version')!r} differs from gemini-extension.json {gemini.get('version')!r}",
            )
        elif not SEMVER_RE.match(str(gemini.get("version", ""))):
            r.error(check, "gemini-extension.json", f"version {gemini.get('version')!r} is not a SemVer version")
        else:
            r.ok(check)
    if plugin and market:
        listed = [p.get("name") for p in market.get("plugins", [])]
        if plugin.get("name") not in listed:
            r.error(check, ".claude-plugin/marketplace.json", f"does not list plugin {plugin.get('name')!r}")
        else:
            r.ok(check)

    # Claude also loads a root .mcp.json as this repo's own project config, where ${CLAUDE_PLUGIN_ROOT}
    # is unset and the server fails to start. Plugin servers belong in plugin.json instead.
    if (ROOT / ".mcp.json").exists():
        r.error(check, ".mcp.json", "define the plugin's MCP servers in .claude-plugin/plugin.json instead")

    # MCP server parity: identical apart from each CLI's extension-root placeholder.
    def normalize(value):
        if isinstance(value, dict):
            return {k: normalize(v) for k, v in value.items()}
        if isinstance(value, list):
            return [normalize(v) for v in value]
        if isinstance(value, str):
            return value.replace("${extensionPath}${/}", "<root>/").replace("${CLAUDE_PLUGIN_ROOT}/", "<root>/")
        return value

    g = normalize(gemini.get("mcpServers", {}))
    c = normalize(plugin.get("mcpServers", {}))
    for name in sorted(set(g) | set(c)):
        if name not in g or name not in c:
            r.error(check, "MCP servers", f"'{name}' only defined for {'Claude' if name in c else 'Gemini'}")
            continue
        diffs = [k for k in sorted(set(g[name]) | set(c[name])) if g[name].get(k) != c[name].get(k)]
        if diffs:
            r.error(check, "MCP servers", f"'{name}' differs between Gemini and Claude in: {', '.join(diffs)}")
        else:
            r.ok(check)


def check_skills(r):
    check = "Skills"
    for d in sorted(p for p in SKILLS_DIR.iterdir() if p.is_dir()):
        skill_md = d / "SKILL.md"
        if not skill_md.exists():
            r.error(check, rel(d), "missing SKILL.md")
            continue
        meta = parse_frontmatter(read(skill_md))
        if meta is None:
            r.error(check, rel(skill_md), "missing or unterminated YAML frontmatter")
            continue
        if meta.get("name") != d.name:
            r.error(check, rel(skill_md), f"frontmatter name {meta.get('name')!r} does not match folder '{d.name}'")
        elif not meta.get("description"):
            r.error(check, rel(skill_md), "frontmatter has no description")
        else:
            r.ok(check)


def check_agents(r):
    check = "Agents"
    skills = skill_names()
    for path in sorted(AGENTS_DIR.glob("*.md")):
        text = read(path)
        meta = parse_frontmatter(text)
        if meta is None:
            r.error(check, rel(path), "missing or unterminated YAML frontmatter")
            continue
        if meta.get("name") != path.stem:
            r.error(check, rel(path), f"frontmatter name {meta.get('name')!r} does not match file name '{path.stem}'")
        if not meta.get("description"):
            r.error(check, rel(path), "frontmatter has no description")
        portfolio = agent_portfolio(path)
        if not portfolio:
            r.error(check, rel(path), "declares no skills (no 'Skills Portfolio' list or frontmatter 'skills:')")
        for skill in portfolio:
            if skill not in skills:
                r.error(check, rel(path), f"declares skill '{skill}' which does not exist under skills/")
        for section in AGENT_SECTIONS:
            if not re.search(rf"^#+\s+.*{re.escape(section)}", text, re.MULTILINE):
                r.warn(check, rel(path), f"missing section '{section}'")
        r.ok(check)


def check_registry(r):
    """templates/SWARM_REGISTRY.md must match the agent definitions, and the orchestrator must import it."""
    check = "Swarm registry"
    where = rel(REGISTRY)
    if not REGISTRY.exists():
        r.error(check, where, "file missing; run python scripts/build-registry.py")
    elif read(REGISTRY) != registry.render():
        r.error(check, where, "out of date with agents-src/*.md; run python scripts/build-registry.py")
    else:
        r.ok(check)
    if ORCHESTRATOR.exists() and "@SWARM_REGISTRY.md" in read(ORCHESTRATOR):
        r.ok(check)
    else:
        r.error(check, rel(ORCHESTRATOR), "does not import @SWARM_REGISTRY.md")


def check_generated_agents(r):
    """The per-CLI agent files, orchestrator addenda and plugin.json agent list must match agents-src/ and profiles/."""
    check = "Generated agents"
    try:
        stale = agent_build.stale_outputs()
    except agent_build.BuildError as error:
        r.error(check, "profiles/", str(error))
        return
    for path in stale:
        r.error(check, rel(path), "out of date with agents-src/ and profiles/; run python scripts/build-agents.py")
    if not stale:
        r.ok(check)


def check_page_layouts(r):
    """The built-in catalog must be rendered from its data files, and the page-creation examples must validate."""
    check = "Page layouts"
    where = rel(page_catalog.MARKDOWN_PATH)
    if not page_catalog.MARKDOWN_PATH.exists() or read(page_catalog.MARKDOWN_PATH) != page_catalog.render_markdown():
        r.error(check, where, "out of date with the catalog data files; run python scripts/build-page-catalog.py")
    else:
        r.ok(check)
    script = page_catalog.SKILL_DIR / "scripts" / "page_assembly_api.py"
    with tempfile.TemporaryDirectory() as workspace:
        # The master page example uses the site's custom header and footer (#497), which the page script finds in
        # the workspace's liferay/fragments/: the fixtures hold them.
        fragments = ROOT / "tests" / "fixtures" / "create-fragment"
        shutil.copytree(fragments, Path(workspace) / "liferay" / "fragments")
        for layout in sorted((page_catalog.SKILL_DIR / "templates").glob("*.layout.json")):
            result = subprocess.run(
                [sys.executable, str(script), str(layout), "--check"],
                cwd=workspace,
                capture_output=True,
                text=True,
                stdin=subprocess.DEVNULL,
            )
            if result.returncode == 0:
                r.ok(check)
            else:
                r.error(check, rel(layout), " ".join((result.stdout + result.stderr).split()))


def check_skill_usage(r):
    """Every skill must be reachable: assigned to an agent, or named by the orchestrator, a command or another skill."""
    check = "Skill usage"
    skills = skill_names()
    used = set()
    for path in AGENTS_DIR.glob("*.md"):
        used.update(agent_portfolio(path))
    sources = [ORCHESTRATOR] + list((ROOT / "commands").rglob("*.toml")) + list(SKILLS_DIR.glob("*/SKILL.md"))
    for path in sources:
        if not path.exists():
            continue
        own = path.parent.name if path.name == "SKILL.md" else None
        for name in re.findall(r"`([\w-]+)`", read(path)):
            if name in skills and name != own:
                used.add(name)
    for skill in sorted(skills):
        if skill in used:
            r.ok(check)
        else:
            r.warn(check, f"skills/{skill}", "not used by any agent, the orchestrator, a command or another skill")


def check_commands(r):
    check = "Commands"
    skills = skill_names()
    for path in sorted((ROOT / "commands").rglob("*.toml")):
        named = [n for n in re.findall(r"`([\w-]+)`\s+skill", read(path))]
        if not named:
            r.warn(check, rel(path), "does not delegate to a skill (the protocol may be duplicated in the command)")
        for name in named:
            if name in skills:
                r.ok(check)
            else:
                r.error(check, rel(path), f"delegates to skill '{name}' which does not exist")


def check_references(r):
    """File references in Markdown must exist, and script commands must be runnable from the demo workspace."""
    check = "File references"
    for path in markdown_files():
        skill_dir = owning_skill_dir(path)
        in_fence = False
        for lineno, line in enumerate(read(path).splitlines(), 1):
            where = f"{rel(path)}:{lineno}"
            if line.lstrip().startswith("```"):
                in_fence = not in_fence

            unrunnable = set(MD_LINK_RE.findall(line))  # links are checked by check_links
            for script in PYTHON_CMD_RE.findall(line):
                if "/" not in script:
                    continue  # a file the agent writes itself, e.g. `python app.py`
                if not script.lstrip('"').startswith(("<skill_dir>/", "<extension_root>/")):
                    unrunnable.add(script)
                    r.error(
                        check,
                        where,
                        f"`python {script}` is run from the demo workspace, where this path does "
                        f"not exist; prefix it with <skill_dir>/ or <extension_root>/",
                    )

            for prefix, target in PATH_RE.findall(line):
                target = target.rstrip(".")
                if PLACEHOLDER_CHARS & set(target) or target.endswith("/") or target in unrunnable:
                    continue
                if prefix == "<skill_dir>/":
                    if skill_dir is None:
                        r.warn(check, where, f"'<skill_dir>/{target}' used outside a skill")
                        continue
                    candidates = [skill_dir / target]
                elif prefix == "<extension_root>/" or target.startswith("skills/"):
                    candidates = [ROOT / target]
                elif skill_dir is not None:
                    candidates = [skill_dir / target, ROOT / target]
                else:
                    candidates = [ROOT / target]
                if any(c.exists() for c in candidates):
                    r.ok(check)
                else:
                    r.error(check, where, f"references '{prefix}{target}' which does not exist")


def check_links(r):
    """Relative links in every Markdown file must point to an existing file, and #anchors to an existing heading.
    External URLs are not checked: that needs network access and makes the audit flaky (#59)."""
    check = "Markdown links"
    anchor_cache = {}

    def anchors_of(path):
        if path not in anchor_cache:
            anchor_cache[path] = markdown_links.anchors(read(path))
        return anchor_cache[path]

    for path in all_markdown_files():
        for lineno, target in markdown_links.links(read(path)):
            if markdown_links.is_external(target):
                continue
            where = f"{rel(path)}:{lineno}"
            file_part, anchor = markdown_links.split_target(target)
            linked = (path.parent / file_part).resolve() if file_part else path
            if not linked.exists():
                r.error(check, where, f"broken link '{file_part}'")
                continue
            if anchor and linked.suffix.lower() == ".md" and anchor not in anchors_of(linked):
                r.error(check, where, f"'{target}': {rel(linked)} has no heading with the anchor '#{anchor}'")
                continue
            r.ok(check)


def check_markdown_hygiene(r):
    check = "Markdown hygiene"
    for path in markdown_files():
        text = read(path)
        fences = [i for i, line in enumerate(text.splitlines(), 1) if line.lstrip().startswith("```")]
        if len(fences) % 2:
            r.error(check, f"{rel(path)}:{fences[-1]}", "unclosed code fence")
        for tag in ("```markdown", "```text"):
            if tag in text:
                r.warn(check, rel(path), f"uses '{tag}' fence (use a plain ``` fence)")
        emojis = set(EMOJI_RE.findall(text))
        if emojis:
            r.warn(check, rel(path), f"contains emoji {sorted(emojis)}")
        r.ok(check)


def check_cli_neutrality(r):
    check = "CLI neutrality"
    for path in markdown_files():
        for lineno, line in enumerate(read(path).splitlines(), 1):
            for term in CLI_SPECIFIC_TERMS:
                if re.search(rf"(?<![\w$]){re.escape(term)}(?!\w)", line):
                    r.error(check, f"{rel(path)}:{lineno}", f"CLI-specific term '{term}'")
        r.ok(check)


def check_root_context_files(r):
    """A root GEMINI.md would be the Gemini CLI extension's context file (gemini-extension.json, contextFileName) and
    load into every user's demo session. Developer instructions live in AGENTS.md, which CLAUDE.md imports."""
    check = "Root context files"
    if (ROOT / "GEMINI.md").exists():
        r.error(
            check, "GEMINI.md", "remove it: the Gemini CLI extension loads it into every demo session; use AGENTS.md"
        )
    if not (ROOT / "AGENTS.md").is_file():
        r.error(check, "AGENTS.md", "missing: the instructions for assistants working on this repository")
    claude = ROOT / "CLAUDE.md"
    if claude.is_file() and "@AGENTS.md" not in read(claude):
        r.error(check, "CLAUDE.md", "must import AGENTS.md (@AGENTS.md)")
    r.ok(check)


ENV_RULE = re.compile(r"(FORBIDDEN|MUST NOT|never)\b[^\n]{0,80}`\.env`", re.I)


def has_env_rule(text):
    """True when an agent's instructions forbid reading the workspace .env file (#290)."""
    return bool(ENV_RULE.search(text))


# API keys may also come from the system environment (#372): agents must not read or print them.
KEY_VARIABLES_RULE = re.compile(
    r"\bNever read, print or echo the API key environment variables\b[^\n]*`~/\.lda/settings\.properties`", re.I
)


def has_key_variables_rule(text):
    """True when instructions forbid reading or printing the API key environment variables and the global settings
    file, which can hold API keys (#372, #383)."""
    return bool(KEY_VARIABLES_RULE.search(text))


def check_credentials(r):
    """Agents and skills must never be told to read .env directly; lda.env or the proxy tools do that.
    Every agent must also carry the rule that forbids reading it."""
    check = "Credentials"
    for path in [*sorted(AGENTS_DIR.glob("*.md")), ORCHESTRATOR]:
        if not has_key_variables_rule(read(path)):
            r.error(
                check,
                rel(path),
                "has no rule that forbids reading or printing the API key environment variables and ~/.lda/settings.properties",
            )
    for path in sorted(AGENTS_DIR.glob("*.md")):
        if not has_env_rule(read(path)):
            r.error(
                check,
                rel(path),
                "has no rule that forbids reading `.env` (see the other agents' Credential Protection)",
            )
    allowed = re.compile(r"NOT|never|Never|forbidden|FORBIDDEN|exclu|gitignore|lda\.env|proxy|\.env\.example", re.I)
    reading = re.compile(
        r"(read|load|pars|open|recover|defined in|from (the|your) )[^.]{0,60}`?\.env\b"
        r"|`?\.env`?\s+(file\s+)?to\s+(get|obtain|recover|read)",
        re.I,
    )
    for path in markdown_files():
        for lineno, line in enumerate(read(path).splitlines(), 1):
            if reading.search(line) and not allowed.search(line):
                r.error(
                    check, f"{rel(path)}:{lineno}", "instructs reading .env directly; use lda.env or the proxy tools"
                )
        r.ok(check)


# The permission rule (#327): permissions are set as rules (Guest visibility on the Space, structure or object,
# a role's access in the role file with a scope), never as grants on single items, and a permission problem
# goes back to the spec that owns the rule.
NO_ITEM_GRANTS = re.compile(r"\b(never|FORBIDDEN|MUST NOT)\b[^\n]{0,40}\bgrant\w*\b[^\n]{0,40}\bsingle items?\b", re.I)
BACK_TO_SPEC = re.compile(r"\bpermission problem\b[^\n]{0,40}\bgoes back to the\b[^\n]{0,60}\bspec\b", re.I)


def has_permission_rule(text):
    """True when instructions forbid grants on single items and send permission problems back to the owning spec."""
    return bool(NO_ITEM_GRANTS.search(text) and BACK_TO_SPEC.search(text))


def check_permissions(r):
    """Every agent and the orchestrator must carry the permission rule (#327)."""
    check = "Permissions"
    for path in [*sorted(AGENTS_DIR.glob("*.md")), ORCHESTRATOR]:
        if not has_permission_rule(read(path)):
            r.error(
                check,
                rel(path),
                "has no permission rule: permissions as rules, never grants on single items, "
                "a permission problem goes back to the spec that owns the rule (see the agents' Permissions as Rules)",
            )
    r.ok(check)


# The spec-conflict rule (#334): when a spec asks for something the skill forbids, the agent never works around the
# rule, builds the rest and reports the conflict in `Open:` so that the spec is revised.
NO_WORKAROUND = re.compile(r"\bspec\b[^\n]{0,80}\bforbid\w*\b[^\n]{0,300}\bnever work around\b", re.I)
REPORT_CONFLICT = re.compile(r"`Open:`[^\n]{0,60}\bspec section\b", re.I)


def has_spec_conflict_rule(text):
    """True when instructions forbid working around a skill rule a spec breaks and report the conflict in `Open:`."""
    return bool(NO_WORKAROUND.search(text) and REPORT_CONFLICT.search(text))


def check_spec_conflicts(r):
    """Every generated agent must carry the spec-conflict rule of profiles/rules.md (#334)."""
    check = "Spec conflicts"
    try:
        outputs = agent_build.build_outputs()
    except agent_build.BuildError as error:
        r.error(check, "profiles/", str(error))
        return
    agents = {p.name for p in AGENTS_DIR.glob("*.md")}
    for path, text in sorted(outputs.items()):
        if path.name in agents and not has_spec_conflict_rule(text):
            r.error(
                check,
                rel(path),
                "has no spec-conflict rule: never work around a skill rule the spec breaks, report it in `Open:` "
                "(add spec-conflict to the agent set in profiles/rules.md and keep {{rules agent}} in the source)",
            )
    r.ok(check)


def check_changelog_files(r):
    """Every file in changelog.d/ must be a valid changelog file, and CHANGELOG.md must keep its Unreleased section (#367)."""
    check = "Changelog files"
    for name, text in changelog.read_files(ROOT / changelog.DIRECTORY):
        for problem in changelog.check_file(name, text):
            r.error(check, f"{changelog.DIRECTORY}/{name}", problem)
    try:
        changelog.unreleased_bounds(read(ROOT / "CHANGELOG.md"))
    except ValueError as error:
        r.error(check, "CHANGELOG.md", str(error))
    r.ok(check)


def check_skill_rules(r):
    """Every skill rule a spec could break is covered by its spec guide, and every script refusal has a rule id or a
    builder-only mark, unless it is in tests/skill_rule_baseline.json (#366). In pull requests, also warns about
    added lines that read like a rule but have no marker, when the skill's spec guides did not change."""
    check = "Skill rules"
    for level, where, msg in skill_rules.findings(ROOT):
        (r.error if level == "ERROR" else r.warn)(check, where, msg)
    base = os.environ.get("GITHUB_BASE_REF")
    if base:
        added = skill_rules.added_lines(ROOT, base)
        if added is None:
            r.warn(check, "skills/", f"cannot compare with origin/{base} (fetch the base branch)")
        else:
            for where, msg in skill_rules.prose_warnings(added):
                r.warn(check, where, msg)
    r.ok(check)


def python_files():
    for path in sorted(ROOT.rglob("*.py")):
        if not EXCLUDED_DIRS & set(path.relative_to(ROOT).parts):
            yield path


# A hand-written swap of - and _ (#505). Language keys go through lib/lda/languages.py; another swap says why on its line.
SEPARATOR_SWAP = re.compile(r"""\.replace\(\s*(['"])[-_]\1\s*,\s*(['"])[-_]\2\s*\)""")
NOT_A_LANGUAGE = "# not a language key"
LANGUAGES_MODULE = ROOT / "lib" / "lda" / "languages.py"


def separator_swaps(source):
    """Line numbers that swap - and _ without the NOT_A_LANGUAGE marker."""
    return [
        n for n, line in enumerate(source.splitlines(), 1) if SEPARATOR_SWAP.search(line) and NOT_A_LANGUAGE not in line
    ]


def check_language_keys(r):
    """Language keys are converted only through lda.languages, never by swapping - and _ (#505, #496)."""
    check = "Language keys"
    for path in python_files():
        if path == LANGUAGES_MODULE or "tests" in path.relative_to(ROOT).parts:
            continue
        for lineno in separator_swaps(read(path)):
            r.error(
                check,
                f"{rel(path)}:{lineno}",
                "swaps - and _ by hand: convert language keys with lda.languages (language_id, by_language_id, "
                f"language_code); for anything else, say so with '{NOT_A_LANGUAGE}' on the line",
            )
    r.ok(check)


# A program list that names LDM by its bare name (#516): on Windows, Python then finds only ldm.exe, never an ldm.cmd.
BARE_LDM = re.compile(r"""\[\s*(['"])ldm\1\s*[,\]]""")


def bare_ldm_calls(source):
    """Line numbers that start LDM from a bare ["ldm", ...] list instead of lda.ldm.command()."""
    return [n for n, line in enumerate(source.splitlines(), 1) if BARE_LDM.search(line)]


def check_ldm_calls(r):
    """Scripts start LDM only through lda.ldm.command(), which resolves it the way a terminal does (#516)."""
    check = "LDM calls"
    for path in python_files():
        if "tests" in path.relative_to(ROOT).parts:
            continue
        for lineno in bare_ldm_calls(read(path)):
            r.error(
                check,
                f"{rel(path)}:{lineno}",
                'starts LDM from a bare ["ldm", ...] list: use lda.ldm.command(...), or Windows finds only ldm.exe',
            )
    r.ok(check)


def check_python(r):
    """Every script compiles, imports cleanly, finds lib/lda the standard way, and only calls lda.env functions that exist."""
    check = "Python scripts"
    env_lib = ROOT / "lib" / "lda" / "env.py"
    env_api = set()
    if env_lib.exists():
        env_api = {n.name for n in ast.walk(ast.parse(read(env_lib))) if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
    else:
        r.error(check, rel(env_lib) if env_lib.parent.exists() else "lib/lda/env.py", "shared library missing")

    importer = (
        "import importlib.util, os, sys\n"
        "p = sys.argv[1]\n"
        "sys.path.insert(0, os.path.dirname(p))\n"
        "spec = importlib.util.spec_from_file_location('_audit_target', p)\n"
        "spec.loader.exec_module(importlib.util.module_from_spec(spec))\n"
    )
    local_modules = {p.stem for p in python_files()} | {p.name for p in ROOT.iterdir() if p.is_dir()}

    with tempfile.TemporaryDirectory() as scratch:
        for path in python_files():
            where = rel(path)
            try:
                tree = ast.parse(read(path), filename=where)
            except SyntaxError as e:
                r.error(check, f"{where}:{e.lineno}", f"syntax error: {e.msg}")
                continue

            source = read(path)
            in_lib = path.relative_to(ROOT).parts[0] in ("lib", "tests")
            if not in_lib:
                for lineno, line in enumerate(source.splitlines(), 1):
                    if LEGACY_IMPORT_RE.search(line) and line.strip() != LDA_HEADER:
                        r.error(
                            check, f"{where}:{lineno}", "locates shared code by hand; use the standard lib/lda header"
                        )
                if "from lda import" in source and LDA_HEADER not in source:
                    r.error(check, where, "imports lda without the standard header line (see lib/lda/__init__.py)")
                is_script = (
                    "scripts" in path.relative_to(ROOT).parts and "templates" not in path.relative_to(ROOT).parts
                )
                if (
                    is_script
                    and not re.search(r"^from lda(\.\w+)? import", source, re.MULTILINE)
                    and '.reconfigure(encoding="utf-8"' not in source
                ):
                    r.error(
                        check,
                        where,
                        "neither imports lda nor switches stdout/stderr to UTF-8 (crashes on non-ASCII "
                        "output on a Windows console)",
                    )

            uses_env = re.search(r"^\s*from lda import .*\benv\b", source, re.MULTILINE)
            for node in ast.walk(tree):
                if (
                    uses_env
                    and isinstance(node, ast.Attribute)
                    and isinstance(node.value, ast.Name)
                    and node.value.id == "env"
                    and env_api
                    and node.attr not in env_api
                ):
                    r.error(
                        check, f"{where}:{node.lineno}", f"calls env.{node.attr}(), which does not exist in lda.env"
                    )

            # Only import-check runnable scripts; templates are copied into projects, not executed here.
            if "scripts" not in path.relative_to(ROOT).parts or path.name == "dry_run_audit.py":
                r.ok(check)
                continue
            try:
                result = subprocess.run(
                    [sys.executable, "-c", importer, str(path)], cwd=scratch, capture_output=True, text=True, timeout=30
                )
            except subprocess.TimeoutExpired:
                r.error(check, where, "import timed out (module-level code may be doing real work)")
                continue
            if result.returncode == 0:
                r.ok(check)
                continue
            missing = re.search(r"ModuleNotFoundError: No module named '([\w.]+)'", result.stderr)
            if missing and missing.group(1).split(".")[0] not in local_modules:
                r.warn(check, where, f"dependency '{missing.group(1)}' is not installed in this Python")
            else:
                last = result.stderr.strip().splitlines()[-1] if result.stderr.strip() else "unknown error"
                r.error(check, where, f"fails on import: {last}")


def is_placeholder(script):
    """Planned scripts that are not implemented yet carry LDA_PLACEHOLDER = True."""
    return re.search(r"^LDA_PLACEHOLDER\s*=\s*True", read(script), re.M) is not None


def check_linters(r):
    """Each skill linter must pass the skill's own templates, and be documented somewhere."""
    check = "Linters vs templates"
    docs = "\n".join(read(p) for p in markdown_files())
    for linter in sorted(SKILLS_DIR.glob("*/scripts/lint_*.py")):
        skill_dir = linter.parent.parent
        if is_placeholder(linter):
            if linter.name in docs:
                r.error(
                    check, rel(linter), "is a placeholder but is referenced from the docs; agents would run a no-op"
                )
            else:
                r.ok(check)
            continue
        if linter.name not in docs:
            r.warn(check, rel(linter), "not referenced by any skill, agent or the orchestrator")
        templates = skill_dir / "templates"
        if not templates.is_dir():
            r.warn(check, rel(linter), "skill has no templates/ folder to verify the linter against")
            continue
        result = subprocess.run(
            [sys.executable, str(linter), str(templates)], cwd=ROOT, capture_output=True, text=True, timeout=60
        )
        if result.returncode == 0:
            r.ok(check)
        else:
            out = (result.stdout + result.stderr).strip().splitlines()
            r.error(check, rel(linter), f"rejects its own skill's templates: {out[-1] if out else 'no output'}")


def check_unreferenced_scripts(r):
    check = "Script discoverability"
    docs = "\n".join(read(p) for p in markdown_files())
    for script in sorted(SKILLS_DIR.glob("*/scripts/*.py")):
        if script.name.startswith("lint_"):
            continue  # covered by the linter check
        if script.name in docs:
            r.ok(check)
        else:
            r.warn(check, rel(script), "not referenced by any skill, agent or the orchestrator")


def check_scaffold_paths(r):
    """Files the root scripts read from the extension must exist."""
    check = "Scaffold paths"
    for script in sorted((ROOT / "scripts").glob("*.py")):
        for lineno, line in enumerate(read(script).splitlines(), 1):
            m = re.search(r"os\.path\.join\(\s*extension_dir\s*,([^)]*)\)", line)
            if not m:
                continue
            target = ROOT.joinpath(*re.findall(r"""['"]([^'"]+)['"]""", m.group(1)))
            if target.exists():
                r.ok(check)
            else:
                r.error(check, f"{rel(script)}:{lineno}", f"reads '{rel(target)}' which does not exist")


def check_supported_versions(r):
    """COMPATIBILITY.md lists exactly the supported Liferay versions of lib/lda/requirements.py, and its
    'Results per skill' table has a column for each of them and a row for each skill with scripts (#76), and its
    'Supported LDM versions' table names MIN_LDM_VERSION and TESTED_LDM_VERSION (#209), and its 'Suite runs'
    table has one row per supported version and test suite, with cells the release check can read (#189)."""
    check = "Supported Liferay and LDM versions"
    text = read(ROOT / "COMPATIBILITY.md")
    skills = {p.parent.parent.name for p in SKILLS_DIR.glob("*/scripts/*.py")} - liferay_version.LOCAL_SKILLS
    problems = (
        liferay_version.compatibility_problems(text)
        + liferay_version.results_problems(text, skills)
        + ldm_version.compatibility_problems(text)
        + suite_runs.problems(text, [item["version"] for item in requirements.SUPPORTED_VERSIONS])
    )
    for problem in problems:
        r.error(check, "COMPATIBILITY.md", problem)
    template = ROOT / ".github" / "ISSUE_TEMPLATE" / "1-bug.yml"
    template_problems = liferay_version.bug_template_problems(read(template))
    for problem in template_problems:
        r.error(check, rel(template), problem)
    agent_results = ROOT / "tests" / "agents" / "RESULTS.md"
    agent_problems = liferay_version.agent_results_problems(read(agent_results))
    for problem in agent_problems:
        r.error(check, rel(agent_results), problem)
    if not problems and not template_problems and not agent_problems:
        r.ok(check)


def version_tuple(version):
    m = re.match(r"^(\d+)\.(\d+)\.(\d+)", str(version))
    return tuple(int(x) for x in m.groups()) if m else (0, 0, 0)


def check_version_policy(r):
    """In a pull request, the manifest version may only change on the way into master (the release pull request).

    Issue branches never change it: the Action .github/workflows/dev-version.yml stamps <next release>-dev.<n> on
    develop after every merge, so parallel pull requests can't conflict over the version. GitHub Actions sets
    GITHUB_BASE_REF for pull requests; locally the check is skipped.
    """
    check = "Version policy"
    base = os.environ.get("GITHUB_BASE_REF")
    if not base:
        r.ok(check)
        return
    result = subprocess.run(
        ["git", "show", f"origin/{base}:gemini-extension.json"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if result.returncode != 0:
        r.warn(check, "gemini-extension.json", f"cannot read the version on origin/{base} (fetch the base branch)")
        return
    before = json.loads(result.stdout).get("version")
    now = json.loads(read(ROOT / "gemini-extension.json")).get("version")
    if before == now:
        r.ok(check)
    elif base == "master":
        if "-" in str(now):
            r.error(
                check, "gemini-extension.json", f"a pull request into master must set a release version, not {now!r}"
            )
        else:
            r.ok(check)
    elif planned_release_ok(before, now, _manifest_version("master")):
        r.ok(check)  # planning the next release (a major, or a patch, instead of the next minor)
    else:
        r.error(
            check,
            "gemini-extension.json",
            f"changes the version from {before!r} to {now!r}; only the dev-version Action on develop and the "
            "release pull request into master change it, or a pull request into develop that plans the next "
            "release as 'X.Y.Z-dev', above the latest release",
        )


def _manifest_version(branch):
    """The version in origin/<branch>'s gemini-extension.json, or None when it can't be read."""
    result = subprocess.run(
        ["git", "show", f"origin/{branch}:gemini-extension.json"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if result.returncode != 0:
        return None
    return json.loads(result.stdout).get("version")


def planned_release_ok(before, now, released):
    """Whether a pull request into develop may set its manifests to `now`, a plan for the next release ('X.Y.Z-dev').

    The plan must lie above the latest release (master's version, `released`), not above develop's current plan
    (`before`): after v1.0.0, develop leads to 1.1.0 by itself, and a patch release of fixes merged into develop needs
    '1.0.1-dev' (#617). Without master's version, it must at least lie above `before`."""
    if not re.fullmatch(r"\d+\.\d+\.\d+-dev", str(now)):
        return False
    floor = released if released else before
    return version_tuple(now) > version_tuple(floor)


CHECKS = [
    ("Manifests", check_manifests),
    ("Version policy", check_version_policy),
    ("Skills", check_skills),
    ("Agents", check_agents),
    ("Swarm registry", check_registry),
    ("Generated agents", check_generated_agents),
    ("Page layouts", check_page_layouts),
    ("Skill usage", check_skill_usage),
    ("Commands", check_commands),
    ("File references", check_references),
    ("Markdown links", check_links),
    ("Markdown hygiene", check_markdown_hygiene),
    ("CLI neutrality", check_cli_neutrality),
    ("Credentials", check_credentials),
    ("Permissions", check_permissions),
    ("Spec conflicts", check_spec_conflicts),
    ("Skill rules", check_skill_rules),
    ("Changelog files", check_changelog_files),
    ("Root context files", check_root_context_files),
    ("Python scripts", check_python),
    ("Language keys", check_language_keys),
    ("LDM calls", check_ldm_calls),
    ("Linters vs templates", check_linters),
    ("Script discoverability", check_unreferenced_scripts),
    ("Scaffold paths", check_scaffold_paths),
    ("Supported Liferay and LDM versions", check_supported_versions),
]


def main():
    parser = argparse.ArgumentParser(description="Structural audit of the Liferay Demo Agents extension.")
    parser.add_argument("--strict", action="store_true", help="also fail on warnings")
    args = parser.parse_args()

    r = Report()
    for _, fn in CHECKS:
        fn(r)
    r.print([name for name, _ in CHECKS])

    errors, warns = r.count("ERROR"), r.count("WARN")
    print(f"\nSUMMARY: {errors} error(s), {warns} warning(s)")
    sys.exit(1 if errors or (args.strict and warns) else 0)


if __name__ == "__main__":
    main()
