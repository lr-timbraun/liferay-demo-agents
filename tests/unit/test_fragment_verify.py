"""Unit tests for deploy_fragments.py --verify (#176): it reads the set and its fragments back with the deploy run's
comparison, names each difference with the value found and the value expected, and writes nothing."""

import copy
import importlib.util
import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "deploy_fragments", ROOT / "skills/create-fragment/scripts/deploy_fragments.py"
)
api = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(api)

# The only fragment services --verify may call: list calls that change nothing
READS = {"fragment.fragmentcollection/get-fragment-collections", "fragment.fragmententry/get-fragment-entries"}
HTML = '<div class="acme-card">\n  <h2 data-lfr-editable-id="title" data-lfr-editable-type="text">Card</h2>\n</div>'
CSS = ".acme-card { padding: 1rem; }"
CONFIGURATION = {"fieldSets": [{"fields": [{"name": "dark", "label": "Dark", "type": "checkbox"}]}]}


class ReadOnly:
    """A Liferay client for one design library that answers reads and fails the test on any write: a REST call other
    than GET, or a fragment service other than the two list calls."""

    def __init__(self, collections, entries):
        self.collections, self.entries = collections, entries
        self.calls = []

    def get(self, path):
        if path.endswith("/connected-sites?pageSize=500"):
            return 200, {"items": [{"id": 1}]}
        if "/fragment-sets" in path:
            return 200, {"items": [{"externalReferenceCode": c["externalReferenceCode"]} for c in self.collections]}
        if "headless-asset-library" in path:
            return 200, {"type": "DesignLibrary"}
        return 200, {"id": 100}

    def request(self, method, path, body=None):
        if method != "GET":
            raise AssertionError(f"--verify wrote to Liferay: {method} {path}")
        return self.get(path)

    def jsonws(self, method, **params):
        if method not in READS:
            raise AssertionError(f"--verify called a fragment service that writes: {method}")
        self.calls.append(method)
        if method.endswith("get-fragment-collections"):
            return 200, copy.deepcopy(self.collections)
        return 200, copy.deepcopy(self.entries)


def write_set(tmp_path):
    folder = tmp_path / "acme" / "acme-card"
    folder.mkdir(parents=True)
    (folder / "fragment.json").write_text(
        json.dumps(
            {
                "name": "Acme Card",
                "htmlPath": "index.html",
                "cssPath": "index.css",
                "configurationPath": "configuration.json",
            }
        ),
        encoding="utf-8",
    )
    (folder / "index.html").write_text(HTML, encoding="utf-8")
    (folder / "index.css").write_text(CSS, encoding="utf-8")
    (folder / "configuration.json").write_text(json.dumps(CONFIGURATION, indent=2), encoding="utf-8")
    (folder.parent / "collection.json").write_text(
        json.dumps({"name": "Acme", "description": "Acme parts", "designLibrary": "ACME_DESIGN"}), encoding="utf-8"
    )
    return folder.parent


def stored():
    """What Liferay's list calls return for the deployed set, with the fields Liferay fills in itself."""
    collection = {
        "fragmentCollectionId": 1,
        "fragmentCollectionKey": "acme",
        "externalReferenceCode": "acme",
        "name": "Acme",
        "description": "Acme parts",
        "uuid": "x-1",
        "modifiedDate": 1767000000000,
    }
    entry = {
        "fragmentEntryId": 10,
        "fragmentEntryKey": "acme-card",
        "fragmentCollectionId": "1",
        "type": "1",
        "status": 0,
        "name": "Acme Card",
        "html": HTML,
        "css": CSS,
        "js": "",
        # Liferay keeps the JSON as sent; the comparison reads it as JSON, so formatting does not count
        "configuration": json.dumps(CONFIGURATION),
        "icon": "code",
        "cacheable": False,
        "typeOptions": "",
        "readOnly": False,
        "mvccVersion": 4,
        "modifiedDate": 1767000000000,
    }
    return collection, entry


def verify(tmp_path, collection, entry):
    fragment_set, fragments, problems = api.load(write_set(tmp_path))
    assert problems == []
    liferay = ReadOnly([collection] if collection else [], [entry] if entry else [])
    deployer = api.Deployer(liferay, fragment_set, fragments)
    return deployer, deployer.verify(), liferay


