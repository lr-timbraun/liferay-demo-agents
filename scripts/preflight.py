#!/usr/bin/env python3
"""
Checks, read-only, that the running Liferay instance is ready for LDA's builder scripts.

  python "<extension_root>/scripts/preflight.py"                          Run all checks.
  python "<extension_root>/scripts/preflight.py" --languages de-DE,en-US   Also require these languages.

Run it from the workspace root after Liferay has booted: at /lda:init and /lda:activate after the boot, at
/lda:resume, after an upgrade, before and after each snapshot, before the build, and whenever a build script reports that
Liferay does not answer. It reports the Liferay version and warns, without failing, when LDA does not support it
(COMPATIBILITY.md). It fails when LDM is older than LDA needs and warns when it is newer than the version LDA was
tested with, and warns when a newer LDA is published (or the check could not run). It checks the admin login, every required feature flag (read from the page's Liferay.FeatureFlags, so it
proves the flag is active, not only written), the fragment propagation configuration, the Tomcat
setting that keeps redirects on https behind LDM's proxy, the APIs the scripts use, search (and the search container's clause limit, which LDM sets too low), the available languages, and for each microservice its container
(stopped, unhealthy or holding routes from before Liferay's start), whether it runs the project's current code, and
its OAuth scope grants (which Liferay can drop when it starts). It changes nothing.
Exit code 0: ready. Exit code 1: something is missing; each problem names its fix.
"""

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import (
    cms,
    design_libraries,
    env,
    images,
    ldm,
    ldm_version,
    liferay_version,
    mcp,
    microservices,
    search_engine,
    settings,
    tls,
    tomcat,
)
from lda import version as lda_version
from lda.languages import language_code
from lda.requirements import DESIGN_LIBRARY_APIS, OPTIONAL_FLAGS, OSGI_CONFIGS, REQUIRED_APIS, required_flags
from lda.rest import Liferay

PROPERTIES = settings.PROPERTIES
OSGI_DIR = settings.OSGI_DIR
written_flags = settings.written_flags
osgi_value = settings.osgi_value


