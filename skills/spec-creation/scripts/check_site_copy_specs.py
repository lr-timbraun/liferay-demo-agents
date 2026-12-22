#!/usr/bin/env python3
"""
Checks the specifications the site-copy-agent drafted for one scenario, offline (Liferay is not contacted).

  python <skill_dir>/scripts/check_site_copy_specs.py liferay/specs/site-copy/<scenario-name>/

Run it from the workspace root. It reads every Markdown file below the scenario folder and lists every problem at
once, each with its file and line, and exits with 1 when it finds one. It prints OK otherwise.

Per spec:
  - the front matter and the '# Specification:' title are there, and the spec type fits the folder it is in
    (fragments/, content/, pages/, site-design-spec.md);
  - every '##' section of the spec type's template (templates/<type>-spec.template.md) is there, in the template's
    order and filled; sections the template leaves empty (Additional Instructions) may stay empty;
  - nothing of the template is left: no '[...]' placeholder of the template, no YYYY-MM-DD, TODO or TBD, no example
    table row copied unchanged;
  - it is self-contained: no links to or names of other Markdown documents, no DEMO_PLAN.md or
    IMPLEMENTATION_PLAN.md, no storyboard steps, no ids of other specs, no "see the ... spec".
  - a content spec's Structure ERC and every Item ERC are uppercase letters, digits and '_', as deploy_content.py
    requires.
  Fenced code blocks (the literal source markup) are not read for these checks.

Across the specs of the scenario:
  - the site design spec (site-design-spec.md) and exactly one master page spec exist;
  - every custom fragment key in a page's Page Structure table (written in backticks) has a fragment spec;
  - every content structure ERC a page names (Page Structure, Dynamic Content, Displays) has a content spec;
  - every page's Style Book key is the one of the site design spec, and every content page's master page is the
    scenario's master page spec;
  - fragment keys, structure ERCs, page ERCs and spec ids are unique.
When the scenario's site copy spec (type site-copy) is in the folder, or next to it with this folder as its Output,
its Copy Scope pages and its Naming (master page ERC, Style Book key, fragment set) are checked against the specs.
"""

import argparse
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import page_catalog  # noqa: E402

for stream in (sys.stdout, sys.stderr):
    stream.reconfigure(encoding="utf-8", errors="replace")

TEMPLATES = Path(__file__).resolve().parents[1] / "templates"

# Where each spec type the site-copy-agent drafts lives in the scenario folder
FOLDERS = {"fragment": "fragments", "content-structure": "content", "page-assembly": "pages"}
SITE_DESIGN_FILE = "site-design-spec.md"
DRAFTED_TYPES = {*FOLDERS, "site-design"}
INPUT_TYPE = "site-copy"
PAGE_TYPES = ("Master Page", "Content Page", "Display Page Template")

# Field labels and table columns this script reads; tests/unit/test_site_copy_spec_check.py checks that the
# templates still have them.
FIELDS = {
    "fragment": ["Fragment Set", "Fragment Key"],
    "content-structure": ["Structure ERC"],
    "site-design": ["Style Book"],
    "page-assembly": ["Page Type", "Page ERC", "Master Page ERC", "Style Book Key", "Displays"],
    "site-copy": ["Output", "Master Page ERC", "Style Book Key", "Fragment Set"],
}
COLUMNS = {
    "content-structure": {"Content Items": "Item ERC"},
    "page-assembly": {"Page Structure": "Building Blocks", "Dynamic Content": "Content Structure"},
    "site-copy": {"Copy Scope": "Target Page ERC"},
}

