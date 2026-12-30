#!/usr/bin/env python3
"""
Creates or updates one Liferay Data Set (table, list and card views over a REST collection) from a data
set file, then verifies it.

  python <skill_dir>/scripts/deploy_data_set.py liferay/data-sets/<slug>/data-set.json           Deploy and verify.
  python <skill_dir>/scripts/deploy_data_set.py liferay/data-sets/<slug>/data-set.json --check   Validate offline.
  python <skill_dir>/scripts/deploy_data_set.py liferay/data-sets/<slug>/data-set.json --verify  Compare, write nothing.

Run it from the workspace root. The file format is documented in references/DATA_SET_FILE_REFERENCE.md.
The data set and its columns, views, filters, sorts and actions are matched by external reference code;
children the file no longer lists are deleted, so the result always matches the file. --verify reads the data set
back and compares it with the file in the same way the deploy run checks its result, without writing to Liferay.
"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import personas
from lda.languages import by_language_id
from lda.rest import Liferay, error_text, quote

DATA_SETS = "/o/data-set-admin/data-sets"
OBJECTS = "/o/object-admin/v1.0/object-definitions"
ERC = re.compile(r"^[A-Z][A-Z0-9_]*$")
FIELD = re.compile(r"^[A-Za-z_][A-Za-z0-9_.]*$")
LANGUAGE = re.compile(r"^[a-z]{2,3}-[A-Z]{2}$")
VIEWS = ["table", "list", "cards"]
SLOTS = ["title", "description", "image", "symbol"]
RENDERERS = [
    "default",
    "label",
    "date",
    "dateTime",
    "boolean",
    "status",
    "link",
    "image",
    "actionLink",
    "quantitySelector",
]
TARGETS = ["link", "modal", "sidePanel"]
# List and card slots show a field's REST value as text: Liferay applies no renderer there (rendererName on the
# section is stored but ignored, 2026.Q4.3, #528). Dates show as ISO strings, booleans as nothing, and a picklist's
# {key, name} object breaks the whole data set (React error #31).
RAW_SLOT_TYPES = {
    "Date": "shows as an ISO string such as 2027-01-15T00:00:00.000Z",
    "DateTime": "shows as an ISO string such as 2026-12-20T17:58:56Z",
    "Boolean": "shows nothing",
    "Picklist": "breaks the whole data set (its value is a {key, name} object)",
    "MultiselectPicklist": "breaks the whole data set (its value is a list of {key, name} objects)",
    "Object": "breaks the whole data set (its value is an object, not text); use one of its fields, e.g. "
    "'status.label' or 'creator.name'",
}
RAW_SLOT_SYSTEM_FIELDS = {
    "dateCreated": "DateTime",
    "dateModified": "DateTime",
    "datePublished": "DateTime",
    "status": "Object",
    "creator": "Object",
}
CHILDREN = ["TableSections", "ListSections", "CardsSections", "SelectionFilters", "DateFilters", "Sorts", "Actions"]
CHILD_NAMES = {
    "TableSections": "column",
    "ListSections": "list slot",
    "CardsSections": "card slot",
    "SelectionFilters": "selection filter",
    "DateFilters": "date filter",
    "Sorts": "sort",
    "Actions": "action",
}
NESTED = "?nestedFields=" + ",".join(f"dataSetToDataSet{k}" for k in CHILDREN)


def slug(value):
    return re.sub(r"[^A-Z0-9]+", "_", str(value).upper()).strip("_")


def i18n(value):
    """Child labels: a string (default language) or a map per language -> Liferay's {en_US: ...}."""
    if isinstance(value, str):
        return {"en_US": value}
    return by_language_id(value)


def label_problems(value, where):
    if isinstance(value, str) and value.strip():
        return []
    if isinstance(value, dict) and value and all(isinstance(k, str) and LANGUAGE.match(k) for k in value):
        return []
    return [
        f'{where}: a label is required (a string or a map such as {{"en-US": "..."}}); without one Liferay hides or breaks the element'
    ]


