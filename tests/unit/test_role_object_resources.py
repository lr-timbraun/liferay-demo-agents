"""Object resources under the names the roles API reports (#530): 2026.Q1.16 reports an object definition's resource
as ObjectDefinition#<external reference code>, other releases as its className; the scripts compare by className."""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))

from lda import roles  # noqa: E402

PREFIX = "com.liferay.object.model.ObjectDefinition#"
NEWS = {"id": 37601, "externalReferenceCode": "ACME_NEWS", "className": PREFIX + "M4E3"}


class FakeLiferay:
    def __init__(self, definitions):
        self.definitions = definitions
        self.listings = 0

    def get(self, path):
        assert path.startswith(roles.OBJECT_DEFINITIONS)
        self.listings += 1
        return 200, {"items": list(self.definitions), "lastPage": 1}


def role(*names):
    return {
        "rolePermissions": [{"resourceName": n, "scope": 2, "primaryKey": "1", "actionIds": ["VIEW"]} for n in names]
    }


def test_every_reported_name_maps_to_the_class_name():
    liferay = FakeLiferay([NEWS])
    for name in (PREFIX + "M4E3", PREFIX + "37601", PREFIX + "ACME_NEWS"):
        stored = roles.normalize(liferay, role(name))
        assert stored["rolePermissions"][0]["resourceName"] == NEWS["className"]


def test_other_resources_stay_and_need_no_listing():
    liferay = FakeLiferay([NEWS])
    stored = roles.normalize(liferay, role("com.liferay.document.library.kernel.model.DLFileEntry"))
    assert stored["rolePermissions"][0]["resourceName"] == "com.liferay.document.library.kernel.model.DLFileEntry"
    assert liferay.listings == 0


def test_a_definition_created_during_the_run_is_found():
    liferay = FakeLiferay([NEWS])
    roles.normalize(liferay, role(PREFIX + "ACME_NEWS"))
    liferay.definitions.append({"id": 37700, "externalReferenceCode": "ACME_EVENT", "className": PREFIX + "Q9Z1"})
    stored = roles.normalize(liferay, role(PREFIX + "ACME_EVENT"))
    assert stored["rolePermissions"][0]["resourceName"] == PREFIX + "Q9Z1"
    assert liferay.listings == 2


def test_holds_matches_a_grant_reported_by_external_reference_code():
    liferay = FakeLiferay([NEWS])
    stored = roles.normalize(
        liferay,
        {
            "rolePermissions": [
                {"resourceName": PREFIX + "ACME_NEWS", "scope": 1, "primaryKey": "9", "actionIds": ["VIEW"]}
            ]
        },
    )
    assert roles.holds(stored, NEWS["className"], "VIEW")


def test_add_entry_resource_reported_by_external_reference_code_maps_to_the_id():
    liferay = FakeLiferay([NEWS])
    stored = roles.normalize(liferay, role("com.liferay.object#ACME_NEWS", "com.liferay.object#37601"))
    assert [p["resourceName"] for p in stored["rolePermissions"]] == ["com.liferay.object#37601"] * 2
    assert liferay.listings == 1
