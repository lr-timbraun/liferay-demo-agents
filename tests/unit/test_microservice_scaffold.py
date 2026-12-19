"""Unit tests for deploy_microservice.py --new (scaffold) and the consistency checks of --check (#141)."""

import json
import pathlib
import re
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))

from lda import microservices as ms  # noqa: E402

TEMPLATES = ROOT / "skills" / "liferay-microservices" / "templates"


def check(project):
    descriptor = (project / "client-extension.yaml").read_text(encoding="utf-8")
    lcp = json.loads((project / "LCP.json").read_text(encoding="utf-8"))
    return ms.consistency_problems(project, descriptor, lcp)


def new(tmp_path, stack, name="acme-orders-actions"):
    target = tmp_path / name
    ms.scaffold(TEMPLATES, target, name, stack)
    return target


@pytest.mark.parametrize("stack", sorted(ms.STACKS))
def test_new_project_is_consistent(tmp_path, stack):
    project = new(tmp_path, stack)
    problems, warnings = check(project)
    assert problems == []
    assert any("still the template's example" in w for w in warnings)
    descriptor = (project / "client-extension.yaml").read_text(encoding="utf-8")
    assert "acme-claims" not in descriptor and "ACME Claims Actions" not in descriptor
    assert re.search(r"^acme-orders-actions-oaua:$", descriptor, flags=re.M)
    assert re.search(r"^acme-orders-actions-triage:$", descriptor, flags=re.M)
    assert "name: Acme Orders Actions" in descriptor
    lcp = json.loads((project / "LCP.json").read_text(encoding="utf-8"))
    assert lcp["id"] == "acmeordersactions"
    assert lcp["env"]["LIFERAY_OAUTH_APPLICATION_EXTERNAL_REFERENCE_CODES"] == "acme-orders-actions-oaua"
    for wiring in ("object-actions.json", "object-validation-rules.json"):
        assert json.loads((project / wiring).read_text(encoding="utf-8")) == []


def test_new_spring_boot_project_renames_package_and_class(tmp_path):
    project = new(tmp_path, "spring-boot")
    package_dir = project / "src" / "main" / "java" / "com" / "acme" / "orders" / "actions"
    application = package_dir / "AcmeOrdersActionsApplication.java"
    assert application.is_file()
    assert "package com.acme.orders.actions;" in application.read_text(encoding="utf-8")
    assert not (project / "src" / "main" / "java" / "com" / "acme" / "claims").exists()
    properties = (project / "src" / "main" / "resources" / "application-default.properties").read_text(encoding="utf-8")
    assert "reference.codes=acme-orders-actions-oaua" in properties


def test_java_package_falls_back_for_invalid_words():
    assert ms.java_package("acme-orders") == "com.acme.orders"
    assert ms.java_package("acme-2fa") == "com.acme2fa"
    assert ms.java_package("new-hire") == "com.newhire"


@pytest.mark.parametrize("name", ["Acme-Orders", "acme_orders", "2acme", "acme--orders"])
def test_new_refuses_bad_names(tmp_path, name):
    with pytest.raises(ValueError, match="lowercase words"):
        ms.scaffold(TEMPLATES, tmp_path / "x", name, "python")


def test_new_refuses_existing_folder(tmp_path):
    new(tmp_path, "python")
    with pytest.raises(ValueError, match="already exists"):
        new(tmp_path, "python")


def edit(path, old, new_text):
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new_text), encoding="utf-8")


def test_check_catches_a_mismatched_application_erc(tmp_path):
    project = new(tmp_path, "spring-boot")
    edit(
        project / "src" / "main" / "resources" / "application-default.properties",
        "codes=acme-orders-actions-oaua",
        "codes=other-oaua",
    )
    edit(
        project / "client-extension.yaml",
        "oAuth2ApplicationExternalReferenceCode: acme-orders-actions-oaua\n    resourcePath: /claims/triage",
        "oAuth2ApplicationExternalReferenceCode: other-oaua\n    resourcePath: /claims/triage",
    )
    problems, _ = check(project)
    assert any("application-default.properties" in p and "other-oaua" in p for p in problems)
    assert any(
        "'acme-orders-actions-triage' oAuth2ApplicationExternalReferenceCode is 'other-oaua'" in p for p in problems
    )


def test_check_catches_a_mismatched_port(tmp_path):
    project = new(tmp_path, "python")
    edit(project / "LCP.json", '"loadBalancer": {"targetPort": 8000}', '"loadBalancer": {"targetPort": 8001}')
    problems, _ = check(project)
    assert any("the port differs" in p and "loadBalancer.targetPort = 8001" in p for p in problems)