def validate(data):
    p = []
    if not isinstance(data, dict):
        return ["file: must be a JSON object"]
    allowed = {
        "erc",
        "label",
        "description",
        "source",
        "defaultView",
        "itemsPerPage",
        "itemsPerPageOptions",
        "search",
        "searchAsYouType",
        "hideManagementBarWhenEmpty",
        "fixedFilter",
        "columns",
        "list",
        "cards",
        "filters",
        "sorts",
        "actions",
        "creationActions",
        "checkAs",
    }
    for key in data:
        if key not in allowed:
            p.append(f"file: unknown property '{key}' (allowed: {sorted(allowed)})")
    if not isinstance(data.get("erc"), str) or not ERC.match(data["erc"]):
        p.append("erc: [data-set-creation.erc-format] must be uppercase letters, digits and '_'")
    if not isinstance(data.get("label"), str) or not data["label"].strip():
        p.append("label: the data set name is required (a plain string)")
    p += personas.validate(data.get("checkAs"))
    source = data.get("source")
    if not isinstance(source, dict) or not (
        ("object" in source and set(source) <= {"object", "site"})
        or ("structure" in source and "space" in source and set(source) <= {"structure", "space", "drafts"})
        or ("restApplication" in source and set(source) <= {"restApplication", "restEndpoint", "restSchema"})
    ):
        p.append(
            'source: {"object": "<ERC>", "site": "<site ERC, for a site-scoped object>"}, '
            '{"structure": "<CMS structure ERC>", "space": "<Space ERC>", "drafts": false}, or {"restApplication", "restEndpoint", "restSchema"}'
        )
    elif "drafts" in source:
        if not isinstance(source["drafts"], bool):
            p.append("source.drafts: true or false")
        elif source["drafts"] and any(
            isinstance(c, dict) and c.get("user") == "guest" and c.get("sees") for c in data.get("checkAs") or []
        ):
            p.append(
                "source.drafts: [data-set-creation.drafts-signed-in-only] a data set that shows drafts reads the Space's full list, which guests cannot read; "
                "leave 'drafts' out for a data set guests see"
            )
    views = [v for v in VIEWS if (v == "table" and data.get("columns")) or (v != "table" and data.get(v))]
    if not views:
        p.append("file: define at least one view: 'columns' (table), 'list' or 'cards'")
    if data.get("defaultView", views[0] if views else "table") not in views:
        p.append(f"defaultView: must be one of the defined views {views}")
    fields = []
    for i, column in enumerate(data.get("columns") or []):
        w = f"columns[{i}]"
        if not isinstance(column, dict) or not FIELD.match(str(column.get("field", ""))):
            p.append(f"{w}: needs a 'field' (a field name, dot notation for picklists and relationships)")
            continue
        if column["field"] in fields:
            p.append(
                f"{w}: [data-set-creation.one-column-per-field] field '{column['field']}' is used by two columns; Liferay then shifts every following column"
            )
        fields.append(column["field"])
        p += label_problems(column.get("label"), f"{w}.label")
        if column.get("renderer", "default") not in RENDERERS and not str(column.get("renderer", "")).startswith(
            "LXC:"
        ):
            p.append(
                f"{w}.renderer: [data-set-creation.renderers] must be one of {RENDERERS} or 'LXC:<cell renderer client extension>'"
            )
        if "." in column["field"] and column.get("sortable"):
            p.append(
                f"{w}.sortable: [data-set-creation.sortable-direct-only] dotted fields cannot be sorted by the API; set it to false"
            )
    for view in ("list", "cards"):
        slots = data.get(view)
        if slots is not None:
            if (
                not isinstance(slots, dict)
                or not slots
                or any(k not in SLOTS for k in slots)
                or not all(FIELD.match(str(v)) for v in slots.values())
            ):
                p.append(f"{view}: must map slots {SLOTS} to field names")
    filter_fields = []
    for i, f in enumerate(data.get("filters") or []):
        w = f"filters[{i}]"
        if (
            not isinstance(f, dict)
            or f.get("type") not in ("selection", "date", "dateTime")
            or not FIELD.match(str(f.get("field", "")))
        ):
            p.append(f"{w}: needs 'type' (selection, date, dateTime) and 'field'")
            continue
        if f["field"] in filter_fields:
            p.append(
                f"{w}: [data-set-creation.one-filter-per-field] field '{f['field']}' already has a filter; two filters on one field share their value"
            )
        filter_fields.append(f["field"])
        p += label_problems(f.get("label"), f"{w}.label")
        if f["type"] == "selection" and not (f.get("picklist") or isinstance(f.get("object"), dict)):
            p.append(
                f"{w}: a selection filter needs 'picklist' (picklist ERC) or 'object' ({{\"erc\": ..., \"labelField\": ...}})"
            )
    for i, s in enumerate(data.get("sorts") or []):
        w = f"sorts[{i}]"
        if (
            not isinstance(s, dict)
            or not FIELD.match(str(s.get("field", "")))
            or s.get("direction", "asc") not in ("asc", "desc")
        ):
            p.append(f"{w}: needs 'field' and 'direction' (asc or desc)")
            continue
        p += label_problems(s.get("label"), f"{w}.label")
    if sum(1 for s in data.get("sorts") or [] if isinstance(s, dict) and s.get("default")) > 1:
        p.append("sorts: only one sort can be the default")
    for kind in ("actions", "creationActions"):
        for i, a in enumerate(data.get(kind) or []):
            w = f"{kind}[{i}]"
            if not isinstance(a, dict) or not isinstance(a.get("url"), str) or a.get("target", "link") not in TARGETS:
                p.append(f"{w}: [data-set-creation.action-targets] needs 'url' and a 'target' of {TARGETS}")
                continue
            p += label_problems(a.get("label"), f"{w}.label")
            if "key" in a and not (isinstance(a["key"], str) and re.match(r"^[a-z][a-z0-9-]*$", a["key"])):
                p.append(f"{w}.key: lowercase letters, digits and '-'")
    return p


