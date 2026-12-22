"""The setup check of /lda:init: every tool an LDA workspace needs, checked before anything is created (#501).

  python "<extension_root>/lib/lda/setup_check.py"                 check everything, print what is missing and its fix
  python "<extension_root>/lib/lda/setup_check.py" --json          the same as JSON, for the command to act on
  python "<extension_root>/lib/lda/setup_check.py" --url <url>     also check that the URL's host name resolves
  python "<extension_root>/lib/lda/setup_check.py" --only hosts --url <url>   only the hosts entry
  python "<extension_root>/lib/lda/setup_check.py" --install ldm,python-packages,chromium
                                                                    run those fixes (only "auto" ones), then check again

Each prerequisite is reported once. A failed one carries its fix for this operating system, of one of three kinds:

- auto: needs no admin rights; LDA runs it with --install, but only after the user has agreed (the LDM installer,
  `ldm upgrade`, `blade update`, the Python libraries, Chromium).
- user: the documented install command the user runs (Docker, Java, Blade, Node, mkcert, Python).
- admin: needs a password or admin rights (`mkcert -install`, a hosts entry, starting the Docker service). Printed,
  never run.

Docker's engine, Compose and memory come from `ldm doctor --json` when LDM can run it; without LDM, from `docker`
itself. mkcert is checked here, not through the doctor: the doctor calls the root CA trusted on Windows and Linux as
soon as its folder exists, while this check looks for it in the trust store.

Exit code 0 when every required prerequisite is there (warnings and optional tools don't count), 1 otherwise.
"""

import argparse
import json
import os
import re
import shutil
import socket
import ssl
import subprocess
import sys
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

if not __package__:  # run as a script: make the lda package importable
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lda import ldm_version, requirements  # noqa: E402

LDM_DOCS = "https://peterrichards-lr.github.io/liferay-docker-manager/tutorials/quick_start/"
LDM_RELEASES = "https://github.com/peterrichards-lr/liferay-docker-manager/releases/latest/download"
BLADE_DOCS = "https://learn.liferay.com/w/dxp/development/tooling/blade-cli"

OK, MISSING, OUTDATED, UNSUPPORTED, NOT_RUNNING, UNTRUSTED, NOT_ON_PATH, BROKEN, WARNING = (
    "ok",
    "missing",
    "outdated",
    "unsupported",
    "not_running",
    "untrusted",
    "not_on_path",
    "broken",
    "warning",
)
TOO_LOW = "too_low"
AUTO, USER, ADMIN = "auto", "user", "admin"


def os_name(platform=None):
    platform = platform or sys.platform
    if platform.startswith("win"):
        return "windows"
    return "macos" if platform == "darwin" else "linux"


class Machine:
    """What the checks ask the machine: tools on PATH, their output, files, names. Tests replace it."""

    def __init__(self, platform=None, environ=None, home=None):
        self.os = os_name(platform)
        self.environ = os.environ if environ is None else environ
        self.home = Path(home) if home else Path.home()

    def which(self, name):
        return shutil.which(name, path=self.environ.get("PATH"))

    def run(self, args, timeout=60):
        """(exit code, stdout, stderr); exit code None when the program could not start or did not answer."""
        program = self.which(args[0]) or args[0]
        try:
            result = subprocess.run(
                [program, *args[1:]],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                env=dict(self.environ),
            )
        except (OSError, subprocess.SubprocessError) as error:
            return None, "", str(error)
        return result.returncode, result.stdout or "", result.stderr or ""

    def exists(self, path):
        return Path(path).exists()

    def resolve(self, host):
        """The addresses a host name resolves to, or an empty set."""
        try:
            return {info[4][0] for info in socket.getaddrinfo(host, None)}
        except (OSError, UnicodeError):
            return set()

    def missing_python_packages(self):
        """pip package names of the libraries the running Python lacks."""
        import importlib.util

        return [pip for module, pip in requirements.PYTHON_PACKAGES.items() if importlib.util.find_spec(module) is None]

    def chromium_installed(self):
        """True, False, or None when Playwright is missing (then Chromium can't be checked)."""
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            return None
        try:
            with sync_playwright() as playwright:
                return Path(playwright.chromium.executable_path).exists()
        except Exception:
            return False

    def mkcert_ca(self):
        from lda import tls

        return tls.mkcert_ca_file()

    def ca_trusted(self, ca_file):
        """Whether the OS trust store holds the CA certificate: Python's default certificates read it on Windows
        (the user's and the machine's Root store) and Linux (the system bundle mkcert -install updates); on macOS the
        keychain is asked, as LDM's doctor does."""
        if self.os == "macos":
            code, out, _ = self.run(["security", "find-certificate", "-c", "mkcert"], timeout=20)
            return code == 0 and bool(out.strip())
        try:
            der = ssl.PEM_cert_to_DER_cert(Path(ca_file).read_text(encoding="utf-8"))
            return der in ssl.create_default_context().get_ca_certs(binary_form=True)
        except (OSError, ValueError):
            return False