def page_dict(html, name):
    """Reads a JavaScript object literal such as `FeatureFlags: {'LPD-1': true, ...}` from the page."""
    match = re.search(name + r"\s*:\s*\{([^}]*)\}", html)
    if not match:
        return None
    return dict(re.findall(r"'([^']+)'\s*:\s*('(?:[^'\\]|\\.)*'|true|false)", match.group(1)))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--languages", help="comma-separated languages the demo needs, e.g. de-DE,en-US")
    args = parser.parse_args()

    problems = []
    liferay = Liferay()
    print(f"Preflight for {liferay.host}")
    if tls.is_local_host(liferay.host):
        print("  ok    Liferay host is the LDM project's local instance")
    else:
        print(
            f"  warn  Liferay host {liferay.host} is not the LDM project's: LDA_ALLOW_REMOTE_HOST=true in .env lets "
            "LDA use it with the admin account. Remove it unless you mean to work on that instance."
        )

    status, html = liferay.get("/")
    if status != 200 or not isinstance(html, str):
        hint = (
            " Right after `ldm run` or a restart, LDM's proxy answers 404 until Liferay has started (minutes on a "
            "fresh instance): wait and run the preflight again."
            if status == 404
            else ""
        )
        sys.exit(f"Error: the home page answered HTTP {status}. Is Liferay up? (`ldm status`, `ldm run`){hint}")

    version, source = liferay_version.workspace_version()
    if version is None:
        print(f"  warn  Liferay version unknown ({source}); supported: {liferay_version.supported_labels()}")
    elif liferay_version.is_supported(version):
        print(f"  ok    Liferay {version.label} is supported (from the {source})")
    else:
        print(
            f"  warn  Liferay {version.label} is not a version LDA supports, so it is untested (from the {source}). "
            f"Supported: {liferay_version.supported_labels()}. The upgrade skill moves a workspace to one of them."
        )

    lda_state, lda_line = lda_version.check_line()
    print(f"  {'ok  ' if lda_state == 'current' else 'warn'}  {lda_line}")

    ldm_found, reason = ldm_version.installed()
    if ldm_found is None:
        print(f"  warn  LDM version unknown ({reason}); LDA needs {ldm_version.MIN_LDM_VERSION} or newer")
    else:
        state, message = ldm_version.assess(*ldm_found)
        if state == "old":
            problems.append(message)
        else:
            print(f"  {'ok  ' if state == 'ok' else 'warn'}  {message}")

    status, me = liferay.get("/o/headless-admin-user/v1.0/my-user-account")
    api_down = status == 404
    if status == 200:
        print(f"  ok    admin login ({me.get('emailAddress')})")
    elif not api_down:
        problems.append(
            f"admin login failed (HTTP {status}): check the credentials in .env (/lda:resume refreshes them)"
        )

    flags = page_dict(html, "FeatureFlags") or {}
    written = written_flags()
    restart = False
    if not flags:
        problems.append("the page shows no Liferay.FeatureFlags, so the flags cannot be checked")
    for flag, label in required_flags(version).items():
        if flags.get(flag) == "true":
            print(f"  ok    flag {flag} {label}")
        elif written.get(flag) == "true":
            restart = True
            problems.append(f"flag {flag} ({label}) is in {PROPERTIES} but not active: restart Liferay (`ldm restart`)")
        else:
            problems.append(f"flag {flag} ({label}) is missing: run the scaffold (/lda:resume), then restart Liferay")
    for flag, label in OPTIONAL_FLAGS.items():
        print(f"  {'on ' if flags.get(flag) == 'true' else 'off'}   flag {flag} {label} (optional)")

    for name, values in OSGI_CONFIGS.items():
        path = OSGI_DIR / name
        for key, value in values.items():
            current = osgi_value(path, key) if path.exists() else None
            if current == value:
                print(f"  ok    {name.split('.')[-2]}: {key}={value}")
            else:
                problems.append(
                    f"{path}: {key} should be {value} (now {current or 'missing'}): run the scaffold (/lda:resume)"
                )

    proxy_problem = tomcat.problem()
    if proxy_problem:
        problems.append(proxy_problem)
    else:
        print("  ok    Tomcat takes the scheme and port from LDM's proxy (RemoteIpValve)")

    failed = []
    libraries = None
    for label, path in REQUIRED_APIS:
        status, _ = liferay.get(path)
        if status == 200:
            print(f"  ok    API {label}")
            continue
        if label in DESIGN_LIBRARY_APIS:
            if libraries is None:
                libraries = design_libraries.available(liferay.get)
            if not libraries:
                print(f"  info  API {label} is not on this Liferay, which has no design libraries")
                continue
        failed.append((label, status))
    if libraries is None:
        libraries = design_libraries.available(liferay.get)
    if not libraries:
        # The Design Libraries flag can be on (2026.Q1 LTS) without the release having design libraries (#506)
        print(
            "  info  design libraries: not on this Liferay, whatever its flag says (no DesignLibrary asset library "
            "type). Fragments go into the Global site, Style Books into the sites a site file connects the design "
            "library to; that is expected"
        )
    if cms.earlier_api(liferay.get) and cms.cms_app_missing(liferay.get):
        # 2026.Q1 LTS whose CMS flag came after the first start (#524)
        print(
            "  warn  the CMS app has no pages (it answers 404): this Liferay's CMS flag was turned on after its first "
            "start, and Liferay sets the app up only then. Spaces and content still deploy and pages show them; a "
            "demo that edits content in the CMS needs a workspace started fresh with the flags in place"
        )
    if failed and (api_down or len(failed) == len(REQUIRED_APIS)):
        problems.append(
            "pages answer but the /o/ APIs return 404: Liferay probably started before search was ready. "
            "Wait until search is up, then restart Liferay (`ldm restart`)"
        )
    else:
        for label, status in failed:
            hint = " (a flag that needs a restart?)" if restart else ""
            problems.append(f"API {label} answered HTTP {status}{hint}")

    # The Liferay API proxy forwards the agents' MCP calls to Liferay's MCP server (#492)
    state, message = mcp.check(liferay.host)
    if state == "ok":
        print(f"  ok    {message}")
    elif state == "earlier":
        print(f"  info  {message}")
    else:
        problems.append(message)

    if not failed or len(failed) < len(REQUIRED_APIS):
        local = env.get_admin_email().split("@")[0]
        status, found, waited = search_engine.wait_for_hits(
            lambda: liferay.get(f"/o/headless-admin-user/v1.0/user-accounts?search={local}&pageSize=1")
        )
        if status == 200 and (found or {}).get("totalCount", 0) > 0:
            print(f"  ok    search{f' (answered after {waited:.0f} s)' if waited >= 1 else ''}")
            # LDM's search container allows so few clauses that searches of everyone but administrators fail (#356).
            clause_state, clause_message = search_engine.check()
            if clause_state == "low":
                engine_script = Path(__file__).resolve().parents[1] / "lib" / "lda" / "search_engine.py"
                problems.append(
                    f'{clause_message}. Repair: python "{engine_script}" --repair (restarts the search container '
                    "that every LDM project shares)"
                )
            else:
                print(f"  {'ok  ' if clause_state == 'ok' else 'info'}  {clause_message}")
        else:
            problems.append(
                f"search does not answer (HTTP {status}, no hits for the admin user after {waited:.0f} s): check the "
                "search container, then restart Liferay"
            )

    # Microservices: Liferay re-registers their OAuth applications on every start and may drop scope grants then; a
    # code change or a snapshot restore can leave an older build deployed (#300).
    deploy_script = (
        Path(__file__).resolve().parents[1] / "skills" / "liferay-microservices" / "scripts" / "deploy_microservice.py"
    )
    meta = ldm.read_meta() if Path("meta").exists() else {}
    ldm_project = meta.get("project_name") or Path.cwd().name
    for project in microservices.find_projects():
        repair_command = f'python "{deploy_script}" liferay/client-extensions/{project.name} --repair'
        deploy = f'python "{deploy_script}" liferay/client-extensions/{project.name}'
        if meta:
            stale, notices = microservices.code_problems(Path.cwd(), ldm_project, project)
            for notice in notices:
                print(f"  info  microservice {project.name}: {notice}")
            if stale:
                problems.append(
                    f"microservice {project.name}: {'; '.join(stale)}. Deploy the current code (not --repair, which "
                    f"builds nothing): {deploy}"
                )
                continue
        broken = microservices.container_problems(Path.cwd(), ldm_project, project) if meta else []
        if broken:
            # LDM gives a changed LCP.json env to the container only at `ldm run`; --repair can't do that
            restart = any("`ldm run`" in problem for problem in broken)
            repair = f"run `ldm stop` and `ldm run`, then {deploy}" if restart else repair_command
            problems.append(f"microservice {project.name}: {'; '.join(broken)}. Repair: {repair}")
            continue
        try:
            report = microservices.scope_report(meta, project)
        except RuntimeError as error:
            print(f"  info  microservice {project.name}: scope grants not checked ({error})")
            continue
        for notice in report["notices"]:
            print(f"  info  microservice {project.name}: {notice}")
        if report["problems"] and report["repairable"]:
            problems.append(f"microservice {project.name}: {'; '.join(report['problems'])}. Repair: {repair_command}")
        elif report["problems"]:
            problems.append(
                f"microservice {project.name}: {'; '.join(report['problems'])}. A redeploy doesn't repair these: check "
                "the scope names in its client-extension.yaml (OAUTH2_GUIDE.md of the api-usage skill, Scopes)"
            )
        else:
            print(f"  ok    microservice {project.name}: current code, every OAuth scope granted")

    available = page_dict(html, "available") or {}
    languages = sorted(language_code(code) for code in available)
    print(f"  info  available languages: {', '.join(languages) or 'unknown'}")
    if args.languages:
        for language in (item.strip() for item in args.languages.split(",") if item.strip()):
            if language_code(language) not in languages:
                problems.append(
                    f"language {language} is not available in the instance (Instance Settings > Localization)"
                )

    # The image provider is a workspace choice (/lda:settings); its keys are checked there, not here (no network).
    provider = images.chosen()
    if provider:
        configured = images.PROVIDERS[provider].configured() if provider in images.PROVIDERS else False
        state = "ok  " if configured else "warn"
        note = "" if configured else f" but {images.PROVIDERS[provider].key_variable() or 'its key'} is not in .env"
        print(f"  {state}  image provider {provider}{note} (/lda:settings checks it)")
    else:
        print("  warn  no image provider chosen: agents use stock photos; choose one with /lda:settings")

    if problems:
        print(f"Not ready: {len(problems)} problem(s):")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    print("Ready: every required flag, setting and API is in place.")


if __name__ == "__main__":
    main()
