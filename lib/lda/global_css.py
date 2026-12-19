"""
Checks and scaffolding for global CSS client extension projects (global-css-creation skill, #139, #122).

The rules are documented in skills/global-css-creation/references/GLOBAL_CSS_GUIDE.md.
"""

import re

from lda import global_assets as ga

KNOWN_KEYS = ga.COMMON_KEYS
TEMPLATE = "global-css-template"
TEMPLATE_TITLE = "Global CSS Template"
CLASS_PREFIX = "gct"  # class prefix in the template (Global CSS Template)
WRAPPER = ":where(#wrapper)"
# Selectors that restyle Liferay's own UI or every element of a kind, fragments included
FORBIDDEN_SELECTOR = re.compile(
    r"(^|[\s>+~(,])(html|body|:root)(?![\w-])|\.lfr-|\.control-menu|\.portlet-topper|#wrapper(?!\))"
)
BARE_ELEMENT = re.compile(
    r"^(a|h[1-6]|p|button|input|select|textarea|img|ul|ol|li|table|section|div|span|nav|header|footer)"
    r"([:\[]|$)"
)
BARE_CLAY = re.compile(r"^\.(btn|form-control|card|nav-link|navbar|dropdown-menu)(?![\w-])")
HARD_CODED_COLOR = re.compile(r"(?<![\w-])(#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\()")


def split_selectors(prelude):
    """The selectors of a selector list: split at commas outside parentheses, brackets and quotes, so
    ':is(h1, h2)' and '[data-x="a,b"]' stay whole (#459)."""
    parts, depth, quote, start = [], 0, None, 0
    for index, char in enumerate(prelude):
        if quote:
            if char == quote:
                quote = None
        elif char in "'\"":
            quote = char
        elif char in "([":
            depth += 1
        elif char in ")]":
            depth = max(depth - 1, 0)
        elif char == "," and depth == 0:
            parts.append(prelude[start:index].strip())
            start = index + 1
    parts.append(prelude[start:].strip())
    return [p for p in parts if p]


def _leading_alternatives(rest):
    """The selectors a rule targets first: the items of a leading ':is(...)' or ':where(...)', else the rest
    itself. ':where(#wrapper) :is(h1, h2)' targets every h1 and h2."""
    match = re.match(r":(is|where)\(", rest)
    if not match:
        return [rest]
    depth = 0
    for index in range(match.end() - 1, len(rest)):
        if rest[index] == "(":
            depth += 1
        elif rest[index] == ")":
            depth -= 1
            if depth == 0:
                return split_selectors(rest[match.end() : index])
    return [rest]


def _strip_comments(css):
    return re.sub(r"/\*.*?\*/", lambda m: re.sub(r"[^\n]", " ", m.group(0)), css, flags=re.S)


def _blocks(css):
    """Yields (prelude, depth, at-rule chain) for every block of a comment-free stylesheet. Raises ValueError for
    unbalanced braces."""
    stack, start = [], 0
    for index, char in enumerate(css):
        if char == "{":
            prelude = css[start:index].strip().split(";")[-1].strip()
            yield prelude, [p for p in stack if p.startswith("@")]
            stack.append(prelude)
            start = index + 1
        elif char == "}":
            if not stack:
                line = css.count("\n", 0, index) + 1
                raise ValueError(f"line {line}: '}}' without a matching '{{'")
            stack.pop()
            start = index + 1
    if stack:
        raise ValueError(f"'{stack[-1][:40]}' is never closed (missing '}}')")


def css_problems(css, name="global.css"):
    """(problems, warnings) for one stylesheet."""
    problems, warnings = [], []
    css = _strip_comments(css)
    try:
        blocks = list(_blocks(css))
    except ValueError as error:
        return [f"{name}: {error}"], []
    if "!important" in css:
        problems.append(f"{name}: '!important' overrides fragment and Style Book styles; remove it")
    for match in re.finditer(r"@import\s+(url\()?\s*['\"]?(https?:)?//", css):
        problems.append(
            f"{name}: [global-css-creation.no-remote-import] remote @import ({match.group(0)[:40]}...); demos must not load third-party CSS"
        )
    for prelude, at_rules in blocks:
        if not prelude or prelude.startswith("@"):
            continue
        if any(a.startswith("@keyframes") for a in at_rules):
            continue
        in_layer = any(a.startswith("@layer") for a in at_rules)
        for selector in split_selectors(prelude):
            if FORBIDDEN_SELECTOR.search(selector):
                problems.append(
                    f"{name}: [global-css-creation.not-liferay-ui] '{selector}' styles Liferay's page or UI itself (html, body, :root, #wrapper, .lfr-*, "
                    "control menu); style your own classes under :where(#wrapper)"
                )
                continue
            rest = selector
            if selector.startswith(WRAPPER):
                rest = selector[len(WRAPPER) :].strip()
            elif not in_layer:
                problems.append(f"{name}: '{selector}' must start with {WRAPPER} (zero specificity: fragments win)")
                continue
            rest = rest.lstrip(">").strip()
            bare = [a for a in _leading_alternatives(rest) if BARE_ELEMENT.match(a) or BARE_CLAY.match(a)]
            if bare:
                rest = bare[0]
                problems.append(
                    f"{name}: [global-css-creation.own-classes] '{selector}' restyles every {rest.split(':')[0].split('[')[0]} on the page, fragments "
                    "included; target a class of your own"
                )
    for match in HARD_CODED_COLOR.finditer(css):
        line = css.count("\n", 0, match.start()) + 1
        warnings.append(f"{name}: line {line}: hard-coded color '{match.group(0)}'; use a token (var(--primary), ...)")
    animated = re.search(r"(?<![\w-])(animation|transition)\s*:", css) is not None
    if animated and "prefers-reduced-motion" not in css:
        warnings.append(f"{name}: animations without a prefers-reduced-motion: reduce rule")
    return problems, warnings


def project_problems(project):
    """(problems, warnings, entry ERC) of a global CSS project before building."""
    problems, warnings, erc, _, sources = ga.check_project(
        project,
        "globalCSS",
        "css",
        KNOWN_KEYS,
        "scope company also loads the CSS on Control Panel and admin pages; prefer layout and attach it to the "
        "master page",
    )
    for source in sources:
        found, cautions = css_problems(source.read_text(encoding="utf-8"), f"{source.parent.name}/{source.name}")
        problems += found
        warnings += cautions
    return problems, warnings, erc


def class_prefix(name):
    """The short prefix of the project's CSS classes: the initials of its words (acme-global-css -> agc)."""
    return ga.initials(name)


def scaffold(template, target, name, title=None):
    """Copies the template to target with the template's ERC, title and class prefix replaced."""
    return ga.scaffold(
        template,
        target,
        name,
        [(TEMPLATE, name), (TEMPLATE_TITLE, title or ga.title_of(name)), (f"{CLASS_PREFIX}-", f"{ga.initials(name)}-")],
    )