FENCE = re.compile(r"^\s*(```+|~~~+)")
H1 = re.compile(r"^#\s+\S")
H2 = re.compile(r"^##(?!#)\s+(.*?)\s*#*\s*$")
FIELD = re.compile(r"^\s*[*-]\s+\*\*(.+?)(?:\s*\([^)]*\))?:\*\*\s*(.*)$")
TEMPLATE_PLACEHOLDER = re.compile(r"\[[^\[\]\n]+\](?!\()")
GENERIC_PLACEHOLDERS = re.compile(r"YYYY-MM-DD|\bTODO\b|\bTBD\b|\bFIXME\b|to be decided", re.I)
BACKTICKED = re.compile(r"`([^`\n]+)`")
ERC = re.compile(r"^[A-Z][A-Z0-9_]*$")
FRAGMENT_KEY = re.compile(r"^[a-z0-9][a-z0-9-]*$")
EMPTY_VALUES = {"", "-", "none", "n/a"}
SELF_CONTAINED = "a spec is self-contained: write the details out and name items by their identifier"
REFERENCES = [
    re.compile(r"\b(?:DEMO_PLAN|IMPLEMENTATION_PLAN)\b(?:\.md)?"),
    re.compile(r"\bstoryboard\b", re.I),
    re.compile(r"\b(?:see|as in) step \d+", re.I),
    re.compile(r"[\w./-]*\w\.md\b", re.I),
    re.compile(
        r"\b(?:see|refer to|(?:as )?(?:described|defined|specified|shown|listed) in)\b(?:\s+the)?(?:\s+[\w-]+){0,3}"
        r"\s+(?:spec|specs|specification|specifications|document|plan)\b",
        re.I,
    ),
]
SPEC_ID = re.compile(r"\bSPEC-[A-Z0-9]+(?:-[A-Z0-9]+)*\b")


def normalize(heading):
    """'2. Page Structure' and '2 page structure' are the same section."""
    return re.sub(r"\s+", " ", re.sub(r"^\d+\.?\s*", "", heading)).strip().lower()


def squash(line):
    return re.sub(r"\s+", " ", line).strip()


def split_row(text):
    return [cell.strip() for cell in text.strip().strip("|").split("|")]


def first_token(value):
    """The key or ERC a field value starts with: '`acme-set` (Acme; ...)' -> 'acme-set'."""
    if value is None:
        return None
    match = re.match(r"\s*`?([^\s`(,;]+)", value)
    return match[1] if match else ""


class Doc:
    """A Markdown spec: front matter, title, '##' sections and the lines outside fenced code."""

    def __init__(self, path, text):
        self.path = path
        self.lines = text.splitlines()
        self.front = {}  # key -> (value, line)
        self.title_line = None
        self.sections = []  # dicts: title, key, line, body [(line, text)], code (has fenced code)
        start = 0
        if self.lines and self.lines[0].strip() == "---":
            for index in range(1, len(self.lines)):
                if self.lines[index].strip() == "---":
                    start = index + 1
                    break
                key, sep, value = self.lines[index].partition(":")
                if sep:
                    self.front[key.strip()] = (value.strip(), index + 1)
            else:
                self.front = {}  # no closing '---': not front matter
        self.content_start = start + 1
        self.outside = []  # (line, text) outside fenced code, after the front matter
        fence = None
        section = None
        for index in range(start, len(self.lines)):
            lineno, line = index + 1, self.lines[index]
            match = FENCE.match(line)
            if match and (fence is None or (match[1][0] == fence[0] and len(match[1]) >= len(fence))):
                fence = match[1] if fence is None else None
                if section is not None:
                    section["code"] = True
                continue
            if fence is not None:
                continue
            self.outside.append((lineno, line))
            heading = H2.match(line)
            if heading:
                section = {"title": heading[1], "key": normalize(heading[1]), "line": lineno, "body": [], "code": False}
                self.sections.append(section)
            elif H1.match(line):
                self.title_line = self.title_line or lineno
            elif section is not None:
                section["body"].append((lineno, line))

    @property
    def type(self):
        return self.front.get("type", ("", None))[0]

    def section(self, key):
        return next((s for s in self.sections if s["key"] == normalize(key)), None)

    @staticmethod
    def filled(section):
        return section["code"] or any(text.strip() and text.strip() != "---" for _, text in section["body"])

    def field(self, label):
        """(value, line) of the first '*   **Label:** value' line, or (None, None)."""
        for lineno, text in self.outside:
            match = FIELD.match(text)
            if match and match[1].strip().lower() == label.lower():
                return match[2].strip(), lineno
        return None, None

    def table(self, section_key, column):
        """Rows [(line, cell)] of the column starting with `column` in the first table of a section."""
        section = self.section(section_key)
        if section is None:
            return []
        rows = [(lineno, text) for lineno, text in section["body"] if text.strip().startswith("|")]
        if len(rows) < 2:
            return []
        header = split_row(rows[0][1])
        index = next((i for i, cell in enumerate(header) if cell.lower().startswith(column.lower())), None)
        if index is None:
            return []
        return [(lineno, cells[index]) for lineno, text in rows[2:] if len(cells := split_row(text)) > index]


