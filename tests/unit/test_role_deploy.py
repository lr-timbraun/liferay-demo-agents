"""Unit tests for deploy_role.py: resolving role file rows into Liferay resources (#320)."""

import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "deploy_role", ROOT / "skills/user-permission-management/scripts/deploy_role.py"
)
roles = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(roles)

WIDGET_PORTLET = "com_liferay_client_extension_web_internal_portlet_ClientExtensionEntryPortlet_42_LXC_acme_claim_form"


def role_file(*rows):
    return {
        "erc": "ACME_ROLE",
        "type": "regular",
        "name": "Acme",
        "title": {"en-US": "Acme"},
        "permissions": list(rows),
    }


def test_widget_row_resolves_to_the_portlet_id_with_the_company_id():
    resolver = roles.Resolver(liferay=None, company_id=42)
    assert resolver.resources("widget:acme-claim-form", ["VIEW", "ADD_TO_PAGE"]) == [
        (WIDGET_PORTLET, ["VIEW", "ADD_TO_PAGE"])
    ]


def test_widget_row_is_valid():
    assert roles.validate(role_file({"resource": "widget:acme-claim-form", "actions": ["VIEW"]})) == []


def test_widget_row_needs_a_client_extension_erc():
    for resource in ("widget:", "widget:LXC:acme", "widget:Acme_Form"):
        problems = roles.validate(role_file({"resource": resource, "actions": ["VIEW"]}))
        assert problems and "client extension ERC" in problems[0], resource


def test_plain_resource_names_pass_through():
    resolver = roles.Resolver(liferay=None, company_id=42)
    assert resolver.resources("90", ["VIEW_CONTROL_PANEL"]) == [("90", ["VIEW_CONTROL_PANEL"])]


# Picklists (#285): an object row with VIEW or ADD_OBJECT_ENTRY includes reading the object's picklists.
PICKLIST = "com.liferay.list.type.model.ListTypeDefinition"


class FakeLiferay:
    def __init__(self, answers):
        self.answers = answers

    def get(self, path):
        return self.answers.get(path, (404, {}))


def resolver_with_ticket(fields):
    path = "/o/object-admin/v1.0/object-definitions/by-external-reference-code/TICKET"
    definition = {"id": 9, "className": "com.liferay.object.model.ObjectDefinition#X9", "objectFields": fields}
    return roles.Resolver(FakeLiferay({path: (200, definition)}), company_id=42)


PICKLIST_FIELDS = [{"name": "subject", "businessType": "Text"}, {"name": "priority", "businessType": "Picklist"}]


def test_object_access_records_picklist_fields():
    for actions in (["VIEW"], ["ADD_OBJECT_ENTRY"], ["UPDATE", "VIEW"]):
        resolver = resolver_with_ticket(PICKLIST_FIELDS)
        resolver.resources("object:TICKET", actions)
        assert resolver.picklist_objects == {"TICKET": ["priority"]}, actions


def test_no_picklist_read_without_view_or_add_or_without_picklist_fields():
    resolver = resolver_with_ticket(PICKLIST_FIELDS)
    resolver.resources("object:TICKET", ["UPDATE", "DELETE"])
    assert resolver.picklist_objects == {}
    resolver = resolver_with_ticket([{"name": "subject", "businessType": "Text"}])
    resolver.resources("object:TICKET", ["VIEW"])
    assert resolver.picklist_objects == {}


def test_regular_role_gets_company_view_on_picklists():
    row, message = roles.picklist_permission("regular", {"TICKET": ["priority"]}, 42, set())
    assert row == {"resourceName": PICKLIST, "actionIds": ["VIEW"], "scope": 1, "primaryKey": "42"}
    assert "TICKET (priority)" in message


def test_picklist_row_already_in_the_file_is_not_added_twice():
    wanted = {(PICKLIST, 1, "42", "VIEW")}
    assert roles.picklist_permission("regular", {"TICKET": ["priority"]}, 42, wanted) == (None, None)


def test_scoped_role_cannot_hold_the_picklist_read_and_is_warned():
    row, message = roles.picklist_permission("site", {"TICKET": ["priority"]}, 42, set())
    assert row is None and "regular role" in message


def test_no_picklist_objects_need_nothing():
    assert roles.picklist_permission("regular", {}, 42, set()) == (None, None)


# Per-item grants (#319): listed after deploying; --remove-item-grants removes them on documents and object or CMS
# entries, never on pages.
DOC = "com.liferay.document.library.kernel.model.DLFileEntry"
NEWS = "com.liferay.object.model.ObjectDefinition#N1"
LAYOUT = "com.liferay.portal.kernel.model.Layout"
ROLE = {
    "id": 5,
    "rolePermissions": [
        {"resourceName": NEWS, "scope": 4, "primaryKey": "101", "actionIds": ["VIEW", "UPDATE"]},
        {"resourceName": NEWS, "scope": 4, "primaryKey": "102", "actionIds": ["VIEW"]},
        {"resourceName": DOC, "scope": 4, "primaryKey": "201", "actionIds": ["VIEW"]},
        {"resourceName": LAYOUT, "scope": 4, "primaryKey": "301", "actionIds": ["VIEW"]},
        {"resourceName": NEWS, "scope": 2, "primaryKey": "77", "actionIds": ["VIEW"]},
        {"resourceName": LAYOUT, "scope": 4, "primaryKey": "302", "actionIds": []},
    ],
}


def test_item_grants_lists_individual_scope_per_resource():
    assert roles.item_grants(ROLE) == {
        DOC: [("201", ["VIEW"])],
        NEWS: [("101", ["UPDATE", "VIEW"]), ("102", ["VIEW"])],
        LAYOUT: [("301", ["VIEW"])],
    }


def test_report_names_each_resource_and_marks_pages_as_kept():
    lines = roles.item_grant_report(roles.item_grants(ROLE))
    assert f"  - {NEWS}: 2 item(s), UPDATE, VIEW" in lines
    assert f"  - {LAYOUT}: 1 item(s), VIEW (kept by --remove-item-grants)" in lines
    assert "does not control them" in lines[0]
    assert roles.item_grant_report({}) == []


def test_only_documents_and_entries_are_removable():
    assert roles.removable_item_resource(DOC)
    assert roles.removable_item_resource(NEWS)
    assert not roles.removable_item_resource(LAYOUT)
    assert not roles.removable_item_resource("com.liferay.journal.model.JournalArticle")


class RecordingLiferay:
    def __init__(self):
        self.removed = []

    def jsonws(self, method, **params):
        self.removed.append((method, params["name"], params["scope"], params["primKey"], params["actionId"]))
        return 200, {}


def test_removal_leaves_page_permissions_alone():
    liferay = RecordingLiferay()
    assert roles.remove_item_grants(liferay, ROLE, 42) == []
    removed = {(name, key, action) for _, name, scope, key, action in liferay.removed if scope == 4}
    assert removed == {(NEWS, "101", "UPDATE"), (NEWS, "101", "VIEW"), (NEWS, "102", "VIEW"), (DOC, "201", "VIEW")}
    assert all(m == "resourcepermission/remove-resource-permission" for m, *_ in liferay.removed)
