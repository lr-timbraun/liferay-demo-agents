"""
Builds, checks, hot-deploys and verifies client extensions in an LDM workspace.

Frontend and configuration-only client extensions (custom elements, global CSS, global JS) are deployed by placing
their zip in LDM's hot deploy folder `<LDM project>/deploy`. Liferay picks them up there, moves the zip to
`osgi/modules/` and serves the files itself under `/o/<project>/`: no container and no `ldm deploy`. Microservice
client extensions need a container and are deployed by the liferay-microservices skill instead.

Each client extension skill's script deploys its own type with this module, and each skill's guide documents its
type's rules for agents. The generic rules, for contributors (sources: learn.liferay.com "Working with client
extensions", "Packaging client extensions" and the YAML reference; Liferay's sample workspace; the workspace Gradle
plugin; live checks on Liferay 2026.Q4 with LDM):

- Layout: one project per folder in liferay/client-extensions/<project>/ with one client-extension.yaml. Every
  top-level key except `assemble` is an entry, and the key is its ERC, which pages, master pages and data sets store.
- Grouping: a project combines configuration types (CONFIGURATION_TYPES) with at most one of the frontend,
  microservice or batch groups; a wrong mix fails the build. With two globalCSS (or globalJS) entries in one project,
  Liferay injects only the ERC that sorts first, so each global file gets its own project.
- `assemble` is a top-level list of {from | fromTask, include, into, hashify}. Frontend files go into `static/`; a
  package.json `build` script runs first. A missing or misnested block doesn't fail the build: the task shows
  NO-SOURCE and the zip has no files.
- `hashify` is one glob matched against the file name; name.ext becomes name.<sha1>.ext. At build time every frontend
  setting whose key contains `url` and whose value contains `*` is resolved against `static/` (`*` doesn't cross
  `/`): no match fails the build, several matches become a list. Liferay serves the files at /o/<project>/<file>.
- The zip (dist/<project>.zip, built only by Gradle): <project>.client-extension-config.json at the root (entries
  keyed `<pid>~<ERC>` with type, projectId = project name without `-`, webContextPath, typeSettings with the resolved
  file names), `static/`, LCP.json, Dockerfile, WEB-INF/liferay-plugin-package.properties. Hot deploy needs a
  directory entry for every folder (else NoSuchFileException) and forward slashes (zip_problems).
- Deploy: the zip goes into <LDM project>/deploy (hot_deploy). Copies in LDM's own client-extensions/ folder or
  directly in osgi/client-extensions/ would make LDM run the extension as a container and bring an old version back
  on `ldm run` and restore, so remove_stale_copies deletes them. Never `docker cp` into the Liferay container.
- Verify: no headless endpoint lists client extensions. Liferay logs `STARTED <projectId>_<version>` (wait_started
  counts it before and after), and every named file must answer 200 under /o/<project>/ (verify_assets). Where the
  extension takes effect is the owning skill's check.
- The Gradle property dxp.lxc.liferay.com.virtualInstanceId is deprecated; use liferay.virtual.instance.id.
- Builds run one at a time per workspace (build_lock): every Gradle build runs the workspace's yarn install, which
  links all client extension projects into liferay/node_modules, and two at once fail with `EEXIST ... symlink` (#286).
"""

import contextlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

# Client extension types by group (Liferay's workspace plugin, client-extension.properties). A project may combine
# configuration types with one other group, never two of the others.
FRONTEND_TYPES = {
    "customElement",
    "editorConfigContributor",
    "fdsCellRenderer",
    "fdsFilter",
    "fdsVisualizationMode",
    "globalCSS",
    "globalJS",
    "jsImportMapsEntry",
    "staticContent",
    "themeCSS",
    "themeFavicon",
    "themeSpritemap",
    "commerceCheckoutStep",
}
CONFIGURATION_TYPES = {"iframe", "instanceSettings", "oAuthApplicationHeadlessServer", "oAuthApplicationUserAgent"}
MICROSERVICE_TYPES = {
    "captcha",
    "commercePaymentIntegration",
    "commerceShippingEngine",
    "commerceTaxEngine",
    "notificationType",
    "objectAction",
    "objectEntryManager",
    "objectValidationRule",
    "workflowAction",
}
BATCH_TYPES = {"batch", "siteInitializer"}

# Type settings that hold file names relative to the zip's static/ folder
URL_SETTINGS = ("url", "urls", "cssURLs")


