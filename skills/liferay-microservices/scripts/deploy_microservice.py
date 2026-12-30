#!/usr/bin/env python3
"""
Builds and deploys one microservice client extension (backend actions) to the local LDM stack, wires
its object actions (object-actions.json) and validation rules (object-validation-rules.json), and verifies that
Liferay can reach it.

  python <skill_dir>/scripts/deploy_microservice.py --new <name> --stack python|spring-boot [--title "<Name>"]
                                                                                                 New project.
  python <skill_dir>/scripts/deploy_microservice.py liferay/client-extensions/<project>           Deploy and verify.
  python <skill_dir>/scripts/deploy_microservice.py liferay/client-extensions/<project> --check   Validate offline.
  python <skill_dir>/scripts/deploy_microservice.py liferay/client-extensions/<project> --verify  Compare, change nothing.
  python <skill_dir>/scripts/deploy_microservice.py liferay/client-extensions/<project> --repair  Check and repair after a Liferay start.
  python <skill_dir>/scripts/deploy_microservice.py liferay/client-extensions/<project> --remove  Unwire and remove a deployed microservice.

--new copies the stack's template to liferay/client-extensions/<name>/ and derives every name from <name>: the OAuth
application ERC (<name>-oaua) in client-extension.yaml, LCP.json and the Spring Boot properties, the example functions'
ERCs, LCP.json's id, the Java package and application class. --check verifies that these names, the port and the routes
agree across the files.

--verify compares the deployment with the project and changes nothing: it runs the checks of --repair and names, for each
difference, whether --repair or a plain deploy fixes it.

--repair builds nothing, so it never picks up a code change: after a change to the code, always run the plain deploy.
It checks that the deployed build is the project's current source (the deploy records a hash of the source in the zip
and the container), that Liferay reaches the service and that the extension's OAuth application holds every scope
client-extension.yaml asks for, as that scope's family grants it. Liferay re-registers the application on every
start, and if that runs before an object's or a REST application is up, the application silently loses methods
(writes then fail with 403). Those grants are repaired by redeploying the extension's zip. For a payment integration it
also checks the home page URL Liferay calls it at (http at the container); a zip that carries https is rewired and
redeployed. Run it after every Liferay
start (the preflight reports which projects need it).

The deploy hands the built zip to `ldm deploy`, which writes the service's addresses into it; an extension with a
payment integration is wired and placed by the script itself, because LDM gives its OAuth application the public host
(LDM bug, LDA #410). Either way the script reads the deployed zip's addresses back.

Workarounds for LDM bugs, each tracked in an LDA issue until LDM fixes it: deploy and --repair strip Liferay's
container port from routes/default/dxp (#158). The docker-compose.override.yml older LDA versions wrote for an LDM
project with an uppercase name (#159) is deleted.

Run it from the LDM project root (the folder with `meta`). The project layout is documented in
references/MICROSERVICE_GUIDE.md.
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import zipfile
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import client_extensions, commerce, ldm, tls
from lda.languages import by_language_id
from lda.microservices import (
    STACKS,
    add_source_hash,
    address_problems,
    code_problems,
    consistency_problems,
    container_source_hash,
    dxp_route_ports,
    env_drift,
    home_page_problems,
    internal_applications,
    object_action_trigger_problem,
    race_explained,
    remove_old_image_override,
    repair_dxp_routes,
    scaffold,
    scope_report,
    source_hash,
    started_before,
    validation_rule_body,
    validation_rule_problems,
    wire_addresses,
    zip_source_hash,
)
from lda.rest import Liferay, error_text, quote

OBJECTS = "/o/object-admin/v1.0/object-definitions"
WORKFLOWS = "/o/headless-admin-workflow/v1.0/workflow-definitions"
FUNCTION_TYPES = {"objectAction", "objectValidationRule", "workflowAction"}
REQUIRED_FILES = ["client-extension.yaml", "Dockerfile", "LCP.json"]
ERC = re.compile(r"^[A-Z][A-Z0-9_]*$")
TEMPLATES = Path(__file__).resolve().parents[1] / "templates"


def fail(message):
    sys.exit(f"Error: {message}")


def validate(project):
    """(problems, warnings, LCP.json, object actions, validation rules) of a project before building."""
    problems, warnings = [], []
    for name in REQUIRED_FILES:
        if not (project / name).is_file():
            problems.append(f"{name} is missing")
    if problems:
        return problems, warnings, None, [], []
    descriptor = (project / "client-extension.yaml").read_text(encoding="utf-8")
    if "type: oAuthApplicationUserAgent" not in descriptor:
        problems.append(
            "[liferay-microservices.user-agent-app] client-extension.yaml needs an oAuthApplicationUserAgent (the actions authenticate with it)"
        )
    if ".serviceAddress:" not in descriptor:
        problems.append("the oAuthApplicationUserAgent needs a .serviceAddress line")
    if "curl" not in (project / "Dockerfile").read_text(encoding="utf-8"):
        problems.append("the Dockerfile must install curl: LDM's health check calls the readiness path with it")
    try:
        lcp = json.loads((project / "LCP.json").read_text(encoding="utf-8"))
    except ValueError as error:
        return problems + [f"LCP.json is not valid JSON: {error}"], warnings, None, [], []
    if not re.match(r"^[a-z0-9]+$", str(lcp.get("id", ""))):
        problems.append("LCP.json 'id' must be lowercase letters and digits")
    if not isinstance((lcp.get("loadBalancer") or {}).get("targetPort"), int):
        problems.append("LCP.json needs loadBalancer.targetPort (the port the service listens on)")
    if not (lcp.get("env") or {}).get("LIFERAY_OAUTH_APPLICATION_EXTERNAL_REFERENCE_CODES"):
        problems.append(
            "LCP.json env needs LIFERAY_OAUTH_APPLICATION_EXTERNAL_REFERENCE_CODES (the OAuth application ERC)"
        )
    if (project / "build.gradle").is_file():
        properties = project / "src" / "main" / "resources" / "application-default.properties"
        if not properties.is_file() or "liferay.oauth.application.external.reference.codes" not in properties.read_text(
            encoding="utf-8"
        ):
            problems.append(
                "Spring Boot: src/main/resources/application-default.properties needs liferay.oauth.application.external.reference.codes"
            )
        if "fromTask: bootJar" not in descriptor:
            problems.append("Spring Boot: client-extension.yaml must assemble 'fromTask: bootJar'")
    elif not (project / "app.py").is_file():
        problems.append(
            "[liferay-microservices.runtime] the project is neither Python (app.py) nor Spring Boot (build.gradle)"
        )
    readiness = ((lcp.get("readinessProbe") or {}).get("httpGet") or {}).get("path")
    if not readiness:
        problems.append("LCP.json needs readinessProbe.httpGet.path (e.g. /ready)")
    actions = []
    actions_file = project / "object-actions.json"
    if actions_file.is_file():
        try:
            actions = json.loads(actions_file.read_text(encoding="utf-8"))
        except ValueError as error:
            return problems + [f"object-actions.json is not valid JSON: {error}"], warnings, lcp, [], []
        executors = set(re.findall(r"^([a-z0-9-]+):\n(?:    .*\n)*?    type: objectAction", descriptor, flags=re.M))
        for index, action in enumerate(actions if isinstance(actions, list) else []):
            where = f"object-actions.json[{index}]"
            if not isinstance(action, dict):
                problems.append(f"{where}: must be an object")
                continue
            if not ERC.match(str(action.get("object", ""))):
                problems.append(f"{where}.object: the object ERC is required")
            if not re.match(r"^[a-z][A-Za-z0-9]*$", str(action.get("name", ""))):
                problems.append(f"{where}.name: a camelCase action name is required")
            trigger_problem = object_action_trigger_problem(action.get("object"), action.get("trigger"))
            if trigger_problem:
                problems.append(f"{where}.trigger: [liferay-microservices.object-action-triggers] {trigger_problem}")
            if action.get("action") not in executors:
                problems.append(
                    f"{where}.action: '{action.get('action')}' is not an objectAction in client-extension.yaml ({sorted(executors)})"
                )
    rules = []
    rules_file = project / "object-validation-rules.json"
    if rules_file.is_file():
        try:
            rules = json.loads(rules_file.read_text(encoding="utf-8"))
        except ValueError as error:
            return problems + [f"object-validation-rules.json is not valid JSON: {error}"], warnings, lcp, actions, []
    problems += validation_rule_problems(rules, descriptor)
    found, cautions = consistency_problems(project, descriptor, lcp)
    problems += [p for p in found if p not in problems]
    warnings += cautions
    return problems, warnings, lcp, actions, rules if isinstance(rules, list) else []


def run(command, cwd, what, timeout=900):
    result = subprocess.run(
        command,
        cwd=cwd,
        shell=sys.platform == "win32",
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    if result.returncode != 0:
        fail(f"{what} failed:\n{(result.stdout + result.stderr)[-2000:]}")
    return result.stdout


def docker(*args):
    return subprocess.run(
        ["docker", *args], capture_output=True, text=True, encoding="utf-8", errors="replace"
    ).stdout.strip()


def container_log(service, lines):
    """The container's last log lines. `docker logs` writes the container's stderr (Python tracebacks, uvicorn's
    messages) to its own stderr, so both streams are read."""
    return subprocess.run(
        ["docker", "logs", "--tail", str(lines), service],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    ).stdout.strip()


def container_health(service):
    """'healthy', 'starting' or 'unhealthy' while the container runs; its state ('exited', 'dead', ...) once it has
    stopped; '' when there is no such container."""
    state = docker("inspect", "--format", "{{.State.Status}}", service)
    if state in ("", "running"):
        return docker("inspect", "--format", "{{.State.Health.Status}}", service) if state else ""
    return state


def wait_healthy(service, timeout=240):
    """The container's health once it is healthy, has stopped or the timeout has passed."""
    deadline = time.time() + timeout
    health = container_health(service)
    while time.time() < deadline and health not in ("healthy", "", "exited", "dead"):
        time.sleep(5)
        health = container_health(service)
    return health


