"""Unit tests for guestView on Spaces in deploy_site.py (#325).

A Space with guestView is public as a whole: Guest grants with the Space's group scope on documents and on every CMS
structure, and Guest in the Space's CMS default permissions, which Liferay copies onto each new item.
"""

import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "deploy_site", ROOT / "skills/space-site-management/scripts/deploy_site.py"
)
site = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(site)

# A new Space's defaults on 2026.Q4.3 (shortened).
DEFAULTS = {
    "OBJECT_ENTRY_FOLDERS": {"Owner": ["VIEW", "UPDATE"], "User": ["VIEW", "SUBSCRIBE"]},
    "L_CONTENTS": {"Owner": ["VIEW", "DELETE"], "Asset Library Member": ["ADD_DISCUSSION", "DOWNLOAD", "VIEW"]},
    "L_FILES": {"Owner": ["VIEW", "DOWNLOAD_FILE"], "User": ["VIEW"]},
}

NOTE = {
    "className": "com.liferay.object.model.ObjectDefinition#A1B2",
    "objectFolderExternalReferenceCode": "L_CMS_CONTENT_STRUCTURES",
    "objectFields": [{"name": "title"}, {"name": "photo"}],
}
DATASHEET = {
    "className": "com.liferay.object.model.ObjectDefinition#C3D4",
    "objectFolderExternalReferenceCode": "L_CMS_FILE_TYPES",
    "objectFields": [{"name": "title"}, {"name": "file"}],
}
VIDEO = {
    "externalReferenceCode": "L_CMS_EXTERNAL_VIDEO",
    "className": "com.liferay.object.model.ObjectDefinition#S1T1",
    "objectFolderExternalReferenceCode": "L_CMS_FILE_TYPES",
    "objectFields": [{"name": "title"}, {"name": "url"}],
}


def others(defaults):
    return {section: {r: a for r, a in roles.items() if r != "Guest"} for section, roles in defaults.items()}


def test_merge_adds_guest_as_the_cms_screen_does():
    merged = site.merge_guest_defaults(DEFAULTS, "Guest", True)
    assert merged["OBJECT_ENTRY_FOLDERS"]["Guest"] == ["VIEW"]
    assert merged["L_CONTENTS"]["Guest"] == ["VIEW"]
    assert merged["L_FILES"]["Guest"] == ["VIEW", "DOWNLOAD_FILE"]
    assert others(merged) == DEFAULTS


def test_merge_keeps_other_roles_and_does_not_change_its_input():
    original = {section: {r: list(a) for r, a in roles.items()} for section, roles in DEFAULTS.items()}
    site.merge_guest_defaults(DEFAULTS, "Guest", True)
    assert original == DEFAULTS


def test_merge_is_idempotent_and_keeps_extra_guest_actions():
    once = site.merge_guest_defaults(DEFAULTS, "Guest", True)
    once["L_CONTENTS"]["Guest"].append("ADD_DISCUSSION")
    twice = site.merge_guest_defaults(once, "Guest", True)
    assert twice == once


def test_merge_off_removes_only_guest():
    on = site.merge_guest_defaults(DEFAULTS, "Guest", True)
    off = site.merge_guest_defaults(on, "Guest", False)
    assert off == DEFAULTS
    assert site.merge_guest_defaults(DEFAULTS, "Guest", False) == DEFAULTS


def test_public_contract_is_guest_view_on_contents():
    on = site.merge_guest_defaults(DEFAULTS, "Guest", True)
    assert site.space_is_public(on, "Guest")
    assert not site.space_is_public(DEFAULTS, "Guest")
    only_files = {"L_FILES": {"Guest": ["VIEW"]}}
    assert not site.space_is_public(only_files, "Guest")