class ClientExtensionError(Exception):
    """A build, packaging or deploy problem, with a message meant for the user."""


def _scalar(value):
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        return value[1:-1]
    return value


def read_descriptor(text):
    """
    Reads a client-extension.yaml as written in LDA's projects: top-level keys (entries and `assemble`), each with
    properties that are scalars, lists (`-   item`) or maps (`key: value`); `assemble` is a list of maps whose values
    may be lists. Returns {top key: value}, where an entry's value is {property: str | list | dict}. Not a general
    YAML parser: comments, blank lines, quoted scalars and these shapes only. Raises ValueError for a line it cannot
    place.
    """
    result = {}
    entry = None  # current top-level key
    prop = prop_indent = None  # current property (entries) or key of the current list item (assemble)
    item_indent = None  # indent of the '-' of the current assemble item
    for number, raw in enumerate(text.splitlines(), 1):
        if raw.lstrip().startswith("#"):
            continue
        line = raw.split(" #", 1)[0].rstrip()
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip(" "))
        stripped = line.strip()
        if indent == 0:
            key, sep, value = stripped.partition(":")
            if not sep:
                raise ValueError(f"line {number}: expected 'key:' at the top level")
            entry = key.strip()
            result[entry] = _scalar(value) if value.strip() else None
            prop = item_indent = None
            continue
        if entry is None or isinstance(result[entry], str):
            raise ValueError(f"line {number}: indented line outside an entry")
        if result[entry] is None:
            result[entry] = [] if stripped.startswith("-") else {}
        container = result[entry]
        if isinstance(container, list):
            if stripped.startswith("-") and (item_indent is None or indent <= item_indent):
                item_indent = indent
                item = stripped[1:].strip()
                key, sep, value = item.partition(":")
                if sep and not item.startswith(("'", '"')):
                    container.append({key.strip(): _scalar(value) if value.strip() else []})
                    prop, prop_indent = key.strip(), indent
                else:
                    container.append(_scalar(item))
                    prop = None
                continue
            current = container[-1] if container and isinstance(container[-1], dict) else None
            if current is None:
                raise ValueError(f"line {number}: line outside a list item")
            if stripped.startswith("-"):
                if prop is None or not isinstance(current.get(prop), list):
                    raise ValueError(f"line {number}: list item without a key")
                current[prop].append(_scalar(stripped[1:]))
                continue
            key, sep, value = stripped.partition(":")
            if not sep:
                raise ValueError(f"line {number}: expected 'key: value'")
            prop = key.strip()
            current[prop] = _scalar(value) if value.strip() else []
            continue
        if stripped.startswith("-"):
            if prop is None or indent <= prop_indent:
                raise ValueError(f"line {number}: list item without a property")
            if not isinstance(container[prop], list):
                container[prop] = []
            container[prop].append(_scalar(stripped[1:]))
            continue
        key, sep, value = stripped.partition(":")
        if not sep:
            raise ValueError(f"line {number}: expected 'key: value'")
        key = key.strip()
        if prop is not None and indent > prop_indent:
            if not isinstance(container[prop], dict):
                container[prop] = {}
            container[prop][key] = _scalar(value)
            continue
        prop, prop_indent = key, indent
        container[key] = _scalar(value) if value.strip() else ""
    return result


def gradle_wrapper(workspace):
    liferay_dir = Path(workspace) / "liferay"
    wrapper = liferay_dir / ("gradlew.bat" if sys.platform == "win32" else "gradlew")
    if not wrapper.is_file():
        raise ClientExtensionError(f"no Gradle wrapper at {wrapper}: run this from the LDM project root")
    return liferay_dir, wrapper


def gradle_project_path(workspace, project_dir):
    """`liferay/client-extensions/my-cx` -> `:client-extensions:my-cx` (the workspace's Gradle project path)."""
    liferay_dir = (Path(workspace) / "liferay").resolve()
    relative = Path(project_dir).resolve().relative_to(liferay_dir)
    return ":" + ":".join(relative.parts)


BUILD_LOCK = ".lda-build.lock"
# A lock older than this is taken over even if its process seems to run (the Gradle build times out after 900 s)
BUILD_LOCK_STALE = 1200


def _process_alive(pid):
    """Whether a process with this id runs on this machine (True when it cannot be told)."""
    if not isinstance(pid, int) or pid <= 0:
        return False
    if sys.platform == "win32":
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return kernel32.GetLastError() == 5  # access denied: it exists
        try:
            code = ctypes.c_ulong()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return True
            return code.value == 259  # STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


