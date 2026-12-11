"""Consistent LDM snapshots and restores, shared by the workspace-snapshots skill (Phase 3 test runs) and the
upgrade skill.

A snapshot is consistent only when Liferay is stopped and the database runs: while Liferay runs, LDM copies the
database, the document library and the search index at different moments; with the whole project stopped, LDM 2.27
writes a snapshot without the database and still reports success (#186). take_snapshot() therefore stops only the
Liferay service and refuses a snapshot whose meta does not include the database. After restoring, `ldm restore` probes
the search indexes once and can fail on healthy ones (#187); restore() accepts that only when every named index answers
a search. `ldm run` reports Liferay ready before LDM's proxy routes to it; wait_reachable() waits for the proxy.
Checked live with LDM 2.27.2 (#57, #81).
"""

import json
import re
import ssl
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

BOOT_TIMEOUT = 3600  # the database upgrade of a large demo can take a long time


class Report:
    def __init__(self):
        self.results = []

    def add(self, ok, step, detail=""):
        self.results.append((ok, step, detail))
        print(f"  {'ok  ' if ok else 'FAIL'}  {step}{': ' + detail if detail else ''}", flush=True)
        return ok

    def note(self, step, detail):
        self.results.append((None, step, detail))
        print(f"  info  {step}: {detail}", flush=True)

    @property
    def failed(self):
        return [r for r in self.results if r[0] is False]

    def summary(self, title, on_failure=None):
        """Prints the totals and every failure; `on_failure` is a line printed only when something failed."""
        passed = sum(1 for r in self.results if r[0])
        print(f"\n{title}: {passed} passed, {len(self.failed)} failed")
        for _, step, detail in self.failed:
            print(f"  - {step}{': ' + detail if detail else ''}")
        if self.failed and on_failure:
            print(on_failure)


def section(title):
    print(f"\n== {title}", flush=True)


def run(command, timeout=600):
    """Runs a command, streaming its output; True when it exits with 0."""
    print("  $ " + " ".join(str(part) for part in command), flush=True)
    try:
        result = subprocess.run([str(part) for part in command], timeout=timeout)
    except subprocess.TimeoutExpired:
        print(f"  timed out after {timeout} s")
        return False
    except OSError as error:
        print(f"  cannot run {command[0]}: {error}")
        return False
    return result.returncode == 0


