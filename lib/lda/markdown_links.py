"""Links and heading anchors of Markdown files, by GitHub's rules (used by the audit's "Markdown links" check)."""

import re
import unicodedata
from urllib.parse import unquote

_FENCE_RE = re.compile(r"^\s*(```|~~~)")
_ATX_RE = re.compile(r"^ {0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
_SETEXT_RE = re.compile(r"^ {0,3}(=+|-+)\s*$")
_HTML_ANCHOR_RE = re.compile(r"<a\s[^>]*\b(?:id|name)\s*=\s*[\"']([^\"']+)[\"']", re.I)
_INLINE_CODE_RE = re.compile(r"(`+)(.+?)\1")
_LINK_RE = re.compile(r"!?\[((?:[^\[\]]|\[[^\]]*\])*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
_REFERENCE_DEF_RE = re.compile(r"^ {0,3}\[[^\]]+\]:\s*<?([^\s>]+)>?")
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_EMPHASIS_RE = re.compile(r"(\*{1,3}|_{1,3}|~~)(?=\S)(.+?)(?<=\S)\1")


def _outside_fences(text):
    """(line number, line) for every line outside fenced code blocks."""
    in_fence = None
    for lineno, line in enumerate(text.splitlines(), 1):
        match = _FENCE_RE.match(line)
        if match:
            if in_fence is None:
                in_fence = match[1]
                continue
            if match[1] == in_fence:
                in_fence = None
                continue
        if in_fence is None:
            yield lineno, line


def slug(heading):
    """The anchor GitHub gives a heading: inline Markdown and HTML removed, lowercase, everything but letters,
    marks, numbers, '-', '_' and spaces removed, every space turned into '-'."""
    text = _INLINE_CODE_RE.sub(lambda m: m[2], heading)
    text = _LINK_RE.sub(lambda m: m[1], text)
    text = _HTML_TAG_RE.sub("", text)
    text = _EMPHASIS_RE.sub(lambda m: m[2], text)
    # GitHub keeps letters, marks (such as an emoji's variation selector), numbers, '_', '-' and spaces.
    kept = (c for c in text.strip().lower() if c in "-_ " or unicodedata.category(c)[0] in "LMN")
    return "".join(kept).replace(" ", "-")


def anchors(text):
    """Every anchor a Markdown text defines: its headings' slugs (with -1, -2 for repeats) and <a id/name>."""
    found = set()
    seen = {}
    previous = ""
    for _, line in _outside_fences(text):
        heading = None
        atx = _ATX_RE.match(line)
        if atx:
            heading = atx[2]
        elif _SETEXT_RE.match(line) and previous.strip() and not previous.lstrip().startswith(("|", "-", "*", ">")):
            heading = previous.strip()
        if heading is not None:
            base = slug(heading)
            count = seen.get(base, 0)
            seen[base] = count + 1
            found.add(base if count == 0 else f"{base}-{count}")
        found.update(a.lower() for a in _HTML_ANCHOR_RE.findall(line))
        previous = line
    return found


def links(text):
    """(line number, target) of every link outside code: inline links, images and reference definitions."""
    for lineno, line in _outside_fences(text):
        line = _INLINE_CODE_RE.sub("", line)
        for _, target in _LINK_RE.findall(line):
            yield lineno, target
        definition = _REFERENCE_DEF_RE.match(line)
        if definition:
            yield lineno, definition[1]


def is_external(target):
    return bool(re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I))


def split_target(target):
    """(path, anchor) of a link target; the anchor is decoded and lowercase, '' when there is none."""
    path, _, anchor = target.partition("#")
    return unquote(path), unquote(anchor).lower()
