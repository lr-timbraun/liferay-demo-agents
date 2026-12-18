"""
Unit tests for deploy_microservice.py's health wait (#299): Liferay rewrites the routes while it registers a
redeployed extension, and a service that reads them at startup can exit. The deploy restarts a stopped container once
before it fails, and fails with the container's log when the restart does not help.
"""

import importlib.util
import pathlib

import pytest

SCRIPT = pathlib.Path(__file__).resolve().parents[2] / "skills" / "liferay-microservices" / "scripts"
SERVICE = "acmeclaims"


@pytest.fixture
def script(monkeypatch):
    spec = importlib.util.spec_from_file_location("deploy_microservice_health", SCRIPT / "deploy_microservice.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    clock = [0.0]  # sleep advances a fake clock, so a container that never gets healthy times out at once

    def sleep(seconds):
        clock[0] += seconds

    monkeypatch.setattr(module, "time", type("FakeTime", (), {"time": lambda: clock[0], "sleep": sleep}))
    return module


def fake_container(script, monkeypatch, before, after_restart=None):
    """A container whose health runs through `before` (staying in the last value) and, after a `docker restart`,
    through `after_restart`. Returns the docker commands run."""
    commands = []
    healths = list(before)

    def container_health(service):
        return healths.pop(0) if len(healths) > 1 else healths[0]

    def docker(*args):
        commands.append(args[0])
        if args[0] == "restart" and after_restart:
            healths[:] = list(after_restart)
        return ""

    def container_log(service, lines):
        commands.append("logs")
        return "FileNotFoundError: /etc/liferay/lxc/routes/x"

    monkeypatch.setattr(script, "container_health", container_health)
    monkeypatch.setattr(script, "docker", docker)
    monkeypatch.setattr(script, "container_log", container_log)
    return commands


def test_a_healthy_container_is_not_restarted(script, monkeypatch):
    commands = fake_container(script, monkeypatch, ["starting", "starting", "healthy"])
    script.ensure_healthy(SERVICE)
    assert commands == []


def test_the_log_includes_the_containers_stderr(script, monkeypatch):
    """`docker logs` replays the container's stderr, where Python writes its tracebacks, on its own stderr."""
    calls = []

    def run(command, **kwargs):
        calls.append((command, kwargs))
        return type("Result", (), {"stdout": "Traceback ...\nFileNotFoundError: x\n"})()

    monkeypatch.setattr(script.subprocess, "run", run)
    assert script.container_log(SERVICE, 40).endswith("FileNotFoundError: x")
    command, kwargs = calls[0]
    assert command == ["docker", "logs", "--tail", "40", SERVICE]
    assert kwargs["stderr"] is script.subprocess.STDOUT


def test_a_container_that_exited_is_restarted_once(script, monkeypatch, capsys):
    commands = fake_container(script, monkeypatch, ["starting", "exited"], after_restart=["starting", "healthy"])
    script.ensure_healthy(SERVICE)
    assert commands.count("restart") == 1
    out = capsys.readouterr().out
    assert "restarting it once" in out and "FileNotFoundError" in out


def test_a_container_that_exits_again_fails_with_its_log(script, monkeypatch):
    commands = fake_container(script, monkeypatch, ["exited"], after_restart=["starting", "exited"])
    with pytest.raises(SystemExit) as failure:
        script.ensure_healthy(SERVICE)
    assert commands.count("restart") == 1
    assert "is 'exited'" in str(failure.value) and "FileNotFoundError" in str(failure.value)


@pytest.mark.parametrize("health", ["", "unhealthy"])
def test_a_missing_or_running_unhealthy_container_is_not_restarted(script, monkeypatch, health):
    commands = fake_container(script, monkeypatch, [health])
    with pytest.raises(SystemExit):
        script.ensure_healthy(SERVICE)
    assert "restart" not in commands


def test_wait_stops_at_once_for_a_stopped_container(script, monkeypatch):
    calls = []
    monkeypatch.setattr(script, "container_health", lambda service: calls.append(service) or "exited")
    assert script.wait_healthy(SERVICE) == "exited"
    assert len(calls) == 1


@pytest.mark.parametrize(
    ("state", "health", "expected"),
    [
        ("running", "healthy", "healthy"),
        ("running", "starting", "starting"),
        ("exited", "unhealthy", "exited"),
        ("", "", ""),
    ],
)
def test_container_health_reports_the_state_of_a_stopped_container(script, monkeypatch, state, health, expected):
    monkeypatch.setattr(script, "docker", lambda *args: health if "Health" in args[-2] else state)
    assert script.container_health(SERVICE) == expected