class Template:
    """What a spec type's template requires: its front matter keys, its sections in order and which of them may stay
    empty, its placeholders and its example table rows."""

    def __init__(self, path):
        doc = Doc(path, path.read_text(encoding="utf-8"))
        self.name = path.name
        self.type = doc.type
        self.front_keys = list(doc.front)
        self.sections = [(s["key"], s["title"], Doc.filled(s)) for s in doc.sections]
        self.placeholders = set()
        self.examples = set()
        table_line = 0
        for _, text in doc.outside:
            self.placeholders.update(TEMPLATE_PLACEHOLDER.findall(text))
            if text.strip().startswith("|"):
                table_line += 1
                if table_line > 2:
                    self.examples.add(squash(text))
            else:
                table_line = 0


def load_templates():
    """{spec type: Template} from the skill's templates folder, keyed by each template's front matter type."""
    templates = (Template(path) for path in sorted(TEMPLATES.glob("*.template.md")))
    return {template.type: template for template in templates if template.type}


def builtin_keys():
    """Keys of Liferay's built-in fragments and widgets, which pages may name without a fragment spec."""
    try:
        return set(page_catalog.load_fragments()) | set(page_catalog.load_widgets())
    except (OSError, ValueError):
        return set()


def read(path, problems=None):
    try:
        return Doc(path, path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError) as error:
        if problems is not None:
            problems.append((path, 0, f"cannot read: {error}"))
        return None


def display(path):
    try:
        return Path(os.path.relpath(path)).as_posix()
    except ValueError:
        return Path(path).as_posix()


