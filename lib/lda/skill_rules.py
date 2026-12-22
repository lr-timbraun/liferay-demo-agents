"""Skill rules and their coverage in the spec guides (used by the audit's "Skill rules" check, #366).

A rule that limits what a spec may ask for is defined once in its skill's SKILL.md or references/ with
`<!-- skill-rule <skill>.<name> -->`, where <skill> is the skill's folder. A spec guide that states it carries
`<!-- covers <skill>.<name> -->`. A script refusal that enforces it starts its message with `[<skill>.<name>]`;
a refusal only the builder can cause (file format, JSON shape) carries a `# builder-only` comment instead.
Refusals that existed before these markers are listed in tests/skill_rule_baseline.json, which may only shrink.
"""

import ast
import json
import re
import subprocess
from collections import Counter
from pathlib import Path

RULE_ID = r"[a-z0-9-]+\.[a-z0-9-]+"
RULE_RE = re.compile(rf"<!--\s*skill-rule\s+({RULE_ID})\s*-->")
COVERS_RE = re.compile(rf"<!--\s*covers\s+({RULE_ID})\s*-->")
SCRIPT_ID_RE = re.compile(rf"\[({RULE_ID})\]")
BUILDER_ONLY_DOC = "<!-- builder-only -->"
BUILDER_ONLY_SCRIPT = "# builder-only"
PROSE_RULE_RE = re.compile(r"\b(never|must|cannot|forbidden)\b", re.I)

GUIDES_DIR = Path("skills") / "spec-creation" / "references"
BASELINE = Path("tests") / "skill_rule_baseline.json"

# Each spec guide and the skills that build the specs written with it. A rule of a skill must be covered by at
# least one guide that names the skill here. The site copy spec is a plan of other specs: it covers no skill.
GUIDE_SKILLS = {
    "BACKEND_ACTION_SPEC_GUIDE.md": ["liferay-microservices", "api-usage"],
    "COMMERCE_CATALOG_SPEC_GUIDE.md": ["catalog-management"],
    "CONTENT_STRUCTURE_SPEC_GUIDE.md": ["liferay-content"],
    "CUSTOM_ELEMENT_SPEC_GUIDE.md": ["create-custom-element", "api-usage"],
    "COLLECTION_SPEC_GUIDE.md": ["collection-creation"],
    "DATA_SET_SPEC_GUIDE.md": ["data-set-creation"],
    "FRAGMENT_SPEC_GUIDE.md": ["create-fragment"],
    "NAVIGATION_MENU_SPEC_GUIDE.md": ["space-site-management"],
    "OBJECT_SPEC_GUIDE.md": ["liferay-objects"],
    "PAGE_ASSEMBLY_SPEC_GUIDE.md": ["page-creation"],
    "ROLES_PERMISSIONS_SPEC_GUIDE.md": ["user-permission-management"],
    "SITE_COPY_SPEC_GUIDE.md": [],
    "SITE_DESIGN_SPEC_GUIDE.md": ["style-book-creation", "global-css-creation", "global-js-creation"],
    "SITE_SPACE_SPEC_GUIDE.md": ["space-site-management"],
    "TAXONOMY_SPEC_GUIDE.md": ["liferay-content"],
    "USERS_ACCOUNTS_SPEC_GUIDE.md": ["user-permission-management"],
    "WORKFLOW_SPEC_GUIDE.md": ["liferay-workflows"],
}

# Calls that refuse a file: `problems.add(where, message)` and `problems.append(message)` (also on `errors` and `p`),
# `self.error(where, message)`, `fail(message)`, `sys.exit(message)` and `raise <Name>Error(message)`.
_COLLECTORS = {"problems", "errors", "p"}


def guides_of(skill):
    return [guide for guide, skills in GUIDE_SKILLS.items() if skill in skills]


def rule_sources(root):
    """The Markdown files that may define rules: every skill's SKILL.md and references/, except spec-creation."""
    for path in sorted((root / "skills").glob("*/SKILL.md")) + sorted((root / "skills").glob("*/references/**/*.md")):
        if path.relative_to(root / "skills").parts[0] != "spec-creation":
            yield path


def markers(text, pattern):
    """(id, line number) for every marker of the pattern in the text."""
    return [(m[1], lineno) for lineno, line in enumerate(text.splitlines(), 1) for m in pattern.finditer(line)]


