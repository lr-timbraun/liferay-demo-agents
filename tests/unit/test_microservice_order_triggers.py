"""Unit tests for object action triggers of system objects in deploy_microservice.py --check (#19).

Liferay's order object L_COMMERCE_ORDER has two triggers of its own, liferay/commerce_order_status and
liferay/commerce_payment_status, and refuses `standalone` on every system object (checked on 2026.Q4.3).
"""

import importlib.util
import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))

from lda import microservices as ms  # noqa: E402

TEMPLATES = ROOT / "skills" / "liferay-microservices" / "templates"
SCRIPT = ROOT / "skills" / "liferay-microservices" / "scripts" / "deploy_microservice.py"


def deploy_script():
    spec = importlib.util.spec_from_file_location("deploy_microservice", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def project_with_actions(tmp_path, actions):
    project = tmp_path / "acme-orders-actions"
    ms.scaffold(TEMPLATES, project, "acme-orders-actions", "python")
    (project / "object-actions.json").write_text(json.dumps(actions), encoding="utf-8")
    return project


def action(obj, trigger):
    return {"object": obj, "name": "notifyOrder", "trigger": trigger, "action": "acme-orders-actions-triage"}


@pytest.mark.parametrize("trigger", ["liferay/commerce_order_status", "liferay/commerce_payment_status", "onAfterAdd"])
def test_check_accepts_the_order_triggers(tmp_path, trigger):
    project = project_with_actions(tmp_path, [action("L_COMMERCE_ORDER", trigger)])
    problems, _, _, actions, _ = deploy_script().validate(project)
    assert [p for p in problems if "trigger" in p] == []
    assert actions[0]["trigger"] == trigger


def test_check_refuses_an_order_trigger_on_another_object(tmp_path):
    project = project_with_actions(tmp_path, [action("ACME_CLAIM", "liferay/commerce_order_status")])
    problems, *_ = deploy_script().validate(project)
    assert any("'liferay/commerce_order_status' is a trigger of L_COMMERCE_ORDER only" in p for p in problems)


def test_check_refuses_standalone_on_a_system_object(tmp_path):
    project = project_with_actions(tmp_path, [action("L_COMMERCE_ORDER", "standalone")])
    problems, *_ = deploy_script().validate(project)
    assert any("Liferay refuses 'standalone' on a system object" in p for p in problems)


def test_trigger_problems():
    assert ms.object_action_trigger_problem("ACME_CLAIM", "standalone") is None
    assert ms.object_action_trigger_problem("L_COMMERCE_ORDER", "onAfterUpdate") is None
    assert "must be one of" in ms.object_action_trigger_problem("ACME_CLAIM", "onAfterSave")