def require_healthy(service, after=""):
    """Waits until the container is healthy; fails with its last log lines when it stops or the wait times out."""
    health = wait_healthy(service)
    if health != "healthy":
        # builder-only: the container's state, not a spec choice
        fail(f"container {service} is '{health or 'missing'}'{after}. Its log:\n{container_log(service, 40)}")


def repair_routes(workspace):
    """Workaround for a Liferay defect (#158, #558): strips the port Liferay appends (:8080, :443) from routes/default/dxp."""
    routes = workspace / "routes" / "default" / "dxp"
    try:
        changed = repair_dxp_routes(routes)
    except OSError as error:
        print(f"Warning: could not repair {routes} (#158): {error}")
        return
    if changed:
        print(
            f"Repaired {', '.join(changed)}: removed the port Liferay appends to its domains (Liferay defect, LDA #158, #558)."
        )


def restart_if_stale(workspace, service, name):
    """
    Restarts the service if Liferay (or repair_routes) rewrote its routes after it started: the instance's domains in
    routes/default/dxp, and its OAuth application in routes/default/<project>, which Liferay writes again whenever it
    registers the application. The Spring Boot library reads them once at startup (the Python template reads them on
    every call), and `ldm deploy --rebuild` keeps a container whose image didn't change.
    """
    routes = workspace / "routes" / "default"
    # Stopped containers too: the Spring Boot service exits at startup when it can't reach Liferay's keys.
    if not docker("ps", "-aq", "--filter", f"name=^{service}$") or not started_before(
        service, [routes / "dxp", routes / name]
    ):
        return
    print(f"Restarting {service}: Liferay rewrote its routes after it started ...")
    docker("restart", service)
    require_healthy(service, " after the restart")