class Checker:
    def __init__(self, folder):
        self.folder = folder
        self.problems = []  # (path, line or 0, message)
        self.templates = load_templates()
        self.builtins = builtin_keys()

    def add(self, path, line, message):
        self.problems.append((path, line or 0, message))

    # Per spec

    def check_spec(self, doc):
        if not doc.front:
            self.add(doc.path, 1, "has no front matter (id, title, type, status, last_updated between '---' lines)")
            return
        for key, (value, line) in doc.front.items():
            if not value:
                self.add(doc.path, line, f"front matter '{key}' is empty")
        template = self.templates.get(doc.type)
        if template is None:
            self.add(doc.path, doc.front.get("type", ("", 1))[1], f"unknown spec type '{doc.type}'")
            return
        for key in template.front_keys:
            if key not in doc.front:
                self.add(doc.path, 1, f"front matter has no '{key}'")
        if doc.title_line is None:
            self.add(doc.path, doc.content_start, "has no '# Specification: <name>' title")
        self.check_sections(doc, template)
        self.check_leftovers(doc, template)
        self.check_references(doc)

    def check_sections(self, doc, template):
        required = [key for key, _, _ in template.sections]
        found = {}
        for section in doc.sections:
            if section["key"] in found and section["key"] in required:
                self.add(doc.path, section["line"], f"section '## {section['title']}' appears twice")
            found.setdefault(section["key"], section)
        last = None
        for index, (key, title, filled_in_template) in enumerate(template.sections):
            section = found.get(key)
            if section is None:
                where = next((found[k]["line"] for k in required[index + 1 :] if k in found), len(doc.lines))
                self.add(doc.path, where, f"missing section '## {title}' (from {template.name})")
                continue
            if last is not None and section["line"] < last["line"]:
                self.add(
                    doc.path,
                    section["line"],
                    f"section '## {section['title']}' must come after '## {last['title']}' (order of {template.name})",
                )
            else:
                last = section
            if filled_in_template and not Doc.filled(section):
                self.add(doc.path, section["line"], f"section '## {section['title']}' is empty")

    def check_leftovers(self, doc, template):
        lines = [(line, f"{key}: {value}") for key, (value, line) in doc.front.items()] + doc.outside
        for lineno, text in lines:
            found = [p for p in TEMPLATE_PLACEHOLDER.findall(text) if p in template.placeholders]
            found += GENERIC_PLACEHOLDERS.findall(text)
            if found:
                self.add(doc.path, lineno, f"template placeholder {', '.join(sorted(set(found)))} not replaced")
            elif text.strip().startswith("|") and squash(text) in template.examples:
                self.add(doc.path, lineno, f"example row of {template.name} copied unchanged")

    def check_references(self, doc):
        own_id = doc.front.get("id", ("", None))[0]
        for lineno, text in doc.outside:
            found = []
            for pattern in REFERENCES:
                found += [m[0] for m in pattern.finditer(text) if not any(m[0] in f for f in found)]
            found += sorted(set(SPEC_ID.findall(text)) - {own_id})
            if found:
                names = ", ".join(f"'{f}'" for f in found)
                self.add(doc.path, lineno, f"refers to other documents or specs ({names}); {SELF_CONTAINED}")

    def check_placement(self, doc):
        relative = doc.path.relative_to(self.folder)
        line = doc.front.get("type", ("", 1))[1]
        if doc.type == "site-design":
            if relative.as_posix() != SITE_DESIGN_FILE:
                self.add(doc.path, line, f"the site design spec belongs in {SITE_DESIGN_FILE} of the scenario folder")
        elif doc.type in FOLDERS:
            if len(relative.parts) < 2 or relative.parts[0] != FOLDERS[doc.type]:
                self.add(doc.path, line, f"a {doc.type} spec belongs in {FOLDERS[doc.type]}/ of the scenario folder")
        elif doc.type in self.templates:
            types = ", ".join(sorted(DRAFTED_TYPES))
            self.add(doc.path, line, f"type '{doc.type}' is not a type the site-copy-agent drafts ({types})")

    # Across specs

    def required_field(self, doc, label):
        value, line = doc.field(label)
        if value is None:
            self.add(doc.path, doc.title_line or 1, f"has no '**{label}:**' line")
        return value, line

    def check_erc(self, doc, line, value, what):
        """deploy_content.py --check refuses any other ERC of a structure or an item."""
        if value and not TEMPLATE_PLACEHOLDER.search(value) and not ERC.match(value):
            self.add(doc.path, line, f"{what} '{value}' must be uppercase letters, digits and '_', e.g. ACME_NEWS")

    def unique(self, index, value, doc, line, what):
        if value in index:
            self.add(doc.path, line, f"{what} '{value}' is also defined in {display(index[value][0].path)}")
        else:
            index[value] = (doc, line)

    def check_scenario(self, docs, input_doc):
        ids, fragments, structures, pages = {}, {}, {}, {}
        sets = []
        design_doc, style_book = None, None
        for doc in docs:
            spec_id, line = doc.front.get("id", ("", 1))
            if spec_id:
                self.unique(ids, spec_id, doc, line, "spec id")
            if doc.type == "fragment":
                key, line = self.required_field(doc, "Fragment Key")
                if key:
                    self.unique(fragments, first_token(key), doc, line, "fragment key")
                value, line = self.required_field(doc, "Fragment Set")
                if value:
                    sets.append((first_token(value), doc, line))
            elif doc.type == "content-structure":
                erc, line = self.required_field(doc, "Structure ERC")
                if erc:
                    self.unique(structures, first_token(erc), doc, line, "structure ERC")
                    self.check_erc(doc, line, first_token(erc), "Structure ERC")
                for line, cell in doc.table("Content Items", COLUMNS["content-structure"]["Content Items"]):
                    self.check_erc(doc, line, first_token(cell), "Item ERC")
            elif doc.type == "site-design":
                design_doc = doc
                style_book = first_token(self.required_field(doc, "Style Book")[0])
            elif doc.type == "page-assembly":
                erc, line = self.required_field(doc, "Page ERC")
                if erc:
                    self.unique(pages, first_token(erc), doc, line, "page ERC")

        if design_doc is None:
            self.add(self.folder / SITE_DESIGN_FILE, None, "missing: the scenario needs its site design spec")

        masters = {}
        for erc, (doc, _) in pages.items():
            page_type, line = self.required_field(doc, "Page Type")
            if page_type is None:
                continue
            page_type = page_type.replace("`", "").strip()
            if page_type not in PAGE_TYPES:
                self.add(doc.path, line, f"Page Type '{page_type}' is not one of {', '.join(PAGE_TYPES)}")
            if page_type == "Master Page":
                masters[erc] = doc
        if not masters:
            self.add(self.folder / FOLDERS["page-assembly"], None, "missing: the scenario needs one master page spec")
        elif len(masters) > 1:
            for doc in masters.values():
                self.add(doc.path, doc.field("Page Type")[1], "the scenario has more than one master page spec")

        for erc, (doc, _) in pages.items():
            self.check_page(doc, erc in masters, masters, fragments, structures, style_book)

        if input_doc is not None:
            self.check_naming(input_doc, pages, masters, sets, style_book, design_doc)

    def check_page(self, doc, is_master, masters, fragments, structures, style_book):
        def check_structure(erc, line, where):
            if erc not in structures:
                self.add(doc.path, line, f"{where} names content structure '{erc}', which has no content spec")

        for line, cell in doc.table("Page Structure", COLUMNS["page-assembly"]["Page Structure"]):
            if TEMPLATE_PLACEHOLDER.search(cell) or cell.lower() in EMPTY_VALUES:
                continue
            tokens = [token.strip() for token in BACKTICKED.findall(cell)]
            if not tokens and "drop zone" not in cell.lower():
                self.add(doc.path, line, "Page Structure names no fragment key in backticks (write fragments as `key`)")
            for token in tokens:
                if ERC.match(token):
                    check_structure(token, line, "Page Structure")
                elif token not in self.builtins and FRAGMENT_KEY.match(token) and token not in fragments:
                    self.add(doc.path, line, f"Page Structure uses fragment '{token}', which has no fragment spec")

        for line, cell in doc.table("Dynamic Content", COLUMNS["page-assembly"]["Dynamic Content"]):
            erc = cell.replace("`", "").strip()
            if not TEMPLATE_PLACEHOLDER.search(erc) and erc.lower() not in EMPTY_VALUES:
                check_structure(erc, line, "Dynamic Content")

        displays, line = doc.field("Displays")
        erc = first_token(displays)
        if erc and erc.lower() not in EMPTY_VALUES and not TEMPLATE_PLACEHOLDER.search(displays):
            check_structure(erc, line, "Displays")

        key, line = self.required_field(doc, "Style Book Key")
        key = first_token(key)
        if key and style_book and key != style_book:
            self.add(doc.path, line, f"Style Book Key '{key}' is not the site design spec's Style Book '{style_book}'")

        if not is_master:
            master, line = self.required_field(doc, "Master Page ERC")
            master = first_token(master)
            if master and masters and master not in masters:
                self.add(doc.path, line, f"Master Page ERC '{master}' has no master page spec")

    def check_naming(self, input_doc, pages, masters, sets, style_book, design_doc):
        source = f"(Naming of {display(input_doc.path)})"
        scope = set()
        for line, cell in input_doc.table("Copy Scope", COLUMNS["site-copy"]["Copy Scope"]):
            erc = cell.replace("`", "").strip()
            if not erc or TEMPLATE_PLACEHOLDER.search(erc):
                continue
            scope.add(erc)
            if erc not in pages:
                self.add(input_doc.path, line, f"Copy Scope page '{erc}' has no page spec in pages/")
        if scope:
            for erc, (doc, line) in pages.items():
                if erc not in scope and erc not in masters:
                    self.add(doc.path, line, f"page '{erc}' is not in the Copy Scope of {display(input_doc.path)}")

        master = first_token(input_doc.field("Master Page ERC")[0])
        if master and len(masters) == 1 and master not in masters:
            doc = next(iter(masters.values()))
            self.add(doc.path, doc.field("Page ERC")[1], f"the master page ERC is not '{master}' {source}")
        key = first_token(input_doc.field("Style Book Key")[0])
        if key and style_book and key != style_book:
            line = design_doc.field("Style Book")[1]
            self.add(design_doc.path, line, f"Style Book '{style_book}' is not '{key}' {source}")
        fragment_set = first_token(input_doc.field("Fragment Set")[0])
        if fragment_set and not TEMPLATE_PLACEHOLDER.search(fragment_set):
            for value, doc, line in sets:
                if value != fragment_set:
                    self.add(doc.path, line, f"Fragment Set '{value}' is not '{fragment_set}' {source}")

    def find_input(self, docs):
        """The scenario's site copy spec: in the folder, or next to it with the folder as its Output."""
        inside = [doc for doc in docs if doc.type == INPUT_TYPE]
        if inside:
            return inside[0]
        for path in sorted(self.folder.parent.glob("*.md")):
            doc = read(path)
            if doc is None or doc.type != INPUT_TYPE:
                continue
            output = (doc.field("Output")[0] or "").replace("\\", "/").strip(" `")
            if output.rstrip("/").endswith("/" + self.folder.name):
                return doc
        return None

    def run(self):
        docs = [doc for path in sorted(self.folder.rglob("*.md")) if (doc := read(path, self.problems))]
        input_doc = self.find_input(docs)
        drafted = [doc for doc in docs if doc.type != INPUT_TYPE]
        for doc in drafted:
            self.check_spec(doc)
            self.check_placement(doc)
        self.check_scenario(drafted, input_doc)
        return drafted, input_doc


