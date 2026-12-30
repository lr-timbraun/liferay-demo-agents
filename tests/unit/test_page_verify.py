"""page_assembly_api.py --verify (#181): reads the page back, compares it with the layout file and writes nothing."""

import copy
import importlib.util
import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "page_assembly_api", ROOT / "skills" / "page-creation" / "scripts" / "page_assembly_api.py"
)
api = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(api)

SITE = f"{api.API}/sites/ACME"
PAGE = f"{SITE}/site-pages/acme-home"
LAYOUT = {
    "site": "ACME",
    "page": "acme-home",
    "name": "Home",
    "friendlyUrl": "/home",
    "masterPage": "acme-master",
    "elements": [
        {
            "id": "hero",
            "type": "Container",
            "cssClasses": ["acme-hero"],
            "elements": [
                {
                    "id": "title",
                    "fragment": "BASIC_COMPONENT-heading",
                    "editables": {"element-text": "Welcome to Acme"},
                    "config": {"headingLevel": "h1"},
                },
                {
                    "id": "intro",
                    "fragment": "BASIC_COMPONENT-paragraph",
                    "editables": {"element-text": "<p>Insurance & more</p>"},
                },
            ],
        }
    ],
}


class ReadOnly(api.Liferay):
    """The page script's Liferay client answering GETs from a table; fails the test on any write. Of JSON-WS it
    allows only the read services (get-..., fetch-...) the reference checks use."""

    def __init__(self, answers):
        self.host = "https://liferay.test"
        self.headers = {}
        self._cache = {}
        self.answers = answers
        self.calls = []

    def request(self, method, path, body=None):
        if method != "GET":
            raise AssertionError(f"--verify wrote to Liferay: {method} {path}")
        self.calls.append(path)
        return self.answers.get(path, (404, {}))

    def jsonws(self, path, **form):
        if not path.rsplit("/", 1)[-1].startswith(("get-", "fetch-")):
            raise AssertionError(f"--verify called a JSON-WS service that writes: {path}")
        return []

    def upload(self, *args, **kwargs):
        raise AssertionError("--verify uploaded a file")


def built_body():
    assembler = api.Assembler(copy.deepcopy(LAYOUT), None)
    body = assembler.build()
    assert assembler.errors == []
    return body


def add_liferay_fields(elements):
    """What Liferay adds to an element in its answer: ids, its own keys, language keys as locales."""
    for element in elements:
        element["id"] = 4711
        definition = element["pageElementDefinition"]
        instance = definition.get("fragmentInstance")
        if instance:
            instance["fragmentInstanceId"] = "abc123"
            for editable in instance.get("fragmentEditableElements") or []:
                value = editable["fragmentEditableElementValue"]
                inline = (value.get("fragmentLinkTextValue") or {}).get("textFragmentValue") or value.get(
                    "htmlFragmentValue"
                )
                inline["fragmentInlineValue"]["value_i18n"] = {
                    "en_US": f"  {inline['fragmentInlineValue']['value_i18n']['en-US']}\n"
                }
        add_liferay_fields(element.get("pageElements") or [])


def stored_page():
    """The page as Liferay answers it after a deploy of LAYOUT."""
    body = built_body()
    # One copy per specification: both share one element list in the request
    specifications = [copy.deepcopy(spec) for spec in body["pageSpecifications"]]
    for spec in specifications:
        spec["status"] = "Approved"
        spec["dateCreated"] = "2026-12-29T10:00:00Z"
        add_liferay_fields(spec["pageExperiences"][0]["pageElements"])
        # The paragraph's HTML comes back escaped
        intro = spec["pageExperiences"][0]["pageElements"][0]["pageElements"][1]
        intro["pageElementDefinition"]["fragmentInstance"]["fragmentEditableElements"][0][
            "fragmentEditableElementValue"
        ]["htmlFragmentValue"]["fragmentInlineValue"]["value_i18n"] = {"en_US": "<p>Insurance &amp; more</p>"}
    return {
        "uuid": "6f0c",
        "externalReferenceCode": "acme-home",
        "type": "ContentPage",
        "name_i18n": {"en_US": "Home"},
        "friendlyUrlPath_i18n": {"en_US": "/home"},
        "pageSettings": {"type": "ContentPageSettings", "hiddenFromNavigation": False, "priority": 3},
        "pageSpecifications": specifications,
    }


def elements_of(page, spec=0):
    return page["pageSpecifications"][spec]["pageExperiences"][0]["pageElements"]


