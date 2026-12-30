#!/usr/bin/env python3
"""
Creates or updates one CMS content structure and its content items in a Space from a content file,
then verifies the result.

  python <skill_dir>/scripts/deploy_content.py liferay/content/<structure-erc>/content.json           Deploy and verify.
  python <skill_dir>/scripts/deploy_content.py liferay/content/<structure-erc>/content.json --check   Validate offline.
  python <skill_dir>/scripts/deploy_content.py liferay/content/<structure-erc>/content.json --verify  Compare, write nothing.

Run it from the workspace root. The file format is documented in references/CONTENT_FILE_REFERENCE.md.
The structure and items are matched by external reference code, so running the file again updates in place.
"""

import argparse
import base64
import html
import json
import math
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import access_policies, cms, guest, languages, names, personas
from lda.languages import language_id
from lda.rest import Liferay, error_text, quote

OBJECTS = "/o/object-admin/v1.0/object-definitions"
SPACES = "/o/headless-asset-library/v1.0/asset-libraries"
TAXONOMY = "/o/headless-admin-taxonomy/v1.0"
CMS = "L_CMS"  # ERC of the CMS group, which holds all vocabularies, categories and tags of Spaces (#291)
ERC = re.compile(r"^[A-Z][A-Z0-9_]*$")
FIELD_NAME = re.compile(r"^[a-z][A-Za-z0-9]*$")
LANGUAGE = re.compile(r"^[a-z]{2,3}-[A-Z]{2}$")
SEPARATOR = re.compile(r"^[a-z0-9][a-z0-9-]*$")
URL_TITLE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
# The two kinds of CMS structure, by object folder. A file type is a structure whose items are files (Files section
# of the CMS); Liferay recognizes it by its folder and a required system Attachment field named exactly 'file'
# (CMSFileTypeUtil.hasFileObjectField).
FOLDERS = {"content": "L_CMS_CONTENT_STRUCTURES", "file": "L_CMS_FILE_TYPES"}
FILE_FIELD = "file"
EXTENSION = re.compile(r"^[a-z0-9]+$")
# A CMS structure lives in Spaces; without acceptAllGroups, Spaces refuse its items.
SPACE_SETTINGS = {"domain": "space", "acceptAllGroups": "true"}
# The earlier CMS API of the 2026.Q1 LTS (lda.cms) has no domain setting and refuses a structure that sends it.
EARLIER_SPACE_SETTINGS = {"acceptAllGroups": "true"}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".svg"}
# Guests reach a Space's list of approved items (/scopes/<Space ERC>/approved) only through a default Service Access
# Policy entry; without it Liferay answers 403 before it checks any permission. The entry opens the method, the
# item permissions still decide what each guest sees (verified on 2026.Q4.3: only items of guest-visible
# structures, no drafts). The plain list (/scopes/<Space ERC>) stays closed: it would also show guests the drafts of
# a guest-visible structure.
CMS_LIST_POLICY = "LDA_GUEST_CMS_LISTS"
CMS_LIST_POLICY_TITLE = "LDA: guests list approved CMS content of Spaces"
CMS_LIST_SIGNATURES = (
    "com.liferay.object.rest.internal.resource.v1_0.ObjectEntryResourceImpl#getScopeScopeKeyApprovedPage",
)
# Spec field type -> (businessType, DBType)
FIELD_TYPES = {
    "text": ("Text", "String"),
    "longText": ("LongText", "Clob"),
    "richText": ("RichText", "Clob"),
    "image": ("Attachment", "Long"),
    "date": ("Date", "Date"),
    "dateTime": ("DateTime", "DateTime"),
    "boolean": ("Boolean", "Boolean"),
    "integer": ("Integer", "Integer"),
    "decimal": ("Decimal", "Double"),
}
TRANSLATABLE = {"text", "longText", "richText"}
# Fields a Collection can filter or sort by (collection-creation skill), once they are indexed. Text and boolean fields
# are always indexed (search, Collection Display filters); other fields only with "searchable": true, so the index
# holds only what a Collection uses.
SEARCHABLE = {"text", "longText", "richText", "date", "dateTime", "boolean", "integer", "decimal"}
IMAGE_SETTINGS = {
    "acceptedFileExtensions": "jpeg, jpg, png, webp, gif, svg",
    "maximumFileSize": 20,
    "fileSource": "userComputerToCMSBasicDocument",
    "showFilesInLibrary": False,
}
# Reserved by Liferay's system fields on every object.
RESERVED_FIELDS = {
    "id",
    "externalReferenceCode",
    "creator",
    "createDate",
    "modifiedDate",
    "status",
    "displayDate",
    "expirationDate",
    "reviewDate",
    "keywords",
    "taxonomyCategoryIds",
}


def system_name(erc):
    """ACME_NEWS_ARTICLE -> AcmeNewsArticle (Liferay derives the REST path from it)."""
    return "".join(part.capitalize() for part in erc.split("_"))


class Problems(list):
    def add(self, where, message):
        self.append(f"{where}: {message}")


def text_map(value, languages, default, where, problems):
    if isinstance(value, str):
        return {default: value}
    if not isinstance(value, dict) or not value:
        problems.add(where, "must be a string or a map of translations")
        return {}
    for language in value:
        if language not in languages:
            problems.add(where, f"language '{language}' is not one of {languages}")
    if default not in value:
        problems.add(where, f"needs a value in the default language '{default}'")
    return value


def file_name_rule(path, where, problems):
    """The uploaded file keeps the local file's name, so it must be one Liferay accepts (lda.names)."""
    problem = names.file_name_problem(Path(path).name)
    if problem:
        problems.add(where, f"[liferay-content.file-names] '{Path(path).name}' {problem}; rename the file")