def check(folder):
    """(problems as 'file:line: message' sorted by file and line, the drafted specs, the site copy spec or None)."""
    checker = Checker(Path(folder))
    drafted, input_doc = checker.run()
    problems = []
    for path, line, message in sorted(set(checker.problems), key=lambda p: (display(p[0]), p[1], p[2])):
        problems.append(f"{display(path)}:{line}: {message}" if line else f"{display(path)}: {message}")
    return problems, drafted, input_doc


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", help="the scenario folder, liferay/specs/site-copy/<scenario-name>/")
    args = parser.parse_args()
    folder = Path(args.folder)
    if not folder.is_dir():
        sys.exit(f"Error: {args.folder} is not a folder")
    problems, drafted, input_doc = check(folder)
    if problems:
        print(f"Error: {display(folder)} has {len(problems)} problem(s):")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    counts = {}
    for doc in drafted:
        counts[doc.type] = counts.get(doc.type, 0) + 1
    summary = ", ".join(f"{counts[t]} {t}" for t in ("fragment", "content-structure", "page-assembly") if t in counts)
    against = f"; checked against {display(input_doc.path)}" if input_doc is not None else ""
    print(
        f"OK: {display(folder)}: {len(drafted)} spec(s) are complete and self-contained ({summary}, site design)"
        f"{against}."
    )


if __name__ == "__main__":
    main()
