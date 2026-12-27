"""Unit tests for lib/lda/setup_check.py: the setup check of /lda:init (#501). The machine is faked: no tool runs."""

import json
from pathlib import Path

import pytest

from lda import setup_check as sc
from lda.requirements import (
    JAVA_VERSIONS,
    MIN_BLADE_VERSION,
    MIN_DOCKER_MEMORY_GB,
    MIN_LDM_VERSION,
    MIN_NODE_VERSION,
    MIN_PYTHON_VERSION,
    RECOMMENDED_DOCKER_MEMORY_GB,
    TESTED_LDM_VERSION,
)

# Values that move with lib/lda/requirements.py are built from it, so an update there breaks no test (#627).
NEXT_LDM = ".".join([*TESTED_LDM_VERSION.split(".")[:-1], str(int(TESTED_LDM_VERSION.split(".")[-1]) + 1)])
UNSUPPORTED_JAVA = max(JAVA_VERSIONS) + 1

ALL_TOOLS = ("python", "docker", "ldm", "mkcert", "java", "javac", "blade", "node", "git", "gh")

DOCTOR = {
    "schema_version": 1,
    "status": "fail",
    "checks": [
        {"name": "Docker Engine", "subsystem": "docker", "status": "pass", "detail": "Running (v29.9.2)"},
        {"name": "Docker Compose", "subsystem": "docker", "status": "pass", "detail": "Plugin v2 Detected"},
        {"name": "Docker Memory", "subsystem": "project", "status": "pass", "detail": "15.4 GB (Liferay heap 7 GB)"},
        {"name": "Executable Integrity", "subsystem": "system", "status": "fail", "detail": "irrelevant to LDA"},
    ],
}


class FakeMachine(sc.Machine):
    """A machine with the given tools on PATH and the given command output."""

    def __init__(self, os_="windows", tools=ALL_TOOLS, outputs=None, **state):
        self.os = os_
        self.environ = {}
        self.home = Path("/home/demo")
        self.tools = set(tools)
        self.outputs = {
            "python --version": (0, f"Python {MIN_PYTHON_VERSION[0]}.{MIN_PYTHON_VERSION[1]}.2\n", ""),
            "ldm --version": (0, f"ldm {TESTED_LDM_VERSION}\n", ""),
            "ldm doctor --json": (1, json.dumps(DOCTOR), "=== LDM Doctor ===\n"),
            "java -version": (0, "", f'openjdk version "{max(JAVA_VERSIONS)}.0.5" 2024-10-15 LTS\n'),
            "blade version": (0, f"blade version {'.'.join(map(str, MIN_BLADE_VERSION))}.202610291858\n", ""),
            "node --version": (0, f"v{'.'.join(map(str, MIN_NODE_VERSION))}\n", ""),
            "docker version --format {{.Server.Version}}": (0, "29.9.2\n", ""),
            "docker compose version": (0, "Docker Compose version v2.40.0\n", ""),
            "docker info --format {{.MemTotal}}": (0, str(16 * 1024**3), ""),
        }
        self.outputs.update(outputs or {})
        self.state = {"packages": [], "chromium": True, "ca": "rootCA.pem", "trusted": True, "files": set()}
        self.state.update(state)
        self.calls = []

    def which(self, name):
        if name in self.tools:
            return f"C:/tools/{name}.exe" if self.os == "windows" else f"/usr/bin/{name}"
        if name + "-cmd" in self.tools:
            return f"C:/tools/{name}.CMD"
        return None

    def run(self, args, timeout=60):
        key = " ".join(a.removesuffix(".cmd") for a in args)
        self.calls.append(key)
        return self.outputs.get(key, (None, "", f"{args[0]}: not found"))

    def exists(self, path):
        return str(Path(path)) in {str(Path(f)) for f in self.state["files"]}

    def resolve(self, host):
        return self.state.get("hosts", {}).get(host, set())

    def missing_python_packages(self):
        return list(self.state["packages"])

    def chromium_installed(self):
        return self.state["chromium"]

    def mkcert_ca(self):
        return self.state["ca"]

    def ca_trusted(self, ca_file):
        return self.state["trusted"]


def by_id(machine, url=None, only=None):
    results, _ = sc.run_checks(machine, url, only)
    return {r["id"]: r for r in results}


