"""Waiting until Liferay answers through LDM's proxy (lib/lda/reachable.py) and its use before the agent admin's
first login (scripts/provision-agent-admin.py, #523)."""

import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))

from lda import reachable  # noqa: E402


@pytest.fixture
def no_sleep(monkeypatch):
    clock = iter(range(0, 100000, 10))
    monkeypatch.setattr(reachable.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(reachable.time, "time", lambda: next(clock))


def provision():
    spec = importlib.util.spec_from_file_location(
        "provision_agent_admin", ROOT / "scripts" / "provision-agent-admin.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_wait_returns_once_the_home_page_answers(no_sleep):
    answers = iter([404, None, 404, 200])
    code, waited = reachable.wait("https://acme.demo/", probe=lambda url: next(answers))
    assert code == 200 and waited > 0


def test_wait_gives_up_after_the_timeout(no_sleep):
    code, waited = reachable.wait("https://acme.demo/", timeout=60, probe=lambda url: 404)
    assert code == 404 and waited >= 60


def test_the_agent_admin_waits_for_the_proxy_before_logging_in(monkeypatch, no_sleep, capsys):
    module = provision()
    answers = iter([404, 404, 200])
    monkeypatch.setattr(module.reachable, "status", lambda url: next(answers))
    module.wait_for_liferay("https://acme.demo")
    assert "Waiting until Liferay answers at https://acme.demo/ (HTTP 404" in capsys.readouterr().out


def test_the_agent_admin_stops_when_liferay_never_answers(monkeypatch, no_sleep, capsys):
    module = provision()
    monkeypatch.setattr(module.reachable, "status", lambda url: 404)
    with pytest.raises(SystemExit):
        module.wait_for_liferay("https://acme.demo", timeout=60)
    assert "Liferay does not answer at https://acme.demo/" in capsys.readouterr().out


def test_a_wrong_password_and_an_unreachable_api_read_differently(monkeypatch, capsys):
    module = provision()
    monkeypatch.setattr(module, "wait_for_liferay", lambda host: None)
    monkeypatch.setattr(module.env, "get_host", lambda: "https://acme.demo")
    monkeypatch.setattr(module.env, "get_admin_email", lambda: "admin@acme.demo")
    monkeypatch.setattr(module.env, "get_admin_password", lambda: "secret")
    for code, expected in ((401, "wrong email or password"), (404, "failed with HTTP 404")):
        monkeypatch.setattr(module, "make_request", lambda url, code=code, **kwargs: (code, {}))
        with pytest.raises(SystemExit):
            module.main()
        assert expected in capsys.readouterr().out
