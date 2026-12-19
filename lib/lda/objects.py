"""Rules and checks for object definition files and entries files (skill liferay-objects, #247).

Both scripts of the skill use this module: create-object-definition.py validates a definition file with
validate_definition(), deploy_entries.py validates an entries file against it with validate_entries(). Every rule
here was checked live on 2026.Q4.3 (see the skill's references); a rule exists because Liferay rejects the value
with an unclear message, answers HTTP 500, or accepts it and leaves something that does not work.
"""

import datetime
import re
import time
from pathlib import Path

DEFINITIONS = "/o/object-admin/v1.0/object-definitions"
RELATIONSHIPS = "/o/object-admin/v1.0/object-relationships"
PICKLISTS = "/o/headless-admin-list-type/v1.0/list-type-definitions"
WORKFLOW = "/o/headless-admin-workflow/v1.0"

ERC = re.compile(r"^[A-Z][A-Z0-9_]*$")
ENTRY_ERC = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
OBJECT_NAME = re.compile(r"^[A-Z][A-Za-z0-9]*$")
FIELD_NAME = re.compile(r"^[a-z][A-Za-z0-9]*$")
PICKLIST_KEY = re.compile(r"^[A-Za-z0-9]{1,75}$")
LANGUAGE = re.compile(r"^[a-z]{2,3}_[A-Z]{2}$")
SEPARATOR = re.compile(r"^[a-z0-9][a-z0-9-]*$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
DATE_TIME = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?Z$")
PHONE = re.compile(r"^\+[1-9]\d{6,14}$")

# Business types LDA builds. Liferay derives the database type from each one and ignores a DBType that is sent.
BUSINESS_TYPES = {
    "Text",
    "LongText",
    "RichText",
    "Integer",
    "LongInteger",
    "Decimal",
    "PrecisionDecimal",
    "Date",
    "DateTime",
    "Boolean",
    "Picklist",
    "MultiselectPicklist",
    "Attachment",
    "AutoIncrement",
    "EmailAddress",
    "PhoneNumber",
}
NOT_BUILT = {
    "Relationship": "declare it in 'objectRelationships'; Liferay adds the relationship field itself",
    "Encrypted": "it needs an encryption algorithm and key in the server's portal properties",
    "Formula": "LDA does not build formula fields",
    "Aggregation": "LDA does not build aggregation fields",
    "Assignee": "LDA does not build assignee fields",
    "Location": "LDA does not build location fields",
}
# Refused by Liferay (live) or listed as reserved in Liferay's documentation.
RESERVED = {
    "actions",
    "companyId",
    "createDate",
    "creator",
    "dateCreated",
    "dateModified",
    "displayDate",
    "expirationDate",
    "externalReferenceCode",
    "groupId",
    "id",
    "keywords",
    "lastPublishDate",
    "modifiedDate",
    "mvccVersion",
    "objectDefinitionId",
    "objectEntryId",
    "reviewDate",
    "status",
    "statusByUserId",
    "statusByUserName",
    "statusDate",
    "taxonomyCategoryIds",
    "userEmailAddress",
    "userFirstName",
    "userId",
    "userLastName",
    "userName",
    "uuid",
}
FILE_SOURCES = {"documentsAndMedia", "userComputerToDocumentsAndMedia", "userComputerToCMSBasicDocument"}
TIME_STORAGE = {"convertToUTC", "useInputAsEntered"}
RELATIONSHIP_TYPES = {"oneToMany", "manyToMany"}
DELETION_TYPES = {"cascade", "disassociate", "prevent"}
SCOPES = {"company", "site"}
TEXT_LIMIT = 280
INT_RANGE = (-(2**31), 2**31 - 1)
# The expression builder's regex function is match(field, "regex"); matches( is a syntax error (2026.Q4.3, #288).
DDM_MATCHES = re.compile(r"\bmatches\s*\(")

# Root properties of Liferay's payload that a definition file may set, and LDA's own keys.
DEFINITION_KEYS = {
    "externalReferenceCode",
    "name",
    "label",
    "pluralLabel",
    "scope",
    "panelCategoryKey",
    "titleObjectFieldName",
    "friendlyURLSeparator",
    "objectFields",
    "objectRelationships",
    "objectValidationRules",
    "accountEntryRestricted",
    "accountEntryRestrictedObjectFieldName",
    "enableCategorization",
    "enableComments",
    "enableLocalization",
    "enableObjectEntryHistory",
    "enableObjectEntryDraft",
    "active",
    "portlet",
}
LDA_KEYS = {"picklists", "workflow", "workflowSites", "guestView", "guestAdd"}
FIELD_KEYS = {
    "name",
    "label",
    "businessType",
    "required",
    "indexed",
    "indexedAsKeyword",
    "localized",
    "defaultValue",
    "listTypeDefinitionExternalReferenceCode",
    "objectFieldSettings",
    "externalReferenceCode",
}
RELATIONSHIP_KEYS = {
    "name",
    "label",
    "type",
    "deletionType",
    "objectDefinitionExternalReferenceCode1",
    "objectDefinitionExternalReferenceCode2",
}
# Definition properties the scripts change on an existing object and compare when verifying.
UPDATABLE = ("label", "pluralLabel", "titleObjectFieldName", "panelCategoryKey")
# Feature switches the scripts set after creating the object and compare when verifying: Liferay's create call drops
# some of them (enableObjectEntryHistory read back false on 2026.Q4.3, #288). Each maps to the value a file that
# leaves it out gets, or None when the script then keeps Liferay's value. The object's widget ("Show widget in page
# builder") is off unless the file asks for it: its UI is not good enough for a demo (#308, #342).
FLAGS = {
    "enableCategorization": None,
    "enableComments": None,
    "enableObjectEntryHistory": None,
    "portlet": False,
}


class Problems(list):
    def add(self, where, message):
        self.append(f"{where}: {message}")


def settings(field):
    """A field's objectFieldSettings as a dict of name -> value (as Liferay or the file gives them)."""
    return {s.get("name"): s.get("value") for s in field.get("objectFieldSettings") or [] if isinstance(s, dict)}


def wanted_flags(data):
    """flag -> the value the object must have: the file's, or the default of a flag the file leaves out."""
    wanted = {flag: data[flag] for flag in FLAGS if flag in data}
    wanted.update({flag: default for flag, default in FLAGS.items() if flag not in data and default is not None})
    return wanted


def flag_differences(data, stored):
    """flag -> wanted value, for each feature switch the stored definition does not have as the file wants."""
    return {flag: want for flag, want in wanted_flags(data).items() if bool(stored.get(flag)) != want}


def same_setting(expected, stored):
    return str(expected).strip().lower() == str(stored).strip().lower()


def localized(value, where, problems):
    if not isinstance(value, dict) or not value:
        problems.add(where, 'must be a map of translations such as {"en_US": "Support Ticket"}')
        return
    for language, text in value.items():
        if not LANGUAGE.match(str(language)):
            problems.add(where, f"'{language}' must be a language id such as 'en_US' (underscore)")
        if not isinstance(text, str) or not text.strip():
            problems.add(where, f"the {language} text must not be empty")


def picklist_keys(definition):
    """picklist ERC -> set of keys, from the definition file's own picklists."""
    keys = {}
    for picklist in definition.get("picklists") or []:
        if isinstance(picklist, dict) and isinstance(picklist.get("externalReferenceCode"), str):
            keys[picklist["externalReferenceCode"]] = {
                i.get("key") for i in picklist.get("listTypeEntries") or [] if isinstance(i, dict)
            }
    return keys


def validate_definition(data):
    """Problems in a definition file, found without Liferay."""
    problems = Problems()
    if not isinstance(data, dict):
        problems.add("file", "must be a JSON object")
        return problems
    for key in data:
        if key == "DBType":
            continue
        if key not in DEFINITION_KEYS | LDA_KEYS:
            problems.add("file", f"unknown property '{key}' (LDA builds {sorted(DEFINITION_KEYS | LDA_KEYS)})")
    erc = data.get("externalReferenceCode")
    if not isinstance(erc, str) or not ERC.match(erc) or erc.startswith("L_"):
        problems.add(
            "externalReferenceCode",
            "[liferay-objects.erc-format] must be uppercase letters, digits and '_' (e.g. ACME_TICKET); 'L_' is Liferay's",
        )
    if not isinstance(data.get("name"), str) or not OBJECT_NAME.match(data["name"]):
        problems.add(
            "name",
            "[liferay-objects.object-name] must be CamelCase letters and digits starting with a capital (e.g. AcmeTicket)",
        )
    localized(data.get("label"), "label", problems)
    localized(data.get("pluralLabel"), "pluralLabel", problems)
    scope = data.get("scope", "company")
    if scope not in SCOPES:
        problems.add("scope", f"must be one of {sorted(SCOPES)}")
    separator = data.get("friendlyURLSeparator")
    if separator is not None and (not isinstance(separator, str) or not SEPARATOR.match(separator)):
        problems.add(
            "friendlyURLSeparator",
            "[liferay-objects.url-separator-format] must be lowercase letters, digits and '-' (Liferay lowercases it)",
        )
    for key in ("guestView", "guestAdd", "enableLocalization", "enableObjectEntryDraft", *FLAGS):
        if not isinstance(data.get(key, False), bool):
            problems.add(key, "must be true or false")
    if data.get("active", True) is not True:
        problems.add("active", "must be true (an inactive object has no API and no entries)")

    file_keys = validate_picklists(data.get("picklists"), problems)

    fields = data.get("objectFields")
    names = set()
    if not isinstance(fields, list) or not fields:
        problems.add("objectFields", "must list at least one field")
        fields = []
    for index, field in enumerate(fields):
        name = validate_field(field, f"objectFields[{index}]", file_keys, problems)
        if name in names:
            problems.add(f"objectFields[{index}].name", f"'{name}' is defined twice")
        names.add(name)
    title = data.get("titleObjectFieldName")
    if title is not None and title not in names:
        problems.add("titleObjectFieldName", f"'{title}' is not one of the object's fields")

    for index, relationship in enumerate(data.get("objectRelationships") or []):
        validate_relationship(relationship, f"objectRelationships[{index}]", erc, problems)
    restricted = data.get("accountEntryRestricted", False)
    if not isinstance(restricted, bool):
        problems.add("accountEntryRestricted", "must be true or false")
    elif restricted and not any(
        isinstance(r, dict)
        and r.get("objectDefinitionExternalReferenceCode1") == "L_ACCOUNT"
        and r.get("objectDefinitionExternalReferenceCode2") == erc
        and r.get("type") == "oneToMany"
        for r in data.get("objectRelationships") or []
    ):
        problems.add(
            "accountEntryRestricted",
            "[liferay-objects.account-restriction-relationship] needs a oneToMany relationship from L_ACCOUNT to this object in 'objectRelationships'",
        )
    if "accountEntryRestrictedObjectFieldName" in data:
        problems.add("accountEntryRestrictedObjectFieldName", "leave it out: the script takes it from the relationship")
    for index, rule in enumerate(data.get("objectValidationRules") or []):
        where = f"objectValidationRules[{index}]"
        if not isinstance(rule, dict):
            problems.add(where, "must be an object")
            continue
        localized(rule.get("name"), f"{where}.name", problems)
        localized(rule.get("errorLabel"), f"{where}.errorLabel", problems)
        if rule.get("engine") != "ddm":
            problems.add(f"{where}.engine", "must be 'ddm' (expression builder; Groovy needs the script console)")
        if not isinstance(rule.get("script"), str) or not rule["script"].strip():
            problems.add(f"{where}.script", "must be the condition entries must meet, e.g. 'amount <= 10000'")
        elif rule.get("engine") == "ddm" and DDM_MATCHES.search(rule["script"]):
            problems.add(
                f"{where}.script",
                "[liferay-objects.ddm-regex-match] write match(field, \"regex\"): Liferay answers 'Syntax Error' to matches(",
            )

    workflow = data.get("workflow")
    if workflow is not None and (not isinstance(workflow, str) or not workflow.strip()):
        problems.add("workflow", "must be the name of a workflow definition, e.g. 'Single Approver'")
    sites = data.get("workflowSites")
    if workflow and scope == "site":
        if not isinstance(sites, list) or not sites or not all(isinstance(s, str) and s for s in sites):
            problems.add("workflowSites", "a site-scoped object with a workflow must list the site ERCs to link it in")
    elif sites is not None:
        problems.add("workflowSites", "only a site-scoped object with a workflow has workflow sites")
    return problems


def validate_picklists(picklists, problems):
    if picklists is None:
        return {}
    if not isinstance(picklists, list):
        problems.add("picklists", "must be a list")
        return {}
    keys = {}
    for index, picklist in enumerate(picklists):
        where = f"picklists[{index}]"
        if not isinstance(picklist, dict):
            problems.add(where, "must be an object")
            continue
        for key in picklist:
            if key not in {"externalReferenceCode", "name_i18n", "listTypeEntries"}:
                problems.add(where, f"unknown property '{key}'")
        erc = picklist.get("externalReferenceCode")
        if not isinstance(erc, str) or not ERC.match(erc):
            problems.add(f"{where}.externalReferenceCode", "must be uppercase letters, digits and '_'")
        localized(picklist.get("name_i18n"), f"{where}.name_i18n", problems)
        items = picklist.get("listTypeEntries")
        if not isinstance(items, list) or not items:
            problems.add(f"{where}.listTypeEntries", "must list at least one item")
            items = []
        seen = set()
        for i, item in enumerate(items):
            here = f"{where}.listTypeEntries[{i}]"
            if not isinstance(item, dict) or set(item) - {"key", "name_i18n"}:
                problems.add(here, 'must be {"key": "inReview", "name_i18n": {"en_US": "In Review"}}')
                continue
            key = item.get("key")
            if not isinstance(key, str) or not PICKLIST_KEY.match(key):
                problems.add(
                    f"{here}.key",
                    f"[liferay-objects.picklist-keys] {key!r}: only ASCII letters and digits, at most 75 (Liferay answers HTTP 500 to '_', '-', '.')",
                )
            elif key in seen:
                problems.add(f"{here}.key", f"'{key}' is listed twice")
            seen.add(key)
            localized(item.get("name_i18n"), f"{here}.name_i18n", problems)
        if isinstance(erc, str):
            keys[erc] = seen
    return keys


def validate_field(field, where, file_keys, problems):
    if not isinstance(field, dict):
        problems.add(where, "must be an object")
        return None
    for key in field:
        if key == "DBType":
            problems.add(f"{where}.DBType", "leave it out: Liferay derives it from businessType and ignores it")
        elif key not in FIELD_KEYS:
            problems.add(where, f"unknown property '{key}'")
    name = field.get("name")
    if not isinstance(name, str) or not FIELD_NAME.match(name):
        problems.add(
            f"{where}.name",
            f"[liferay-objects.field-name-format] {name!r}: must start with a lowercase letter, then letters and digits only",
        )
    elif name in RESERVED:
        problems.add(
            f"{where}.name",
            f"[liferay-objects.reserved-field-names] '{name}' is reserved by Liferay; choose another name",
        )
    localized(field.get("label"), f"{where}.label", problems)
    kind = field.get("businessType")
    if kind in NOT_BUILT:
        problems.add(f"{where}.businessType", f"[liferay-objects.unbuilt-field-types] {kind}: {NOT_BUILT[kind]}")
        return name
    if kind not in BUSINESS_TYPES:
        problems.add(f"{where}.businessType", f"{kind!r} is not one of {sorted(BUSINESS_TYPES)}")
        return name
    for key in ("required", "indexed", "indexedAsKeyword", "localized"):
        if key in field and not isinstance(field[key], bool):
            problems.add(f"{where}.{key}", "must be true or false")
    raw = field.get("objectFieldSettings", [])
    if not isinstance(raw, list) or not all(isinstance(s, dict) and set(s) == {"name", "value"} for s in raw):
        problems.add(f"{where}.objectFieldSettings", 'must be a list of {"name": ..., "value": ...}')
        raw = []
    found = settings(field)
    required = field.get("required") is True
    if kind == "Boolean" and required:
        problems.add(
            f"{where}.required",
            "[liferay-objects.boolean-not-required] a required Boolean refuses every entry with false; leave it optional",
        )
    if kind == "AutoIncrement":
        if required:
            problems.add(
                f"{where}.required",
                "[liferay-objects.autoincrement-not-required] an AutoIncrement field cannot be required (Liferay answers HTTP 500)",
            )
        if not str(found.get("initialValue", "")).isdigit():
            problems.add(
                f"{where}.objectFieldSettings",
                "[liferay-objects.autoincrement-initial-value] an AutoIncrement field needs 'initialValue' (digits)",
            )
    if kind == "DateTime" and found.get("timeStorage") not in TIME_STORAGE:
        problems.add(
            f"{where}.objectFieldSettings",
            f"[liferay-objects.datetime-time-storage] a DateTime field needs 'timeStorage': one of {sorted(TIME_STORAGE)}",
        )
    if kind == "PhoneNumber":
        source = found.get("countrySource")
        if source not in ("definedByUser", "fixed"):
            problems.add(
                f"{where}.objectFieldSettings",
                "[liferay-objects.phone-country-source] a PhoneNumber field needs 'countrySource': definedByUser or fixed",
            )
        elif source == "fixed" and not found.get("country"):
            problems.add(
                f"{where}.objectFieldSettings",
                "[liferay-objects.phone-country-source] countrySource 'fixed' needs 'country' (e.g. DE)",
            )
    if kind == "Attachment":
        if "showFilesInDocumentsAndMedia" in found:
            problems.add(f"{where}.objectFieldSettings", "'showFilesInDocumentsAndMedia' is now 'showFilesInLibrary'")
        if found.get("fileSource") not in FILE_SOURCES:
            problems.add(
                f"{where}.objectFieldSettings",
                f"[liferay-objects.attachment-settings] fileSource must be one of {sorted(FILE_SOURCES)} ('userComputer' is refused); "
                "only userComputerToDocumentsAndMedia lets visitors upload through a page form",
            )
        for setting in ("acceptedFileExtensions", "maximumFileSize"):
            if setting not in found:
                problems.add(
                    f"{where}.objectFieldSettings",
                    f"[liferay-objects.attachment-settings] an Attachment field needs '{setting}'",
                )
        if field.get("indexed"):
            problems.add(
                f"{where}.indexed",
                "[liferay-objects.attachment-not-searchable] an Attachment field cannot be searched; set indexed to false",
            )
    if kind in ("Picklist", "MultiselectPicklist"):
        picklist = field.get("listTypeDefinitionExternalReferenceCode")
        if not isinstance(picklist, str) or not picklist:
            problems.add(f"{where}.listTypeDefinitionExternalReferenceCode", "a picklist field needs its picklist ERC")
        default = field.get("defaultValue")
        if default is not None and picklist in file_keys and default not in file_keys[picklist]:
            problems.add(
                f"{where}.defaultValue",
                f"[liferay-objects.picklist-default] '{default}' is not a key of picklist {picklist}",
            )
    elif "listTypeDefinitionExternalReferenceCode" in field:
        problems.add(f"{where}.listTypeDefinitionExternalReferenceCode", "only picklist fields have a picklist")
    if field.get("localized") and kind not in ("Text", "LongText", "RichText"):
        problems.add(
            f"{where}.localized",
            "[liferay-objects.translated-text-fields] only Text, LongText and RichText fields can be translated",
        )
    return name


def validate_relationship(relationship, where, own_erc, problems):
    if not isinstance(relationship, dict):
        problems.add(where, "must be an object")
        return
    for key in relationship:
        if key not in RELATIONSHIP_KEYS:
            problems.add(where, f"unknown property '{key}'")
    if not isinstance(relationship.get("name"), str) or not FIELD_NAME.match(relationship["name"]):
        problems.add(f"{where}.name", "must be camelCase letters and digits, e.g. categoryTickets")
    localized(relationship.get("label"), f"{where}.label", problems)
    if relationship.get("type") not in RELATIONSHIP_TYPES:
        problems.add(f"{where}.type", f"must be one of {sorted(RELATIONSHIP_TYPES)}")
    if relationship.get("deletionType", "cascade") not in DELETION_TYPES:
        problems.add(f"{where}.deletionType", f"must be one of {sorted(DELETION_TYPES)}")
    parent = relationship.get("objectDefinitionExternalReferenceCode1", own_erc)
    child = relationship.get("objectDefinitionExternalReferenceCode2")
    for key, value in (("1", parent), ("2", child)):
        if not isinstance(value, str) or not value:
            problems.add(f"{where}.objectDefinitionExternalReferenceCode{key}", "must be an object ERC")
    if own_erc not in (parent, child):
        problems.add(where, f"one side must be this object ({own_erc})")


def relationship_ends(relationship, own_erc):
    """(parent ERC, child ERC): side 1 defaults to the object of the file."""
    return relationship.get("objectDefinitionExternalReferenceCode1", own_erc), relationship[
        "objectDefinitionExternalReferenceCode2"
    ]


# ---- entries ---------------------------------------------------------------------------------------------------


def validate_entries(data, definition, base_dir):
    """Problems in an entries file, checked against the object's definition file (without Liferay)."""
    problems = Problems()
    if not isinstance(data, dict):
        problems.add("file", "must be a JSON object")
        return problems
    for key in data:
        if key not in {"object", "site", "entries"}:
            problems.add("file", f"unknown property '{key}'")
    erc = definition.get("externalReferenceCode")
    if data.get("object") != erc:
        problems.add("object", f"must be the ERC of the definition next to it ({erc})")
    if definition.get("scope", "company") == "site":
        if not isinstance(data.get("site"), str) or not data["site"]:
            problems.add("site", "a site-scoped object's entries need the site ERC they belong to")
    elif "site" in data:
        problems.add("site", "only entries of a site-scoped object belong to a site")
    entries = data.get("entries")
    if not isinstance(entries, list) or not entries:
        problems.add("entries", "must list at least one entry")
        return problems
    fields = {f.get("name"): f for f in definition.get("objectFields") or [] if isinstance(f, dict)}
    keys = picklist_keys(definition)
    seen = set()
    for index, entry in enumerate(entries):
        where = f"entries[{index}]"
        if not isinstance(entry, dict):
            problems.add(where, "must be an object")
            continue
        for key in entry:
            if key not in {"erc", "values", "parents", "links", "owner", "transitions", "status"}:
                problems.add(where, f"unknown property '{key}'")
        entry_erc = entry.get("erc")
        if not isinstance(entry_erc, str) or not ENTRY_ERC.match(entry_erc):
            problems.add(f"{where}.erc", "must be the entry's ERC (letters, digits, '_', '.', '-')")
        elif entry_erc in seen:
            problems.add(f"{where}.erc", f"'{entry_erc}' is listed twice")
        seen.add(entry_erc)
        where = f"entries[{index}] ({entry_erc})"
        values = entry.get("values", {})
        if not isinstance(values, dict):
            problems.add(f"{where}.values", "must be an object of field values")
            values = {}
        for name, value in values.items():
            field = fields.get(name)
            if field is None:
                problems.add(f"{where}.values.{name}", "is not a field of the object (parents go into 'parents')")
                continue
            check_value(field, value, keys, base_dir, f"{where}.values.{name}", problems)
        for name, field in fields.items():
            if field.get("required") and field.get("businessType") != "AutoIncrement" and name not in values:
                problems.add(f"{where}.values", f"required field '{name}' is missing")
        for key in ("parents", "links"):
            refs = entry.get(key, {})
            if not isinstance(refs, dict):
                problems.add(f"{where}.{key}", "must map relationship names to ERCs")
                continue
            for relationship, value in refs.items():
                if not isinstance(relationship, str) or not FIELD_NAME.match(relationship):
                    problems.add(f"{where}.{key}", f"{relationship!r} must be a relationship name")
                ok = isinstance(value, str) and value if key == "parents" else _erc_list(value)
                if not ok:
                    expected = "the parent entry's ERC" if key == "parents" else "a list of related entries' ERCs"
                    problems.add(f"{where}.{key}.{relationship}", f"must be {expected}")
        owner = entry.get("owner")
        if owner is not None and (not isinstance(owner, str) or "@" not in owner):
            problems.add(f"{where}.owner", "must be a demo user's email address")
        transitions = entry.get("transitions", [])
        if not _name_list(transitions):
            problems.add(f"{where}.transitions", "must be a list of transition names, e.g. ['approve']")
        status = entry.get("status")
        if status is not None and status not in ("approved", "pending", "denied"):
            problems.add(f"{where}.status", "must be approved, pending or denied")
        if (transitions or status) and not definition.get("workflow"):
            problems.add(
                where, "'transitions' and 'status' need a workflow on the object ('workflow' in the definition)"
            )
    return problems


def _erc_list(value):
    return isinstance(value, list) and value and all(isinstance(v, str) and v for v in value)


def _name_list(value):
    return isinstance(value, list) and all(isinstance(v, str) and v for v in value)


def check_value(field, value, keys, base_dir, where, problems):
    kind = field.get("businessType")
    if field.get("localized") and isinstance(value, dict):
        for language, text in value.items():
            if not LANGUAGE.match(str(language)):
                problems.add(where, f"'{language}' must be a language id such as 'en_US'")
            check_value(dict(field, localized=False), text, keys, base_dir, f"{where}.{language}", problems)
        return
    if kind in ("Text", "LongText", "RichText", "EmailAddress", "PhoneNumber"):
        if not isinstance(value, str):
            problems.add(where, "must be text")
        elif kind == "Text" and len(value) > TEXT_LIMIT:
            problems.add(
                where,
                f"[liferay-objects.text-max-length] has {len(value)} characters; a Text field holds at most {TEXT_LIMIT} (use LongText)",
            )
        elif kind == "EmailAddress" and "@" not in value:
            problems.add(where, "must be an email address")
        elif kind == "PhoneNumber" and not PHONE.match(value):
            problems.add(where, f"{value!r}: write it as Liferay stores it, in E.164 form such as '+49401234567'")
    elif kind in ("Integer", "LongInteger"):
        if not isinstance(value, int) or isinstance(value, bool):
            problems.add(where, "must be a whole number")
        elif kind == "Integer" and not INT_RANGE[0] <= value <= INT_RANGE[1]:
            problems.add(where, "is too large for an Integer field (use LongInteger)")
    elif kind in ("Decimal", "PrecisionDecimal"):
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            problems.add(where, "must be a number")
    elif kind == "Date":
        if not (isinstance(value, str) and DATE.match(value) and _is_date(value)):
            problems.add(where, "must be a date like '2027-03-15'")
    elif kind == "DateTime":
        if not (isinstance(value, str) and DATE_TIME.match(value) and _is_date(value[:10])):
            problems.add(where, "must be a UTC date-time like '2027-03-15T09:30:00Z'")
    elif kind == "Boolean":
        if not isinstance(value, bool):
            problems.add(where, "must be true or false")
    elif kind == "Picklist":
        _check_keys(field, [value] if isinstance(value, str) else None, keys, where, problems)
    elif kind == "MultiselectPicklist":
        _check_keys(field, value if _name_list(value) and value else None, keys, where, problems)
    elif kind == "Attachment":
        extensions = {
            e.strip().lower().lstrip(".")
            for e in str(settings(field).get("acceptedFileExtensions", "")).split(",")
            if e.strip()
        }
        if not isinstance(value, str) or not value:
            problems.add(where, "must be a file path relative to the entries file")
        elif not (Path(base_dir) / value).is_file():
            problems.add(where, f"file {value} not found next to the entries file")
        elif "*" not in extensions and Path(value).suffix.lower().lstrip(".") not in extensions:
            problems.add(where, f"{value}: the field accepts only {sorted(extensions)}")
    elif kind == "AutoIncrement":
        problems.add(
            where,
            "[liferay-objects.no-autoincrement-values] Liferay numbers AutoIncrement fields itself; leave the value out",
        )


def _check_keys(field, values, keys, where, problems):
    if values is None:
        problems.add(where, "must be a picklist key" + ("s (a list)" if field["businessType"] != "Picklist" else ""))
        return
    known = keys.get(field.get("listTypeDefinitionExternalReferenceCode"))
    for value in values:
        if known is not None and value not in known:
            problems.add(
                where, f"'{value}' is not a key of picklist {field['listTypeDefinitionExternalReferenceCode']}"
            )


def _is_date(text):
    try:
        datetime.date.fromisoformat(text)
        return True
    except ValueError:
        return False


# ---- comparing stored values ----------------------------------------------------------------------------------


def stored_matches(field, expected, stored):
    """Whether the value Liferay returns for a field is the value the entries file gives (attachments excluded)."""
    kind = field.get("businessType")
    if field.get("localized") and isinstance(expected, dict):
        return True  # compared per language through <name>_i18n by the caller
    if kind == "Picklist":
        return (stored or {}).get("key") == expected if isinstance(stored, dict) else stored == expected
    if kind == "MultiselectPicklist":
        got = {(s or {}).get("key") if isinstance(s, dict) else s for s in stored or []}
        return got == set(expected)
    if kind == "Date":
        return isinstance(stored, str) and stored[:10] == expected
    if kind == "DateTime":
        return isinstance(stored, str) and stored[:16] == expected[:16]
    if kind in ("Decimal", "PrecisionDecimal"):
        try:
            return abs(float(stored) - float(expected)) < 1e-9
        except (TypeError, ValueError):
            return False
    if kind == "EmailAddress":
        return isinstance(stored, str) and stored.lower() == expected.lower()
    return stored == expected


def relationship_field(definition, relationship):
    """The child's relationship field for a one-to-many relationship (r_<name>_c_<parent>Id), or None."""
    prefix = f"r_{relationship}_"
    for field in definition.get("objectFields") or []:
        name = field.get("name", "")
        if field.get("businessType") == "Relationship" and name.startswith(prefix) and name.endswith("Id"):
            return name
    return None


# ---- workflow ---------------------------------------------------------------------------------------------------


class WorkflowError(Exception):
    pass


def take_transition(liferay, erc, entry_id, transition, attempts=15):
    """Takes a workflow transition on an entry's open task as the calling user (the admin); returns a report line.

    The task is found through the task search by the entry's id (the task's objectReviewed.id); the search reads
    the search index, which lags a few seconds behind a new or updated entry. In a parallel review (a fork) the
    entry has several open tasks at once: the one that offers the transition is taken."""
    items = None
    for attempt in range(attempts):
        status, data = liferay.request(
            "POST", f"{WORKFLOW}/workflow-tasks?pageSize=20", {"assetPrimaryKeys": [entry_id], "completed": False}
        )
        items = data.get("items") if status == 200 and isinstance(data, dict) else None
        if items:
            break
        if attempt < attempts - 1:
            time.sleep(2)
    if not items:
        raise WorkflowError(
            f"entry '{erc}' has no open workflow task, so '{transition}' cannot be taken; "
            "is the object's workflow linked (run its definition file)?"
        )
    task = choose_task(liferay, items, transition) if len(items) > 1 else items[0]
    if task is None:
        raise WorkflowError(
            f"entry '{erc}': none of its open tasks ({', '.join(t['name'] for t in items)}) offers '{transition}'"
        )
    status, data = liferay.request("POST", f"{WORKFLOW}/workflow-tasks/{task['id']}/assign-to-me", {})
    if status != 200:
        raise WorkflowError(f"entry '{erc}': cannot assign task '{task['name']}' to the admin (HTTP {status})")
    status, data = liferay.request(
        "POST",
        f"{WORKFLOW}/workflow-tasks/{task['id']}/change-transition",
        {"transitionName": transition, "comment": "Demo data"},
    )
    if status != 200:
        detail = data.get("title") if isinstance(data, dict) else data
        raise WorkflowError(
            f"entry '{erc}': transition '{transition}' from task '{task['name']}' was refused (HTTP {status}): {detail}"
        )
    return f"Entry '{erc}': {task['name']} -> {transition}."


def choose_task(liferay, tasks, transition):
    """The open task that offers a transition, by the task names Liferay's next-transitions lists (None if none)."""
    status, data = liferay.request(
        "POST", f"{WORKFLOW}/workflow-tasks/next-transitions", {"workflowTaskIds": [t["id"] for t in tasks]}
    )
    offering = set()
    for group in (data or {}).get("workflowTaskTransitions") or [] if status == 200 else []:
        if any(t.get("name") == transition for t in group.get("transitions") or []):
            offering.add(group.get("workflowTaskName"))
    return next((t for t in tasks if t["name"] in offering), None)
