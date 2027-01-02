"""The instance's default language, available languages and time zone, read from what a guest sees (#662).

Liferay has no headless API for these instance settings, and JSON-WS does not report them either (the company's
fields come back as null; the Guest site's entry in the Site API keeps an old default language). A guest's view of
the Guest site shows them: the Guest site inherits the instance's languages, so its page gives the default language
(Liferay.ThemeDisplay.getDefaultLanguageId), the guest's time zone, which is the instance's (getTimeZone), and one
hreflang link per available language. Verified on 2026.Q1.16 LTS and 2026.Q4.3.
"""

import locale
import re
import urllib.error
import urllib.request

from lda import tls
from lda.languages import language_id

GUEST_SITE = "/web/guest"
DEFAULT = re.compile(r"getDefaultLanguageId\s*:\s*\(\)\s*=>\s*['\"]([A-Za-z_]+)['\"]")
TIME_ZONE = re.compile(r"getTimeZone\s*:\s*\(\)\s*=>\s*['\"]([^'\"]+)['\"]")
HREFLANG = re.compile(r"hreflang=\"([A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*)\"")


def parse(page):
    """(default language ID, [available language IDs], time zone) from a guest page of the Guest site; a value the
    page does not show is None (an empty list for the languages)."""
    default = DEFAULT.search(page)
    time_zone = TIME_ZONE.search(page)
    available = []
    for tag in HREFLANG.findall(page):
        lang = language_id(tag)
        if lang not in available:
            available.append(lang)
    default = default.group(1) if default else None
    if default and default not in available:
        available.insert(0, default)
    return default, available, time_zone.group(1) if time_zone else None


def read(liferay):
    """(default language ID, [available language IDs], time zone) of the instance, or None when the Guest site's page
    does not answer a guest or shows no default language."""

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None

    opener = urllib.request.build_opener(NoRedirect, urllib.request.HTTPSHandler(context=tls.context_for(liferay.host)))
    try:
        with opener.open(liferay.host + GUEST_SITE, timeout=60) as response:
            page = response.read().decode("utf-8", "replace")
    except (urllib.error.URLError, OSError):
        return None
    default, available, time_zone = parse(page)
    return (default, available, time_zone) if default else None


def known(code):
    """True when a language code names a language and country Liferay can use: Liferay accepts any value as the
    instance default, and an invented one (xx_XX) breaks every page (MissingResourceException, verified on
    2026.Q1.16). Python's locale aliases list the real language and country pairs."""
    key = language_id(code).lower()
    return key in locale.locale_alias or f"{key}.utf8" in locale.locale_alias