def validate(data, base_dir):
    problems = Problems()
    if not isinstance(data, dict):
        problems.add("file", "must be a JSON object")
        return problems
    for key in data:
        if key not in {"space", "defaultLanguage", "languages", "structure", "items", "guestView", "checkAs"}:
            problems.add("file", f"unknown property '{key}'")
    if not isinstance(data.get("space"), str) or not ERC.match(data["space"]):
        problems.add("space", "the ERC of the Space that stores the items is required")
    default = data.get("defaultLanguage", "en-US")
    languages = data.get("languages", [default])
    if not isinstance(default, str) or not LANGUAGE.match(default):
        problems.add("defaultLanguage", "must be a language code such as 'en-US'")
    if (
        not isinstance(languages, list)
        or default not in languages
        or not all(isinstance(lang, str) and LANGUAGE.match(lang) for lang in languages)
    ):
        problems.add("languages", "must list language codes such as ['en-US', 'de-DE'], including the default")
        languages = [default]
    if not isinstance(data.get("guestView", False), bool):
        problems.add("guestView", "must be true or false")
    problems.extend(personas.validate(data.get("checkAs")))

    structure = data.get("structure")
    if not isinstance(structure, dict):
        problems.add("structure", "is required")
        return problems
    for key in structure:
        if key not in {"erc", "kind", "name", "pluralName", "urlSeparator", "titleField", "fields", "fileExtensions"}:
            problems.add("structure", f"unknown property '{key}'")
    structure_kind = structure.get("kind", "content")
    if structure_kind not in FOLDERS:
        problems.add("structure.kind", "must be 'content' (items are texts) or 'file' (each item is a file)")
    extensions = structure.get("fileExtensions")
    if extensions is not None:
        if structure_kind != "file":
            problems.add("structure.fileExtensions", "only a structure of kind 'file' takes fileExtensions")
        elif (
            not isinstance(extensions, list)
            or not extensions
            or not all(isinstance(e, str) and EXTENSION.match(e) for e in extensions)
        ):
            problems.add(
                "structure.fileExtensions", "must list lowercase file extensions without a dot: ['pdf', 'docx']"
            )
            extensions = None
    erc = structure.get("erc")
    if not isinstance(erc, str) or not ERC.match(erc) or erc.startswith("L_"):
        problems.add(
            "structure.erc",
            "[liferay-content.structure-erc-format] must be uppercase letters, digits and '_', starting with a letter ('L_' is reserved)",
        )
    text_map(structure.get("name"), languages, default, "structure.name", problems)
    text_map(structure.get("pluralName", structure.get("name")), languages, default, "structure.pluralName", problems)
    if not isinstance(structure.get("urlSeparator"), str) or not SEPARATOR.match(structure["urlSeparator"]):
        problems.add(
            "structure.urlSeparator",
            "[liferay-content.url-separator-format] must be a lowercase word such as 'news' (letters, digits, '-')",
        )
    fields = {}
    for index, field in enumerate(structure.get("fields") or []):
        where = f"structure.fields[{index}]"
        if not isinstance(field, dict):
            problems.add(where, "must be an object")
            continue
        for key in field:
            if key not in {"name", "label", "type", "required", "translated", "searchable"}:
                problems.add(where, f"unknown property '{key}'")
        if "searchable" in field and field.get("type") not in SEARCHABLE:
            problems.add(
                f"{where}.searchable",
                f"[liferay-content.searchable-fields] only {sorted(SEARCHABLE)} fields can filter or sort a Collection",
            )
        name = field.get("name")
        if not isinstance(name, str) or not FIELD_NAME.match(name) or name in RESERVED_FIELDS:
            problems.add(
                f"{where}.name", f"must be camelCase and not one of Liferay's own fields {sorted(RESERVED_FIELDS)}"
            )
        elif name == FILE_FIELD:
            problems.add(
                f"{where}.name",
                "[liferay-content.no-file-field] 'file' is reserved: a structure of kind 'file' gets its file field from the script; "
                "name a file field of a content structure differently (e.g. 'attachment')",
            )
        elif name in fields:
            problems.add(f"{where}.name", f"'{name}' is defined twice")
        if field.get("type") not in FIELD_TYPES:
            problems.add(f"{where}.type", f"[liferay-content.field-types] must be one of {list(FIELD_TYPES)}")
        elif field.get("translated") and field["type"] not in TRANSLATABLE:
            problems.add(
                f"{where}.translated",
                "[liferay-content.translated-text-fields] only text, longText and richText fields can be translated",
            )
        text_map(field.get("label"), languages, default, f"{where}.label", problems)
        fields[name] = field
    if not fields:
        problems.add("structure.fields", "at least one field is required")
    title = structure.get("titleField")
    if title not in fields or (fields.get(title) or {}).get("type") != "text":
        problems.add(
            "structure.titleField",
            "[liferay-content.title-field-text] must name a text field of the structure (it becomes the item title and URL)",
        )

    url_titles = {}
    for index, item in enumerate(data.get("items") or []):
        where = f"items[{index}]"
        if not isinstance(item, dict):
            problems.add(where, "must be an object")
            continue
        for key in item:
            if key not in {"erc", "file", "values", "urlTitle", "categories", "tags"}:
                problems.add(where, f"unknown property '{key}'")
        if structure_kind == "file":
            path = item.get("file")
            if not isinstance(path, str) or not path:
                problems.add(f"{where}.file", "each item of a file type needs its file, next to the content file")
            elif not (base_dir / path).is_file():
                problems.add(f"{where}.file", f"file {path} not found next to the content file")
            elif extensions and Path(path).suffix.lower().lstrip(".") not in extensions:
                problems.add(f"{where}.file", f"{path} is not one of the structure's fileExtensions {extensions}")
            if isinstance(path, str) and path:
                file_name_rule(path, f"{where}.file", problems)
        elif "file" in item:
            problems.add(
                f"{where}.file",
                "[liferay-content.content-kind-images-only] only items of a structure of kind 'file' take a file",
            )
        if not isinstance(item.get("erc"), str) or not ERC.match(item["erc"]):
            problems.add(f"{where}.erc", "must be uppercase letters, digits and '_'")
        if "urlTitle" in item:
            titles = text_map(item["urlTitle"], languages, default, f"{where}.urlTitle", problems)
            for language, url_title in titles.items():
                if not isinstance(url_title, str) or not URL_TITLE.match(url_title):
                    problems.add(
                        f"{where}.urlTitle",
                        f"[liferay-content.url-title-format] '{url_title}' must be lowercase letters and digits joined by '-', such as 'new-plant-opens'",
                    )
                elif url_title in url_titles.setdefault(language, {}):
                    problems.add(
                        f"{where}.urlTitle",
                        f"[liferay-content.url-title-format] '{url_title}' [{language}] is already the URL title of item '{url_titles[language][url_title]}'",
                    )
                else:
                    url_titles[language][url_title] = item.get("erc")
        values = item.get("values")
        if not isinstance(values, dict):
            problems.add(f"{where}.values", "must be an object of field values")
            continue
        for name, value in values.items():
            field = fields.get(name)
            v_where = f"{where}.values.{name}"
            if field is None:
                problems.add(v_where, "is not a field of the structure")
                continue
            kind = field.get("type")
            if kind in TRANSLATABLE:
                if field.get("translated"):
                    text_map(value, languages, default, v_where, problems)
                elif not isinstance(value, str):
                    problems.add(v_where, "must be a string (the field is not translated)")
            elif kind == "image":
                path = value if isinstance(value, str) else None
                if path is None or Path(path).suffix.lower() not in IMAGE_EXTENSIONS:
                    problems.add(
                        v_where, f"must be an image file path relative to the content file ({sorted(IMAGE_EXTENSIONS)})"
                    )
                elif not (base_dir / path).is_file():
                    problems.add(v_where, f"file {path} not found next to the content file")
                if isinstance(path, str) and path:
                    file_name_rule(path, v_where, problems)
            elif kind == "date" and not (isinstance(value, str) and re.match(r"^\d{4}-\d{2}-\d{2}$", value)):
                problems.add(v_where, "must be a date like '2027-03-15'")
            elif kind == "dateTime" and not (
                isinstance(value, str) and re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?Z$", value)
            ):
                problems.add(v_where, "must be a UTC date-time like '2027-03-15T09:00:00Z'")
            elif kind == "boolean" and not isinstance(value, bool):
                problems.add(v_where, "must be true or false")
            elif kind == "integer" and (not isinstance(value, int) or isinstance(value, bool)):
                problems.add(v_where, "must be a whole number")
            elif kind == "decimal" and (not isinstance(value, (int, float)) or isinstance(value, bool)):
                problems.add(v_where, "must be a number")
        for name, field in fields.items():
            if field.get("required") and name not in values:
                problems.add(f"{where}.values", f"required field '{name}' is missing")
        for key in ("categories", "tags"):
            entries = item.get(key, [])
            if not isinstance(entries, list) or not all(isinstance(e, str) and e for e in entries):
                problems.add(f"{where}.{key}", "must be a list of strings")
        for position, tag in enumerate(item.get("tags") if isinstance(item.get("tags"), list) else []):
            problem = names.tag_problem(tag) if isinstance(tag, str) and tag else None
            if problem:
                problems.add(f"{where}.tags[{position}]", f"[liferay-content.tag-names] '{tag}' {problem}")
        for category in item.get("categories") or []:
            if not ERC.match(category):
                problems.add(f"{where}.categories", f"'{category}' must be a category ERC")
    return problems


