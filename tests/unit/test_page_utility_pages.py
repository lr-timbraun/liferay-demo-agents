"""Unit tests for utility pages (sign in, error pages) in page_assembly_api.py (#306)."""

import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "page_assembly_api", ROOT / "skills/page-creation/scripts/page_assembly_api.py"
)
api = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(api)

LAYOUT = {
    "type": "UtilityPage",
    "utilityType": "Login",
    "default": True,
    "site": "ACME",
    "page": "acme-sign-in",
    "name": "Sign In",
    "friendlyUrl": "/sign-in",
    "masterPage": "acme-master",
    "elements": [{"id": "login", "widget": "com_liferay_login_web_portlet_LoginPortlet", "decoration": "barebone"}],
}


def build(**changes):
    assembler = api.Assembler(dict(LAYOUT, **changes), None)
    return assembler, assembler.build()


def test_a_login_page_body():
    assembler, body = build()
    assert assembler.errors == []
    assert body["type"] == "Login"
    assert body["markedAsDefault"] is True
    assert body["name"] == "Sign In"
    assert body["friendlyUrlPath_i18n"] == {"en-US": "/sign-in"}
    assert [s["externalReferenceCode"] for s in body["pageSpecifications"]] == ["acme-sign-in", "acme-sign-in-draft"]


def test_a_utility_page_needs_a_known_type_and_a_master_page():
    assembler, _ = build(utilityType="Welcome", masterPage=None)
    assert any("'utilityType'" in e for e in assembler.errors)
    assert any("[page-creation.master-page-required]" in e for e in assembler.errors)


def test_content_page_keys_are_refused_on_a_utility_page():
    assembler, _ = build(parentPage="home")
    assert any("unknown properties ['parentPage']" in e for e in assembler.errors)


def test_rename_specifications_uses_the_generated_codes():
    _, body = build()
    published, draft = api.rename_specifications(body["pageSpecifications"], "f6851a53")
    assert published["externalReferenceCode"] == "f6851a53"
    assert published["draftContentPageSpecificationExternalReferenceCode"] == "f6851a53-draft"
    assert draft["externalReferenceCode"] == "f6851a53-draft"
    assert published["pageExperiences"][0]["externalReferenceCode"] == "f6851a53-default"
    assert draft["pageExperiences"][0]["externalReferenceCode"] == "f6851a53-draft-default"
    assert body["pageSpecifications"][0]["externalReferenceCode"] == "acme-sign-in"  # the original is unchanged


class Recorder:
    """Answers the utility page requests and records them."""

    def __init__(self, stored_ercs, default_after_put):
        self.stored_ercs, self.default_after_put, self.calls = stored_ercs, default_after_put, []

    def request(self, method, path, body=None):
        self.calls.append((method, path, body))
        if method == "GET":
            if self.stored_ercs is None:
                return 404, {}
            return 200, {"items": [{"externalReferenceCode": e} for e in self.stored_ercs]}
        if method == "PUT":
            return 200, {"markedAsDefault": self.default_after_put}
        return 200, {}


def test_a_page_created_elsewhere_is_updated_with_its_own_specification_codes():
    _, body = build()
    liferay = Recorder(["f6851a53", "f6851a53-draft"], default_after_put=True)
    status, _, spec_erc = api.send_utility_page(liferay, "/sites/ACME/utility-pages/acme-sign-in", LAYOUT, body)
    assert status == 200 and spec_erc == "f6851a53"
    put = next(c for c in liferay.calls if c[0] == "PUT")
    assert [s["externalReferenceCode"] for s in put[2]["pageSpecifications"]] == ["f6851a53", "f6851a53-draft"]
    assert not any(c[0] == "PATCH" for c in liferay.calls)


def test_a_new_page_keeps_the_script_codes_and_is_marked_default_after_the_put():
    _, body = build()
    liferay = Recorder(None, default_after_put=False)
    status, _, spec_erc = api.send_utility_page(liferay, "/sites/ACME/utility-pages/acme-sign-in", LAYOUT, body)
    assert status == 200 and spec_erc is None
    assert ("PATCH", "/sites/ACME/utility-pages/acme-sign-in", {"markedAsDefault": True}) in liferay.calls