def slot_problems(data, definition):
    """[data-set-creation.slot-field-types] List and card slots whose field Liferay shows raw, empty or broken, by the
    source's object definition. Dotted fields other than a picklist's .name/.key (related entries) are not checked."""
    types = {f.get("name"): f.get("businessType") for f in (definition or {}).get("objectFields") or []}
    problems = []
    for view in ("list", "cards"):
        for slot, field in (data.get(view) or {}).items():
            name, _, sub = str(field).partition(".")
            # System fields first: a definition lists them under other names or types (status as Text)
            kind = RAW_SLOT_SYSTEM_FIELDS.get(name) or types.get(name)
            if kind not in RAW_SLOT_TYPES or (sub and kind == "Picklist" and sub in ("name", "key")):
                continue
            if sub and kind not in ("Picklist", "MultiselectPicklist"):  # status.label, creator.name: text
                continue
            problems.append(
                f"{view}.{slot}: [data-set-creation.slot-field-types] '{field}' ({kind}) {RAW_SLOT_TYPES[kind]}: "
                "list and card slots apply no renderer. Use a text field (one the entries fill with the formatted value), "
                "'<picklist>.name', or show the field in a table column with a renderer"
            )
    return problems


def comparable(value):
    """A value as the comparison sees it: Liferay returns an empty text as null, and drops empty translations."""
    if value is None:
        return ""
    if isinstance(value, dict):
        return {k: comparable(v) for k, v in value.items() if comparable(v) != ""}
    return value


def field_differences(expected, stored):
    """(field, found, expected) for each field the file sets that Liferay holds differently.

    Only the fields the deploy run sends are compared; ids, dates and other fields Liferay fills in are not. A field
    Liferay does not return is skipped, except a translated label (<name>_i18n): then its plain <name>, which Liferay
    returns in the default language, is compared with the file's en_US text.
    """
    result = []
    for name, want in expected.items():
        if name in stored:
            found = stored[name]
        elif name.endswith("_i18n") and name[:-5] in stored and isinstance(want, dict) and "en_US" in want:
            name, want, found = name[:-5], want["en_US"], stored[name[:-5]]
        else:
            continue
        if comparable(found) != comparable(want):
            result.append((name, found, want))
    return result


