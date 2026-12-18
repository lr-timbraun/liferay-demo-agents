"""Unit tests for Liferay's naming rules (lib/lda/names.py) and their checks in the content, taxonomy and page
scripts (#293, #332), and for error_text in lib/lda/rest.py (#340)."""

import copy
import importlib.util
import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))

from lda import names  # noqa: E402
from lda.rest import error_text  # noqa: E402

CONTENT = ROOT / "skills/liferay-content"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


deploy_content = load("deploy_content", CONTENT / "scripts/deploy_content.py")
deploy_taxonomy = load("deploy_taxonomy", CONTENT / "scripts/deploy_taxonomy.py")
api = load("page_assembly_api", ROOT / "skills/page-creation/scripts/page_assembly_api.py")


# ---- the rules ---------------------------------------------------------------------------------------------------


def test_ordinary_tags_pass():
    for tag in ("solar", "grid storage", "food and beverage", "b2b", "über-uns", "t" * 75):
        assert names.tag_problem(tag) is None, tag


def test_a_tag_with_an_ampersand_names_it():
    problem = names.tag_problem("food & beverage")
    assert problem and "'&'" in problem and "'and'" in problem


@pytest.mark.parametrize("character", list("&'@\\]}:,=></[{%|+#`?\";*~"))
def test_every_invalid_tag_character_is_refused(character):
    assert f"'{character}'" in names.tag_problem(f"a{character}b")


def test_a_tag_with_a_line_break_is_refused():
    assert "line break" in names.tag_problem("a\nb")


def test_a_tag_longer_than_75_characters_is_refused():
    assert "75" in names.tag_problem("t" * 76)


def test_vocabulary_name_length():
    assert names.vocabulary_name_problem("v" * 75) is None
    assert "75" in names.vocabulary_name_problem("v" * 76)


def test_category_names_take_any_character_up_to_255():
    assert names.category_name_problem("Food & Beverage / Retail: EMEA?") is None
    assert names.category_name_problem("c" * 255) is None
    assert "255" in names.category_name_problem("c" * 256)


@pytest.mark.parametrize(
    "name, expected",
    [
        ("a:b.pdf", "':'"),
        ("a?b.pdf", "'?'"),
        ("a*b.pdf", "'*'"),
        ("a|b.pdf", "'|'"),
        ('a"b.pdf', "'\"'"),
        ("a<b.pdf", "'<'"),
        ("a\\b.pdf", "'\\\\'"),
        ("a^b.pdf", "'^'"),
        ("report.", "ends with '.'"),
        ("report ", "ends with a space"),
        ("con.pdf", "reserved device name"),
        ("LPT1.txt", "reserved device name"),
        ("nul", "reserved device name"),
        ("y" * 252 + ".pdf", "255"),
    ],
)
def test_file_names_liferay_refuses(name, expected):
    problem = names.file_name_problem(name)
    assert problem and expected in problem, (name, problem)


def test_ordinary_file_names_pass():
    for name in ("pump-x200.pdf", "Data Sheet (v2).pdf", "a&b.pdf", "console.pdf", "com10.txt", "x" * 251 + ".pdf"):
        assert names.file_name_problem(name) is None, name


def test_folder_names_follow_the_file_name_rules():
    assert names.folder_name_problem("Brochures 2027") is None
    assert "folder name" in names.folder_name_problem("a:b")


def test_page_name_length():
    assert names.page_name_problem("n" * 255) is None
    assert "255" in names.page_name_problem("n" * 256)


@pytest.mark.parametrize(
    "url",
    [
        "/home",
        "/about-us",
        "/pages",
        "/web-shop",
        "/group-news",
        "/documents",
        "/über-uns",
        "/products/x200",
        "/2027-report",
        "/ab",
    ],
)
def test_ordinary_friendly_urls_pass(url):
    assert names.friendly_url_problem(url) is None


@pytest.mark.parametrize(
    "url, expected",
    [
        ("home", "start with '/'"),
        ("/home/", "end with '/'"),
        ("/a//b", "'//'"),
        ("/a b", "a space"),
        ("/a&b", "'&'"),
        ("/a?b", "'?'"),
        ("/widget", "widget*"),
        ("/widget-demo", "widget*"),
        ("/api-docs", "api*"),
        ("/web", "'web'"),
        ("/WEB/shop", "'web'"),
        ("/page", "'page'"),
        ("/c", "'c'"),
        ("/robots.txt", "robots.txt"),
        ("/news/-/x", "'/-/'"),
        ("/news/-", "'/-/'"),
        ("/w/x", "one-letter"),
        ("/x", "one-letter"),
        ("/2027", "only digits"),
        ("/" + "z" * 255, "255"),
        ("/" + "ü" * 50, "255"),
    ],
)
def test_friendly_urls_liferay_refuses(url, expected):
    problem = names.friendly_url_problem(url)
    assert problem and expected in problem, (url, problem)


# ---- the scripts -------------------------------------------------------------------------------------------------


def taxonomy(**extra):
    data = {
        "spaces": ["ACME_NEWSROOM"],
        "vocabulary": {"erc": "ACME_TOPIC", "name": "Topic"},
        "categories": [{"erc": "ACME_TOPIC_SOLAR", "name": "Solar"}],
    }
    data.update(extra)
    return "\n".join(deploy_taxonomy.validate(data))


