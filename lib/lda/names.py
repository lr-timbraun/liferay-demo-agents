"""Liferay's naming rules for the names LDA scripts write (#293, #332).

Liferay refuses a name that breaks one of these rules, often with a bare HTTP 500 that names no cause (#294), or
quietly cuts a name that is too long. The scripts check names with these functions in --check, before anything is
deployed. Each rule names the Liferay class or property it comes from; read from the 2026.Q4.3 bytecode and
portal.properties, and checked against the API of that version.

Every function returns None for a good value, or the broken rule as text that names the offending character or limit.
The caller adds the field and the value.
"""

import urllib.parse

# ---- tags --------------------------------------------------------------------------------------------------------

# AssetTagLocalServiceImpl._INVALID_CHARACTERS (validate -> _isValidWord).
TAG_INVALID_CHARACTERS = "&'@\\]}:,=></\n[{%|+#`?\"\r;*~"
# AssetTag.name has no max-length hint in portal-model-hints.xml: ModelHints' default for a String, 75.
TAG_MAX_LENGTH = 75


def _shown(character):
    return {"\n": "a line break", "\r": "a carriage return", " ": "a space"}.get(character, f"'{character}'")


def tag_problem(name):
    """A tag name (AssetTagLocalServiceImpl.validate)."""
    if not isinstance(name, str) or not name.strip():
        return "a tag name cannot be empty"
    bad = sorted({c for c in name if c in TAG_INVALID_CHARACTERS}, key=name.index)
    if bad:
        return (
            f"contains {', '.join(_shown(c) for c in bad)}, which Liferay refuses in tag names "
            f"(write 'and' instead of '&'; refused: {' '.join(c for c in TAG_INVALID_CHARACTERS if c.isprintable())}, "
            "line breaks)"
        )
    if len(name) > TAG_MAX_LENGTH:
        return f"is {len(name)} characters long; Liferay allows at most {TAG_MAX_LENGTH} in a tag name"
    return None


# ---- vocabularies and categories ---------------------------------------------------------------------------------

# AssetVocabulary.name has no max-length hint: ModelHints' default 75. A longer name gives a bare HTTP 500.
VOCABULARY_NAME_MAX_LENGTH = 75
# portal-model-hints.xml, AssetCategory.name. The taxonomy API cuts a longer name to 255 without telling, so two
# names that share their first 255 characters collide (DuplicateCategoryException, HTTP 409).
CATEGORY_NAME_MAX_LENGTH = 255


def vocabulary_name_problem(name):
    """A vocabulary name (AssetVocabularyLocalServiceImpl.validate, column length)."""
    if not isinstance(name, str) or not name.strip():
        return "a vocabulary name cannot be empty"
    if len(name) > VOCABULARY_NAME_MAX_LENGTH:
        return (
            f"is {len(name)} characters long; Liferay allows at most {VOCABULARY_NAME_MAX_LENGTH} in a vocabulary name"
        )
    return None


def category_name_problem(name):
    """A category name (AssetCategoryLocalServiceImpl.validate, AssetCategory.name max-length)."""
    if not isinstance(name, str) or not name.strip():
        return "a category name cannot be empty"
    if len(name) > CATEGORY_NAME_MAX_LENGTH:
        return (
            f"is {len(name)} characters long; Liferay allows at most {CATEGORY_NAME_MAX_LENGTH} in a category name "
            "and cuts the rest"
        )
    return None


# ---- documents and folders ---------------------------------------------------------------------------------------

# DLValidatorImpl.isValidName with the defaults of portal.properties: dl.char.blacklist (contained anywhere),
# dl.char.last.blacklist (at the end), dl.name.blacklist (the name without its extension, ignoring case).
DL_CHAR_BLACKLIST = ("\\", "//", ":", "*", "?", '"', "<", ">", "|", "../", "/..")
DL_CHAR_LAST_BLACKLIST = (" ", ".")
DL_NAME_BLACKLIST = (
    ("con", "prn", "aux", "nul") + tuple(f"com{n}" for n in range(1, 10)) + tuple(f"lpt{n}" for n in range(1, 10))
)
# DLWebDAVUtil.isRepresentableTitle: dl.webdav.substitution.char, which stands in for '/' over WebDAV.
DL_WEBDAV_SUBSTITUTION_CHAR = "^"
# portal-model-hints.xml, DLFileEntry.fileName, .title and DLFolder.name. A longer file name is cut, extension and all.
DL_NAME_MAX_LENGTH = 255


def _dl_name_problem(name, what):
    if not isinstance(name, str) or not name.strip():
        return f"a {what} cannot be empty"
    contained = [s for s in DL_CHAR_BLACKLIST if s in name]
    if contained:
        return f"contains {', '.join(repr(s) for s in contained)}, which Liferay refuses in a {what}"
    if DL_WEBDAV_SUBSTITUTION_CHAR in name:
        return f"contains '{DL_WEBDAV_SUBSTITUTION_CHAR}', which Liferay refuses in a {what} (it stands in for '/' over WebDAV)"
    ending = next((s for s in DL_CHAR_LAST_BLACKLIST if name.endswith(s)), None)
    if ending:
        return f"ends with {_shown(ending)}, which Liferay refuses at the end of a {what}"
    stem = name.rsplit(".", 1)[0] if "." in name else name
    if stem.lower() in DL_NAME_BLACKLIST:
        return f"'{stem}' is a reserved device name that Liferay refuses as a {what}, with any extension"
    if len(name) > DL_NAME_MAX_LENGTH:
        return f"is {len(name)} characters long; Liferay allows at most {DL_NAME_MAX_LENGTH} in a {what}"
    return None