def check(id_, label, status, found="", required="", fix=None, blocking=True, note="", run_as=None):
    """One prerequisite's result. `fix` is (kind, command) for this OS; `blocking` False for warnings and optional
    tools."""
    result = {
        "id": id_,
        "label": label,
        "status": status,
        "found": found,
        "required": required,
        "blocking": bool(blocking and status != OK),
    }
    if status != OK and fix:
        result["fix"] = {"kind": fix[0], "command": fix[1]}
    if note:
        result["note"] = note
    if run_as:
        result["run_as"] = run_as
    return result


def run_as(machine, name):
    """The name a POSIX shell such as Git Bash must call: on Windows a launcher `x.cmd` runs only as `x.cmd` there."""
    found = machine.which(name)
    if machine.os == "windows" and found and Path(found).suffix.lower() in (".cmd", ".bat"):
        return name + Path(found).suffix.lower()
    return name


def parse_version(text, pattern=r"(\d+)\.(\d+)(?:\.(\d+))?"):
    match = re.search(pattern, text or "")
    if not match:
        return None
    return tuple(int(part or 0) for part in match.groups())


def label(version):
    return ".".join(str(part) for part in version)


# --- fixes per OS ---------------------------------------------------------------------------------------------------

FIXES = {
    "python": {
        "windows": (USER, "winget install -e --id Python.Python.3.12"),
        "macos": (USER, "brew install python"),
        "linux": (ADMIN, "sudo apt install python3 python3-pip python-is-python3"),
    },
    "python-command": {
        "windows": (USER, "winget install -e --id Python.Python.3.12  (then open a new terminal)"),
        "macos": (USER, "echo 'export PATH=\"$(brew --prefix python)/libexec/bin:$PATH\"' >> ~/.zshrc"),
        "linux": (ADMIN, "sudo apt install python-is-python3"),
    },
    "docker": {
        "windows": (USER, "winget install -e --id Docker.DockerDesktop  (then start Docker Desktop)"),
        "macos": (USER, "brew install --cask docker  (then start Docker Desktop; Colima or OrbStack work too)"),
        "linux": (ADMIN, "Docker Engine and its Compose plugin: https://docs.docker.com/engine/install/"),
    },
    "docker-start": {
        "windows": (USER, "Start Docker Desktop and wait until its engine runs"),
        "macos": (USER, "Start Docker Desktop (or `colima start`) and wait until its engine runs"),
        "linux": (ADMIN, "sudo systemctl start docker"),
    },
    "docker-permission": {
        "linux": (ADMIN, "sudo usermod -aG docker $USER  (then log out and back in)"),
    },
    "docker-compose": {
        "windows": (USER, "Update Docker Desktop: winget upgrade -e --id Docker.DockerDesktop"),
        "macos": (USER, "Update Docker Desktop: brew upgrade --cask docker"),
        "linux": (ADMIN, "sudo apt install docker-compose-plugin"),
    },
    "docker-memory": {
        "windows": (
            USER,
            "Give Docker at least 8 GB of memory: in %USERPROFILE%\\.wslconfig set `memory=8GB` under [wsl2], then "
            "`wsl --shutdown` and start Docker Desktop again",
        ),
        "macos": (
            USER,
            "Give Docker at least 8 GB of memory (Docker Desktop's resources, or `colima start --memory 8`)",
        ),
        "linux": (USER, "Docker Engine uses the machine's memory: one Liferay needs about 8 GB free"),
    },
    "ldm": {
        "windows": (
            AUTO,
            'powershell -NoProfile -ExecutionPolicy Bypass -Command "irm ' + LDM_RELEASES + '/install.ps1 | iex"',
        ),
        "macos": (AUTO, f"curl -fsSL {LDM_RELEASES}/install.sh | sh"),
        "linux": (AUTO, f"curl -fsSL {LDM_RELEASES}/install.sh | sh"),
    },
    "ldm-upgrade": {name: (AUTO, "ldm upgrade -y") for name in ("windows", "macos", "linux")},
    "mkcert": {
        "windows": (USER, "scoop install mkcert  (or, as Administrator: choco install mkcert)"),
        "macos": (USER, "brew install mkcert nss"),
        "linux": (ADMIN, "sudo apt install mkcert libnss3-tools"),
    },
    "mkcert-install": {name: (ADMIN, "mkcert -install") for name in ("windows", "macos", "linux")},
    "java": {
        "windows": (USER, "winget install -e --id Microsoft.OpenJDK.21"),
        "macos": (USER, "brew install --cask zulu@21"),
        "linux": (ADMIN, "sudo apt install openjdk-21-jdk"),
    },
    "blade": {
        "windows": (
            USER,
            "Download and run the Liferay Project SDK installer, which installs Blade and puts it on PATH: "
            "https://github.com/liferay/liferay-ide/releases/",
        ),
        "macos": (
            USER,
            "curl -L https://raw.githubusercontent.com/liferay/liferay-blade-cli/master/cli/installers/local | sh",
        ),
        "linux": (
            USER,
            "curl -L https://raw.githubusercontent.com/liferay/liferay-blade-cli/master/cli/installers/local | sh",
        ),
    },
    "blade-update": {name: (AUTO, "blade update") for name in ("windows", "macos", "linux")},
    "node": {
        "windows": (USER, "winget install -e --id OpenJS.NodeJS.LTS"),
        "macos": (USER, "brew install node"),
        "linux": (ADMIN, "sudo apt install nodejs  (if that is older than 18: https://nodejs.org/en/download)"),
    },
    "python-packages": {name: (AUTO, "python -m pip install {packages}") for name in ("windows", "macos", "linux")},
    "chromium": {name: (AUTO, "python -m playwright install chromium") for name in ("windows", "macos", "linux")},
    "git": {
        "windows": (USER, "winget install -e --id Git.Git"),
        "macos": (USER, "brew install git"),
        "linux": (ADMIN, "sudo apt install git"),
    },
    "gh": {
        "windows": (USER, "winget install -e --id GitHub.cli"),
        "macos": (USER, "brew install gh"),
        "linux": (ADMIN, "sudo apt install gh"),
    },
}