def test_a_complete_machine_passes_and_docker_comes_from_ldm_doctor():
    machine = FakeMachine()
    results, note = sc.run_checks(machine)
    result = sc.summary(machine, results, note)
    assert result["ok"], [r for r in results if r["status"] != "ok"]
    assert result["auto_fixes"] == []
    assert note == "ldm doctor --json"
    assert "docker version --format {{.Server.Version}}" not in machine.calls  # the doctor answered it
    assert {r["id"] for r in results} >= {"python", "docker", "docker-compose", "docker-memory", "ldm", "mkcert"}


@pytest.mark.parametrize("tool", ["docker", "ldm", "mkcert", "java", "blade", "node"])
def test_a_missing_required_tool_is_reported_once_with_its_fix_and_blocks(tool):
    machine = FakeMachine(tools=[t for t in ALL_TOOLS if t != tool])
    results, note = sc.run_checks(machine)
    matching = [r for r in results if r["id"] == tool]
    assert len(matching) == 1
    assert matching[0]["status"] == "missing"
    assert matching[0]["blocking"]
    assert matching[0]["fix"]["command"]
    assert not sc.summary(machine, results, note)["ok"]


def test_missing_ldm_offers_its_installer_as_an_auto_fix_per_os():
    for os_, script in (("windows", "install.ps1"), ("macos", "install.sh"), ("linux", "install.sh")):
        machine = FakeMachine(os_=os_, tools=[t for t in ALL_TOOLS if t != "ldm"])
        results, note = sc.run_checks(machine)
        ldm = next(r for r in results if r["id"] == "ldm")
        assert ldm["fix"]["kind"] == "auto"
        assert script in ldm["fix"]["command"]
        assert "ldm" in sc.summary(machine, results, note)["auto_fixes"]
        assert "sudo" not in ldm["fix"]["command"]


def test_ldm_installed_but_not_on_path_says_to_open_a_new_terminal():
    machine = FakeMachine(tools=[t for t in ALL_TOOLS if t != "ldm"], files={"/home/demo/liferay/ldm/ldm.cmd"})
    ldm = by_id(machine)["ldm"]
    assert ldm["status"] == "not_on_path"
    assert "new terminal" in ldm["fix"]["command"]


def test_a_too_old_ldm_blocks_with_the_upgrade_command():
    machine = FakeMachine(outputs={"ldm --version": (0, "ldm 2.27.6\n", "")})
    ldm = by_id(machine)["ldm"]
    assert ldm["status"] == "outdated"
    assert ldm["blocking"]
    assert ldm["fix"] == {"kind": "auto", "command": "ldm upgrade -y"}


@pytest.mark.parametrize(
    ("text", "status"),
    [
        (f"ldm {MIN_LDM_VERSION}", "ok"),
        ("ldm 2.27.7", "outdated"),
        (f"ldm {MIN_LDM_VERSION}-pre.3", "outdated"),  # a pre-release comes before its release
        (f"ldm {NEXT_LDM}-pre.2", "warning"),  # newer than the tested version, but a pre-release
        ("ldm 99.0.0", "warning"),  # newer than the tested version
        ("ldm unknown", "broken"),
    ],
)
def test_assess_ldm(text, status):
    assert sc.assess_ldm(text)[0] == status


def test_an_untested_ldm_warns_without_a_fix_and_does_not_block():
    machine = FakeMachine(outputs={"ldm --version": (0, f"ldm {NEXT_LDM}-pre.2\n", "")})
    ldm = by_id(machine)["ldm"]
    assert ldm["status"] == "warning"
    assert not ldm["blocking"]
    assert "fix" not in ldm


def test_ldm_called_through_its_cmd_launcher_is_named_for_posix_shells(capsys):
    machine = FakeMachine(tools=[t for t in ALL_TOOLS if t != "ldm"] + ["ldm-cmd"])
    results, note = sc.run_checks(machine)
    assert next(r for r in results if r["id"] == "ldm")["run_as"] == "ldm.cmd"
    sc.print_report(sc.summary(machine, results, note))
    assert "call it as ldm.cmd" in capsys.readouterr().out


def test_docker_installed_but_not_running_blocks_with_the_start_step():
    doctor = dict(DOCTOR, checks=[{"name": "Docker Engine", "status": "fail", "detail": "Not reachable"}])
    machine = FakeMachine(outputs={"ldm doctor --json": (1, json.dumps(doctor), "")})
    results = by_id(machine)
    assert results["docker"]["status"] == "not_running"
    assert results["docker"]["blocking"]
    assert "Start Docker Desktop" in results["docker"]["fix"]["command"]
    assert "docker-compose" not in results  # not checked while the engine is down