def differences(body, stored):
    """Every point where the data set Liferay holds (stored, read with NESTED) differs from body, the data set the
    deploy run sends: the data set's own fields, then each view slot, column, filter, sort and action by ERC."""
    erc = body["externalReferenceCode"]
    own = {k: v for k, v in body.items() if not k.startswith("dataSetToDataSet")}
    problems = [
        f"data set '{erc}': {name} is {found!r}, expected {want!r}"
        for name, found, want in field_differences(own, stored)
    ]
    for kind in CHILDREN:
        what = CHILD_NAMES[kind]
        held = {c.get("externalReferenceCode"): c for c in stored.get(f"dataSetToDataSet{kind}") or []}
        wanted = body.get(f"dataSetToDataSet{kind}") or []
        for child in wanted:
            child_erc = child["externalReferenceCode"]
            if child_erc not in held:
                problems.append(f"{what} '{child_erc}' does not exist")  # builder-only
                continue
            fields = {k: v for k, v in child.items() if k != "externalReferenceCode"}
            problems += [
                f"{what} '{child_erc}': {name} is {found!r}, expected {want!r}"
                for name, found, want in field_differences(fields, held[child_erc])
            ]
        for child_erc in sorted(set(held) - {c["externalReferenceCode"] for c in wanted}, key=str):
            problems.append(f"{what} '{child_erc}' is in Liferay but not in the file")  # builder-only
    return problems


def cms_endpoint(source):
    """The list a data set over CMS content reads.

    The approved list holds the approved version of every item the viewer may see: guests can read it, and
    it never shows drafts. The Space's full list adds drafts, for editors' data sets; guests cannot read it.
    """
    if source.get("drafts"):
        return f"/scopes/{source['space']}"
    return f"/scopes/{source['space']}/approved"