def _read_lock(path):
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return None, None
    try:
        return text, json.loads(text)
    except ValueError:
        return text, {}


def _stale(holder, path):
    try:
        age = time.time() - path.stat().st_mtime
    except OSError:
        return False
    if age > BUILD_LOCK_STALE:
        return True
    # A lock being written has no content yet; give its owner a moment
    return bool(holder) and not _process_alive(holder.get("pid"))


def _describe(holder):
    if not holder:
        return "another build"
    started = time.strftime("%H:%M:%S", time.localtime(holder.get("started", 0)))
    return f"{holder.get('what', 'a build')} (process {holder.get('pid')}, since {started})"


@contextlib.contextmanager
def build_lock(liferay_dir, what, timeout=1800, poll=2.0, log=print):
    """
    Holds the workspace's build lock (liferay/.lda-build.lock) while the block runs, so client extension builds in
    one workspace run one after another. Waits while another build holds it, says once that it waits and for which
    build, takes over a lock whose process has ended, and raises ClientExtensionError after `timeout` seconds. The
    lock is removed when the block ends, also when it fails.
    """
    path = Path(liferay_dir) / BUILD_LOCK
    content = json.dumps({"pid": os.getpid(), "what": what, "started": time.time()})
    deadline = time.time() + timeout
    waited_since = None
    while True:
        try:
            descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            text, holder = _read_lock(path)
            if text is None:
                continue  # released in the meantime
            if _stale(holder, path):
                # Remove it only if it is still the lock judged stale (another waiter may have replaced it)
                if _read_lock(path)[0] == text:
                    with contextlib.suppress(OSError):
                        path.unlink()
                    log(f"Removed the build lock of {_describe(holder)}, which no longer runs.")
                continue
            if waited_since is None:
                waited_since = time.time()
                log(f"Waiting for {_describe(holder)} to finish: builds in one workspace run one at a time ...")
            if time.time() > deadline:
                raise ClientExtensionError(  # builder-only
                    f"{_describe(holder)} still holds the build lock {path} after {timeout} s. If no build runs, "
                    "delete that file and try again."
                ) from None
            time.sleep(poll)
            continue
        except PermissionError:
            # Windows: the file is being deleted by its owner
            if time.time() > deadline:
                raise ClientExtensionError(f"cannot create the build lock {path}") from None  # builder-only
            time.sleep(poll)
            continue
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(content)
        break
    if waited_since is not None:
        log(f"Waited {time.time() - waited_since:.0f} s for the other build.")
    try:
        yield
    finally:
        if _read_lock(path)[0] == content:
            with contextlib.suppress(OSError):
                path.unlink()


def _symlink_race(output):
    """Whether a failed build hit yarn's symlink race (two installs linking the same projects at once)."""
    return "EEXIST" in output and "symlink" in output


def build(workspace, project_dirs, log=print):
    """
    Builds the given client extension projects with one Gradle run, holding the workspace's build lock; returns
    {project_dir: zip path}. Retries once when yarn's install hit a symlink race.
    """
    liferay_dir, wrapper = gradle_wrapper(workspace)
    tasks = [f"{gradle_project_path(workspace, p)}:build" for p in project_dirs]
    with build_lock(liferay_dir, "the build of " + ", ".join(Path(p).name for p in project_dirs), log=log):
        for attempt in (1, 2):
            result = subprocess.run(
                [str(wrapper), *tasks, "-q"],
                cwd=liferay_dir,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=900,
                shell=sys.platform == "win32",
            )
            output = (result.stdout + result.stderr).strip()
            if result.returncode == 0 or attempt == 2 or not _symlink_race(output):
                break
            log(
                "The build failed on yarn's EEXIST symlink race (a build outside LDA ran at the same time); retrying once ..."
            )
    if result.returncode != 0:
        raise ClientExtensionError("the Gradle build failed:\n" + "\n".join(output.splitlines()[-30:]))
    zips = {}
    for project_dir in project_dirs:
        built = Path(project_dir) / "dist" / f"{Path(project_dir).name}.zip"
        if not built.is_file():
            raise ClientExtensionError(f"the build produced no {built} (is the assemble block right?)")
        zips[project_dir] = built
    return zips