def fix_for(machine, name, **values):
    kind, command = FIXES[name][machine.os]
    return kind, command.format(**values) if values else command


def hosts_fix(machine, host):
    line = f"127.0.0.1 {host}"
    if machine.os == "windows":
        return ADMIN, (
            f'In a PowerShell run as Administrator: Add-Content -Path "$env:SystemRoot\\System32\\drivers\\etc\\hosts" '
            f'-Value "{line}"'
        )
    return ADMIN, f'echo "{line}" | sudo tee -a /etc/hosts'


# --- checks ---------------------------------------------------------------------------------------------------------


def check_python(machine):
    required = label(requirements.MIN_PYTHON_VERSION) + " or newer"
    if not machine.which("python"):
        running = label(sys.version_info[:3])
        return check(
            "python",
            "Python",
            NOT_ON_PATH,
            f"no `python` command (this check ran on Python {running})",
            required + ", as the command `python`",
            fix_for(machine, "python-command"),
        )
    code, out, err = machine.run(["python", "--version"], timeout=30)
    version = parse_version(out + err) if code == 0 else None
    if version is None:
        return check("python", "Python", BROKEN, "`python --version` failed", required, fix_for(machine, "python"))
    if version[:2] < requirements.MIN_PYTHON_VERSION:
        return check("python", "Python", OUTDATED, label(version), required, fix_for(machine, "python"))
    return check("python", "Python", OK, label(version), required)