class Deployer:
    def __init__(self, liferay, data):
        self.liferay = liferay
        self.data = data
        self.erc = data["erc"]

    def child_erc(self, kind, name):
        return f"{self.erc}_{kind}_{slug(name)}"

    def resolve_source(self):
        source = self.data["source"]
        if "restApplication" in source:
            return source["restApplication"], source.get("restEndpoint", "/"), source.get("restSchema", "")
        erc = source.get("object") or source.get("structure")
        status, definition = self.liferay.get(f"{OBJECTS}/by-external-reference-code/{quote(erc)}")
        if status != 200:
            sys.exit(f"Error: '{erc}' does not exist; deploy the object or content structure first.")
        self.definition = definition
        application = (
            definition["restContextPath"][2:]
            if definition["restContextPath"].startswith("/o/")
            else definition["restContextPath"]
        )
        if "structure" in source:
            endpoint = cms_endpoint(source)
        elif source.get("site"):
            endpoint = f"/scopes/{source['site']}"
        elif definition.get("scope") == "site":
            sys.exit(f"Error: '{erc}' is site-scoped; name the site whose entries the data set shows ('source.site').")
        else:
            endpoint = "/"
        return application, endpoint, definition["name"]

    def children(self):
        d = self.data
        result = {kind: [] for kind in CHILDREN}
        for column in d.get("columns") or []:
            renderer = column.get("renderer", "default")
            entry = {
                "externalReferenceCode": self.child_erc("COL", column["field"]),
                "fieldName": column["field"],
                "label_i18n": i18n(column["label"]),
                "renderer": renderer,
                "rendererType": "clientExtension" if renderer.startswith("LXC:") else "internal",
                "sortable": bool(column.get("sortable", False)),
                "type": "string",
            }
            result["TableSections"].append(entry)
        for view, kind in (("list", "ListSections"), ("cards", "CardsSections")):
            for slot, field in (d.get(view) or {}).items():
                result[kind].append(
                    {"externalReferenceCode": self.child_erc(view.upper(), slot), "name": slot, "fieldName": field}
                )
        for f in d.get("filters") or []:
            if f["type"] == "selection":
                entry = {
                    "externalReferenceCode": self.child_erc("FILTER", f["field"]),
                    "fieldName": f["field"],
                    "label_i18n": i18n(f["label"]),
                    "include": True,
                    "multiple": bool(f.get("multiple", True)),
                    "preselectedValues": "[]",
                }
                if f.get("picklist"):
                    entry.update(source=f["picklist"], sourceType="OBJECT_PICKLIST")
                else:
                    related = (
                        self.liferay.get(f"{OBJECTS}/by-external-reference-code/{quote(f['object']['erc'])}")[1] or {}
                    )
                    path = related.get("restContextPath", "")
                    entry.update(
                        sourceType="API_REST_APPLICATION",
                        source=path,
                        restApplication=path[2:],
                        restEndpoint="/",
                        restSchema=related.get("name", ""),
                        itemKey="externalReferenceCode",
                        itemLabel=f["object"]["labelField"],
                    )
                result["SelectionFilters"].append(entry)
            else:
                result["DateFilters"].append(
                    {
                        "externalReferenceCode": self.child_erc("FILTER", f["field"]),
                        "fieldName": f["field"],
                        "label_i18n": i18n(f["label"]),
                        "type": "date-time" if f["type"] == "dateTime" else "date",
                    }
                )
        for s in d.get("sorts") or []:
            result["Sorts"].append(
                {
                    "externalReferenceCode": self.child_erc("SORT", f"{s['field']}_{s.get('direction', 'asc')}"),
                    "fieldName": s["field"],
                    "label_i18n": i18n(s["label"]),
                    "orderType": s.get("direction", "asc"),
                    "default": bool(s.get("default")),
                }
            )
        for kind, action_type in (("actions", "item"), ("creationActions", "creation")):
            for a in d.get(kind) or []:
                key = a.get("key") or slug(
                    a["label"] if isinstance(a["label"], str) else next(iter(a["label"].values()))
                )
                entry = {
                    "externalReferenceCode": self.child_erc("ACTION", f"{action_type}_{key}"),
                    "label_i18n": i18n(a["label"]),
                    "type": action_type,
                    "target": a.get("target", "link"),
                    "url": a["url"],
                    "icon": a.get("icon", ""),
                    "permissionKey": a.get("permission", ""),
                }
                if a.get("confirmation"):
                    entry["confirmationMessage_i18n"] = i18n(a["confirmation"])
                result["Actions"].append(entry)
        return result

    def path(self):
        return f"{DATA_SETS}/by-external-reference-code/{quote(self.erc)}"

    def prepare(self):
        """The data set the file describes, as the deploy run sends it and the read-back expects it (reads only)."""
        d = self.data
        self.definition = None
        application, endpoint, schema = self.resolve_source()
        problems = slot_problems(d, self.definition)
        if problems:
            print("Error: nothing was sent; the list or card view would not show these fields readably:")
            for problem in problems:
                print(f"  - {problem}")
            sys.exit(1)
        children = self.children()
        views = [v for v in VIEWS if (v == "table" and d.get("columns")) or (v != "table" and d.get(v))]
        options = d.get("itemsPerPageOptions") or [10, 20, 50]
        body = {
            "externalReferenceCode": self.erc,
            "label": d["label"],
            "description": d.get("description", ""),
            "active": True,
            "restApplication": application,
            "restEndpoint": endpoint,
            "restSchema": schema,
            "defaultVisualizationMode": d.get("defaultView", views[0]),
            "defaultItemsPerPage": d.get("itemsPerPage", 20),
            "listOfItemsPerPage": ", ".join(str(o) for o in options),
            "showSearch": d.get("search", True),
            "searchAsYouType": d.get("searchAsYouType", False),
            "hideManagementBarInEmptyState": d.get("hideManagementBarWhenEmpty", False),
            "additionalAPIURLParameters": d.get("fixedFilter", ""),
            # Column order: a comma-separated list of column ERCs.
            "tableSectionsOrder": ",".join(c["externalReferenceCode"] for c in children["TableSections"]),
        }
        for kind in CHILDREN:
            body[f"dataSetToDataSet{kind}"] = children[kind]
        self.body = body
        return body

    def deploy(self):
        body = self.prepare()
        path = self.path()

        # Children the file no longer lists are deleted first: a PUT that leaves one out fails, because
        # the child's link to the data set is required.
        status, existing = self.liferay.get(path + NESTED)
        if status == 200:
            for kind in CHILDREN:
                wanted = {c["externalReferenceCode"] for c in body[f"dataSetToDataSet{kind}"]}
                for child in existing.get(f"dataSetToDataSet{kind}") or []:
                    if child.get("externalReferenceCode") not in wanted:
                        status, data = self.liferay.request(
                            "DELETE", f"{path}/dataSetToDataSet{kind}/{quote(child['externalReferenceCode'])}"
                        )
                        if status not in (200, 204):
                            sys.exit(
                                f"Error: removing {kind} '{child['externalReferenceCode']}' failed (HTTP {status}): {error_text(data)}"
                            )
                        print(f"Removed {kind} '{child['externalReferenceCode']}' (not in the file).")

        status, data = self.liferay.request("PUT", path, body)
        if status not in (200, 201):
            sys.exit(f"Error: Liferay rejected data set '{self.erc}' (HTTP {status}): {error_text(data)}")
        counts = ", ".join(f"{len(body[f'dataSetToDataSet{k}'])} {k}" for k in CHILDREN if body[f"dataSetToDataSet{k}"])
        print(
            f"Data set '{self.erc}' (id {data.get('id')}) saved: {body['restApplication']}{body['restEndpoint']} ({counts})."
        )

    def verify(self):
        """Reads the data set back and compares it with the file; writes nothing. After deploy() it checks what was
        sent; on its own (--verify) it works out the same data set from the file first, with reads only."""
        body = getattr(self, "body", None) or self.prepare()
        status, stored = self.liferay.get(self.path() + NESTED)
        if status == 404:
            return [f"data set '{self.erc}' does not exist"]
        if status != 200:
            return [f"data set '{self.erc}' cannot be read back (HTTP {status}): {error_text(stored)}"]
        problems = differences(body, stored)
        url = "/o" + stored["restApplication"] + stored["restEndpoint"]
        status, rows = self.liferay.get(url + ("&" if "?" in url else "?") + "pageSize=1")
        if status != 200:
            problems.append(f"the data source {url} answers HTTP {status}")
        else:
            print(
                f"Data source {url} answers with {rows.get('totalCount', 0) if isinstance(rows, dict) else '?'} item(s)."
            )
        # As the people the demo shows the data set to: they see the rows the source returns for them.
        problems += personas.run(self.liferay, self.data.get("checkAs"), personas.rows(url), "the data set's rows")
        return problems


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", help="the data set file (liferay/data-sets/<slug>/data-set.json)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="validate the file offline, without Liferay")
    mode.add_argument("--verify", action="store_true", help="compare Liferay with the file and write nothing")
    args = parser.parse_args()
    try:
        data = json.loads(Path(args.file).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        sys.exit(f"Error: cannot read {args.file}: {error}")
    problems = validate(data)
    if problems:
        print(f"Error: {args.file} has {len(problems)} problem(s):")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    if args.check:
        print(f"OK: {args.file} is valid (data set '{data['erc']}'). Liferay was not contacted.")
        return
    deployer = Deployer(Liferay(), data)
    if not args.verify:
        deployer.deploy()
    problems = deployer.verify()
    if problems:
        heading = "differs from the file" if args.verify else "was sent but does not match the file"
        print(f"Error: data set '{data['erc']}' {heading} in {len(problems)} point(s):")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    checked = personas.report(data.get("checkAs"))
    if args.verify:
        print(
            f"Data set '{data['erc']}' with its views, columns, filters, sorts and actions matches {args.file}"
            f"{' (' + checked + ')' if checked else ''}. Nothing was changed."
        )
        return
    print(
        f"Data set '{data['erc']}' deployed and verified{' (' + checked + ')' if checked else ''}. "
        f'Place it on a page with {{"dataSet": "{data["erc"]}"}} in a layout file.'
    )


if __name__ == "__main__":
    main()
