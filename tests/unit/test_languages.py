"""Unit tests for lda.languages (#435): headless _i18n maps are keyed by BCP 47 tags, which for Chinese carry a script
subtag (zh-Hans-CN) that swapping - and _ never turns into the language ID (zh_CN)."""

import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))

from lda import languages  # noqa: E402


@pytest.mark.parametrize(
    ("key", "expected"),
    [
        ("zh-Hans-CN", "zh_CN"),
        ("zh-Hant-TW", "zh_TW"),
        ("en-US", "en_US"),
        ("en_US", "en_US"),
        ("zh_CN", "zh_CN"),
        ("zh-CN", "zh_CN"),
        ("sr-RS-latin", "sr_RS_latin"),
        ("ca-ES-VALENCIA", "ca_ES_VALENCIA"),
        ("ar-SA", "ar_SA"),
    ],
)
def test_language_id(key, expected):
    assert languages.language_id(key) == expected


def test_covers_chinese_stored_as_bcp47():
    stored = {"zh-Hans-CN": "高", "en-US": "High"}
    assert languages.covers(stored, {"en_US": "High", "zh_CN": "高"})
    assert languages.covers(stored, {"en-US": "High", "zh-CN": "高"})


def test_covers_detects_a_difference_and_a_missing_language():
    stored = {"zh-Hans-CN": "高", "en-US": "High"}
    assert not languages.covers(stored, {"zh_CN": "低"})
    assert not languages.covers(stored, {"de_DE": "Hoch"})
    assert not languages.covers(None, {"en_US": "High"})


def _load(name, path):
    import importlib.util

    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_object_and_workflow_scripts_match_chinese_names():
    stored = {"zh-Hans-CN": "高", "en-US": "High"}
    objects_script = _load("create_object_definition_435", "skills/liferay-objects/scripts/create-object-definition.py")
    workflow_script = _load("deploy_workflow_435", "skills/liferay-workflows/scripts/deploy_workflow.py")
    for script in (objects_script, workflow_script):
        assert script._covers(stored, {"en_US": "High", "zh_CN": "高"})
        assert not script._covers(stored, {"zh_CN": "低"})


class _PageApi:
    """Answers a site page GET the way 2026.Q4.3 does: friendlyUrlPath_i18n keyed by BCP 47 tags."""

    def request(self, method, path, body=None):
        return 200, {"friendlyUrlPath_i18n": {"en-US": "/belt", "zh-Hans-CN": "/chuansongdai"}}


def test_page_url_finds_the_chinese_url_of_a_chinese_site():
    api = _load("page_assembly_api_435", "skills/page-creation/scripts/page_assembly_api.py")
    layout = {"site": "ACME", "page": "acme-home", "name": "Home", "friendlyUrl": "/home", "elements": []}
    assembler = api.Assembler(layout, None)
    assembler.liferay = _PageApi()
    assembler.language = "zh-CN"
    assert assembler.page_url("x", "acme-belt") == "/chuansongdai"
    assembler.language = "en-US"
    assert assembler.page_url("x", "acme-belt") == "/belt"


@pytest.mark.parametrize(
    ("key", "expected"),
    [
        ("zh_CN", "zh-CN"),
        ("zh-Hans-CN", "zh-CN"),
        ("zh-Hant-TW", "zh-TW"),
        ("en_US", "en-US"),
        ("en-US", "en-US"),
        ("sr_RS_latin", "sr-RS-latin"),
        ("ca-ES-VALENCIA", "ca-ES-VALENCIA"),
    ],
)
def test_language_code(key, expected):
    """#505: the site API returns a site's locales as codes (zh-CN), its _i18n maps as tags (zh-Hans-CN)."""
    assert languages.language_code(key) == expected


def test_by_language_id_turns_spec_and_tag_keys_into_ids():
    """#496: what LDA sends is keyed by language IDs, whichever spelling the file or API gave."""
    assert languages.by_language_id({"en-US": "a", "zh-Hans-CN": "b", "de_DE": "c"}) == {
        "en_US": "a",
        "zh_CN": "b",
        "de_DE": "c",
    }