def run(monkeypatch, tmp_path, page):
    """Runs the script with --verify against a client that holds `page`; returns (exit code, output, client)."""
    monkeypatch.chdir(tmp_path)
    layout_file = tmp_path / "home.layout.json"
    layout_file.write_text(json.dumps(LAYOUT), encoding="utf-8")
    client = ReadOnly(
        {
            SITE: (200, {"id": 20121, "defaultLanguageId": "en_US", "friendlyUrlPath": "/acme"}),
            f"{SITE}/master-pages/acme-master": (200, {}),
            f"{PAGE}?nestedFields=pageSpecifications": (200, page) if page else (404, {}),
        }
    )
    monkeypatch.setattr(api, "Liferay", lambda: client)
    monkeypatch.setattr(sys, "argv", ["page_assembly_api.py", str(layout_file), "--verify"])
    try:
        api.main()
        code = 0
    except SystemExit as error:
        code = error.code
    return code, client


def test_an_unchanged_page_matches_and_nothing_is_written(monkeypatch, tmp_path, capsys):
    code, client = run(monkeypatch, tmp_path, stored_page())
    out = capsys.readouterr().out
    assert code == 0, out
    assert "Page 'acme-home' in the site 'ACME' (3 elements) matches" in out
    assert "Nothing was changed." in out
    assert f"{PAGE}?nestedFields=pageSpecifications" in client.calls


def test_a_changed_editable_is_named(monkeypatch, tmp_path, capsys):
    page = stored_page()
    title = elements_of(page)[0]["pageElements"][0]["pageElementDefinition"]["fragmentInstance"]
    title["fragmentEditableElements"][0]["fragmentEditableElementValue"]["fragmentLinkTextValue"]["textFragmentValue"][
        "fragmentInlineValue"
    ]["value_i18n"] = {"en_US": "Hello"}
    code, _ = run(monkeypatch, tmp_path, page)
    out = capsys.readouterr().out
    assert code == 1
    assert "Error: Page 'acme-home' differs from the file in 1 point(s):" in out
    assert (
        "  - specification 'acme-home': element 'title': fragmentInstance.fragmentEditableElements[element-text]"
        ".fragmentEditableElementValue.text.fragmentInlineValue.value_i18n.en-US "
        'is "Hello", expected "Welcome to Acme"'
    ) in out


def test_a_changed_configuration_value_and_title(monkeypatch, tmp_path, capsys):
    page = stored_page()
    page["name_i18n"] = {"en_US": "Start"}
    for spec in (0, 1):
        title = elements_of(page, spec)[0]["pageElements"][0]["pageElementDefinition"]["fragmentInstance"]
        title["fragmentConfigurationFieldValues"]["headingLevel"]["value"] = "h3"
    code, _ = run(monkeypatch, tmp_path, page)
    out = capsys.readouterr().out
    assert code == 1
    assert "differs from the file in 3 point(s)" in out
    assert 'the page\'s name_i18n.en-US is "Start", expected "Home"' in out
    assert "specification 'acme-home-draft': element 'title': fragmentInstance.fragmentConfigurationFieldValues" in out
    assert 'headingLevel.value is "h3", expected "h1"' in out


def test_missing_moved_and_added_elements(monkeypatch, tmp_path, capsys):
    page = stored_page()
    hero = elements_of(page)[0]
    title, intro = hero["pageElements"]
    hero["pageElements"] = [intro]
    intro["position"] = 0
    elements_of(page).append({"externalReferenceCode": "0b5e-generated", "position": 1, "pageElementDefinition": {}})
    code, _ = run(monkeypatch, tmp_path, page)
    out = capsys.readouterr().out
    assert code == 1
    assert "specification 'acme-home': element 'title' is missing" in out
    assert "specification 'acme-home': element 'intro' is at position 0, expected 1" in out
    assert "specification 'acme-home': element '0b5e-generated' is not in the layout file" in out
    assert "draft" not in out


def test_a_missing_page(monkeypatch, tmp_path, capsys):
    code, _ = run(monkeypatch, tmp_path, None)
    out = capsys.readouterr().out
    assert code == 1
    assert "differs from the file in 1 point(s)" in out
    assert "the page does not exist in site 'ACME'" in out