def drop_old_image_override(workspace):
    if remove_old_image_override(workspace):
        print(
            "Deleted docker-compose.override.yml: LDA wrote it for LDM before 2.27.4, which named images of an "
            "uppercase LDM project wrongly (#159); LDM names them correctly now."
        )


def grant_report(meta, project, notices=True):
    """scope_report(); prints its notices. A database that can't be read gives an empty report and a warning."""
    try:
        report = scope_report(meta, project)
    except RuntimeError as error:
        print(f"Warning: scope grants not checked: {error}")
        return {"problems": [], "notices": [], "repairable": True}
    if notices:
        for notice in report["notices"]:
            print(f"info  {notice}")
    return report


RACE_CAUSE = (
    "Likely cause: Liferay registered the application before the object or REST APIs were up; a redeploy of the zip "
    "repairs that."
)
NOT_REPAIRABLE = (
    "A redeploy doesn't repair grants of this scope family. Check the scope names in client-extension.yaml (the "
    "api-usage skill's OAUTH2_GUIDE.md, Scopes); if they are right, the check may be wrong for this scope: report it "
    "as an LDA issue."
)


def print_missing(problems):
    print("Missing OAuth scope grants:")
    for problem in problems:
        print(f"  - {problem}")
    if race_explained(problems):
        print(RACE_CAUSE)