def test_taxonomy_check_refuses_an_ampersand_tag_and_names_it():
    problems = taxonomy(tags=["solar", "food & beverage"])
    assert "tags[1]" in problems and "[liferay-content.tag-names]" in problems and "'&'" in problems
    assert "tags[0]" not in problems


def test_taxonomy_check_accepts_ordinary_tags():
    assert taxonomy(tags=["solar", "food and beverage"]) == ""


def test_taxonomy_check_refuses_a_long_vocabulary_name_in_any_language():
    problems = taxonomy(vocabulary={"erc": "ACME_TOPIC", "name": {"en-US": "Topic", "de-DE": "T" * 80}})
    assert "vocabulary.name[de-DE]" in problems and "[liferay-content.taxonomy-names]" in problems


def test_taxonomy_check_refuses_a_category_name_over_255_characters():
    problems = taxonomy(categories=[{"erc": "ACME_TOPIC_SOLAR", "name": "S" * 256}])
    assert "categories[0].name" in problems and "255" in problems


def test_taxonomy_check_refuses_two_categories_with_one_name_under_one_parent():
    problems = taxonomy(
        categories=[
            {"erc": "ACME_TOPIC_ENERGY", "name": "Energy"},
            {"erc": "ACME_TOPIC_SOLAR", "name": "Solar", "parent": "ACME_TOPIC_ENERGY"},
            {"erc": "ACME_TOPIC_SOLAR_2", "name": "Solar", "parent": "ACME_TOPIC_ENERGY"},
            {"erc": "ACME_TOPIC_SOLAR_TOP", "name": "Solar"},
        ]
    )
    assert "categories[2].name" in problems and "ACME_TOPIC_SOLAR" in problems
    assert "categories[3]" not in problems


TEMPLATE = json.loads((CONTENT / "templates/content.json").read_text(encoding="utf-8"))
FILE_TYPE = json.loads((CONTENT / "templates/file-type.json").read_text(encoding="utf-8"))


def content_problems(data):
    return "\n".join(deploy_content.validate(data, CONTENT / "templates"))


def test_content_check_refuses_an_ampersand_tag_and_names_it():
    data = copy.deepcopy(TEMPLATE)
    data["items"][0]["tags"] = ["solar", "food & beverage"]
    problems = content_problems(data)
    assert "items[0].tags[1]" in problems and "[liferay-content.tag-names]" in problems and "'&'" in problems


def test_content_check_accepts_the_template_tags():
    assert content_problems(TEMPLATE) == ""


def test_content_check_refuses_a_file_name_liferay_refuses():
    data = copy.deepcopy(FILE_TYPE)
    data["items"][0]["file"] = "pump^x200.pdf"
    problems = content_problems(data)
    assert "items[0].file" in problems and "[liferay-content.file-names]" in problems and "'^'" in problems


def test_content_check_refuses_an_image_file_name_liferay_refuses():
    data = copy.deepcopy(TEMPLATE)
    image_field = next(f["name"] for f in data["structure"]["fields"] if f["type"] == "image")
    data["items"][0]["values"][image_field] = "images/con.png"
    problems = content_problems(data)
    assert f"items[0].values.{image_field}" in problems and "reserved device name" in problems


def build_page(**layout):
    base = {
        "site": "ACME_GROUP",
        "page": "acme-home",
        "name": "Home",
        "friendlyUrl": "/home",
        "masterPage": "acme-master",
    }
    base.update(layout)
    base.setdefault("elements", [])
    assembler = api.Assembler(base, None)
    assembler.build()
    return "\n".join(assembler.errors)


def test_page_check_refuses_a_reserved_friendly_url_and_names_the_rule():
    errors = build_page(friendlyUrl="/widget")
    assert "friendlyUrl" in errors and "[page-creation.friendly-url-rules]" in errors and "widget*" in errors


def test_page_check_refuses_a_bad_friendly_url_in_one_language():
    errors = build_page(friendlyUrl={"en-US": "/about", "de-DE": "/2027"})
    assert "only digits" in errors


def test_page_check_accepts_an_ordinary_friendly_url():
    assert "friendly-url" not in build_page(friendlyUrl="/about-us")


def test_page_check_refuses_a_long_page_name():
    errors = build_page(name="N" * 256)
    assert "[page-creation.page-name-rules]" in errors and "255" in errors


def test_page_check_still_names_the_slash_rule():
    assert "[page-creation.friendly-url-slash]" in build_page(friendlyUrl="home")


# ---- error_text (#340) -------------------------------------------------------------------------------------------


def test_error_text_shows_title_and_detail():
    assert error_text({"status": "BAD_REQUEST", "title": "Bad request", "detail": "The name is too long"}) == (
        "Bad request: The name is too long"
    )


def test_error_text_shows_a_detail_equal_to_the_title_once():
    body = {"detail": "The name is too long", "status": "BAD_REQUEST", "title": "The name is too long"}
    assert error_text(body) == "The name is too long"


def test_error_text_without_title_or_detail_shows_the_body():
    assert "INTERNAL_SERVER_ERROR" in error_text({"status": "INTERNAL_SERVER_ERROR", "type": "SomeException"})
    assert "SomeException" in error_text({"status": "INTERNAL_SERVER_ERROR", "type": "SomeException"})


def test_error_text_of_an_empty_body_says_so():
    assert error_text(None) == "(empty response)"
    assert error_text("") == "(empty response)"
