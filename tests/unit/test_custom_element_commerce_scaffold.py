"""deploy_custom_element.py --new <name> --commerce copies the commerce module (#117): agents cannot copy plugin
files themselves (the sandbox refuses a plugin file even as a copy source)."""

import importlib.util
import pathlib

import pytest

SCRIPT = pathlib.Path(__file__).resolve().parents[2] / "skills" / "create-custom-element" / "scripts"


@pytest.fixture
def script():
    spec = importlib.util.spec_from_file_location(
        "deploy_custom_element_under_test", SCRIPT / "deploy_custom_element.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_new_with_commerce_adds_the_module(script, tmp_path, capsys):
    script.new_project(tmp_path, "acme-quick-order", None, commerce=True)
    module = tmp_path / "liferay" / "client-extensions" / "acme-quick-order" / "src" / "commerce.js"
    assert module.read_bytes() == script.COMMERCE_MODULE.read_bytes()
    assert "src/commerce.js" in capsys.readouterr().out


def test_new_without_commerce_has_no_module(script, tmp_path):
    script.new_project(tmp_path, "acme-ticket-board", None)
    assert not (tmp_path / "liferay" / "client-extensions" / "acme-ticket-board" / "src" / "commerce.js").exists()
