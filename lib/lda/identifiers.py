"""
Checks that code agents write gives records created at run time identifiers that cannot collide (#60).

Documents and Media refuses a second document with the same file name, or the same title, in a folder (HTTP 409,
verified on 2026.Q4.3), and Liferay uses the file name as the title when none is sent. Browser code that uploads a
file under the user's own file name therefore works once and fails for the next upload of a file with that name.
The rules are in the api-usage skill's API_USAGE_GUIDE.md, "Identifiers Created at Run Time".
"""

import re

GUIDE = 'api-usage API_USAGE_GUIDE.md, "Identifiers Created at Run Time"'

# form.append('file', file): the browser sends the File's own name.
# An argument, which may contain calls one level deep: input.files[0], el.querySelector('input').files[0].
_ARG = r"""(?:[^,()]|\([^()]*\))+?"""
_FILE_PART_ORIGINAL = re.compile(r"""\.append\(\s*(['"`])file\1\s*,\s*""" + _ARG + r"""\s*\)""")
# form.append('file', file, file.name): the same, spelled out.
_FILE_PART_NAME_ONLY = re.compile(
    r"""\.append\(\s*(['"`])file\1\s*,\s*""" + _ARG + r""",\s*(?:[\w$.\[\]]|\([^()]*\))+\.name\s*\)"""
)
# form.append('document', JSON.stringify({title: 'Receipt', ...})): one fixed title for every upload.
_FIXED_TITLE = re.compile(
    r"""\.append\(\s*(['"`])document\1\s*,\s*JSON\.stringify\(\s*\{[^{}]*?\btitle\s*:\s*(['"])[^'"`$]*\2"""
)


# A // comment (not the // of a URL such as https://), blanked out before matching so line numbers stay.
_LINE_COMMENT = re.compile(r"(?<![:\\])//[^\n]*")


def _line(text, index):
    return text.count("\n", 0, index) + 1


def upload_warnings(sources):
    """Warnings for uploads that reuse the user's file name or a fixed title. sources: {path: text}."""
    warnings = []
    for path, text in sources.items():
        text = _LINE_COMMENT.sub(lambda m: " " * len(m.group()), text)
        for pattern, problem in (
            (_FILE_PART_ORIGINAL, "uploads the file under the user's own file name"),
            (_FILE_PART_NAME_ONLY, "uploads the file under the user's own file name"),
            (_FIXED_TITLE, "gives every uploaded document the same title"),
        ):
            for match in pattern.finditer(text):
                warnings.append(
                    f"{path}:{_line(text, match.start())}: {problem}; a second upload of the same name gets HTTP 409. "
                    f"Use `${{crypto.randomUUID()}}-${{file.name}}` as the file name and leave out the title or make "
                    f"it unique ({GUIDE})"
                )
    return warnings
