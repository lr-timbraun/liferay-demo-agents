"""Tomcat takes the scheme from LDM's TLS proxy (lib/lda/tomcat.py): the scaffold writes the ROOT context file with a
RemoteIpValve that also takes the port (#558), and the preflight reports a workspace without it (#522)."""

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))

from lda import tomcat  # noqa: E402

IMAGE_CONTEXT = (
    '<Context crossContext="true">\n'
    '\t<JarScanner className="com.liferay.support.tomcat.util.scan.NOPJarScanner" />\n'
    "</Context>"
)


def _scaffold():
    spec = importlib.util.spec_from_file_location("scaffold_workspace", ROOT / "scripts" / "scaffold-workspace.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_creates_the_context_file_with_the_image_line_and_the_valve(tmp_path):
    assert tomcat.ensure_root_context(tmp_path) == "created"
    text = (tmp_path / tomcat.ROOT_CONTEXT).read_text(encoding="utf-8")
    assert "NOPJarScanner" in text
    assert tomcat.has_valve(text)
    assert tomcat.problem(tmp_path) is None


def test_adds_the_valve_to_an_existing_file_and_keeps_the_rest(tmp_path):
    path = tmp_path / tomcat.ROOT_CONTEXT
    path.parent.mkdir(parents=True)
    path.write_text(IMAGE_CONTEXT.replace("</Context>", '\t<Resources cachingAllowed="false" />\n</Context>'))
    assert tomcat.ensure_root_context(tmp_path) == "updated"
    text = path.read_text(encoding="utf-8")
    assert "NOPJarScanner" in text and "cachingAllowed" in text
    assert tomcat.has_valve(text)
    assert text.rstrip().endswith("</Context>")


def test_leaves_a_file_with_the_valve_alone(tmp_path):
    tomcat.ensure_root_context(tmp_path)
    before = (tmp_path / tomcat.ROOT_CONTEXT).read_text(encoding="utf-8")
    assert tomcat.ensure_root_context(tmp_path) is None
    assert (tmp_path / tomcat.ROOT_CONTEXT).read_text(encoding="utf-8") == before


def test_a_file_without_a_closing_tag_is_left_unchanged(tmp_path):
    path = tmp_path / tomcat.ROOT_CONTEXT
    path.parent.mkdir(parents=True)
    path.write_text("<Context/>")
    assert tomcat.ensure_root_context(tmp_path) == "unreadable"
    assert path.read_text() == "<Context/>"


def test_a_commented_out_or_other_valve_does_not_count():
    assert not tomcat.has_valve(IMAGE_CONTEXT)
    assert not tomcat.has_valve(f"<Context><!-- {tomcat.VALVE} --></Context>")
    assert not tomcat.has_valve('<Context><Valve className="org.apache.catalina.valves.RemoteIpValve" /></Context>')
    assert not tomcat.has_valve(
        '<Context><Valve className="org.apache.catalina.valves.AccessLogValve" '
        'protocolHeader="X-Forwarded-Proto" /></Context>'
    )


def test_preflight_names_the_fix_for_a_missing_or_incomplete_file(tmp_path):
    missing = tomcat.problem(tmp_path)
    assert "is missing" in missing and "/lda:resume" in missing and "restart" in missing
    path = tmp_path / tomcat.ROOT_CONTEXT
    path.parent.mkdir(parents=True)
    path.write_text(IMAGE_CONTEXT)
    assert "no RemoteIpValve" in tomcat.problem(tmp_path)


def test_scaffold_reports_the_new_file_as_a_change_that_needs_a_restart(tmp_path, monkeypatch, capsys):
    scaffold = _scaffold()
    monkeypatch.chdir(tmp_path)
    assert scaffold.ensure_tomcat_proxy() == [tomcat.ROOT_CONTEXT.as_posix()]
    assert scaffold.ensure_tomcat_proxy() == []
    assert "already takes the scheme and port" in capsys.readouterr().out


OLD_VALVE = '<Valve className="org.apache.catalina.valves.RemoteIpValve" protocolHeader="X-Forwarded-Proto" />'


def test_the_valve_sets_the_local_port_to_the_proxy_port():
    """#558: without changeLocalPort, Liferay writes its connector port :8080 into the microservice routes."""
    assert tomcat.has_local_port(tomcat.DEFAULT_CONTEXT)
    assert tomcat.has_valve(OLD_VALVE) and not tomcat.has_local_port(OLD_VALVE)
    assert not tomcat.has_local_port(f"<Context><!-- {tomcat.VALVE} -->{OLD_VALVE}</Context>")


def test_adds_change_local_port_to_the_valve_of_an_earlier_scaffold(tmp_path):
    path = tmp_path / tomcat.ROOT_CONTEXT
    path.parent.mkdir(parents=True)
    path.write_text(IMAGE_CONTEXT.replace("</Context>", f"\t{OLD_VALVE}\n</Context>"))
    assert "changeLocalPort" in tomcat.problem(tmp_path) and "#558" in tomcat.problem(tmp_path)
    assert tomcat.ensure_root_context(tmp_path) == "updated"
    text = path.read_text(encoding="utf-8")
    assert text == tomcat.DEFAULT_CONTEXT.rstrip("\n")  # one valve, the image line kept
    assert tomcat.problem(tmp_path) is None
    assert tomcat.ensure_root_context(tmp_path) is None


def test_replaces_change_local_port_false_and_keeps_other_attributes(tmp_path):
    path = tmp_path / tomcat.ROOT_CONTEXT
    path.parent.mkdir(parents=True)
    path.write_text(
        '<Context><Valve className="org.apache.catalina.valves.RemoteIpValve" changeLocalPort="false" '
        'protocolHeader="X-Forwarded-Proto" internalProxies=".*"></Valve></Context>'
    )
    assert tomcat.ensure_root_context(tmp_path) == "updated"
    text = path.read_text(encoding="utf-8")
    assert text.count("changeLocalPort") == 1 and 'changeLocalPort="true">' in text
    assert 'internalProxies=".*"' in text and text.endswith("</Valve></Context>")