def doctor_checks(machine, ldm_result):
    """{check name: check} from `ldm doctor --json`, or (None, reason) when it can't run."""
    if ldm_result["status"] not in (OK, WARNING):
        return None, "LDM is not ready"
    code, out, err = machine.run([ldm_result.get("run_as") or "ldm", "doctor", "--json"], timeout=240)
    start = out.find("{")
    if code is None or start < 0:
        return None, (err.strip().splitlines() or ["`ldm doctor --json` printed nothing"])[-1]
    try:
        data = json.loads(out[start:])
    except ValueError:
        return None, "`ldm doctor --json` printed no JSON"
    return {item.get("name"): item for item in data.get("checks", []) if isinstance(item, dict)}, ""


def check_docker(machine, doctor):
    """Docker installed and running, Compose v2 and memory: three results."""
    required = "Docker Engine running and Docker Compose v2"
    if not machine.which("docker"):
        return [check("docker", "Docker", MISSING, "not found", required, fix_for(machine, "docker"))]
    results = []
    if doctor and "Docker Engine" in doctor:
        engine = doctor["Docker Engine"]
        running = engine.get("status") == "pass"
        detail = engine.get("detail", "")
        permission = False
    else:
        code, out, err = machine.run(["docker", "version", "--format", "{{.Server.Version}}"], timeout=60)
        running = code == 0 and bool(out.strip())
        detail = f"Running (v{out.strip()})" if running else (err.strip().splitlines() or ["not reachable"])[-1]
        permission = "permission denied" in err.lower()
    if not running:
        fix = fix_for(machine, "docker-permission" if permission and machine.os == "linux" else "docker-start")
        return [check("docker", "Docker", NOT_RUNNING, detail, required, fix)]
    results.append(check("docker", "Docker", OK, detail, required))

    if doctor and "Docker Compose" in doctor:
        compose_ok = doctor["Docker Compose"].get("status") == "pass"
        compose_detail = doctor["Docker Compose"].get("detail", "")
    else:
        code, out, _ = machine.run(["docker", "compose", "version"], timeout=60)
        compose_ok = code == 0
        compose_detail = out.strip() or "not found"
    results.append(
        check(
            "docker-compose",
            "Docker Compose",
            OK if compose_ok else MISSING,
            compose_detail,
            "v2 (the `docker compose` plugin)",
            fix_for(machine, "docker-compose"),
        )
    )

    memory = None
    if doctor and "Docker Memory" in doctor:
        match = re.search(r"(\d+(?:\.\d+)?)\s*GB", doctor["Docker Memory"].get("detail", ""))
        memory = float(match.group(1)) if match else None
    if memory is None:
        code, out, _ = machine.run(["docker", "info", "--format", "{{.MemTotal}}"], timeout=60)
        if code == 0 and out.strip().isdigit():
            memory = int(out.strip()) / 1024**3
    if memory is not None:
        required_memory = f"{requirements.RECOMMENDED_DOCKER_MEMORY_GB:g} GB or more"
        if memory < requirements.MIN_DOCKER_MEMORY_GB:
            status, blocking = TOO_LOW, True
        elif memory < requirements.RECOMMENDED_DOCKER_MEMORY_GB:
            status, blocking = WARNING, False
        else:
            status, blocking = OK, False
        results.append(
            check(
                "docker-memory",
                "Docker memory",
                status,
                f"{memory:.1f} GB",
                required_memory,
                fix_for(machine, "docker-memory"),
                blocking=blocking,
            )
        )
    return results