def test_docker_without_ldm_is_checked_with_docker_itself():
    machine = FakeMachine(
        os_="linux",
        tools=[t for t in ALL_TOOLS if t != "ldm"],
        outputs={
            "docker version --format {{.Server.Version}}": (
                1,
                "",
                "permission denied while trying to connect to the Docker daemon socket",
            )
        },
    )
    results, note = sc.run_checks(machine)
    docker = next(r for r in results if r["id"] == "docker")
    assert note.startswith("docker (ldm doctor not used")
    assert docker["status"] == "not_running"
    assert docker["fix"] == {"kind": "admin", "command": "sudo usermod -aG docker $USER  (then log out and back in)"}


def test_docker_memory_below_the_floor_blocks_and_below_the_recommendation_warns():
    low, mid, high = (
        MIN_DOCKER_MEMORY_GB - 1,
        (MIN_DOCKER_MEMORY_GB + RECOMMENDED_DOCKER_MEMORY_GB) / 2,
        RECOMMENDED_DOCKER_MEMORY_GB + 8,
    )
    for gb, status, blocking in ((low, "too_low", True), (mid, "warning", False), (high, "ok", False)):
        doctor = dict(DOCTOR, checks=DOCTOR["checks"][:2] + [{"name": "Docker Memory", "detail": f"{gb} GB"}])
        memory = by_id(FakeMachine(outputs={"ldm doctor --json": (0, json.dumps(doctor), "")}))["docker-memory"]
        assert (memory["status"], memory["blocking"]) == (status, blocking)


def test_a_doctor_that_prints_no_json_falls_back_to_docker():
    machine = FakeMachine(outputs={"ldm doctor --json": (2, "Error: no such option: --json", "")})
    results, note = sc.run_checks(machine)
    assert note.startswith("docker (ldm doctor not used")
    assert next(r for r in results if r["id"] == "docker")["status"] == "ok"


@pytest.mark.parametrize(
    ("text", "major"),
    [
        ('openjdk version "21.0.13.1" 2026-11-17 LTS', 21),
        ('openjdk version "17.0.2" 2022-01-18', 17),
        ('java version "1.8.0_381"', 8),
        ('openjdk version "25" 2025-09-16', 25),
        ("nonsense", None),
    ],
)
def test_parse_java(text, major):
    assert sc.parse_java(text) == major


def test_java_versions_liferay_does_not_support_block():
    for text, status in (
        ('java version "1.8.0_381"', "outdated"),
        (f'openjdk version "{UNSUPPORTED_JAVA}"', "unsupported"),
    ):
        java = by_id(FakeMachine(outputs={"java -version": (0, "", text)}))["java"]
        assert java["status"] == status
        assert java["blocking"]


def test_a_java_runtime_without_a_jdk_is_reported():
    java = by_id(FakeMachine(tools=[t for t in ALL_TOOLS if t != "javac"]))["java"]
    assert java["status"] == "missing"
    assert "no JDK" in java["found"]


def test_blade_that_cannot_run_without_java_says_so():
    machine = FakeMachine(
        tools=[t for t in ALL_TOOLS if t not in ("java", "javac")], outputs={"blade version": (1, "", "")}
    )
    assert by_id(machine)["blade"]["found"] == "needs Java first"


def test_an_old_blade_offers_blade_update():
    blade = by_id(FakeMachine(outputs={"blade version": (0, "blade version 7.0.5.2024\n", "")}))["blade"]
    assert blade["status"] == "outdated"
    assert blade["fix"] == {"kind": "auto", "command": "blade update"}


def test_an_old_node_blocks():
    node = by_id(FakeMachine(outputs={"node --version": (0, "v16.20.2\n", "")}))["node"]
    assert (node["status"], node["found"]) == ("outdated", "16.20.2")


def test_an_old_python_on_path_blocks_and_a_missing_python_command_is_named():
    assert (
        by_id(FakeMachine(outputs={"python --version": (0, "Python 3.9.18\n", "")}))["python"]["status"] == "outdated"
    )
    python = by_id(FakeMachine(os_="linux", tools=[t for t in ALL_TOOLS if t != "python"]))["python"]
    assert python["status"] == "not_on_path"
    assert "python-is-python3" in python["fix"]["command"]


