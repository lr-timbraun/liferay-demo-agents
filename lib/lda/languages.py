"""Language keys: the only place LDA converts between Liferay's spellings of a language.

Liferay spells one language three ways, and mixes them even within one response (2026.Q4.3):

- Language ID, `zh_CN`, `en_US`: Liferay's own key. The object admin API, sites and Spaces, users, data sets,
  navigation menus, CMS and object entries and commerce all take it. Page element settings in the layout structure
  (a Collection Display's empty message) take only this form: other keys are stored but never shown (#496).
- Language code, `zh-CN`, `en-US`: the language ID with hyphens. LDA's spec files use it, and the site API returns a
  site's `locales` in it.
- BCP 47 tag, `zh-Hans-CN`, `en-US`: the keys of the `_i18n` maps headless APIs return (a site's `name_i18n`).
  Chinese carries a script subtag, so the tag is not always the code. Checked live for all of Liferay's default
  languages: every other tag is the code, variants included (sr-RS-latin, ca-ES-VALENCIA).

| Surface (2026.Q4.3) | Takes | Returns |
| --- | --- | --- |
| Object admin API (labels, picklists, validation rules, actions) | language IDs or codes; drops `zh-Hans-CN` | IDs |
| Site API (headless-admin-site) | `defaultLanguageId` and `locales` as IDs | `defaultLanguageId` as ID, `locales` as codes, `_i18n` as tags |
| Layout structure element settings (`message_i18n`) | IDs only (#496) | IDs |
| Other headless `_i18n` maps (CMS and object entries, commerce) | IDs | tags |
| `Liferay.Language.available` (preflight) | - | IDs |

So LDA sends language IDs (`language_id`, `by_language_id`), compares stored maps with files by language ID
(`covers`), and shows or keys a language as a code (`language_code`). Never swap - and _ yourself: the audit fails on
it outside this module.
"""

import re

SCRIPT = re.compile(r"^[A-Za-z]{4}$")


def _parts(key):
    """The parts of a language ID, code or BCP 47 tag, without a script subtag: zh-Hans-CN -> [zh, CN]."""
    parts = re.split(r"[-_]", str(key))
    if len(parts) > 2 and SCRIPT.match(parts[1]):
        del parts[1]
    return parts


def language_id(key):
    """Liferay's language ID for a language ID, code or BCP 47 tag: zh-Hans-CN -> zh_CN, en-US -> en_US."""
    return "_".join(_parts(key))


def language_code(key):
    """The language code (the ID with hyphens) for a language ID, code or BCP 47 tag: zh_CN -> zh-CN,
    zh-Hans-CN -> zh-CN, en_US -> en-US."""
    return "-".join(_parts(key))


def by_language_id(translations):
    """A translation map keyed by language IDs, whatever keys it came with."""
    return {language_id(k): v for k, v in (translations or {}).items()}


def covers(stored, wanted):
    """Whether a stored translation map holds every translation the file gives (Liferay may hold others)."""
    stored = by_language_id(stored)
    return all(stored.get(k) == v for k, v in by_language_id(wanted).items())