def _template(node):
    """The literal text of a message expression, with `{}` for every computed part."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in node.values)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _template(node.left) + _template(node.right)
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "format"
        and isinstance(node.func.value, ast.Constant)
    ):
        return str(node.func.value.value)
    return "{}"


def _message_node(node):
    if isinstance(node, ast.Raise):
        exc = node.exc
        if isinstance(exc, ast.Call) and isinstance(exc.func, ast.Name) and exc.func.id.endswith("Error") and exc.args:
            return exc.args[0]
        return None
    if not isinstance(node, ast.Call):
        return None
    call, func = node, node.func
    if isinstance(func, ast.Name):
        return call.args[0] if func.id == "fail" and call.args else None
    if not isinstance(func, ast.Attribute):
        return None
    if func.attr == "error" and len(call.args) >= 2:
        return call.args[1]
    if func.attr == "exit" and isinstance(func.value, ast.Name) and func.value.id == "sys":
        return call.args[0] if call.args else None
    target = func.value
    name = target.id if isinstance(target, ast.Name) else target.attr if isinstance(target, ast.Attribute) else None
    if name not in _COLLECTORS:
        return None
    if func.attr == "add" and len(call.args) >= 2:
        return call.args[1]
    if func.attr == "append" and call.args:
        return call.args[0]
    return None


def refusals(text):
    """(line number, message template, rule id or None, builder-only) for every refusal in a Python source.
    Messages without literal text (a message passed on from elsewhere) are not refusals of their own."""
    lines = text.splitlines()
    found = []
    for node in ast.walk(ast.parse(text)):
        message = _message_node(node)
        if message is None:
            continue
        template = _template(message)
        if not template.replace("{}", "").strip(" :.-"):
            continue
        span = lines[node.lineno - 1 : node.end_lineno]
        if node.lineno >= 2 and lines[node.lineno - 2].strip().startswith("#"):
            span.append(lines[node.lineno - 2])  # a comment line of its own just above the call
        builder_only = any(BUILDER_ONLY_SCRIPT in line for line in span)
        rule = SCRIPT_ID_RE.search(template)
        found.append((node.lineno, template, rule[1] if rule else None, builder_only))
    return sorted(found)


def script_files(root):
    return sorted((root / "skills").glob("*/scripts/*.py")) + sorted(
        p for p in (root / "lib" / "lda").glob("*.py") if p.name != "skill_rules.py"
    )


def untagged(root):
    """{script path relative to root: [message templates]} of the refusals without a rule id or builder-only mark."""
    result = {}
    for path in script_files(root):
        templates = [
            t for _, t, rule, builder in refusals(path.read_text(encoding="utf-8")) if not rule and not builder
        ]
        if templates:
            result[path.relative_to(root).as_posix()] = sorted(templates)
    return result


def write_baseline(root):
    """Writes the baseline from the current tree. Only for its first creation: afterwards it may only shrink."""
    (root / BASELINE).write_text(json.dumps(untagged(root), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def findings(root):
    """(level, where, message) for every problem with the skill rules, their coverage and the script refusals."""
    out = []

    def rel(path):
        return path.relative_to(root).as_posix()

    guides = {p.name: p for p in sorted((root / GUIDES_DIR).glob("*_SPEC_GUIDE.md"))}
    for name in sorted(set(guides) - set(GUIDE_SKILLS)):
        out.append(("ERROR", rel(guides[name]), "spec guide missing from GUIDE_SKILLS in lib/lda/skill_rules.py"))
    for name in sorted(set(GUIDE_SKILLS) - set(guides)):
        out.append(("ERROR", (GUIDES_DIR / name).as_posix(), "named in GUIDE_SKILLS but does not exist"))
    for name, skills in GUIDE_SKILLS.items():
        for skill in skills:
            if not (root / "skills" / skill / "SKILL.md").is_file():
                out.append(
                    ("ERROR", "lib/lda/skill_rules.py", f"GUIDE_SKILLS names unknown skill '{skill}' for {name}")
                )

    defined = {}
    for path in rule_sources(root):
        skill = path.relative_to(root / "skills").parts[0]
        for rule, lineno in markers(path.read_text(encoding="utf-8"), RULE_RE):
            where = f"{rel(path)}:{lineno}"
            if rule in defined:
                out.append(("ERROR", where, f"rule '{rule}' is already defined at {defined[rule]}"))
                continue
            defined[rule] = where
            if rule.split(".")[0] != skill:
                out.append(("ERROR", where, f"rule '{rule}' must start with its skill's folder name '{skill}.'"))
            elif not guides_of(skill):
                out.append(("ERROR", where, f"no spec guide is mapped to '{skill}' in GUIDE_SKILLS"))

    covered = {}
    for name, path in guides.items():
        for rule, lineno in markers(path.read_text(encoding="utf-8"), COVERS_RE):
            covered.setdefault(rule, []).append(name)
            if rule not in defined:
                out.append(("ERROR", f"{rel(path)}:{lineno}", f"covers unknown rule '{rule}'"))
    for rule, where in sorted(defined.items()):
        skill = rule.split(".")[0]
        if guides_of(skill) and not set(covered.get(rule, [])) & set(guides_of(skill)):
            out.append(
                (
                    "ERROR",
                    where,
                    f"rule '{rule}' is not covered by {' or '.join(guides_of(skill))} (<!-- covers {rule} -->)",
                )
            )

    baseline_path = root / BASELINE
    baseline = json.loads(baseline_path.read_text(encoding="utf-8")) if baseline_path.is_file() else {}
    for path in script_files(root):
        found = refusals(path.read_text(encoding="utf-8"))
        for lineno, _, rule, _ in found:
            if rule and rule not in defined:
                out.append(("ERROR", f"{rel(path)}:{lineno}", f"refusal names unknown rule '{rule}'"))
        new = Counter(t for _, t, rule, builder in found if not rule and not builder)
        new.subtract(Counter(baseline.get(rel(path), [])))
        for lineno, template, rule, builder in found:
            if not rule and not builder and new[template] > 0:
                new[template] -= 1
                out.append(
                    (
                        "ERROR",
                        f"{rel(path)}:{lineno}",
                        "new refusal without a rule id: start its message with [<skill>.<rule>] (a rule the spec "
                        "guide covers) or mark it '# builder-only'",
                    )
                )
        for template, count in sorted(new.items()):
            for _ in range(-count):
                out.append(
                    ("ERROR", BASELINE.as_posix(), f"stale entry for {rel(path)}: remove {json.dumps(template)}")
                )
    for name in sorted(set(baseline) - {rel(p) for p in script_files(root)}):
        out.append(("ERROR", BASELINE.as_posix(), f"stale entries for {name}, which no longer exists: remove them"))
    return out


def added_lines(root, base):
    """{path: [(line number, text)]} of the lines a pull request adds, compared with origin/<base>."""
    diff = subprocess.run(
        ["git", "diff", "--unified=0", "--no-color", f"origin/{base}", "HEAD", "--", "skills/"],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if diff.returncode != 0:
        return None
    added, path, lineno = {}, None, 0
    for line in diff.stdout.splitlines():
        if line.startswith("+++ "):
            path = line[6:] if line.startswith("+++ b/") else None
        elif line.startswith("@@"):
            lineno = int(re.search(r"\+(\d+)", line)[1])
        elif line.startswith("+") and path:
            added.setdefault(path, []).append((lineno, line[1:]))
            lineno += 1
    return added


def prose_warnings(added):
    """(where, message) for every added line that reads like a rule of a skill that builds specs, without a marker,
    in a change that touches none of that skill's spec guides."""
    changed_guides = {Path(p).name for p in added if p.startswith(GUIDES_DIR.as_posix() + "/")}
    out = []
    for path, lines in sorted(added.items()):
        parts = Path(path).parts
        if len(parts) < 3 or parts[0] != "skills" or parts[1] == "spec-creation" or not path.endswith(".md"):
            continue
        if parts[2] != "SKILL.md" and parts[2] != "references":
            continue
        guides = guides_of(parts[1])
        if not guides or changed_guides & set(guides):
            continue
        for lineno, text in lines:
            if PROSE_RULE_RE.search(text) and not RULE_RE.search(text) and BUILDER_ONLY_DOC not in text:
                out.append(
                    (
                        f"{path}:{lineno}",
                        f"reads like a new rule, and {' / '.join(guides)} did not change: if a spec could break it, "
                        "mark it <!-- skill-rule ... --> and cover it in the guide; otherwise mark it <!-- builder-only -->",
                    )
                )
    return out