def test_mkcert_without_a_trusted_root_ca_needs_the_user_to_run_mkcert_install():
    for state in ({"ca": None}, {"trusted": False}):
        mkcert = by_id(FakeMachine(**state))["mkcert"]
        assert mkcert["status"] == "untrusted"
        assert mkcert["blocking"]
        assert mkcert["fix"] == {"kind": "admin", "command": "mkcert -install"}


def test_missing_python_libraries_and_chromium_are_auto_fixes_that_do_not_block():
    machine = FakeMachine(packages=["playwright", "Pillow"], chromium=None)
    results, note = sc.run_checks(machine)
    result = sc.summary(machine, results, note)
    assert result["ok"]
    packages = next(r for r in results if r["id"] == "python-packages")
    assert packages["fix"] == {"kind": "auto", "command": "python -m pip install playwright Pillow"}
    assert result["auto_fixes"] == ["python-packages", "chromium"]


def test_git_and_github_cli_are_optional():
    machine = FakeMachine(tools=[t for t in ALL_TOOLS if t not in ("git", "gh")])
    results, note = sc.run_checks(machine)
    assert sc.summary(machine, results, note)["ok"]
    assert {r["id"]: r["status"] for r in results}["gh"] == "missing"


def test_hosts_entry_missing_prints_the_admin_command_for_the_os():
    windows = by_id(FakeMachine(), url="https://acme.demo", only=["hosts"])["hosts"]
    assert windows["status"] == "missing"
    assert windows["fix"]["kind"] == "admin"
    assert "drivers\\etc\\hosts" in windows["fix"]["command"]
    assert "127.0.0.1 acme.demo" in windows["fix"]["command"]
    linux = by_id(FakeMachine(os_="linux"), url="acme.demo", only=["hosts"])["hosts"]
    assert linux["fix"]["command"] == 'echo "127.0.0.1 acme.demo" | sudo tee -a /etc/hosts'


def test_hosts_entry_present_or_localhost_passes():
    machine = FakeMachine(hosts={"acme.demo": {"127.0.0.1"}})
    assert by_id(machine, url="https://acme.demo", only=["hosts"])["hosts"]["status"] == "ok"
    assert by_id(machine, url="https://localhost", only=["hosts"])["hosts"]["status"] == "ok"
    remote = by_id(FakeMachine(hosts={"acme.demo": {"203.0.113.5"}}), url="https://acme.demo", only=["hosts"])
    assert remote["hosts"]["status"] == "missing"


def test_only_runs_the_named_checks():
    machine = FakeMachine()
    results, _ = sc.run_checks(machine, "https://localhost", ["hosts"])
    assert [r["id"] for r in results] == ["hosts"]
    assert machine.calls == []


def test_install_runs_only_auto_fixes(monkeypatch, capsys):
    ran = []
    monkeypatch.setattr(sc.subprocess, "run", lambda args, **kw: ran.append(args) or type("R", (), {"returncode": 0}))
    machine = FakeMachine(tools=[t for t in ALL_TOOLS if t != "mkcert"], packages=["pypdf"])
    results, _ = sc.run_checks(machine)
    assert not sc.install(machine, results, ["mkcert", "python-packages", "chromium"])
    out = capsys.readouterr().out
    assert "refused mkcert" in out
    assert "skip chromium" in out
    assert len(ran) == 1
    assert ran[0][1:] == ["-m", "pip", "install", "pypdf"]


def test_the_report_names_each_problem_once_with_its_fix(capsys):
    machine = FakeMachine(tools=[t for t in ALL_TOOLS if t != "node"])
    results, note = sc.run_checks(machine)
    sc.print_report(sc.summary(machine, results, note))
    out = capsys.readouterr().out
    assert out.count("Node.js") == 2  # the line and the result
    assert "winget install -e --id OpenJS.NodeJS.LTS" in out
    assert "missing or not ready: Node.js" in out


def test_every_fix_has_a_command_for_every_os():
    for name, per_os in sc.FIXES.items():
        if name == "docker-permission":
            continue  # only Linux has docker group permissions
        assert set(per_os) == {"windows", "macos", "linux"}, name
        assert all(kind in (sc.AUTO, sc.USER, sc.ADMIN) and command for kind, command in per_os.values())


def test_admin_commands_are_never_auto_fixes():
    for per_os in sc.FIXES.values():
        for kind, command in per_os.values():
            if "sudo" in command or "Administrator" in command or "mkcert -install" in command:
                assert kind != sc.AUTO, command
