"""Unit tests for the LDM workarounds in lib/lda/microservices.py (#158, #159)."""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))

from lda import microservices as ms  # noqa: E402


def write_routes(folder, protocol="https", domain="test.demo:8080"):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "com.liferay.lxc.dxp.server.protocol").write_text(protocol, encoding="utf-8")
    for name in ms.DXP_DOMAIN_FILES:
        (folder / name).write_text(domain, encoding="utf-8")


def test_repair_strips_the_container_port(tmp_path):
    write_routes(tmp_path)
    (tmp_path / "com.liferay.lxc.dxp.domains").write_text("test.demo:8080,other.demo:8080", encoding="utf-8")
    assert ms.repair_dxp_routes(tmp_path) == list(ms.DXP_DOMAIN_FILES)
    assert (tmp_path / "com.liferay.lxc.dxp.mainDomain").read_text(encoding="utf-8") == "test.demo"
    assert (tmp_path / "com.liferay.lxc.dxp.domains").read_text(encoding="utf-8") == "test.demo,other.demo"
    assert ms.repair_dxp_routes(tmp_path) == []  # idempotent


def test_repair_leaves_other_ports_and_http_alone(tmp_path):
    write_routes(tmp_path / "a", domain="test.demo:18080")
    assert ms.repair_dxp_routes(tmp_path / "a") == []
    write_routes(tmp_path / "b", protocol="http")
    assert ms.repair_dxp_routes(tmp_path / "b") == []
    assert ms.repair_dxp_routes(tmp_path / "missing") == []


def test_image_override_round_trip():
    entries = {
        "LdaUpper-acme": ("ldaupper-acme:latest", "C:/Liferay/Projects/LdaUpper/client-extensions/acme"),
        "LdaUpper-other": ("ldaupper-other:latest", "/home/demo/LdaUpper/client-extensions/other"),
    }
    text = ms.render_image_overrides(entries)
    assert text.startswith(ms.OVERRIDE_HEADER) and "\nservices:\n" in text
    assert ms.read_image_overrides(text) == entries
    assert ms.render_image_overrides({}) == ""


def test_foreign_override_is_not_ours():
    assert ms.read_image_overrides("services:\n  web:\n    image: nginx\n") is None


def test_needs_image_override():
    assert ms.needs_image_override("LdaUpper-acmeclaimsactions")
    assert not ms.needs_image_override("ldatest-acmeclaimsactions")