def test_verify_and_check_exclude_each_other(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["page_assembly_api.py", "x.json", "--verify", "--check"])
    with pytest.raises(SystemExit):
        api.main()
    assert "not allowed with argument" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("found", "expected"),
    [
        ("  Welcome\n to   Acme ", "Welcome to Acme"),  # whitespace Liferay adds to editable HTML
        ("Insurance &amp; more", "Insurance & more"),  # entities
        ("true", True),
        (12, "12"),
        (None, ""),
        ({"en_US": "Home", "de_DE": "Start"}, {"en-US": "Home"}),  # locale keys, languages the file doesn't set
        ({"a": 1}, {"a": 1, "b": 2}),  # a key Liferay doesn't report
        (
            {"fragmentReferenceType": "FragmentItemExternalReference", "externalReferenceCode": "X"},
            {"fragmentReferenceType": "DefaultFragmentReference", "defaultFragmentKey": "BASIC_COMPONENT-heading"},
        ),  # a built-in fragment answered by another kind of reference
        (["b", "a"], ["a", "b"]),
        (["a"], []),
        ('{"cssClass": "primary"}', {"cssClass": "primary"}),
    ],
)
def test_values_liferay_returns_in_another_form_match(found, expected):
    assert api.value_differences(found, expected) == []


@pytest.mark.parametrize(
    ("found", "expected", "field"),
    [
        ("Hello", "Welcome", ""),
        ({"x": [{"id": "Desktop", "s": "1"}]}, {"x": [{"id": "Desktop", "s": "2"}]}, "x[Desktop].s"),
        ({"x": [{"id": "Desktop"}]}, {"x": [{"id": "Tablet"}]}, "x[Tablet]"),
        ({"c": ["a"]}, {"c": ["a", "b"]}, "c"),
        ({"v": {"en_US": "A"}}, {"v": {"en-US": "B"}}, "v.en-US"),
    ],
)
def test_differences_are_named(found, expected, field):
    [(named, _, _)] = api.value_differences(found, expected)
    assert named == field


def test_a_mapped_object_field_matches_its_stored_form():
    """Liferay stores the mapped field 'headline' as 'ObjectField_headline' (seen live on 2026.Q4.3)."""
    sent = {"mapping": {"fieldKey": "headline", "itemReference": {"contextSource": "DisplayPageItem"}}}
    stored = {"mapping": {"fieldKey": "ObjectField_headline", "itemReference": {"contextSource": "DisplayPageItem"}}}
    assert api.value_differences(stored, sent) == []
    other = {"mapping": {"fieldKey": "ObjectField_summary"}}
    assert api.value_differences(other, sent) == [("mapping.fieldKey", "ObjectField_summary", "headline")]


@pytest.mark.parametrize(
    "stored_key, sent_key",
    [
        ("ObjectEntry_displayPageURL", "displayPageURL"),
        ("CPDefinition_name", "name"),
        ("ObjectField_40012#fileURL", "ObjectField_40012#fileURL"),
    ],
)
def test_a_mapped_field_matches_with_its_class_prefix(stored_key, sent_key):
    """Liferay answers a mapped field with its class prefix (seen live on 2026.Q4.3 for links and product names)."""
    assert api.value_differences({"mapping": {"fieldKey": stored_key}}, {"mapping": {"fieldKey": sent_key}}) == []


def test_a_field_key_with_another_name_still_differs():
    found = {"mapping": {"fieldKey": "CPDefinition_description"}}
    assert api.value_differences(found, {"mapping": {"fieldKey": "name"}}) == [
        ("mapping.fieldKey", "CPDefinition_description", "name")
    ]


def test_a_configured_widget_instance_id_is_not_compared():
    """A configured widget gets a fresh instance id on every deploy (LPD-117832): its id never matches the file's."""
    sent = {"widgetInstance": {"widgetName": "com_liferay_x", "widgetInstanceId": "41dbee38473f"}}
    stored = {"widgetInstance": {"widgetName": "com_liferay_x", "widgetInstanceId": "ac04479e49fc"}}
    assert api.value_differences(stored, sent) == []


RICH_SENT = {
    "fragmentEditableElementValue": {
        "type": "RichText",
        "htmlFragmentValue": {"type": "Inline", "fragmentInlineValue": {"value_i18n": {"en-US": "<p>Hello</p>"}}},
    }
}


def rich_stored(text):
    """How Liferay answers a rich-text editable (seen live on 2026.Q4.3): as a Text value."""
    inline = {"type": "Inline", "fragmentInlineValue": {"value_i18n": {"en-US": text}}}
    return {"fragmentEditableElementValue": {"type": "Text", "fragmentLinkTextValue": {"textFragmentValue": inline}}}


def test_a_rich_text_editable_is_compared_in_the_form_liferay_answers():
    assert api.value_differences(rich_stored("<p>Hello</p>"), RICH_SENT) == []
    [(field, found, expected)] = api.value_differences(rich_stored("<p>Edited</p>"), RICH_SENT)
    assert field.endswith("fragmentInlineValue.value_i18n.en-US")
    assert (found, expected) == ("<p>Edited</p>", "<p>Hello</p>")
