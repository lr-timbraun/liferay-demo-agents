"""
Unit tests for deploy_microservice.py's health wait (#299): Liferay rewrites the routes while it registers a
redeployed extension, and a service that reads them at startup can exit. The deploy does not retry blindly: once Liferay
has registered the application, restart_if_stale restarts a container (stopped or not) that started before the routes'
last write, and require_healthy then fails with the container's log, without another restart.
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
        return "c0ffee" if args[0] == "ps" else ""

    def container_log(service, lines):
        commands.append("logs")
        return "FileNotFoundError: /etc/liferay/lxc/routes/x"

    monkeypatch.setattr(script, "container_health", container_health)
    monkeypatch.setattr(script, "docker", docker)
    monkeypatch.setattr(script, "container_log", container_log)
    return commands


def test_a_healthy_container_passes(script, monkeypatch):
    commands = fake_container(script, monkeypatch, ["starting", "starting", "healthy"])
    script.require_healthy(SERVICE)
    assert commands == []


@pytest.mark.parametrize("health", ["exited", "", "unhealthy"])
def test_an_unhealthy_container_fails_with_its_log_and_is_not_restarted(script, monkeypatch, health):
    commands = fake_container(script, monkeypatch, ["starting", health])
    with pytest.raises(SystemExit) as failure:
        script.require_healthy(SERVICE)
    assert "restart" not in commands
    assert f"is '{health or 'missing'}'" in str(failure.value) and "FileNotFoundError" in str(failure.value)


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


def stale(script, monkeypatch, tmp_path, started_before):
    monkeypatch.setattr(script, "started_before", lambda container, folders: started_before)
    return tmp_path


def test_a_container_that_stopped_before_the_routes_were_rewritten_is_restarted_once(script, monkeypatch, tmp_path):
    commands = fake_container(script, monkeypatch, ["exited"], after_restart=["starting", "healthy"])
    script.restart_if_stale(stale(script, monkeypatch, tmp_path, True), SERVICE, "acme-claims")
    script.require_healthy(SERVICE)
    assert commands.count("restart") == 1


def test_a_container_that_stops_again_after_the_restart_fails(script, monkeypatch, tmp_path):
    commands = fake_container(script, monkeypatch, ["exited"], after_restart=["starting", "exited"])
    with pytest.raises(SystemExit) as failure:
        script.restart_if_stale(stale(script, monkeypatch, tmp_path, True), SERVICE, "acme-claims")
    assert commands.count("restart") == 1
    assert "is 'exited' after the restart" in str(failure.value)


def test_a_container_that_crashed_after_the_routes_settled_is_not_restarted(script, monkeypatch, tmp_path):
    """Not the routes race: a code problem, reported with the log."""
    commands = fake_container(script, monkeypatch, ["exited"])
    script.restart_if_stale(stale(script, monkeypatch, tmp_path, False), SERVICE, "acme-claims")
    with pytest.raises(SystemExit):
        script.require_healthy(SERVICE)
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