def read_config(zip_path):
    """
    Returns the client extension entries of a built zip, from its *.client-extension-config.json:
    [{"erc", "type", "name", "projectId", "projectName", "webContextPath", "settings": {key: [values]}}].
    """
    entries = []
    with zipfile.ZipFile(zip_path) as archive:
        for member in archive.namelist():
            if "/" in member or not member.endswith(".client-extension-config.json"):
                continue
            for pid, config in json.loads(archive.read(member)).items():
                settings = {}
                for setting in config.get("typeSettings") or []:
                    key, _, value = setting.partition("=")
                    settings.setdefault(key, []).append(value)
                entries.append(
                    {
                        "erc": pid.split("~", 1)[1] if "~" in pid else pid,
                        "type": config.get("type"),
                        "name": config.get("name"),
                        "projectId": config.get("projectId"),
                        "projectName": config.get("projectName"),
                        "webContextPath": config.get("webContextPath"),
                        "settings": settings,
                    }
                )
    return entries


def rewrite_config(zip_path, change):
    """
    Rewrites the root *.client-extension-config.json of a built zip in place: `change(config)` gets the parsed
    config ({"<pid>~<ERC>": {...}}) and edits it. Every other entry (directory entries included) is copied as it is.
    """
    zip_path = Path(zip_path)
    with zipfile.ZipFile(zip_path) as archive:
        members = [(info, archive.read(info)) for info in archive.infolist()]
    staging = zip_path.with_name(f".{zip_path.name}.part")
    with zipfile.ZipFile(staging, "w", zipfile.ZIP_DEFLATED) as archive:
        for info, data in members:
            if "/" not in info.filename and info.filename.endswith(".client-extension-config.json"):
                config = json.loads(data)
                change(config)
                data = json.dumps(config, indent=4).encode("utf-8")
            archive.writestr(info, data)
    os.replace(staging, zip_path)


def zip_problems(zip_path):
    """
    Checks a client extension zip before it is deployed: forward slashes only, a directory entry for every
    folder, a client extension config at the root, and every file that a frontend entry names under static/.
    Returns a list of problems (empty when the zip is fine).
    """
    problems = []
    with zipfile.ZipFile(zip_path) as archive:
        # orig_filename: on Windows, zipfile turns backslashes into slashes when it reads the names
        originals = [info.orig_filename for info in archive.infolist()]
        names = archive.namelist()
    backslashes = [n for n in originals if "\\" in n]
    if backslashes:
        problems.append(f"paths with backslashes (use forward slashes): {', '.join(backslashes[:5])}")
    present = set(names)
    for name in names:
        parts = name.rstrip("/").split("/")[:-1]
        for depth in range(1, len(parts) + 1):
            folder = "/".join(parts[:depth]) + "/"
            if folder not in present:
                problems.append(
                    f"no directory entry for {folder} (Liferay's hot deploy fails with NoSuchFileException)"
                )
                present.add(folder)
    if not any("/" not in n and n.endswith(".client-extension-config.json") for n in names):
        problems.append("no *.client-extension-config.json at the zip root")
        return problems
    for entry in read_config(zip_path):
        if entry["type"] not in FRONTEND_TYPES:
            continue
        for key in URL_SETTINGS:
            for value in entry["settings"].get(key, []):
                if "://" in value:
                    continue
                path = "static/" + value.split("?", 1)[0].lstrip("/")
                if path not in present:
                    problems.append(f"{entry['erc']}: {key} '{value}' is not in the zip ({path})")
    return problems


def group_of(entry_type):
    for group, types in (
        ("frontend", FRONTEND_TYPES),
        ("configuration", CONFIGURATION_TYPES),
        ("microservice", MICROSERVICE_TYPES),
        ("batch", BATCH_TYPES),
    ):
        if entry_type in types:
            return group
    return "unknown"


def asset_paths(entries):
    """The URL paths (`/o/<project>/<file>`) of the files frontend entries name, for verification."""
    paths = []
    for entry in entries:
        if entry["type"] not in FRONTEND_TYPES:
            continue
        for key in URL_SETTINGS:
            for value in entry["settings"].get(key, []):
                if "://" not in value:
                    paths.append(f"/o{entry['webContextPath']}/{value.split('?', 1)[0].lstrip('/')}")
    return paths