def test_defaults_match():
    on = site.merge_guest_defaults(DEFAULTS, "Guest", True)
    assert site.guest_defaults_match(on, "Guest", True)
    assert not site.guest_defaults_match(DEFAULTS, "Guest", True)
    assert site.guest_defaults_match(DEFAULTS, "Guest", False)
    assert not site.guest_defaults_match(on, "Guest", False)


def test_structure_actions_per_kind():
    assert site.structure_actions(NOTE) == ("VIEW",)
    assert site.structure_actions(DATASHEET) == ("VIEW", "DOWNLOAD_FILE")
    # External Video is a file type without a file; Liferay has no DOWNLOAD_FILE for it.
    assert site.structure_actions(VIDEO) == ("VIEW",)


def test_grant_set_on():
    grants = site.guest_grants(123, [NOTE, DATASHEET, VIDEO], True)
    assert grants == {
        (site.DL_FILE_ENTRY, 2, "123", "VIEW"),
        (site.DL_FILE_ENTRY, 2, "123", "DOWNLOAD"),
        (NOTE["className"], 2, "123", "VIEW"),
        (DATASHEET["className"], 2, "123", "VIEW"),
        (DATASHEET["className"], 2, "123", "DOWNLOAD_FILE"),
        (VIDEO["className"], 2, "123", "VIEW"),
    }


def test_grant_set_off_touches_documents_and_liferay_structures_only():
    # Custom structure grants belong to content files; switching the Space off removes the document grant and the
    # grants on Liferay's own structures, which only the site file sets.
    assert site.guest_grants(123, [NOTE, DATASHEET, VIDEO], False) == {
        (site.DL_FILE_ENTRY, 2, "123", "VIEW"),
        (site.DL_FILE_ENTRY, 2, "123", "DOWNLOAD"),
        (VIDEO["className"], 2, "123", "VIEW"),
    }


def test_stored_grants_reads_only_the_space_group():
    role = {
        "rolePermissions": [
            {"resourceName": site.DL_FILE_ENTRY, "scope": 2, "primaryKey": "123", "actionIds": ["VIEW", "DOWNLOAD"]},
            {"resourceName": site.DL_FILE_ENTRY, "scope": 2, "primaryKey": "999", "actionIds": ["VIEW"]},
            {"resourceName": NOTE["className"], "scope": 1, "primaryKey": "1", "actionIds": ["VIEW"]},
            {"resourceName": NOTE["className"], "scope": 2, "primaryKey": "123", "actionIds": []},
        ]
    }
    assert site.stored_grants(role, 123) == {
        (site.DL_FILE_ENTRY, 2, "123", "VIEW"),
        (site.DL_FILE_ENTRY, 2, "123", "DOWNLOAD"),
    }


def base_file(**space):
    return {
        "site": {
            "erc": "ACME_SITE",
            "name": "Acme",
            "friendlyUrl": "/acme",
            "defaultLanguage": "en-US",
            "languages": ["en-US"],
        },
        "spaces": [
            {
                "erc": "ACME_NEWS",
                "name": "News",
                "friendlyUrl": "/acme-news",
                "defaultLanguage": "en-US",
                "languages": ["en-US"],
                **space,
            }
        ],
    }


def test_validate_guest_view():
    _, spaces, problems = site.validate(base_file(guestView=True))
    assert not problems and spaces[0]["guestView"] is True
    _, spaces, problems = site.validate(base_file())
    assert not problems and spaces[0]["guestView"] is None
    _, _, problems = site.validate(base_file(guestView="yes"))
    assert any("guestView" in p for p in problems)
    connect_only = {"site": base_file()["site"], "spaces": [{"erc": "OTHER", "create": False, "guestView": True}]}
    _, _, problems = site.validate(connect_only)
    assert any("guestView" in p for p in problems)


def test_design_libraries_have_no_guest_view():
    data = base_file()
    data["designLibraries"] = [{"erc": "ACME_DESIGN", "name": "Design", "guestView": True}]
    _, _, problems = site.validate(data)
    assert any("guestView" in p for p in problems)