def installed_ldm_outside_path(machine):
    folder = machine.home / "liferay" / "ldm"
    names = ("ldm.exe", "ldm.cmd") if machine.os == "windows" else ("ldm",)
    return any(machine.exists(folder / name) for name in names)


def assess_ldm(text):
    """(status, found, note) for `ldm --version` output. A pre-release counts as below its release: 2.28.1-pre.2
    meets a minimum of 2.28.0, 2.28.0-pre.3 does not."""
    match = re.search(r"(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.]+))?", text or "")
    if not match:
        return BROKEN, (text or "").strip()[:80] or "no version", ""
    version = tuple(int(part) for part in match.groups()[:3])
    pre = match.group(4)
    found = label(version) + (f"-{pre}" if pre else "")
    if version < ldm_version.MINIMUM or (pre and version == ldm_version.MINIMUM):
        return OUTDATED, found, ""
    if pre:
        return WARNING, found, f"a pre-release; LDA was tested with {requirements.TESTED_LDM_VERSION}"
    if version > ldm_version.TESTED:
        return WARNING, found, f"newer than {requirements.TESTED_LDM_VERSION}, which LDA was tested with: untested"
    return OK, found, ""


def check_ldm(machine):
    required = f"{requirements.MIN_LDM_VERSION} or newer; tested with {requirements.TESTED_LDM_VERSION}"
    if not machine.which("ldm"):
        if installed_ldm_outside_path(machine):
            return check(
                "ldm",
                "LDM",
                NOT_ON_PATH,
                f"installed in {machine.home / 'liferay' / 'ldm'}, but not on this terminal's PATH",
                required,
                (USER, "Open a new terminal (the installer added LDM to PATH) and start the CLI again from it"),
            )
        return check("ldm", "LDM", MISSING, "not found", required, fix_for(machine, "ldm"), note=LDM_DOCS)
    name = run_as(machine, "ldm")
    code, out, err = machine.run([name, "--version"], timeout=60)
    status, found, note = assess_ldm(out + "\n" + err if code is not None else "")
    fix = {OUTDATED: fix_for(machine, "ldm-upgrade"), BROKEN: fix_for(machine, "ldm")}.get(status)
    if status == OUTDATED:
        note = "If it prints a command with sudo (exit code 6), run that command yourself, then check again."
    return check("ldm", "LDM", status, found, required, fix, blocking=status != WARNING, note=note, run_as=name)


def check_mkcert(machine):
    required = "mkcert with a trusted root CA (LDA always runs Liferay over HTTPS)"
    if not machine.which("mkcert"):
        return check("mkcert", "mkcert", MISSING, "not found", required, fix_for(machine, "mkcert"))
    ca_file = machine.mkcert_ca()
    if not ca_file:
        return check(
            "mkcert", "mkcert", UNTRUSTED, "installed, no root CA yet", required, fix_for(machine, "mkcert-install")
        )
    if not machine.ca_trusted(ca_file):
        note = "Linux: install libnss3-tools first, so the browsers trust it too." if machine.os == "linux" else ""
        return check(
            "mkcert",
            "mkcert",
            UNTRUSTED,
            "installed, root CA not in the trust store",
            required,
            fix_for(machine, "mkcert-install"),
            note=note,
        )
    return check("mkcert", "mkcert", OK, "installed, root CA trusted", required)


def parse_java(text):
    """The Java major version from `java -version`: 'openjdk version "21.0.5"' -> 21, 'java version "1.8.0_381"'
    -> 8."""
    match = re.search(r'version "(\d+)(?:\.(\d+))?', text or "")
    if not match:
        return None
    major = int(match.group(1))
    return int(match.group(2) or 0) if major == 1 else major


