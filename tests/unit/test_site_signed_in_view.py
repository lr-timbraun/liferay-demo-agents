"""Unit tests for signedInView on Spaces (#447).

Liferay gives its User role VIEW in every new Space's CMS default permissions and copies it onto each item, so every
signed-in user sees all of a Space's content. signedInView false takes User out of the defaults and off the items
already in the Space; true writes Liferay's defaults back. A content file's guestView true cannot open a closed Space.
"""

import importlib.util
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))
SPEC = importlib.util.spec_from_file_location(
    "deploy_site", ROOT / "skills/space-site-management/scripts/deploy_site.py"
)
site = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(site)

from lda import guest  # noqa: E402

# A new Space's defaults on 2026.Q4.3 (shortened).
DEFAULTS = {
    "OBJECT_ENTRY_FOLDERS": {"Owner": ["VIEW", "UPDATE"], "User": ["VIEW", "SUBSCRIBE"]},
    "L_CONTENTS": {"Owner": ["VIEW", "DELETE"], "Asset Library Member": ["VIEW"], "User": ["VIEW"]},
    "L_FILES": {"Owner": ["VIEW", "DOWNLOAD_FILE"], "User": ["VIEW"]},
}
CLOSED = {
    "OBJECT_ENTRY_FOLDERS": {"Owner": ["VIEW", "UPDATE"]},
    "L_CONTENTS": {"Owner": ["VIEW", "DELETE"], "Asset Library Member": ["VIEW"]},
    "L_FILES": {"Owner": ["VIEW", "DOWNLOAD_FILE"]},
}


def test_closing_removes_only_user_and_keeps_the_input():
    before = json.loads(json.dumps(DEFAULTS))
    assert site.merge_role_defaults(DEFAULTS, "User", site.USER_DEFAULTS, False) == CLOSED
    assert before == DEFAULTS


def test_opening_writes_liferays_user_defaults_back():
    assert site.merge_role_defaults(CLOSED, "User", site.USER_DEFAULTS, True) == DEFAULTS
    assert site.merge_role_defaults(DEFAULTS, "User", site.USER_DEFAULTS, True) == DEFAULTS


def test_user_defaults_match():
    assert site.role_defaults_match(DEFAULTS, "User", site.USER_DEFAULTS, True)
    assert not site.role_defaults_match(DEFAULTS, "User", site.USER_DEFAULTS, False)
    assert site.role_defaults_match(CLOSED, "User", site.USER_DEFAULTS, False)
    assert not site.role_defaults_match(CLOSED, "User", site.USER_DEFAULTS, True)


ITEM = [
    {"roleName": "Owner", "actionIds": ["VIEW", "UPDATE"]},
    {"roleName": "User", "actionIds": ["VIEW"]},
    {"roleName": "Asset Library Member", "actionIds": ["VIEW"]},
]


def test_item_closing_drops_user_and_keeps_every_other_role():
    update = site.item_permissions_with_user(ITEM, False)
    assert update == [ITEM[0], ITEM[2]]
    assert site.item_permissions_with_user(update, False) is None
    assert not site.user_views(update)


def test_item_opening_gives_user_view():
    closed = [ITEM[0], ITEM[2]]
    assert site.item_permissions_with_user(closed, True) == closed + [{"roleName": "User", "actionIds": ["VIEW"]}]
    assert site.item_permissions_with_user(ITEM, True) is None
    subscribed = [{"roleName": "User", "actionIds": ["SUBSCRIBE"]}]
    assert site.item_permissions_with_user(subscribed, True) == [
        {"roleName": "User", "actionIds": ["SUBSCRIBE", "VIEW"]}
    ]


def space_file(**space):
    return {
        "site": {"erc": "S", "name": "S", "friendlyUrl": "/s", "defaultLanguage": "en-US", "languages": ["en-US"]},
        "spaces": [
            {
                "erc": "SP",
                "name": "Sp",
                "friendlyUrl": "/sp",
                "defaultLanguage": "en-US",
                "languages": ["en-US"],
                **space,
            }
        ],
    }


def messages(data):
    return [p for p in site.validate(data)[2]]


def test_validate_signed_in_view():
    assert messages(space_file(signedInView=False)) == []
    assert site.validate(space_file(signedInView=False))[1][0]["signedInView"] is False
    assert site.validate(space_file())[1][0]["signedInView"] is None
    assert messages(space_file(signedInView="no")) == ["spaces[0].signedInView: must be true or false"]


def test_signed_in_view_only_where_the_space_is_created():
    (problem,) = messages({**space_file(), "spaces": [{"erc": "SP", "create": False, "signedInView": False}]})
    assert "[space-site-management.signed-in-view-creator-only]" in problem


def test_a_closed_space_cannot_be_public():
    (problem,) = messages(space_file(signedInView=False, guestView=True))
    assert "[space-site-management.closed-space-not-public]" in problem
    assert messages(space_file(signedInView=True, guestView=True)) == []
    assert messages(space_file(signedInView=False, guestView=False)) == []


class FakeLiferay:
    """Answers the default permissions query of one Space."""

    def __init__(self, defaults):
        self.defaults = defaults

    def get(self, path):
        items = []
        if self.defaults is not None:
            items = [
                {
                    "className": guest.SPACE_CLASS,
                    "classExternalReferenceCode": "SP",
                    "defaultPermissions": json.dumps(self.defaults),
                }
            ]
        return 200, {"items": items}


def test_space_is_closed_reads_the_user_default_on_contents():
    assert guest.space_is_closed(FakeLiferay(CLOSED), "SP")
    assert not guest.space_is_closed(FakeLiferay(DEFAULTS), "SP")
    assert not guest.space_is_closed(FakeLiferay(None), "SP")  # no such Space: the content script says so later