def indexed(field):
    """Whether Liferay indexes a field: text and boolean fields always, others when the file marks them searchable."""
    return field["type"] in TRANSLATABLE or field["type"] == "boolean" or bool(field.get("searchable"))


def label_map(value, default):
    """A name or label of the file as Liferay stores it: translations keyed by language id (en_US)."""
    return {language_id(k): v for k, v in ({default: value} if isinstance(value, str) else value).items()}


def label_update(stored, wanted):
    """The label to PATCH when the stored one lacks a translation of the file (others Liferay holds stay), else None."""
    if languages.covers(stored, wanted):
        return None
    return {**languages.by_language_id(stored), **wanted}


def label_differences(item, what, stored, wanted):
    """One line per translation of a name or label that differs; translations the file does not give are not
    compared."""
    held = languages.by_language_id(stored)
    return [
        f"{item}: {what} [{language}] is {held.get(language)!r}, expected {text!r}"  # builder-only
        for language, text in wanted.items()
        if held.get(language) != text
    ]


def plain_text(value):
    """Rich text as a reader sees it: no tags, entities decoded, whitespace collapsed. Liferay sanitizes rich text
    when it stores it (attributes, line breaks), so rich text is compared by its text."""
    text = html.unescape(re.sub(r"<[^>]+>", " ", value or ""))
    return " ".join(text.split())


def same_value(kind, found, expected):
    """Whether a stored field value is the file's, allowing the forms Liferay answers with: text with other line
    endings, rich text sanitized, a decimal as a float, a date-time with seconds or milliseconds."""
    if kind == "text":
        return found == expected
    if kind == "longText":
        return isinstance(found, str) and found.replace("\r\n", "\n").strip() == expected.replace("\r\n", "\n").strip()
    if kind == "richText":
        return isinstance(found, str) and plain_text(found) == plain_text(expected)
    if kind in ("boolean", "integer"):
        return found == expected and isinstance(found, bool) == isinstance(expected, bool)
    if kind == "decimal":
        try:
            return not isinstance(found, bool) and math.isclose(float(found), float(expected), rel_tol=1e-9)
        except (TypeError, ValueError):
            return False
    if kind == "date":
        return isinstance(found, str) and found[:10] == expected
    if kind == "dateTime":
        return moment(found) is not None and moment(found) == moment(expected)
    return found == expected


def moment(value):
    """A date-time of the file or of Liferay as an aware datetime (UTC when it names no zone), or None."""
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def plan_field_updates(erc, fields, stored_fields, approved, default="en-US"):
    """Compares the file's fields with the stored ones. Returns (problems, updates): problems stop the deploy
    before anything is written; updates are {field id: changes} to PATCH. Liferay lets a field of a published
    structure stop being required, but refuses to make an existing field required (ObjectFieldRequiredException
    in ObjectFieldLocalServiceImpl.validateRequired, whatever the default value or the number of items). A changed
    label is sent with the translations Liferay holds that the file does not give."""
    problems, updates = [], {}
    for field in fields:
        stored = stored_fields.get(field["name"])
        if stored is None:
            continue
        if stored["businessType"] != FIELD_TYPES[field["type"]][0]:
            problems.append(
                f"[liferay-content.field-type-fixed] field '{field['name']}' of '{erc}' is a {stored['businessType']} field in Liferay; "
                "a field's type cannot change"
            )
            continue
        changes = {}
        required = bool(field.get("required"))
        if required != bool(stored.get("required")):
            if required and approved:
                problems.append(
                    f"[liferay-content.no-later-required] field '{field['name']}' of '{erc}' is optional in Liferay and the file makes it required; "
                    "Liferay cannot make a field of a published structure required. Keep it optional in the file, "
                    "or add a new required field under another name"
                )
            else:
                changes["required"] = required
        if (field["type"] == "boolean" or field.get("searchable")) and not stored.get("indexed"):
            # Collection Displays filter by indexed boolean fields, and Collections filter and sort by indexed
            # fields only; the items are re-saved (and so reindexed) after the structure
            changes["indexed"] = True
        if "label" in field:
            label = label_update(stored.get("label"), label_map(field["label"], default))
            if label is not None:
                changes["label"] = label
        if changes:
            updates[stored["id"]] = (field["name"], changes)
    return problems, updates