def check_java(machine):
    required = "a JDK, version " + " or ".join(str(v) for v in requirements.JAVA_VERSIONS)
    if not machine.which("java"):
        return check("java", "Java JDK", MISSING, "not found", required, fix_for(machine, "java"))
    code, out, err = machine.run(["java", "-version"], timeout=60)
    major = parse_java(out + err)
    if major is None:
        return check("java", "Java JDK", BROKEN, "`java -version` failed", required, fix_for(machine, "java"))
    if not machine.which("javac"):
        return check(
            "java",
            "Java JDK",
            MISSING,
            f"Java {major} runtime only, no JDK (javac)",
            required,
            fix_for(machine, "java"),
        )
    if major in requirements.JAVA_VERSIONS:
        return check("java", "Java JDK", OK, str(major), required)
    status = OUTDATED if major < min(requirements.JAVA_VERSIONS) else UNSUPPORTED
    return check(
        "java",
        "Java JDK",
        status,
        str(major),
        required,
        fix_for(machine, "java"),
        note="Then make it the default: JAVA_HOME and the first java on PATH.",
    )


def check_blade(machine, java_ok):
    required = label(requirements.MIN_BLADE_VERSION) + " or newer"
    if not machine.which("blade"):
        return check("blade", "Blade CLI", MISSING, "not found", required, fix_for(machine, "blade"), note=BLADE_DOCS)
    name = run_as(machine, "blade")
    code, out, err = machine.run([name, "version"], timeout=120)
    version = parse_version(out, r"blade version (\d+)\.(\d+)\.(\d+)") if code == 0 else None
    if version is None:
        why = "needs Java first" if not java_ok else (err.strip().splitlines() or ["`blade version` failed"])[-1]
        return check("blade", "Blade CLI", BROKEN, why, required, fix_for(machine, "blade"), run_as=name)
    if version < requirements.MIN_BLADE_VERSION:
        return check(
            "blade", "Blade CLI", OUTDATED, label(version), required, fix_for(machine, "blade-update"), run_as=name
        )
    return check("blade", "Blade CLI", OK, label(version), required, run_as=name)


def check_node(machine):
    required = f"{requirements.MIN_NODE_VERSION[0]} or newer"
    if not machine.which("node"):
        return check("node", "Node.js", MISSING, "not found", required, fix_for(machine, "node"))
    code, out, err = machine.run(["node", "--version"], timeout=30)
    version = parse_version(out, r"v?(\d+)\.(\d+)\.(\d+)") if code == 0 else None
    if version is None:
        return check("node", "Node.js", BROKEN, "`node --version` failed", required, fix_for(machine, "node"))
    if version < requirements.MIN_NODE_VERSION:
        return check("node", "Node.js", OUTDATED, label(version), required, fix_for(machine, "node"))
    return check("node", "Node.js", OK, label(version), required)


def check_python_packages(machine):
    """The Python libraries and Chromium: recommended, not blocking (the browser tests, PDFs and images need them)."""
    required = ", ".join(requirements.PYTHON_PACKAGES.values())
    note = (
        "If pip refuses with externally-managed-environment, add --user --break-system-packages or use a virtual "
        "environment."
        if machine.os == "linux"
        else ""
    )
    missing = machine.missing_python_packages()
    packages = check(
        "python-packages",
        "Python libraries",
        MISSING if missing else OK,
        "missing: " + ", ".join(missing) if missing else "installed",
        required,
        fix_for(machine, "python-packages", packages=" ".join(missing)),
        blocking=False,
        note=note,
    )
    installed = machine.chromium_installed()
    chromium_note = (
        "Linux may also need its system libraries: sudo python -m playwright install-deps chromium"
        if machine.os == "linux"
        else ""
    )
    chromium = check(
        "chromium",
        "Chromium for Playwright",
        OK if installed else MISSING,
        "installed" if installed else ("needs Playwright first" if installed is None else "not installed"),
        "Chromium for the browser scripts",
        fix_for(machine, "chromium"),
        blocking=False,
        note=chromium_note,
    )
    return [packages, chromium]