def test_an_unchanged_set_matches_without_writing(tmp_path):
    deployer, problems, liferay = verify(tmp_path, *stored())
    assert problems == []
    assert set(liferay.calls) == READS
    assert deployer.collection_id == 1 and deployer.fragments[0]["id"] == 10


def test_a_renamed_fragment_is_named_with_found_and_expected(tmp_path):
    collection, entry = stored()
    entry["name"] = "Renamed in Liferay"
    assert verify(tmp_path, collection, entry)[1] == [
        "fragment 'acme-card': name is 'Renamed in Liferay', expected 'Acme Card'"
    ]


def test_changed_html_names_the_line(tmp_path):
    collection, entry = stored()
    entry["html"] = HTML.replace(">Card<", ">Changed<")
    assert verify(tmp_path, collection, entry)[1] == [
        "fragment 'acme-card': html differs from index.html at line 2: found "
        '\'<h2 data-lfr-editable-id="title" data-lfr-editable-type="text">Changed</h2>\', expected '
        '\'<h2 data-lfr-editable-id="title" data-lfr-editable-type="text">Card</h2>\''
    ]


@pytest.mark.parametrize(
    ("field", "value", "expected"),
    [
        ("css", CSS + "\n.extra {}", "css differs from index.css at line 2: found '.extra {}', expected the end"),
        ("js", "console.log(1);", "js differs from index.js at line 1: found 'console.log(1);', expected ''"),
        ("configuration", json.dumps({"fieldSets": []}), "configuration differs from configuration.json"),
        ("type", "3", "type is 'input', expected 'component'"),
        ("status", 2, "is not published (status 2), expected published"),
        ("fragmentCollectionId", 7, "is in another fragment set (id 7)"),
        ("icon", "picture", "icon is 'picture', expected 'code'"),
        ("cacheable", True, "cacheable is True, expected False"),
        ("typeOptions", '{"fieldTypes": ["text"]}', "fieldTypes is ['text'], expected []"),
    ],
)
def test_each_fragment_field_is_compared(tmp_path, field, value, expected):
    collection, entry = stored()
    entry[field] = value
    problems = verify(tmp_path, collection, entry)[1]
    assert len(problems) == 1 and problems[0].startswith("fragment 'acme-card'"), problems
    assert expected in problems[0], problems


def test_set_name_and_description_are_compared(tmp_path):
    collection, entry = stored()
    collection.update(name="Other", description=None)
    assert verify(tmp_path, collection, entry)[1] == [
        "fragment set 'acme': name is 'Other', expected 'Acme'",
        "fragment set 'acme': description is '', expected 'Acme parts'",
    ]


def test_fields_liferay_leaves_out_are_not_compared(tmp_path):
    collection, entry = stored()
    for field in ("icon", "cacheable", "typeOptions"):
        del entry[field]
    assert verify(tmp_path, collection, entry)[1] == []


def test_missing_set_and_fragment_are_reported(tmp_path):
    collection, entry = stored()
    assert verify(tmp_path, None, None)[1] == ["fragment set 'acme' does not exist in design library 'ACME_DESIGN'"]
    assert verify(tmp_path / "2", collection, None)[1] == [
        "fragment 'acme-card' does not exist in design library 'ACME_DESIGN'"
    ]


def test_command_line_verify_exits_0_on_a_match_and_1_on_a_difference(tmp_path, monkeypatch, capsys):
    set_dir = write_set(tmp_path)
    collection, entry = stored()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(api, "Liferay", lambda: ReadOnly([collection], [entry]))
    monkeypatch.setattr(sys, "argv", ["deploy_fragments.py", set_dir.as_posix(), "--verify"])
    api.main()
    out = capsys.readouterr().out
    assert f"match {set_dir.as_posix()}. Nothing was changed." in out
    assert not (set_dir / api.DEPLOY_LOCK).exists()

    entry["name"] = "Renamed"
    with pytest.raises(SystemExit) as raised:
        api.main()
    assert raised.value.code == 1
    out = capsys.readouterr().out
    assert "Error: fragment set 'acme' differs from the files in 1 point(s):" in out
    assert "  - fragment 'acme-card': name is 'Renamed', expected 'Acme Card'" in out


def test_check_and_verify_exclude_each_other(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["deploy_fragments.py", "x", "--check", "--verify"])
    with pytest.raises(SystemExit) as raised:
        api.main()
    assert raised.value.code == 2