def file_name_problem(name):
    """A document's file name or title (DLValidatorImpl.validateFileName)."""
    return _dl_name_problem(name, "file name")


def folder_name_problem(name):
    """A document folder's name (DLValidatorImpl.validateDirectoryName)."""
    return _dl_name_problem(name, "folder name")


# ---- pages -------------------------------------------------------------------------------------------------------

# LayoutLocalServiceHelper.validateName: the length limit is Layout.friendlyURL's max-length (LayoutNameException).
PAGE_NAME_MAX_LENGTH = 255
# LayoutImpl.validateFriendlyURL: TOO_SHORT below 2, TOO_LONG above Layout.friendlyURL's max-length 255.
FRIENDLY_URL_MIN_LENGTH = 2
FRIENDLY_URL_MAX_LENGTH = 255
# LayoutImpl.validateFriendlyURL: Validator.isChar (ASCII letters), Validator.isDigit and these.
FRIENDLY_URL_CHARACTERS = "-%.+/*_"
# layout.friendly.url.keywords in portal.properties. A keyword ending in '*' blocks every URL that starts with it;
# a keyword with a '.' blocks URLs that start with it; any other blocks the URL itself and URLs below it
# (FriendlyURLKeywordsUtil.getLayoutFriendlyURLKeyword, compared in lower case).
LAYOUT_FRIENDLY_URL_KEYWORDS = (
    "_vti_*",
    "a",
    "api*",
    "c",
    "combo",
    "delegate",
    "dtd",
    "elqNow",
    "facebook",
    "google_gadget",
    "group",
    "html",
    "image",
    "language",
    "llms.txt",
    "lucene",
    "netvibes",
    "o",
    "osgi",
    "page",
    "pbhs",
    "private",
    "public",
    "rest",
    "robots.txt",
    "sharepoint*",
    "sitemap*",
    "tunnel-web",
    "user",
    "wap",
    "web",
    "webdav*",
    "widget*",
    "xmlrpc",
)


def page_name_problem(name):
    """A page name (LayoutLocalServiceHelper.validateName)."""
    if not isinstance(name, str) or not name.strip():
        return "a page name cannot be empty"
    if len(name) > PAGE_NAME_MAX_LENGTH:
        return f"is {len(name)} characters long; Liferay allows at most {PAGE_NAME_MAX_LENGTH} in a page name"
    return None


def _friendly_url_keyword(url):
    url = url.lower()
    for keyword in LAYOUT_FRIENDLY_URL_KEYWORDS:
        keyword = keyword.lower()
        if keyword.endswith("*"):
            if url.startswith("/" + keyword[:-1]):
                return keyword
        elif "." in keyword:
            if url.startswith("/" + keyword):
                return keyword
        elif url == "/" + keyword or url.startswith("/" + keyword + "/"):
            return keyword
    return None


def friendly_url_problem(url):
    """A page's friendly URL (LayoutImpl.validateFriendlyURL, LayoutImpl.validateFriendlyURLKeyword,
    LayoutLocalServiceHelper.validateFriendlyURLKeyword and validateFriendlyURL). The page API answers every one of
    these with a bare HTTP 500 (2026.Q4.3)."""
    if not isinstance(url, str) or not url:
        return "a friendly URL cannot be empty"
    if not url.startswith("/"):
        return "must start with '/'"
    if url.endswith("/"):
        return "must not end with '/'"
    if "//" in url:
        return "must not contain '//'"
    # Letters of other alphabets are stored percent-encoded (seen on 2026.Q4.3: '/über-uns' -> '/%C3%BCber-uns');
    # every other character must be one LayoutImpl accepts.
    bad = []
    for c in url:
        if not (c.isascii() and (c.isalnum() or c in FRIENDLY_URL_CHARACTERS)) and not (
            not c.isascii() and c.isalpha()
        ):
            if c not in bad:
                bad.append(c)
    if bad:
        return (
            f"contains {', '.join(_shown(c) for c in bad)}; a friendly URL takes only letters, digits and "
            f"{' '.join(FRIENDLY_URL_CHARACTERS)}"
        )
    length = len(urllib.parse.quote(url, safe=FRIENDLY_URL_CHARACTERS))
    if length < FRIENDLY_URL_MIN_LENGTH:
        return f"is too short; Liferay needs at least {FRIENDLY_URL_MIN_LENGTH} characters"
    if length > FRIENDLY_URL_MAX_LENGTH:
        return f"is {length} characters long (letters outside a-z count as their percent-encoding); Liferay allows at most {FRIENDLY_URL_MAX_LENGTH}"
    keyword = _friendly_url_keyword(url)
    if keyword:
        blocked = f"every URL that starts with '/{keyword[:-1]}'" if keyword.endswith("*") else f"'/{keyword}'"
        return f"is reserved by Liferay (layout.friendly.url.keywords '{keyword}' blocks {blocked})"
    if "/-/" in url or url.endswith("/-"):
        return "must not contain '/-/' or end with '/-': Liferay uses '/-/' to address widgets in a URL"
    first = url.split("/")[1]
    if len(first) == 1 and first.isascii() and first.isalpha():
        return (
            f"starts with the one-letter segment '/{first}', which Liferay keeps for its URL separators "
            "(such as /w/ for web content and /b/ for blogs)"
        )
    if url[1:].isdigit():
        return "is only digits; Liferay refuses it because it reads a numeric URL as a page ID"
    return None
