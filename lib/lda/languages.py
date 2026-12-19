"""Language keys of translation maps.

Files name languages by Liferay language IDs (en_US) or with a hyphen (en-US). Headless APIs return `_i18n` maps keyed
by BCP 47 tags, which are not always the language ID with a hyphen: Chinese carries a script subtag (zh_CN is
zh-Hans-CN, zh_TW is zh-Hant-TW). Checked live on 2026.Q4.3 for all of Liferay's default languages: every other tag is
the language ID with hyphens, variants included (sr-RS-latin, ca-ES-VALENCIA). Compare stored maps with files only
through these functions, never by swapping - and _.
"""

import re

SCRIPT = re.compile(r"^[A-Za-z]{4}$")


def language_id(key):
    """Liferay's language ID for a language ID or BCP 47 tag: zh-Hans-CN -> zh_CN, en-US -> en_US, en_US -> en_US."""
    parts = re.split(r"[-_]", str(key))
    if len(parts) > 2 and SCRIPT.match(parts[1]):
        del parts[1]
    return "_".join(parts)


def by_language_id(translations):
    """A translation map keyed by language IDs, whatever keys it came with."""
    return {language_id(k): v for k, v in (translations or {}).items()}


def covers(stored, wanted):
    """Whether a stored translation map holds every translation the file gives (Liferay may hold others)."""
    stored = by_language_id(stored)
    return all(stored.get(k) == v for k, v in by_language_id(wanted).items())