def stored_settings(definition):
    return {s["name"]: s.get("value") for s in definition.get("objectDefinitionSettings") or []}


def definition_changes(definition, space_settings=None, labels=None):
    """The PATCH that lets a stored structure take URL titles, puts it in the CMS "New" menu, keeps versions of its
    items, keeps it a Space structure and gives it the file's names (labels: {"label": ..., "pluralLabel": ...} by
    language id), or {} when it already does. The PATCH always carries every setting: Liferay replaces
    objectDefinitionSettings with the list it is sent, and a PATCH without it deletes them all (domain and
    acceptAllGroups included)."""
    settings = stored_settings(definition)
    wanted = {**settings, **(SPACE_SETTINGS if space_settings is None else space_settings)}
    names = {}
    for key, value in (labels or {}).items():
        label = label_update(definition.get(key), value)
        if label is not None:
            names[key] = label
    if (
        definition.get("enableFriendlyURLCustomization")
        and definition.get("enableObjectEntryDraft")
        and definition.get("enableObjectEntryVersioning")
        and settings == wanted
        and not names
    ):
        return {}
    return {
        "enableFriendlyURLCustomization": True,
        # The CMS offers a structure in its "New" menu only with drafts enabled (getCMSObjectDefinitions).
        "enableObjectEntryDraft": True,
        "enableObjectEntryVersioning": True,
        "objectDefinitionSettings": [{"name": k, "value": v} for k, v in wanted.items()],
        **names,
    }