def test_check_catches_a_missing_routes_variable(tmp_path):
    project = new(tmp_path, "python")
    lcp = json.loads((project / "LCP.json").read_text(encoding="utf-8"))
    del lcp["env"]["LIFERAY_ROUTES_DXP"]
    (project / "LCP.json").write_text(json.dumps(lcp), encoding="utf-8")
    problems, _ = check(project)
    assert any("env.LIFERAY_ROUTES_DXP must be '/etc/liferay/lxc/dxp-metadata'" in p for p in problems)


@pytest.mark.parametrize("stack", sorted(ms.STACKS))
def test_check_catches_a_function_without_a_route(tmp_path, stack):
    project = new(tmp_path, stack)
    edit(project / "client-extension.yaml", "resourcePath: /claims/triage", "resourcePath: /claims/tirage")
    problems, _ = check(project)
    assert any("calls /claims/tirage, but no code serves it" in p for p in problems)


def test_check_catches_a_wrong_lcp_id(tmp_path):
    project = new(tmp_path, "python")
    edit(project / "LCP.json", '"id": "acmeordersactions"', '"id": "acmeorders"')
    problems, _ = check(project)
    assert any("LCP.json id is 'acmeorders', expected 'acmeordersactions'" in p for p in problems)


def test_unwired_validation_rule_is_a_warning(tmp_path):
    project = new(tmp_path, "python")
    problems, warnings = check(project)
    assert problems == []
    assert any("'acme-orders-actions-amount-limit' is not wired" in w for w in warnings)


def test_java_routes_combine_class_and_method_mappings(tmp_path):
    source = tmp_path / "src" / "main" / "java" / "x" / "A.java"
    source.parent.mkdir(parents=True)
    source.write_text(
        '@RequestMapping("/orders")\nclass A {\n@PostMapping("/approve")\nvoid a() {}\n@GetMapping\nvoid b() {}\n}',
        encoding="utf-8",
    )
    assert ms.code_routes(tmp_path) == {"/orders/approve", "/orders"}


@pytest.mark.parametrize("stack", sorted(ms.STACKS))
def test_new_project_serves_the_example_custom_route(tmp_path, stack):
    project = new(tmp_path, stack)
    assert "/claims/estimate" in ms.code_routes(project)
    _, warnings = check(project)
    assert any("example custom route /claims/estimate" in w for w in warnings)


def only_custom_routes(project, app):
    """The project with its functions removed from client-extension.yaml and app.py replaced (#16)."""
    descriptor = (project / "client-extension.yaml").read_text(encoding="utf-8")
    (project / "client-extension.yaml").write_text(descriptor.split("acme-orders-actions-triage:")[0], encoding="utf-8")
    (project / "app.py").write_text(app, encoding="utf-8")


def test_a_project_with_only_a_custom_route_is_valid(tmp_path):
    project = new(tmp_path, "python")
    only_custom_routes(project, '@app.get("/ready")\ndef r(): ...\n@app.get("/quotes")\ndef q(): ...\n')
    problems, warnings = check(project)
    assert problems == []
    assert not any("example" in w for w in warnings)


def test_a_project_serving_only_its_readiness_path_is_refused(tmp_path):
    project = new(tmp_path, "python")
    only_custom_routes(project, '@app.get("/ready")\ndef r(): ...\n')
    problems, _ = check(project)
    assert any("serves nothing but its readiness path" in p for p in problems)


@pytest.mark.parametrize("stack", sorted(ms.STACKS))
@pytest.mark.parametrize("name", ["acme-claims-actions", "acme-claims-portal"])
def test_new_project_named_like_the_template(tmp_path, stack, name):
    """#261: names that start with the template's name or prefix are replaced once, not twice."""
    project = new(tmp_path, stack, name)
    descriptor = (project / "client-extension.yaml").read_text(encoding="utf-8")
    assert re.search(rf"^{name}-oaua:$", descriptor, flags=re.M)
    assert re.search(rf"^{name}-triage:$", descriptor, flags=re.M)
    assert f"{name}-actions-" not in descriptor and "-actions-actions" not in descriptor
    lcp = json.loads((project / "LCP.json").read_text(encoding="utf-8"))
    assert lcp["env"]["LIFERAY_OAUTH_APPLICATION_EXTERNAL_REFERENCE_CODES"] == f"{name}-oaua"
    assert check(project)[0] == []