def reachable_from_liferay(meta, address, readiness):
    """Whether the Liferay container reaches the service (the path Liferay itself uses for actions)."""
    container = meta.get("liferay_container_name") or meta.get("container_name")
    result = subprocess.run(
        ["docker", "exec", container, "curl", "-fsS", "-m", "10", f"http://{address}{readiness}"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return result.returncode == 0, (result.stderr or result.stdout).strip()[:200]


def wait_for_routes(workspace, name, since, timeout=120):
    """Waits until Liferay has written the application's routes (routes/default/<project>) at or after `since`."""
    folder = workspace / "routes" / "default" / name
    deadline = time.time() + timeout
    while time.time() < deadline:
        if folder.is_dir() and any(f.is_file() and f.stat().st_mtime >= since - 2 for f in folder.iterdir()):
            return True
        time.sleep(5)
    return False


def public_host_of(meta, lcp):
    """The service's public LDM host (`<LCP id>.<LDM host>`), where browsers reach it."""
    return f"{lcp['id']}.{urllib.parse.urlsplit(ldm.get_host(meta)).hostname}"


def deployed_config(zip_path, name):
    """The parsed *.client-extension-config.json of a deployed zip, or None when there is none to read."""
    try:
        with zipfile.ZipFile(zip_path) as archive:
            return json.loads(archive.read(f"{name}.client-extension-config.json"))
    except (OSError, KeyError, ValueError, zipfile.BadZipFile):
        return None


def payment_address_problems(workspace, name, config, public_host, address):
    """
    (problems of the deployed zip's addresses, problems of the home page URLs Liferay holds) for an extension with a
    payment integration; both empty for any other. Liferay calls a payment integration at its application's home page
    URL, which must be the container over http (#398): a zip built by older code carries https.
    """
    if not internal_applications(config):
        return [], []
    routes = workspace / "routes" / "default" / name
    return address_problems(config, public_host, address), home_page_problems(routes, config, address)


def repair(project, lcp):
    """
    --repair: scope grants, a payment integration's home page URL, routes and reachability after a Liferay start.
    Order matters (#217): redeploying the zip for missing grants or a wrong home page makes Liferay write the
    extension's routes again, so the routes are repaired and the container restarted only after that, and
    reachability is checked last, on the container that holds the final routes.
    """
    workspace = Path.cwd()
    meta = ldm.read_meta()
    name = project.name
    service = f"{meta.get('project_name') or workspace.name}-{lcp['id']}"
    address = f"{service}:{lcp['loadBalancer']['targetPort']}"
    readiness = lcp["readinessProbe"]["httpGet"]["path"]
    drop_old_image_override(workspace)
    problems = []
    current = source_hash(project)
    stale, notices = code_problems(workspace, meta.get("project_name") or workspace.name, project)
    for notice in notices:
        print(f"info  {notice}")
    for problem in stale:
        print(f"FAIL  {problem}")
        # builder-only: the deployment's state, not a spec choice
        problems.append(
            f"{problem}: --repair builds nothing; run this script without --repair (a code change always needs the "
            "plain deploy)"
        )
    if not stale and not notices:
        print("ok    the deployed build is the project's current source")
    report = grant_report(meta, project)
    missing = report["problems"]
    if missing and not report["repairable"]:
        print_missing(missing)
        print(NOT_REPAIRABLE)
        problems += missing
        missing = []
    elif missing:
        print_missing(missing)
    deployed = workspace / "osgi" / "client-extensions" / f"{name}.zip"
    config = deployed_config(deployed, name) or {}
    public_host = public_host_of(meta, lcp) if internal_applications(config) else ""
    wrong_zip, wrong_home = payment_address_problems(workspace, name, config, public_host, address)
    for problem in wrong_zip + wrong_home:
        print(f"FAIL  {problem}")
    if missing or wrong_zip or wrong_home:
        # Not dist/<name>.zip: `ldm deploy` writes the service's addresses only into the zip it deploys
        source = next(
            (z for z in (workspace / "client-extensions" / f"{name}.zip", deployed) if z.is_file()),
            None,
        )
        if source is None:
            fail(f"no {name}.zip to redeploy; run this script without --repair")  # builder-only
        if zip_source_hash(source) != current:
            print(
                f"Warning: {source.relative_to(workspace).as_posix()} holds an older build than the project's source. "
                "Redeploying it repairs grants and addresses only; run this script without --repair to deploy the "
                "current code."
            )
        if wrong_zip:
            # A zip built before #394 gives the payment integration's application https (#398): wire it as the
            # deploy does, then let Liferay register it again.
            client_extensions.rewrite_config(source, lambda c: wire_addresses(c, public_host, address))
            print(
                f"Rewired {source.relative_to(workspace).as_posix()}: Liferay calls the payment integration at http://{address}."
            )
        before = sorted(missing)
        redeployed_at = time.time()
        if source != deployed:
            shutil.copyfile(source, deployed)
        else:
            deployed.touch()
        print(f"Redeployed {name}.zip; waiting for Liferay to register the application again ...")
        deadline = time.time() + 240
        while time.time() < deadline:
            time.sleep(10)
            if missing:
                missing = grant_report(meta, project, notices=False)["problems"]
            wrong_home = payment_address_problems(workspace, name, config, public_host, address)[1]
            if not missing and not wrong_home:
                break
        if missing:
            if sorted(missing) == before:
                print(
                    "The redeploy didn't help: the same grants are still missing, so the start order is not the "
                    "likely cause. " + NOT_REPAIRABLE.split(". ", 1)[1]
                )
            problems += missing
        elif before:
            print("ok    scope grants repaired")
        # builder-only: the deployment's state, not a spec choice
        problems += [f"{p}; run this script without --repair to rebuild and deploy it" for p in wrong_home]
        if not wrong_home and internal_applications(config):
            print(f"ok    Liferay calls the payment integration at http://{address} (repaired)")
        if not missing and not wait_for_routes(workspace, name, redeployed_at):
            print(f"Warning: Liferay has not rewritten routes/default/{name} since the redeploy; checking anyway.")
    elif internal_applications(config):
        print(f"ok    Liferay calls the payment integration at http://{address}")
    if not report["problems"]:
        print("ok    every OAuth scope is granted")
    # After the last write of the routes (Liferay's start, or the redeploy above).
    repair_routes(workspace)
    restart_if_stale(workspace, service, name)
    problems += restore_payment_methods(workspace, payment_integration_keys(workspace, project))
    ok, detail = reachable_from_liferay(meta, address, readiness)
    print(f"{'ok   ' if ok else 'FAIL '} Liferay reaches {address}{readiness}" + ("" if ok else f": {detail}"))
    if not ok:
        problems.append(
            f"Liferay cannot reach {address}{readiness} (container {service}: `docker ps`, `docker logs {service}`); "
            "workflow runs started meanwhile stay pending at their action node"
        )
    if problems:
        print(f"Error: microservice '{name}' is not ready:")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    print(f"Microservice '{name}' repaired and verified: current code, reachable from Liferay, all scopes granted.")


def verify(project, lcp):
    """
    --verify: read-only. The checks of --repair (the build is the project's current source, every OAuth scope is
    granted, a payment integration's home page URL, the routes, the container started after its routes were written,
    the payment methods are on their channels, Liferay reaches the service), without its redeploys, route edits,
    restarts and restored payment methods. Each difference names whether --repair or a plain deploy fixes it.
    """
    workspace = Path.cwd()
    meta = ldm.read_meta()
    name = project.name
    ldm_project = meta.get("project_name") or workspace.name
    service = f"{ldm_project}-{lcp['id']}"
    address = f"{service}:{lcp['loadBalancer']['targetPort']}"
    readiness = lcp["readinessProbe"]["httpGet"]["path"]
    differences = []
    stale, notices = code_problems(workspace, ldm_project, project)
    for notice in notices:
        print(f"info  {notice}")
    # builder-only: the deployment's state, not a spec choice
    differences += [f"{p}: deploy the current code (this script without --verify)" for p in stale]
    report = grant_report(meta, project)
    hint = "--repair redeploys the zip for it" if report["repairable"] else NOT_REPAIRABLE
    differences += [f"missing OAuth scope grant: {p} ({hint})" for p in report["problems"]]  # builder-only
    deployed = workspace / "osgi" / "client-extensions" / f"{name}.zip"
    config = deployed_config(deployed, name) or {}
    public_host = public_host_of(meta, lcp) if internal_applications(config) else ""
    wrong_zip, wrong_home = payment_address_problems(workspace, name, config, public_host, address)
    differences += [f"{p} (--repair rewires and redeploys it)" for p in wrong_zip + wrong_home]  # builder-only
    routes = workspace / "routes" / "default"
    differences += [  # builder-only
        f"routes/default/dxp/{file} carries the port Liferay appends (Liferay defect, LDA #158, #558; --repair "
        "strips it)"
        for file in dxp_route_ports(routes / "dxp")
    ]
    if docker("ps", "-aq", "--filter", f"name=^{service}$") and started_before(
        service, [routes / "dxp", routes / name]
    ):
        differences.append(  # builder-only
            f"container {service} started before Liferay last wrote its routes, so it may hold old ones (--repair "
            "restarts it)"
        )
    keys = payment_integration_keys(workspace, project)
    if keys:
        try:
            gaps, skipped = commerce.missing_payment_methods(Liferay(), workspace, keys)
        except commerce.CommerceError as error:
            gaps, skipped = [], []
            differences.append(f"the payment methods could not be read: {error}")  # builder-only
        for line in skipped:
            print(f"note  {line}; deploying its catalog adds the payment method")
        differences += [  # builder-only
            f"payment method '{m['engine']}' is missing on channel '{channel}' (Liferay deletes it on every shutdown "
            "and redeploy; --repair restores it)"
            for channel, _, _, missing in gaps
            for m in missing
        ]
    ok, detail = reachable_from_liferay(meta, address, readiness)
    if not ok:
        differences.append(  # builder-only
            f"Liferay cannot reach {address}{readiness}: {detail} (container {service}: `docker ps`, "
            f"`docker logs {service}`)"
        )
    if differences:
        print(f"Error: microservice '{name}' differs from the project in {len(differences)} point(s):")
        for difference in differences:
            print(f"  - {difference}")
        sys.exit(1)
    print(
        f"Microservice '{name}' matches the project: current code, every OAuth scope granted, current routes, "
        "reachable from Liferay. Nothing was changed."
    )


def all_items(liferay, path):
    """Every item of a paged headless collection."""
    items, page = [], 1
    while True:
        separator = "&" if "?" in path else "?"
        status, data = liferay.get(f"{path}{separator}page={page}&pageSize=100")
        if status != 200:
            fail(f"GET {path} failed (HTTP {status}): {error_text(data)}")
        items += data.get("items") or []
        if page >= (data.get("lastPage") or 1):
            return items
        page += 1


def deployed_entries(workspace, project):
    """{ERC: type} of the extension's entries, from its built zip or else its client-extension.yaml."""
    name = project.name
    for archive in (
        workspace / "osgi" / "client-extensions" / f"{name}.zip",
        workspace / "client-extensions" / f"{name}.zip",
        project / "dist" / f"{name}.zip",
    ):
        if archive.is_file():
            with zipfile.ZipFile(archive) as zipped:
                config = json.loads(zipped.read(f"{name}.client-extension-config.json"))
            return {pid.split("~", 1)[1]: c.get("type") for pid, c in config.items() if "~" in pid}
    descriptor = client_extensions.read_descriptor((project / "client-extension.yaml").read_text(encoding="utf-8"))
    return {erc: entry.get("type") for erc, entry in descriptor.items() if isinstance(entry, dict)}


def payment_integration_keys(workspace, project):
    """Keys of the extension's payment integrations (commercePaymentIntegration), from its zip or its yaml."""
    name = project.name
    for archive in (workspace / "client-extensions" / f"{name}.zip", project / "dist" / f"{name}.zip"):
        if archive.is_file():
            with zipfile.ZipFile(archive) as zipped:
                config = json.loads(zipped.read(f"{name}.client-extension-config.json"))
            return {c.get("key") for c in config.values() if c.get("type") == "commercePaymentIntegration"} - {None}
    descriptor = client_extensions.read_descriptor((project / "client-extension.yaml").read_text(encoding="utf-8"))
    return {
        entry.get("key")
        for entry in descriptor.values()
        if isinstance(entry, dict) and entry.get("type") == "commercePaymentIntegration" and entry.get("key")
    }


def restore_payment_methods(workspace, keys):
    """
    Liferay deletes a payment integration's payment method from every channel whenever the integration is deactivated:
    on each shutdown and each redeploy (FunctionCommercePaymentIntegration.deactivate, checked on 2026.Q4.3, #393). Puts
    them back from the workspace's catalog files. Returns the problems.
    """
    if not keys:
        return []
    try:
        restored, skipped = commerce.restore_payment_methods(Liferay(), workspace, keys)
    except commerce.CommerceError as error:
        return [f"restoring the payment methods failed: {error}"]
    for line in restored:
        print(f"ok    restored {line} (Liferay deletes it on every shutdown and redeploy)")
    for line in skipped:
        print(f"note  {line}; deploying its catalog adds the payment method")
    listed = {m["engine"] for *_, methods in commerce.catalog_payment_methods(workspace, keys) for m in methods}
    for key in sorted(set(keys) - listed):
        print(
            f"note  no catalog file under liferay/commerce lists payment method '{key}' yet: add it to the channel's "
            f"paymentMethods with engine '{key}' and deploy the catalog"
        )
    if listed and not restored and not skipped:
        print(f"ok    payment methods {', '.join(sorted(listed))} are on their channels")
    return []


def remove(project, lcp):
    """
    --remove: unwires a deployed microservice in Liferay, then removes it with `ldm undeploy` (the deployed zip, LDM's
    copy, the container and its image), in the order that keeps its objects working. LDM doesn't check what in
    Liferay still uses the extension.
    """
    workspace = Path.cwd()
    meta = ldm.read_meta()
    name = project.name
    service = f"{meta.get('project_name') or workspace.name}-{lcp['id']}"
    entries = deployed_entries(workspace, project)
    functions = {f"function#{erc}" for erc, kind in entries.items() if kind in FUNCTION_TYPES}
    applications = [erc for erc, kind in entries.items() if kind == "oAuthApplicationUserAgent"]
    liferay = Liferay()

    # 1. A workflow task action whose extension is gone fails and leaves entries pending: refuse while one calls it.
    callers = sorted(
        {
            f"'{w.get('title') or w.get('name')}' calls {f}"
            for w in all_items(liferay, WORKFLOWS)
            for f in functions
            if w.get("active") and f in (w.get("content") or "")
        }
    )
    if callers:
        fail(
            "active workflow definitions still call this microservice; change or deactivate them first (Workflow > Process Builder), "
            "then run --remove again:\n  - " + "\n  - ".join(callers)
        )

    # 2. A validation rule whose extension is gone blocks every save of its object: delete rules and actions first.
    removed = 0
    for definition in all_items(liferay, OBJECTS):
        base = f"{OBJECTS}/{definition['id']}"
        for action in all_items(liferay, f"{base}/object-actions"):
            if action.get("objectActionExecutorKey") in functions:
                status, data = liferay.request("DELETE", f"/o/object-admin/v1.0/object-actions/{action['id']}")
                if status not in (200, 204):
                    fail(f"deleting object action '{action.get('name')}' failed (HTTP {status}): {error_text(data)}")
                print(f"Deleted object action '{action.get('name')}' on '{definition.get('externalReferenceCode')}'.")
                removed += 1
        for rule in all_items(liferay, f"{base}/object-validation-rules"):
            if rule.get("engine") in functions:
                status, data = liferay.request("DELETE", f"/o/object-admin/v1.0/object-validation-rules/{rule['id']}")
                if status not in (200, 204):
                    fail(
                        f"deleting validation rule '{rule.get('externalReferenceCode')}' failed (HTTP {status}): "
                        f"{error_text(data)}"
                    )
                print(
                    f"Deleted validation rule '{rule.get('externalReferenceCode')}' on "
                    f"'{definition.get('externalReferenceCode')}'."
                )
                removed += 1
    if not removed:
        print("No object actions or validation rules use it.")

    # 3. `ldm undeploy` deletes the deployed zip (Liferay stops the extension and removes its OAuth application), LDM's
    # build folder and zip, the container, its image and its docker-compose.yml entry.
    deployed = workspace / "osgi" / "client-extensions" / f"{name}.zip"
    leftovers = [deployed, workspace / "client-extensions" / f"{name}.zip", workspace / "client-extensions" / name]
    if any(path.exists() for path in leftovers) or docker("ps", "-aq", "--filter", f"name=^{service}$"):
        ldm_project = meta.get("project_name") or workspace.name
        run(ldm.command("undeploy", "-y", "--cx-only", "--remove-image", ldm_project, name), workspace, "ldm undeploy")
        print(f"Undeployed {name}; waiting for Liferay to remove its OAuth application ...")
    remaining = applications
    deadline = time.time() + 180
    while remaining and time.time() < deadline:
        remaining = [
            erc
            for erc in applications
            if (data := liferay.get(f"/o/oauth2/application?externalReferenceCode={quote(erc)}")[1])
            and data.get("client_id")
        ]
        if remaining:
            time.sleep(5)
    if remaining:
        fail(f"Liferay still has the OAuth application(s) {remaining}; check the Liferay log.")
    left = [path.relative_to(workspace).as_posix() for path in leftovers if path.exists()]
    if docker("ps", "-aq", "--filter", f"name=^{service}$"):
        left.append(f"container {service}")
    if left:
        # builder-only: the deployment's state, not a spec choice
        fail(f"ldm undeploy left {', '.join(left)}")
    drop_old_image_override(workspace)
    print(f"\nMicroservice '{name}' removed.")
    print(f"Delete {project.relative_to(workspace).as_posix()} too if it should not be deployed again.")


def new_project(workspace, name, stack, title):
    target = workspace / "liferay" / "client-extensions" / name
    if not (workspace / "liferay").is_dir():
        fail(f"no liferay/ workspace in {workspace}; run this from the LDM project root")
    try:
        scaffold(TEMPLATES, target, name, stack, title)
    except ValueError as error:
        fail(str(error))
    problems, warnings, lcp, _, _ = validate(target)
    if problems:
        print("Error: the new project does not pass its own check (a template bug):")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    relative = target.relative_to(workspace).as_posix()
    print(f"Created {relative} ({stack}): OAuth application '{name}-oaua', LCP id '{lcp['id']}'.")
    print(
        "It holds the template's example functions and custom route (/claims/estimate); object-actions.json and "
        "object-validation-rules.json are empty."
    )
    print(
        "Next: replace the examples with the spec's functions (code route + client-extension.yaml entry) and custom "
        "routes (code route only), list the "
        f"object events and validation rules, then run this script on {relative} with --check, then without it."
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("project", nargs="?", help="the client extension folder (liferay/client-extensions/<project>)")
    parser.add_argument("--new", metavar="NAME", help="create liferay/client-extensions/NAME from the stack's template")
    parser.add_argument("--stack", choices=sorted(STACKS), help="with --new: the runtime the spec names")
    parser.add_argument("--title", help="with --new: the OAuth application's display name (default: from NAME)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="validate the project offline")
    mode.add_argument("--verify", action="store_true", help="compare the deployment with the project; change nothing")
    mode.add_argument("--repair", action="store_true", help="after a Liferay start: repair grants, routes, restarts")
    mode.add_argument("--remove", action="store_true", help="unwire and remove a deployed microservice")
    args = parser.parse_args()
    if args.new:
        if not args.stack:
            parser.error("--new needs --stack python or --stack spring-boot (the runtime the spec names)")
        new_project(Path.cwd(), args.new, args.stack, args.title)
        return
    if not args.project:
        parser.error("name a project folder, or use --new <name> --stack <stack>")
    project = Path(args.project).resolve()
    name = project.name
    if args.remove:
        # Needs only the LCP id; the sources may be outdated, which must not block removing what is deployed.
        try:
            lcp = json.loads((project / "LCP.json").read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            fail(f"{project / 'LCP.json'} can't be read ({error}); --remove needs the project's LCP.json")
        remove(project, lcp)
        return
    problems, warnings, lcp, actions, rules = validate(project)
    for warning in warnings:
        print(f"warn  {warning}")
    if problems:
        print(f"Error: {args.project} has {len(problems)} problem(s):")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    if args.check:
        print(
            f"OK: {args.project} is valid ({len(actions)} object action(s) and {len(rules)} validation rule(s) to "
            "wire). Nothing was built or deployed."
        )
        return
    if args.verify:
        verify(project, lcp)
        return
    if args.repair:
        repair(project, lcp)
        return

    workspace = Path.cwd()
    meta = ldm.read_meta()
    ldm_project = meta.get("project_name") or workspace.name
    port = lcp["loadBalancer"]["targetPort"]
    service = f"{ldm_project}-{lcp['id']}"
    address = f"{service}:{port}"
    readiness = lcp["readinessProbe"]["httpGet"]["path"]

    # Browsers (custom elements with OAuth2Client) reach the service at its public LDM route; Liferay's container
    # reaches it only at its container name on LDM's network (the public host resolves to Liferay itself there).
    # `ldm deploy <project> <zip>` writes both into the zip it deploys (LDM 2.27.6); client-extension.yaml stays portable.
    public_host = public_host_of(meta, lcp)

    liferay_dir = workspace / "liferay"
    gradle = liferay_dir / ("gradlew.bat" if sys.platform == "win32" else "gradlew")
    current = source_hash(project)
    print(f"Building {name} ...")
    # One build at a time per workspace: parallel builds break each other's yarn install (#286)
    try:
        with client_extensions.build_lock(liferay_dir, f"the build of {name}"):
            run([str(gradle), f":client-extensions:{name}:build", "-q"], liferay_dir, "the Gradle build")
    except client_extensions.ClientExtensionError as error:
        fail(str(error))
    built = project / "dist" / f"{name}.zip"
    if not built.is_file():
        fail(f"the build produced no {built}")
    with zipfile.ZipFile(built) as archive:
        payment = bool(internal_applications(json.loads(archive.read(f"{name}.client-extension-config.json"))))
    if payment:
        # LDM gives every user agent application the public host over https, where Liferay can't call a payment
        # integration: LDA wires such an extension itself and deploys it past `ldm deploy` (LDM bug, #410)
        client_extensions.rewrite_config(built, lambda config: wire_addresses(config, public_host, address))
    # --verify, --repair and the preflight compare it with the project's source (#300)
    add_source_hash(built, current)
    # Java does not trust LDM's self-signed certificates; the Dockerfile imports this CA if present. It goes into the
    # zip, not only into LDM's build folder: `ldm run` unpacks the zip there again and rebuilds the image.
    authority = tls.mkcert_ca_file()  # the public certificate of the CA that signs LDM's https certificates
    with zipfile.ZipFile(built) as archive:
        wants_authority = "ldm-root-ca.pem" in archive.read("Dockerfile").decode("utf-8", errors="ignore")
        has_authority = "ldm-root-ca.pem" in archive.namelist()
    if authority and wants_authority and not has_authority:
        with zipfile.ZipFile(built, "a", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.write(authority, "ldm-root-ca.pem")
    deployed_at = time.time()
    deployed = workspace / "osgi" / "client-extensions" / f"{name}.zip"
    placed = ""
    if payment:
        with zipfile.ZipFile(built) as archive:
            files = [n for n in archive.namelist() if not n.endswith("/")]
            # LDM builds the container from this folder; replace its content with the new build.
            context = workspace / "client-extensions" / name
            if context.is_dir():
                shutil.rmtree(context)
            for member in files:
                target = context / member
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(archive.read(member))
        for folder in ("client-extensions", "osgi/client-extensions"):
            (workspace / folder).mkdir(parents=True, exist_ok=True)
            shutil.copy2(built, workspace / folder / f"{name}.zip")
    else:
        # Copies the zip into LDM's build folder and, with its addresses, to the folder Liferay deploys from
        placed = run(ldm.command("deploy", "-y", ldm_project, str(built.resolve())), workspace, "ldm deploy of the zip")
        placed = f"\nOutput of ldm deploy:\n{placed[-1500:]}"
    if zip_source_hash(deployed) != current:
        # builder-only: the deployment's state, not a spec choice
        fail(f"{deployed} is not the new build after the deployment.{placed}")
    with zipfile.ZipFile(deployed) as archive:
        config = json.loads(archive.read(f"{name}.client-extension-config.json"))
    problems = address_problems(config, public_host, address)
    if problems:
        # builder-only: the deployment's state, not a spec choice
        fail("the deployed zip can't be reached at these addresses:\n  - " + "\n  - ".join(problems) + placed)
    print(f"Deployed {name}.zip to Liferay. Addresses: browsers https://{public_host}, Liferay http://{address}.")
    drop_old_image_override(workspace)

    application = next(
        (pid.split("~", 1)[1] for pid, c in config.items() if c.get("type") == "oAuthApplicationUserAgent"), None
    )
    # A payment integration's application carries the container's address (wire_addresses), not the public host
    registered_host = address if payment else public_host
    workflow_actions = [pid.split("~", 1)[1] for pid, c in config.items() if c.get("type") == "workflowAction"]

    compose = (
        (workspace / "docker-compose.yml").read_text(encoding="utf-8")
        if (workspace / "docker-compose.yml").is_file()
        else ""
    )
    if not re.search(rf"^  {re.escape(service)}:\s*$", compose, flags=re.M):
        print(
            f"\nFirst deployment of '{name}': LDM must add its container ({service}) to the stack, which needs a restart."
        )
        print(
            f"Ask the user to run, in {workspace}:  ldm stop  then  ldm run   (approve the administrator prompt for the hosts entry)"
        )
        print("Then run this script again to finish wiring and verification.")
        sys.exit(2)
    drift = env_drift(compose, service, lcp)
    if drift:
        print(
            f"\nLCP.json env {', '.join(drift)} of '{name}' changed since LDM's last `ldm run`. LDM gives LCP.json's env "
            "to the container only at `ldm run`, which needs a restart."
        )
        print(f"Ask the user to run, in {workspace}:  ldm stop  then  ldm run")
        print("Then run this script again to finish wiring and verification.")
        sys.exit(2)
    repair_routes(workspace)
    print(f"Rebuilding the {service} container ...")
    run(ldm.command("deploy", "-y", "--rebuild", ldm_project, service), workspace, "ldm deploy")

    # Liferay deletes and rewrites the routes while it registers the redeployed application, and a service that reads
    # them at startup can exit when a file disappears under it (Spring Boot's configtree; liferay.py before #299).
    # Docker's retries (LDM: on-failure, 3) can all fall into that window. A stopped container is therefore not an
    # error yet: once Liferay has registered the application, restart_if_stale restarts it if it started before the
    # routes' last write; one that crashed after it is reported with its log.
    health = wait_healthy(service)
    if health in ("exited", "dead"):
        print(
            f"Container {service} has stopped ({health}), possibly while Liferay rewrote its routes; it is restarted "
            f"once Liferay has registered the application. Its log:\n{container_log(service, 20)}"
        )
    elif health != "healthy":
        require_healthy(service)  # fails: running but unhealthy, or missing

    # Liferay registers the application again for the new zip and rewrites its routes; wait for that write, not for
    # the previous deployment's file.
    home_page = workspace / "routes" / "default" / name / f"{application}.oauth2.home.page.uri"

    def registered():
        if payment:
            # The exact URL: `<container>:<port>` is also part of https://<container>:<port> (#398)
            return not home_page_problems(home_page.parent, config, address)
        return home_page.is_file() and registered_host in home_page.read_text(encoding="utf-8")

    deadline = time.time() + 240
    while time.time() < deadline and not (registered() and home_page.stat().st_mtime >= deployed_at - 2):
        time.sleep(5)
    if not registered():
        fail(
            f"Liferay has not registered the OAuth application '{application}' with {registered_host} yet; "
            "check the Liferay log."
        )
    restart_if_stale(workspace, service, name)
    require_healthy(service)
    running = container_source_hash(service)
    if running != current:
        # builder-only: the deployment's state, not a spec choice
        fail(
            f"container {service} does not run the new build (source hash {running or 'missing'}, expected "
            f"{current[:12]}...): `ldm deploy --rebuild` kept the old image; check `docker images` and the LDM output"
        )
    print(f"ok    container {service} runs the new build")

    liferay = Liferay()
    status, data = liferay.get(f"/o/oauth2/application?externalReferenceCode={quote(application)}")
    if status != 200 or not (data or {}).get("client_id"):
        fail(f"the OAuth application '{application}' is not registered in Liferay")

    for action in actions:
        status, definition = liferay.get(f"{OBJECTS}/by-external-reference-code/{quote(action['object'])}")
        if status != 200:
            fail(f"object '{action['object']}' does not exist; deploy it before wiring its action.")
        body = {
            "active": True,
            "name": action["name"],
            "label": by_language_id(action.get("label") or {"en-US": action["name"]}),
            "objectActionTriggerKey": action["trigger"],
            "objectActionExecutorKey": f"function#{action['action']}",
            "conditionExpression": action.get("condition") or "",
            "parameters": {},
        }
        if action.get("errorMessage"):
            body["errorMessage"] = by_language_id(action["errorMessage"])
        status, existing = liferay.get(f"{OBJECTS}/{definition['id']}/object-actions?pageSize=200")
        match = next((a for a in (existing or {}).get("items", []) if a.get("name") == action["name"]), None)
        if match:
            status, saved = liferay.request("PUT", f"/o/object-admin/v1.0/object-actions/{match['id']}", body)
        else:
            status, saved = liferay.request("POST", f"{OBJECTS}/{definition['id']}/object-actions", body)
        if status not in (200, 201):
            fail(
                f"saving object action '{action['name']}' on '{action['object']}' failed (HTTP {status}): {error_text(saved)}"
            )
        print(
            f"Object action '{action['name']}' on '{action['object']}' ({action['trigger']}) wired to {action['action']}."
        )

    for rule in rules:
        status, definition = liferay.get(f"{OBJECTS}/by-external-reference-code/{quote(rule['object'])}")
        if status != 200:
            fail(f"object '{rule['object']}' does not exist; deploy it before wiring its validation rule.")
        body = validation_rule_body(rule)
        status, existing = liferay.get(f"{OBJECTS}/{definition['id']}/object-validation-rules?pageSize=200")
        match = next(
            (
                r
                for r in (existing or {}).get("items", [])
                if r.get("externalReferenceCode") == body["externalReferenceCode"]
            ),
            None,
        )
        if match:
            status, saved = liferay.request("PUT", f"/o/object-admin/v1.0/object-validation-rules/{match['id']}", body)
        else:
            status, saved = liferay.request("POST", f"{OBJECTS}/{definition['id']}/object-validation-rules", body)
        if status not in (200, 201):
            fail(
                f"saving validation rule '{rule['externalReferenceCode']}' on '{rule['object']}' failed (HTTP {status}): "
                f"{error_text(saved)}"
            )
        print(
            f"Validation rule '{rule['externalReferenceCode']}' on '{rule['object']}' wired to {rule['rule']}: every save "
            "of the object now waits for the service, and is blocked while it is unreachable."
        )

    ready = subprocess.run(
        ["docker", "exec", service, "curl", "-fsS", f"http://localhost:{port}{readiness}"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if ready.returncode != 0:
        fail(f"{service} does not answer {readiness}: {ready.stderr.strip()}")
    ok, detail = reachable_from_liferay(meta, address, readiness)
    if not ok:
        fail(f"Liferay cannot reach {address}{readiness}: {detail}")
    report = grant_report(meta, project)
    missing = report["problems"]
    if missing:
        # builder-only: the deployment's state, not a spec choice
        fail(
            "the OAuth application lacks scope grants:\n  - "
            + "\n  - ".join(missing)
            + "\n"
            + ("Run this script with --repair to repair them." if report["repairable"] else NOT_REPAIRABLE)
        )
    restored = restore_payment_methods(workspace, payment_integration_keys(workspace, project))
    if restored:
        fail(restored[0])
    print(
        f"\nMicroservice '{name}' deployed and verified: container {service} is healthy, reachable from Liferay as {address}, "
        "and its OAuth application holds every scope."
    )
    print(
        "After every Liferay restart, run this script with --repair (the preflight lists the projects). After a code "
        "change, run it without --repair: --repair builds nothing."
    )
    for erc in workflow_actions:
        print(
            f"Workflow action '{erc}': reference it in a workflow task action as <script-language>function#{erc}</script-language>."
        )
    print(f"Follow its log with: docker logs -f {service}")


if __name__ == "__main__":
    main()