class Deployer:
    def __init__(self, liferay, data, base_dir):
        self.liferay = liferay
        self.data = data
        self.base_dir = base_dir
        self.default = data.get("defaultLanguage", "en-US")
        self.languages = data.get("languages", [self.default])
        self.structure = data["structure"]
        self._space_settings = None
        self.fields = {f["name"]: f for f in self.structure["fields"]}
        self.kind = self.structure.get("kind", "content")
        self.category_ids = {}
        self.category_vocabularies = {}
        self.vocabulary_spaces = {}

    def i18n(self, value):
        if isinstance(value, str):
            value = {self.default: value}
        return {language_id(k): v for k, v in value.items()}

    def field_body(self, field):
        business_type, db_type = FIELD_TYPES[field["type"]]
        body = {
            "name": field["name"],
            "label": self.i18n(field["label"]),
            "businessType": business_type,
            "DBType": db_type,
            "required": bool(field.get("required")),
            "localized": bool(field.get("translated")),
            "indexed": indexed(field),
            "indexedAsKeyword": False,
        }
        if field["type"] == "image":
            body["objectFieldSettings"] = [{"name": k, "value": v} for k, v in IMAGE_SETTINGS.items()]
        return body

    def file_field_body(self):
        """The file field of a file type, as the CMS structure builder makes it: locked (system), required."""
        extensions = self.structure.get("fileExtensions")
        settings = {**IMAGE_SETTINGS, "acceptedFileExtensions": ", ".join(extensions) if extensions else "*"}
        settings["maximumFileSize"] = 100
        return {
            "name": FILE_FIELD,
            "label": {language_id(self.default): "File"},
            "businessType": "Attachment",
            "DBType": "Long",
            "required": True,
            "system": True,
            "indexed": True,
            "indexedAsKeyword": False,
            "objectFieldSettings": [{"name": k, "value": v} for k, v in settings.items()],
        }

    @property
    def space_settings(self):
        """The structure settings that make it a Space structure on this Liferay (asked once)."""
        if self._space_settings is None:
            self._space_settings = EARLIER_SPACE_SETTINGS if cms.earlier_api(self.liferay.get) else SPACE_SETTINGS
        return self._space_settings

    def names(self):
        """The structure's names as Liferay stores them: {"label": ..., "pluralLabel": ...} by language id."""
        s = self.structure
        return {
            "label": label_map(s["name"], self.default),
            "pluralLabel": label_map(s.get("pluralName", s["name"]), self.default),
        }

    def call(self, method, path, body=None, what=""):
        status, data = self.liferay.request(method, path, body)
        if status not in (200, 201, 204):
            sys.exit(f"Error: {what} failed (HTTP {status}): {error_text(data)}")
        return data

    # ---- structure -------------------------------------------------------------------------------

    def deploy_structure(self):
        s = self.structure
        if self.space_settings is EARLIER_SPACE_SETTINGS and s["titleField"] != "title":
            print(
                f"Warning: [liferay-content.lts-title-field] this Liferay's CMS lists items by a field named 'title'; "
                f"the items of '{s['erc']}' (title field '{s['titleField']}') appear there as \"Untitled Asset\". "
                "Pages and Collections show the right title."
            )
        erc = s["erc"]
        status, definition = self.liferay.get(f"{OBJECTS}/by-external-reference-code/{quote(erc)}")
        if status != 200:
            body = {
                "externalReferenceCode": erc,
                "name": system_name(erc),
                "label": self.i18n(s["name"]),
                "pluralLabel": self.i18n(s.get("pluralName", s["name"])),
                "scope": "depot",
                "objectFolderExternalReferenceCode": FOLDERS[self.kind],
                "friendlyURLSeparator": s["urlSeparator"],
                # As the CMS structure builder does: without it, Liferay ignores an item's URL title and editors
                # cannot change it.
                "enableFriendlyURLCustomization": True,
                # The CMS offers a structure in its "New" menu only with drafts enabled; saved items stay approved.
                "enableObjectEntryDraft": True,
                # As the CMS structure builder does (#296): editors see an item's versions and can compare and
                # restore them. The builder leaves enableObjectEntryHistory off, and so does the script.
                "enableObjectEntryVersioning": True,
                "titleObjectFieldName": s["titleField"],
                "enableLocalization": any(f.get("translated") for f in s["fields"]),
                "enableCategorization": True,
                "objectDefinitionSettings": [{"name": k, "value": v} for k, v in self.space_settings.items()],
                "objectFields": [self.field_body(f) for f in s["fields"]]
                + ([self.file_field_body()] if self.kind == "file" else []),
            }
            definition = self.call("POST", OBJECTS, body, f"creating structure '{erc}'")
            print(f"Structure '{erc}' (id {definition.get('id')}) created.")
        else:
            if definition.get("scope") != "depot":
                sys.exit(f"Error: '{erc}' exists but is not a CMS structure (scope {definition.get('scope')}).")
            if definition.get("friendlyURLSeparator") != s["urlSeparator"]:
                sys.exit(
                    f"Error: [liferay-content.url-separator-fixed] structure '{erc}' already uses the URL separator '{definition.get('friendlyURLSeparator')}'. "
                    "Changing it breaks every existing item URL; keep the existing one in the file or change it in Liferay deliberately."
                )
            stored_kind = next(
                (k for k, folder in FOLDERS.items() if folder == definition.get("objectFolderExternalReferenceCode")),
                None,
            )
            if stored_kind != self.kind:
                sys.exit(
                    f"Error: [liferay-content.kind-fixed] structure '{erc}' is of kind '{stored_kind}' in Liferay and the file says '{self.kind}'; "
                    "the kind of a structure cannot change. Keep it, or create a structure with a new ERC."
                )
            existing = {f["name"]: f for f in definition.get("objectFields") or []}
            if self.kind == "file":
                self.update_file_field(definition, existing.get(FILE_FIELD))
            approved = (definition.get("status") or {}).get("label") == "approved"
            problems, updates = plan_field_updates(erc, s["fields"], existing, approved, self.default)
            if problems:
                sys.exit("Error: nothing was changed: " + "; ".join(problems) + ".")
            for field in s["fields"]:
                if field["name"] not in existing:
                    self.call(
                        "POST",
                        f"{OBJECTS}/{definition['id']}/object-fields",
                        self.field_body(field),
                        f"adding field '{field['name']}'",
                    )
                    print(f"Field '{field['name']}' added to structure '{erc}'.")
            for field_id, (name, changes) in updates.items():
                self.call(
                    "PATCH", f"/o/object-admin/v1.0/object-fields/{field_id}", changes, f"updating field '{name}'"
                )
                print(f"Field '{name}' of structure '{erc}': {', '.join(f'{k} {v}' for k, v in changes.items())}.")
            changes = definition_changes(definition, self.space_settings, self.names())
            if changes:
                self.call("PATCH", f"{OBJECTS}/{definition['id']}", changes, f"updating structure '{erc}'")
                print(
                    f"Structure '{erc}' updated: names, URL titles, drafts (for the CMS 'New' menu), versions and "
                    "Space settings."
                )
            print(f"Structure '{erc}' up to date.")
        if (definition.get("status") or {}).get("label") != "approved":
            self.call("POST", f"{OBJECTS}/{definition['id']}/publish", what=f"publishing structure '{erc}'")
            print(f"Structure '{erc}' published.")
        status, definition = self.liferay.get(f"{OBJECTS}/by-external-reference-code/{quote(erc)}")
        self.definition = definition
        self.rest = definition["restContextPath"]

    def update_file_field(self, definition, stored):
        """Keeps the accepted extensions of a file type's file field in line with the file."""
        if stored is None or stored.get("businessType") != "Attachment" or not stored.get("system"):
            sys.exit(
                f"Error: file type '{definition['externalReferenceCode']}' has no system 'file' field in Liferay, so the "
                "CMS does not treat it as a file type; create it again under a new ERC."
            )
        wanted = self.file_field_body()["objectFieldSettings"]
        held = {s["name"]: s.get("value") for s in stored.get("objectFieldSettings") or []}
        accepted = next(s["value"] for s in wanted if s["name"] == "acceptedFileExtensions")
        if held.get("acceptedFileExtensions") != accepted:
            # The PATCH carries every setting: Liferay replaces the list with the one it is sent.
            settings = [{"name": k, "value": v} for k, v in {**held, "acceptedFileExtensions": accepted}.items()]
            self.call(
                "PATCH",
                f"/o/object-admin/v1.0/object-fields/{stored['id']}",
                {"objectFieldSettings": settings},
                "updating the accepted file extensions",
            )
            print(f"File type '{definition['externalReferenceCode']}' now accepts: {accepted}.")

    # ---- items -----------------------------------------------------------------------------------

    def find_category(self, erc):
        """Looks a category up by ERC in the CMS group, where taxonomy lives (#291)."""
        if erc not in self.category_ids:
            status, data = self.liferay.get(
                f"{TAXONOMY}/sites/{CMS}/taxonomy-categories/by-external-reference-code/{quote(erc)}"
            )
            if status == 200:
                self.category_ids[erc] = data["id"]
                self.category_vocabularies[erc] = data["taxonomyVocabularyId"]
        return self.category_ids.get(erc)

    def available_here(self, erc):
        """Whether the category's vocabulary is available to the items' Space (its assetLibraries list the Space,
        or hold the entry with id -1 for all Spaces). The CMS editor only offers such categories."""
        vocabulary = self.category_vocabularies[erc]
        if vocabulary not in self.vocabulary_spaces:
            status, data = self.liferay.get(f"{TAXONOMY}/taxonomy-vocabularies/{vocabulary}?fields=assetLibraries")
            if status != 200:
                sys.exit(
                    f"Error: cannot read vocabulary {vocabulary} of category '{erc}' (HTTP {status})."
                )  # builder-only
            entries = data.get("assetLibraries") or []
            self.vocabulary_spaces[vocabulary] = (
                None if any(e.get("id") == -1 for e in entries) else {e.get("externalReferenceCode") for e in entries}
            )
        spaces = self.vocabulary_spaces[vocabulary]
        return spaces is None or self.data["space"] in spaces

    def category_id(self, erc):
        return self.category_ids[erc]

    def read_space(self):
        """The group id of the items' Space, or None when the Space does not exist."""
        status, stored_space = self.liferay.get(f"{SPACES}/{quote(self.data['space'])}")
        self.space_group = stored_space.get("siteId") if status == 200 and isinstance(stored_space, dict) else None
        return self.space_group

    def deploy_items(self):
        space = self.data["space"]
        if self.read_space() is None:
            sys.exit(f"Error: space '{space}' does not exist; deploy its site file first.")
        # Resolve every category before saving anything, so a missing vocabulary stops cleanly after the
        # structure exists (a vocabulary limited to this structure can only be created once it does).
        wanted = sorted({c for item in self.data.get("items") or [] for c in item.get("categories") or []})
        missing = [c for c in wanted if not self.find_category(c)]
        if missing:
            sys.exit(
                f"Error: [liferay-content.categories-available-in-space] structure '{self.structure['erc']}' is deployed, but categories {missing} do not exist in the CMS. "
                "Deploy their taxonomy file, then run this file again to save the items."
            )
        elsewhere = [c for c in wanted if not self.available_here(c)]
        if elsewhere:
            sys.exit(
                f"Error: [liferay-content.categories-available-in-space] structure '{self.structure['erc']}' is deployed, but the vocabularies of categories {elsewhere} are not available to space '{space}'. "
                "Add the Space to the 'spaces' of their taxonomy file (or leave 'spaces' out for all Spaces), deploy it, then run this file again."
            )
        for item in self.data.get("items") or []:
            path = f"{self.rest}/scopes/{quote(space)}/by-external-reference-code/{quote(item['erc'])}"
            status, existing = self.liferay.get(path)
            existing = existing if status == 200 else {}
            body = {
                "externalReferenceCode": item["erc"],
                "keywords": item.get("tags") or [],
                "taxonomyCategoryIds": [self.category_id(c) for c in item.get("categories") or []],
            }
            if "urlTitle" in item:
                # Sent on every save: an item saved without it gets the URL title derived from its title again.
                url_titles = self.i18n(item["urlTitle"])
                body["friendlyUrlPath"] = url_titles[language_id(self.default)]
                body["friendlyUrlPath_i18n"] = url_titles
            if self.kind == "file":
                body[FILE_FIELD] = self.image_value(existing.get(FILE_FIELD), item["file"])
            for name, value in item["values"].items():
                field = self.fields[name]
                if field["type"] in TRANSLATABLE and field.get("translated"):
                    translations = self.i18n(value)
                    body[name] = translations[language_id(self.default)]
                    body[f"{name}_i18n"] = translations
                elif field["type"] == "image":
                    body[name] = self.image_value(existing.get(name), value)
                else:
                    body[name] = value
            saved = self.call("PUT", path, body, f"saving item '{item['erc']}'")
            print(f"Item '{item['erc']}' (id {saved['id']}) saved.")
            # Guest visibility is a rule on the structure (deploy_guest_rule); a Guest grant on the item, as earlier
            # LDA versions wrote, would keep it visible after guestView is switched off.
            removed = guest.remove_item_grants(self.liferay, f"{self.rest}/{saved['id']}", f"item '{item['erc']}'")
            if removed:
                print(
                    f"Item '{item['erc']}': Guest grant {removed} removed (guest access comes from the structure rule)."
                )

    def stored_content(self, stored):
        """The bytes of a stored image or file (empty when Liferay sends none), or None when it cannot be read."""
        if not (isinstance(stored, dict) and stored.get("id")):
            return None
        status, document = self.liferay.get(
            f"/o/headless-delivery/v1.0/documents/{stored['id']}?nestedFields=contentValue"
        )
        if status != 200:
            return None
        return base64.b64decode(document.get("contentValue") or "")

    def image_value(self, stored, path):
        """An image field's or a file type's file: re-uses the stored file when its content is the same as the local
        file's (every upload creates a new document, and Liferay renames it when the name is taken, so names are not
        compared); a changed file is uploaded again, also under the same name."""
        file = self.base_dir / path
        content = file.read_bytes()
        if isinstance(stored, dict) and stored.get("id"):
            current = self.stored_content(stored)
            if current is None or current == content:
                return stored["id"]  # the same, or cannot compare: keep the stored file rather than create a duplicate
            print(f"File {file.name} differs from the stored one; uploading it again.")
        return {"name": file.name, "fileBase64": base64.b64encode(content).decode()}

    def guest_actions(self):
        """What guestView grants: VIEW, and for a file type also DOWNLOAD_FILE, without which Liferay gives guests
        an empty download link (REST file.link.href and pages alike; verified on 2026.Q4.3)."""
        return {"VIEW", "DOWNLOAD_FILE"} if self.kind == "file" else {"VIEW"}

    def deploy_guest_rule(self):
        """guestView as a rule: Guest's permission on the structure's items with the Space's group scope, which
        Liferay checks when an item is read, so it covers every item of the structure in the Space, also those
        created later by editors (lda.guest). true ensures it, false removes it, absent leaves it as it is."""
        self.read_guest_rule()
        if self.guest_view is None:
            return
        erc, space = self.structure["erc"], self.data["space"]
        added, removed, kept = self.rule.apply(
            self.definition["className"], self.space_group, self.guest_view, self.guest_actions(), self.space_public
        )
        if added:
            print(f"Guest {added} granted on the items of '{erc}' in space '{space}' (existing and future items).")
        if removed:
            print(f"Guest {removed} removed from the items of '{erc}' in space '{space}'.")
        if kept or (self.guest_view is False and self.space_public):
            print(
                f"Space '{space}' is public (guestView in its site file): its setting keeps the items of '{erc}' "
                "visible to guests, so guestView false in this file changes nothing."
            )
        if not (added or removed or kept):
            print(f"Guest visibility of '{erc}' in space '{space}' unchanged.")
        if self.guest_view:
            self.open_list_to_guests()

    def read_guest_rule(self):
        """What the guest rule needs, read and not changed: guestView, the Guest role and whether the Space is public."""
        self.guest_view = self.data.get("guestView")
        self.space_public = False
        if self.guest_view is None:
            return
        self.rule = guest.GuestRule(self.liferay)
        if self.guest_view is False:
            self.space_public = guest.space_is_public(self.liferay, self.data["space"])

    def open_list_to_guests(self):
        """Lets guests list the Space's approved items (CMS_LIST_POLICY). Never removed: the entry is company-wide,
        other structures rely on it, and it grants nothing by itself."""
        try:
            done = access_policies.ensure(
                self.liferay, self.rule.company_id(), CMS_LIST_POLICY, CMS_LIST_POLICY_TITLE, CMS_LIST_SIGNATURES
            )
        except access_policies.PolicyError as error:
            sys.exit(f"Error: {error}")
        print(
            f"Service Access Policy '{CMS_LIST_POLICY}' lets guests list approved items"
            + (f" ({done})." if done else " (already in place).")
        )

    # ---- verification ----------------------------------------------------------------------------

    def guest_list(self, visitor, problems):
        """Every item a guest finds in the Space's list of approved items (all pages)."""
        found, page = [], 1
        while True:
            status, data = visitor.get(
                f"{self.rest}/scopes/{quote(self.data['space'])}/approved?pageSize=100&page={page}"
            )
            if status != 200:
                problems.append(f"a guest cannot list the Space's approved items (HTTP {status})")
                return found
            found += data.get("items") or []
            if page >= (data.get("lastPage") or 1):
                return found
            page += 1

    def structure_differences(self):
        """What differs between the stored structure (self.definition) and the file. Ids, dates, the REST path and
        settings Liferay adds itself are not compared; the title field and translatable fields are set once, when the
        structure is created, and are not compared either."""
        s, d = self.structure, self.definition
        item = f"structure '{s['erc']}'"
        problems = []
        expected = (
            ("scope", "depot"),
            ("friendlyURLSeparator", s["urlSeparator"]),
            ("objectFolderExternalReferenceCode", FOLDERS[self.kind]),
        )
        for key, value in expected:
            if d.get(key) != value:
                problems.append(f"{item}: {key} is {d.get(key)!r}, expected {value!r}")  # builder-only
        status = (d.get("status") or {}).get("label")
        if status != "approved":
            problems.append(f"{item}: status is {status!r}, expected 'approved' (published)")  # builder-only
        for key, value in self.names().items():
            problems += label_differences(item, key, d.get(key), value)
        flags = (
            ("enableObjectEntryDraft", "the CMS 'New' menu offers a structure only with drafts"),
            ("enableObjectEntryVersioning", "editors see the versions of its items"),
            ("enableFriendlyURLCustomization", "items take URL titles"),
        )
        for key, why in flags:
            if not d.get(key):
                problems.append(f"{item}: {key} is {d.get(key)!r}, expected True ({why})")  # builder-only
        settings = stored_settings(d)
        for key, value in self.space_settings.items():
            if str(settings.get(key)).lower() != value:
                problems.append(f"{item}: setting {key} is {settings.get(key)!r}, expected {value!r}")  # builder-only
        stored_fields = {f["name"]: f for f in d.get("objectFields") or []}
        for name, field in self.fields.items():
            stored = stored_fields.get(name)
            where = f"{item}: field '{name}'"
            if stored is None:
                problems.append(f"{where} does not exist")  # builder-only
                continue
            business_type = FIELD_TYPES[field["type"]][0]
            if stored.get("businessType") != business_type:
                problems.append(  # builder-only
                    f"{where}: type is {stored.get('businessType')!r}, expected {business_type!r}"
                )
            if bool(stored.get("required")) != bool(field.get("required")):
                problems.append(  # builder-only
                    f"{where}: required is {bool(stored.get('required'))}, expected {bool(field.get('required'))}"
                )
            if (field["type"] == "boolean" or field.get("searchable")) and not stored.get("indexed"):
                problems.append(f"{where}: indexed is {stored.get('indexed')!r}, expected True")  # builder-only
            problems += label_differences(where, "label", stored.get("label"), label_map(field["label"], self.default))
        if self.kind == "file":
            stored = stored_fields.get(FILE_FIELD)
            if stored is None or stored.get("businessType") != "Attachment" or not stored.get("system"):
                problems.append(f"{item}: has no system Attachment field 'file', so it is no file type")  # builder-only
            else:
                held = {x["name"]: x.get("value") for x in stored.get("objectFieldSettings") or []}
                wanted = next(
                    x["value"]
                    for x in self.file_field_body()["objectFieldSettings"]
                    if x["name"] == "acceptedFileExtensions"
                )
                if held.get("acceptedFileExtensions") != wanted:
                    problems.append(  # builder-only
                        f"{item}: accepted file extensions are {held.get('acceptedFileExtensions')!r}, expected {wanted!r}"
                    )
        return problems

    def item_differences(self, item, stored):
        """What differs between a stored item and the file's item. Ids, dates, the creator, the workflow status and
        file names (Liferay renames a file whose name is taken) are not compared; images and files by content."""
        where = f"item '{item['erc']}'"
        problems = []
        if (
            self.kind == "file"
            and self.stored_content(stored.get(FILE_FIELD)) != (self.base_dir / item["file"]).read_bytes()
        ):
            problems.append(f"{where}: file does not hold the content of {item['file']}")  # builder-only
        for name, value in item["values"].items():
            field = self.fields[name]
            kind = field["type"]
            if kind == "image":
                image = stored.get(name)
                if not isinstance(image, dict):
                    problems.append(f"{where}: {name} has no image, expected {value}")  # builder-only
                    continue
                content = self.stored_content(image)
                if content and content != (self.base_dir / value).read_bytes():
                    problems.append(f"{where}: {name} holds another image than {value}")  # builder-only
            elif kind in TRANSLATABLE and field.get("translated"):
                found = languages.by_language_id(stored.get(f"{name}_i18n"))
                for language, text in self.i18n(value).items():
                    if not same_value(kind, found.get(language), text):
                        problems.append(  # builder-only
                            f"{where}: {name} [{language}] is {found.get(language)!r}, expected {text!r}"
                        )
            elif not same_value(kind, stored.get(name), value):
                problems.append(f"{where}: {name} is {stored.get(name)!r}, expected {value!r}")  # builder-only
        if "urlTitle" in item:
            found = languages.by_language_id(stored.get("friendlyUrlPath_i18n"))
            for language, url_title in self.i18n(item["urlTitle"]).items():
                if found.get(language) != url_title:
                    problems.append(  # builder-only
                        f"{where}: URL title [{language}] is {found.get(language)!r}, expected {url_title!r}"
                    )
        wanted = set(item.get("categories") or [])
        held = {b.get("taxonomyCategoryExternalReferenceCode") for b in stored.get("taxonomyCategoryBriefs") or []}
        if held != wanted:
            problems.append(  # builder-only
                f"{where}: categories are {sorted(held, key=str)}, expected {sorted(wanted)}"
            )
        # Liferay stores tags in lower case
        wanted = {t.lower() for t in item.get("tags") or []}
        held = {str(t).lower() for t in stored.get("keywords") or []}
        if held != wanted:
            problems.append(f"{where}: tags are {sorted(held)}, expected {sorted(wanted)}")  # builder-only
        status, permissions = self.liferay.get(f"{self.rest}/{stored['id']}/permissions")
        if status != 200:
            problems.append(f"the permissions of item '{item['erc']}' cannot be read back")
        elif guest.guest_actions(permissions):
            problems.append(
                f"item '{item['erc']}' carries its own Guest grant {sorted(guest.guest_actions(permissions))}"
            )
        return problems

    def read_for_verify(self):
        """--verify: reads the structure and the Space without changing anything. Returns what keeps the comparison
        from running (empty when verify() can run)."""
        erc, space = self.structure["erc"], self.data["space"]
        status, definition = self.liferay.get(f"{OBJECTS}/by-external-reference-code/{quote(erc)}")
        if status != 200 or not isinstance(definition, dict):
            return [f"structure '{erc}' does not exist"]  # builder-only
        self.definition, self.rest = definition, definition.get("restContextPath")
        if self.read_space() is None:
            return [f"space '{space}' does not exist"]  # builder-only
        self.read_guest_rule()
        return []

    def verify(self):
        """The read-back of a deploy run and --verify: what differs from the file. Writes nothing."""
        problems = self.structure_differences()
        space = self.data["space"]
        item_ids = []
        for item in self.data.get("items") or []:
            status, stored = self.liferay.get(
                f"{self.rest}/scopes/{quote(space)}/by-external-reference-code/{quote(item['erc'])}"
            )
            if status != 200 or not isinstance(stored, dict):
                problems.append(f"item '{item['erc']}' does not exist in space '{space}'")  # builder-only
                continue
            item_ids.append((item["erc"], stored["id"]))
            problems += self.item_differences(item, stored)
        rest = self.rest
        if self.guest_view is not None:
            problems += self.rule.problems(
                self.definition["className"],
                self.space_group,
                self.guest_view,
                self.guest_actions(),
                self.space_public,
                f"the items of '{self.structure['erc']}'",
            )
        if self.guest_view:
            # The rule at work: a guest reads every item by its id, as pages read it, gets a file type's download
            # link, and lists the Space's approved items.
            visitor = self.liferay.as_guest()
            try:
                entry = access_policies.find(self.liferay, self.rule.company_id(), CMS_LIST_POLICY)
            except access_policies.PolicyError as error:
                entry, problems = None, problems + [str(error)]
            problems += access_policies.differences(entry, CMS_LIST_POLICY, CMS_LIST_SIGNATURES)
            listed = {i.get("id") for i in self.guest_list(visitor, problems)}
            missing = [erc for erc, item_id in item_ids if item_id not in listed]
            if missing:
                problems.append(f"a guest does not find items {missing} in the Space's list of approved items")
            for erc, item_id in item_ids:
                status, read = visitor.get(f"{rest}/{item_id}")
                if status != 200:
                    problems.append(f"a guest cannot read item '{erc}' (HTTP {status})")
                elif self.kind == "file" and not ((read.get(FILE_FIELD) or {}).get("link") or {}).get("href"):
                    problems.append(f"a guest gets no download link for item '{erc}'")
        # As the people the demo shows the items to (checkAs): each item is readable, as pages read it.

        def probe(client, user):
            for erc, item_id in item_ids:
                status, _ = client.get(f"{rest}/{item_id}")
                if status != 200:
                    return False, f"item '{erc}': HTTP {status}"
            return True, f"{len(item_ids)} item(s)"

        problems += personas.run(self.liferay, self.data.get("checkAs"), probe, "the items")
        return problems


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", help="the content file (liferay/content/<structure-erc>/content.json)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="validate the file offline, without Liferay")
    mode.add_argument("--verify", action="store_true", help="compare Liferay with the file and write nothing")
    args = parser.parse_args()
    path = Path(args.file)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        sys.exit(f"Error: cannot read {args.file}: {error}")
    problems = validate(data, path.parent)
    if problems:
        print(f"Error: {args.file} has {len(problems)} problem(s):")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    erc = data["structure"]["erc"]
    if args.check:
        print(
            f"OK: {args.file} is valid (structure '{erc}', {len(data.get('items') or [])} item(s)). Liferay was not contacted."
        )
        return
    deployer = Deployer(Liferay(), data, path.parent)
    if data.get("guestView") is True and guest.space_is_closed(deployer.liferay, data["space"]):
        sys.exit(
            f"Error: [liferay-content.no-guest-view-in-closed-space] space '{data['space']}' is closed to signed-in "
            "users without a role (signedInView false in its site file), and Liferay gives signed-in users every Guest "
            "permission: guestView true would show this structure's items to all of them. Remove guestView, or open "
            "the Space in its site file."
        )
    items = len(data.get("items") or [])
    if args.verify:
        problems = deployer.read_for_verify() or deployer.verify()
    else:
        deployer.deploy_structure()
        deployer.deploy_items()
        deployer.deploy_guest_rule()
        problems = deployer.verify()
    if problems:
        heading = "differs from the file" if args.verify else "was sent but does not match the file"
        print(f"Error: structure '{erc}' with its items {heading} in {len(problems)} point(s):")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    checked = personas.report(data.get("checkAs"))
    if args.verify:
        print(
            f"Structure '{erc}' and {items} item(s) in space '{data['space']}' match {args.file}"
            + (f" ({checked})" if checked else "")
            + ". Nothing was changed."
        )
        return
    print(f"Structure '{erc}' and {items} item(s) deployed and verified" + (f" ({checked})." if checked else "."))
    print(
        f"Items open at: /web/<site>/{data['structure']['urlSeparator']}/<space friendly URL>/<item URL title> "
        "on sites connected to the Space that have a display page template for the structure."
    )


if __name__ == "__main__":
    main()
