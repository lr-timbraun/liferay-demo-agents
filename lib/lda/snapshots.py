"""Consistent LDM snapshots and restores, shared by the workspace-snapshots skill (Phase 3 test runs) and the
upgrade skill.

`ldm snapshot` makes a snapshot consistent itself (LDM 2.27.5 and newer, LDA's minimum is newer): it stops a running
Liferay while it copies the database, the document library and the search index, and starts it again. Of a stopped
project it starts the database for the dump, but not LDM's shared search container: without it, the snapshot has no
search index and LDM doesn't say so (LDM bug, #186). take_snapshot() therefore needs a running project, and reads the snapshot's meta
back: it refuses one without the database, or without the search index of a project on shared search. `ldm restore` waits for the restored search shards before it checks them, so restore() needs its exit
code only. `ldm run` reports Liferay ready before LDM's proxy routes to it; wait_reachable() waits for the proxy.
Checked live with LDM 2.28.0 (#57, #81, #402, #415, #466).
"""

import json
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

from lda import tls
from lda.ldm import command as ldm_command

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
    """Why a snapshot cannot bring the demo back (None when it can): its meta must say it includes the database."""
    if meta is None:
        return "LDM reported no snapshot folder with this name"
    if str(meta.get("includes_database")).lower() != "true":
        return "the snapshot does not include the database"
    return None


def search_problem(meta, project_meta):
    """Why a new snapshot lacks the search index (None when it has it, or the project has no shared search)."""
    if str(project_meta.get("use_shared_search")).lower() != "true":
        return None
    if meta and meta.get("search_snapshot") not in (None, "", "None"):
        return None
    return "the snapshot has no search index: LDM's shared search container (liferay-search-global) was not running"


def take_snapshot(report, name):
    """Takes the snapshot of the running project and reads its meta back. LDM stops Liferay for the copy and starts
    it again (without waiting until it answers: see wait_reachable())."""
    if not report.add(run(ldm_command("snapshot", "-y", "--name", name), timeout=BOOT_TIMEOUT), f"ldm snapshot {name}"):
        return False
    meta = snapshot_meta(name)
    problem = snapshot_problem(meta)
    if not report.add(problem is None, "snapshot includes the database", problem or ""):
        return False
    problem = search_problem(meta, read_meta())
    return report.add(problem is None, "snapshot includes the search index", problem or "")


def read_meta():
    try:
        return json.loads(Path("meta").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def guest_status(url):
    request = urllib.request.Request(url, headers={"User-Agent": "lda-upgrade-check"})
    try:
        with urllib.request.urlopen(request, timeout=60, context=tls.context_for(url)) as response:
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


def restore(report, name):
    """`ldm restore` of the named snapshot: the database, the document library and the search index."""
    return report.add(run(ldm_command("restore", "-y", "--name", name), timeout=BOOT_TIMEOUT), "ldm restore")