def remove_stale_copies(workspace, name):
    """
    Removes copies of a frontend client extension that would compete with the hot-deployed one: LDM's own copy in
    `client-extensions/` (LDM copies it over the deployed one on run and restore, and runs it as a container) and a
    zip placed directly in `osgi/client-extensions/`. Returns what was removed.
    """
    workspace = Path(workspace)
    removed = []
    for path in (
        workspace / "client-extensions" / f"{name}.zip",
        workspace / "client-extensions" / name,
        workspace / "osgi" / "client-extensions" / f"{name}.zip",
    ):
        if path.is_dir():
            shutil.rmtree(path)
            removed.append(path)
        elif path.is_file():
            path.unlink()
            removed.append(path)
    return removed


def hot_deploy(workspace, zip_path):
    """Places a zip in LDM's hot deploy folder; Liferay picks it up from there. Returns the target path."""
    deploy_dir = Path(workspace) / "deploy"
    deploy_dir.mkdir(parents=True, exist_ok=True)
    target = deploy_dir / Path(zip_path).name
    # Copy next to the folder first and rename, so Liferay's scanner never sees a half-written zip
    staging = Path(workspace) / f".{Path(zip_path).name}.part"
    shutil.copy2(zip_path, staging)
    os.replace(staging, target)
    return target


def _started_count(container, project_id):
    result = subprocess.run(
        ["docker", "logs", "--since", "30m", container],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return (result.stdout + result.stderr).count(f"STARTED {project_id}_")


def started_marker(container, project_id):
    """How often Liferay has logged `STARTED <projectId>_` lately; call before deploying, pass to wait_started."""
    return _started_count(container, project_id)


def wait_started(container, project_id, before, timeout=180):
    """Waits until Liferay logs `STARTED <projectId>_` once more than `before`. Returns True when it did."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if _started_count(container, project_id) > before:
            return True
        time.sleep(3)
    return False


def url_status(url, timeout=20):
    """HTTP status of a GET (LDM's local certificates are self-signed, so they are not verified)."""
    import ssl

    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method="GET"), context=context, timeout=timeout) as r:
            return r.status
    except urllib.error.HTTPError as error:
        return error.code
    except (urllib.error.URLError, OSError):
        return None


def verify_assets(host, entries, timeout=60):
    """Waits until every file the frontend entries name answers 200. Returns the problems (empty when fine)."""
    problems = []
    for path in asset_paths(entries):
        deadline = time.time() + timeout
        status = url_status(host + path)
        while status != 200 and time.time() < deadline:
            time.sleep(3)
            status = url_status(host + path)
        if status != 200:
            problems.append(f"{host}{path} answers {status or 'nothing'}")
    return problems


CONTENT_TYPES = {".js": "javascript", ".css": "css"}


def fetch_asset(url, timeout=20):
    """(status, content type, body) of a GET (LDM's local certificates are self-signed, so they are not verified)."""
    import ssl

    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    try:
        with urllib.request.urlopen(url, context=context, timeout=timeout) as response:
            return response.status, response.headers.get("Content-Type", ""), response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        return error.code, "", ""
    except (urllib.error.URLError, OSError):
        return None, "", ""


def deploy_and_verify(workspace, built, log=print):
    """
    Hot-deploys one built frontend zip into an LDM workspace and verifies it: removes competing copies, places the
    zip in deploy/, waits for Liferay's STARTED line, and checks that every named file answers 200 with a JS or CSS
    content type. Returns (problems, {URL path: body}) so callers can check the served content further.
    Run from the LDM project root (reads `meta`).
    """
    from lda import ldm

    workspace = Path(workspace)
    entries = read_config(built)
    meta = ldm.read_meta()
    host = ldm.get_host(meta)
    container = meta.get("liferay_container_name") or meta.get("container_name")
    name = Path(built).stem
    for path in remove_stale_copies(workspace, name):
        log(f"      removed the old copy {path.relative_to(workspace)}")
    project_id = entries[0]["projectId"]
    before = started_marker(container, project_id)
    hot_deploy(workspace, built)
    log(f"Deployed {Path(built).name} to deploy/; waiting for Liferay ...")
    if not wait_started(container, project_id, before):
        return [f"Liferay did not log 'STARTED {project_id}_' within 3 minutes; check `docker logs {container}`"], {}
    problems = verify_assets(host, entries)
    bodies = {}
    for path in asset_paths(entries):
        status, content_type, body = fetch_asset(host + path)
        wanted = CONTENT_TYPES.get(Path(path).suffix)
        if status == 200 and wanted and wanted not in content_type:
            problems.append(f"{host}{path} is served as '{content_type}', not {wanted}")
        bodies[path] = body
    return problems, bodies