def check_optional(machine, name, what):
    found = machine.which(name)
    return check(
        name,
        what,
        OK if found else MISSING,
        "installed" if found else "not found",
        "optional: only for a GitHub repository of the workspace",
        fix_for(machine, name),
        blocking=False,
    )


def check_hosts(machine, url):
    host = urllib.parse.urlparse(url if "//" in url else "https://" + url).hostname or ""
    required = "a name that resolves to this machine (127.0.0.1)"
    if host == "localhost":
        return check("hosts", f"Host name {host}", OK, "always local", required)
    addresses = machine.resolve(host)
    local = {a for a in addresses if a.startswith("127.") or a == "::1"}
    note = ""
    if machine.os == "windows" and host.endswith(".local"):
        note = "On Windows, .local names can be answered by mDNS instead of the hosts file: prefer .demo or .test."
    if local:
        return check("hosts", f"Host name {host}", OK, ", ".join(sorted(local)), required, note=note)
    found = "resolves to " + ", ".join(sorted(addresses)) if addresses else "does not resolve"
    return check("hosts", f"Host name {host}", MISSING, found, required, hosts_fix(machine, host), note=note)


CHECK_IDS = (
    "python",
    "docker",
    "ldm",
    "mkcert",
    "java",
    "blade",
    "node",
    "python-packages",
    "git",
    "gh",
    "hosts",
)


def run_checks(machine, url=None, only=None):
    """Every check's result, in a fixed order, and a note on how Docker was checked."""
    wanted = set(only or CHECK_IDS)
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {}
        if "python" in wanted:
            futures["python"] = pool.submit(check_python, machine)
        if "java" in wanted or "blade" in wanted:
            futures["java"] = pool.submit(check_java, machine)
        if "node" in wanted:
            futures["node"] = pool.submit(check_node, machine)
        if "mkcert" in wanted:
            futures["mkcert"] = pool.submit(check_mkcert, machine)
        if "python-packages" in wanted:
            futures["python-packages"] = pool.submit(check_python_packages, machine)
        ldm_result = check_ldm(machine) if wanted & {"ldm", "docker"} else None
        doctor_note = ""
        if "docker" in wanted:
            doctor, reason = doctor_checks(machine, ldm_result)
            doctor_note = "ldm doctor --json" if doctor else f"docker (ldm doctor not used: {reason})"
            docker = check_docker(machine, doctor)
        java = futures["java"].result() if "java" in futures else None
        blade = check_blade(machine, java and java["status"] == OK) if "blade" in wanted else None
        results = []
        for id_ in CHECK_IDS:
            if id_ not in wanted:
                continue
            if id_ == "docker":
                results.extend(docker)
            elif id_ == "ldm":
                results.append(ldm_result)
            elif id_ == "java":
                results.append(java)
            elif id_ == "blade":
                results.append(blade)
            elif id_ == "python-packages":
                results.extend(futures[id_].result())
            elif id_ in ("git", "gh"):
                results.append(check_optional(machine, id_, "Git" if id_ == "git" else "GitHub CLI"))
            elif id_ == "hosts":
                if url:
                    results.append(check_hosts(machine, url))
            else:
                results.append(futures[id_].result())
    return results, doctor_note


def summary(machine, results, doctor_note=""):
    return {
        "ok": not any(r["blocking"] for r in results),
        "os": machine.os,
        "docker_checked_with": doctor_note,
        "checks": results,
        "auto_fixes": [r["id"] for r in results if r["status"] != OK and r.get("fix", {}).get("kind") == AUTO],
    }


KIND_TEXT = {AUTO: "LDA can run it for you", USER: "run it yourself", ADMIN: "needs admin rights: run it yourself"}