def capture(command, timeout=600):
    """Runs a command and returns (exit code, combined output)."""
    try:
        result = subprocess.run(
            [str(part) for part in command],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except (OSError, subprocess.SubprocessError) as error:
        return 1, str(error)
    return result.returncode, (result.stdout or "") + (result.stderr or "")


def ldm_services(meta):
    """(project, Liferay service, database service) of the LDM project, from its meta."""
    project = meta.get("project_name") or Path.cwd().name
    return project, "liferay", meta.get("db_container_name") or f"{project}-db"


def snapshot_meta(name, root=Path("snapshots")):
    """The meta of the LDM snapshot with this name, or None. LDM keeps each snapshot in snapshots/<time>/."""
    for path in sorted(root.glob("*/meta"), reverse=True):
        try:
            meta = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if meta.get("name") == name:
            return meta
    return None


def snapshot_problem(meta):
    """Why a snapshot cannot bring the demo back (None when it can). LDM skips the database dump when the database
    container is not running and still reports success (LDM 2.27, #186), so the meta must say it includes the database."""
    if meta is None:
        return "LDM reported no snapshot folder with this name"
    if str(meta.get("includes_database")).lower() != "true":
        return "the snapshot does not include the database"
    return None


def take_snapshot(report, name):
    """Stops Liferay, keeps the database running, and takes a snapshot that includes the database. Liferay is
    stopped so that the database, the document library and the search index are copied in one consistent state."""
    project, liferay, database = ldm_services(read_meta())
    if not report.add(run(["ldm", "stop", project, liferay, "-y"]), "Liferay stopped"):
        return False
    if not report.add(run(["ldm", "start", project, database, "-y"]), "database running"):
        return False
    if not report.add(run(["ldm", "snapshot", "-y", "--name", name]), f"ldm snapshot {name}"):
        return False
    problem = snapshot_problem(snapshot_meta(name))
    return report.add(problem is None, "snapshot includes the database", problem or "")


def read_meta():
    try:
        return json.loads(Path("meta").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def guest_status(url):
    request = urllib.request.Request(url, headers={"User-Agent": "lda-upgrade-check"})
    try:
        with urllib.request.urlopen(request, timeout=60, context=ssl._create_unverified_context()) as response:
            return response.status
    except urllib.error.HTTPError as error:
        return error.code
    except (urllib.error.URLError, OSError):
        return None


def wait_reachable(report, timeout=900):
    """Waits until the home page answers through LDM's proxy. `ldm run` reports Liferay ready before the container's
    health check passes, and the proxy routes to it only after that, so the first requests can get the proxy's 404
    for a few minutes (seen after the database upgrade)."""
    from lda import env

    url = env.get_host().rstrip("/") + "/"
    start = time.time()
    status = guest_status(url)
    while status != 200 and time.time() - start < timeout:
        time.sleep(10)
        status = guest_status(url)
    waited = int(time.time() - start)
    return report.add(
        status == 200,
        f"Liferay reachable at {url}",
        f"after {waited} s" if status == 200 else f"HTTP {status} after {waited} s",
    )


PROBE_RE = re.compile(r"cannot answer a search:\s*(.+)")


ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def probed_indexes(output):
    """The indexes `ldm restore` says cannot answer a search, when that is its only error and the database came
    back; otherwise None. LDM 2.27 probes them before the restored shards are ready and fails on healthy indexes
    (#187)."""
    text = ANSI_RE.sub("", output)
    if "Database restored successfully" not in text:
        return None
    errors = [line for line in text.splitlines() if "\u274c" in line or line.lstrip().startswith(("Error", "ERROR"))]
    if not errors or not all("cannot answer a search" in line for line in errors):
        return None
    match = PROBE_RE.search(text)
    if not match:
        return None
    names = [name.strip().rstrip(".") for name in match.group(1).split(",")]
    return [name for name in names if name] or None


def search_container(meta):
    """The running Elasticsearch container of the project: LDM's shared one, or the project's own."""
    project = meta.get("project_name") or Path.cwd().name
    for name in ("liferay-search-global", f"{project}-search", f"{project}-es"):
        code, output = capture(["docker", "inspect", name, "--format", "{{.State.Running}}"], timeout=20)
        if code == 0 and output.strip() == "true":
            return name
    return None


def index_answers(container, index):
    command = ["docker", "exec", container, "curl", "-s", "-o", "/dev/null", "-w", "%{http_code}"]
    code, output = capture([*command, f"http://localhost:9200/{index}/_search?size=0"], timeout=30)
    return code == 0 and output.strip() == "200"


def indexes_answer(indexes, container, timeout=120):
    """The indexes that still do not answer a search after waiting up to `timeout` seconds (empty when all do)."""
    deadline = time.time() + timeout
    waiting = list(indexes)
    while True:
        waiting = [index for index in waiting if not index_answers(container, index)]
        if not waiting or time.time() >= deadline:
            return waiting
        time.sleep(5)


def restore(report, name):
    """`ldm restore`, accepting LDM's false search-probe failure (#187) once every named index answers."""
    print(f"  $ ldm restore -y --name {name}", flush=True)
    code, output = capture(["ldm", "restore", "-y", "--name", name], timeout=BOOT_TIMEOUT)
    print(output, flush=True)
    if code == 0:
        return report.add(True, "ldm restore")
    indexes = probed_indexes(output)
    if not indexes:
        return report.add(False, "ldm restore", f"exit code {code}")
    container = search_container(read_meta())
    if container is None:
        return report.add(False, "ldm restore", "LDM's search probe failed and no search container runs to recheck")
    silent = indexes_answer(indexes, container)
    if silent:
        return report.add(False, "ldm restore", f"these indexes do not answer a search: {', '.join(silent)}")
    report.note("ldm restore", f"LDM's search probe failed on {len(indexes)} index(es) that answer a search (#187)")
    return report.add(True, "ldm restore (database and search restored)")