def print_report(result, out=None):
    out = out or sys.stdout
    print(f"LDA setup check ({result['os']})", file=out)
    for item in result["checks"]:
        state = "ok" if item["status"] == OK else ("MISSING" if item["blocking"] else "warn")
        line = f"  {state:<8}{item['label']}: {item['found']}"
        if item["status"] not in (OK, WARNING) and item["required"]:
            prefix = "" if item["required"].startswith("optional") else "needs "
            line += f" ({prefix}{item['required']})"
        print(line, file=out)
        if "fix" in item:
            print(f"          fix ({KIND_TEXT[item['fix']['kind']]}): {item['fix']['command']}", file=out)
        if item.get("note"):
            print(f"          {item['note']}", file=out)
        if item.get("run_as") and "." in item["run_as"]:
            print(f"          call it as {item['run_as']} (POSIX shells such as Git Bash need the full name)", file=out)
    if result.get("docker_checked_with"):
        print(f"Docker checked with: {result['docker_checked_with']}", file=out)
    blocking = [i["label"] for i in result["checks"] if i["blocking"]]
    if blocking:
        print(
            f"Result: missing or not ready: {', '.join(blocking)}. Fix them, open a new terminal, check again.",
            file=out,
        )
    else:
        print("Result: every required prerequisite is ready.", file=out)


def install(machine, results, ids, out=None):
    """Runs the auto fixes of the named checks (failed ones only). Returns False when one failed or was refused."""
    out = out or sys.stdout
    by_id = {r["id"]: r for r in results}
    ok = True
    for id_ in ids:
        item = by_id.get(id_)
        if not item or item["status"] == OK:
            print(f"  skip {id_}: nothing to install", file=out)
            continue
        fix = item.get("fix", {})
        if fix.get("kind") != AUTO:
            print(
                f"  refused {id_}: its fix is not one LDA runs ({fix.get('command', 'none')})", file=out
            )  # builder-only
            ok = False
            continue
        command = fix["command"]
        print(f"  running: {command}", file=out)
        if id_ in ("python-packages", "chromium"):
            args = [sys.executable, *command.split()[1:]]
        elif id_ == "ldm" and item["status"] == MISSING:
            args = command if machine.os == "windows" else ["sh", "-c", command]
        else:
            # `ldm upgrade -y`, `blade update`: resolved the way a terminal does, so ldm.cmd and blade.cmd start (#516)
            program = command.split()[0]
            args = [machine.which(program) or program, *command.split()[1:]]
        try:
            code = subprocess.run(args, shell=isinstance(args, str), timeout=1800).returncode
        except (OSError, subprocess.SubprocessError) as error:
            print(f"  failed {id_}: {error}", file=out)
            ok = False
            continue
        if code != 0:
            print(f"  failed {id_}: exit code {code}", file=out)
            ok = False
    return ok


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--json", action="store_true", help="print the result as JSON")
    parser.add_argument("--url", help="the Local URL: also check that its host name resolves to this machine")
    parser.add_argument("--only", help=f"comma-separated checks to run ({', '.join(CHECK_IDS)})")
    parser.add_argument("--install", help="comma-separated checks whose auto fix to run, then check again")
    args = parser.parse_args(argv)
    only = [part.strip() for part in args.only.split(",")] if args.only else None
    unknown = [part for part in only or [] if part not in CHECK_IDS]
    if unknown:
        parser.error(f"unknown check(s): {', '.join(unknown)}")
    machine = Machine()
    results, doctor_note = run_checks(machine, args.url, only)
    if args.install:
        ids = [part.strip() for part in args.install.split(",") if part.strip()]
        install_ok = install(machine, results, ids)
        results, doctor_note = run_checks(machine, args.url, only)
    else:
        install_ok = True
    result = summary(machine, results, doctor_note)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print_report(result)
    return 0 if result["ok"] and install_ok else 1


if __name__ == "__main__":
    sys.exit(main())
