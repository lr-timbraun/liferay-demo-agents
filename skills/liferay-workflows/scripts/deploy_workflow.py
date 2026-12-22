#!/usr/bin/env python3
"""
Deploys one workflow definition from its folder, publishes it, links it to CMS content structures in Spaces and
verifies the result.

  python <skill_dir>/scripts/deploy_workflow.py liferay/workflows/<name>             Deploy, link and verify.
  python <skill_dir>/scripts/deploy_workflow.py liferay/workflows/<name> --check     Validate offline.
  python <skill_dir>/scripts/deploy_workflow.py liferay/workflows/<name> --verify    Compare, write nothing.
  python <skill_dir>/scripts/deploy_workflow.py --new claim-approval                 Start from the template.

Run it from the workspace root. The folder holds workflow.xml (the Kaleo definition) and workflow.json (its title
per language and the CMS structures it is linked to); references/WORKFLOW_FILE_REFERENCE.md documents both. The
definition is found by its name and ERC: running the folder again changes nothing when Liferay already holds the
same definition (every deploy creates a new version, so an unchanged one is not sent). Objects link their workflow
in their own definition file (liferay-objects skill).
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import languages, microservices, workflows
from lda.rest import Liferay, error_text, quote
from lda.workflows import WORKFLOW

TEMPLATE = Path(__file__).resolve().parents[1] / "templates"
DEFINITIONS = f"{WORKFLOW}/workflow-definitions"
OBJECTS = "/o/object-admin/v1.0/object-definitions"
SPACES = "/o/headless-asset-library/v1.0/asset-libraries"
ROLES = "/o/headless-admin-user/v1.0/roles"
USERS = "/o/headless-admin-user/v1.0/user-accounts"


class Stop(Exception):
    """A step failed: the message says what to do."""


class Workflow:
    """A workflow folder: workflow.xml and workflow.json, validated offline."""

    def __init__(self, folder):
        self.folder = Path(folder)
        xml_path, settings_path = self.folder / "workflow.xml", self.folder / "workflow.json"
        try:
            self.xml = xml_path.read_text(encoding="utf-8")
        except OSError as error:
            raise Stop(f"cannot read {xml_path.as_posix()}: {error}") from None
        try:
            self.settings = json.loads(settings_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise Stop(f"cannot read {settings_path.as_posix()}: {error}") from None
        self.problems = workflows.validate_folder(self.xml, self.settings, self.folder.name)
        self.root = workflows.parse(self.xml, workflows.Problems())
        self.name = workflows.text(self.root, "name") if self.root is not None else None
        self.erc = workflows.erc_of(self.name) if self.name else None
        settings = self.settings if isinstance(self.settings, dict) else {}
        self.title = settings.get("title")
        self.links = settings.get("links") or []


class Deployer:
    def __init__(self, liferay, workflow, workspace=Path(".")):
        self.liferay = liferay
        self.workflow = workflow
        self.workspace = Path(workspace)
        self._links = None  # every workflow link of the instance, read once
        self._by_erc = None  # whether Liferay reads and writes definitions by ERC (#565), asked once

    @property
    def by_erc(self):
        if self._by_erc is None:
            self._by_erc = workflows.has_erc_endpoints(self.liferay.get)
        return self._by_erc

    def call(self, method, path, body=None, what=""):
        status, data = self.liferay.request(method, path, body)
        if status not in (200, 201, 204):
            raise Stop(f"{what} failed (HTTP {status}): {error_text(data)}")
        return data

    def get(self, path, what):
        status, data = self.liferay.get(path)
        if status == 404:
            return None
        if status != 200:
            raise Stop(f"cannot read {what} (HTTP {status}): {error_text(data)}")
        return data

    # ---- what the definition needs (read only, before deploying) -------------------------------------------------

    def missing(self):
        """Everything the definition names that Liferay or the workspace lacks."""
        root = self.workflow.root
        problems = []
        wanted = workflows.named_roles(root)
        if wanted:
            # Without types the roles API leaves out account roles (type 6); a list needs repeated parameters.
            data = self.get(f"{ROLES}?pageSize=500&types=1&types=2&types=3&types=5&types=6", "Liferay's roles") or {}
            problems += workflows.role_problems(wanted, data.get("items") or [])
        for email in workflows.named_users(root):
            if self.get(f"{USERS}/by-email-address/{quote(email)}", f"user {email}") is None:
                problems.append(
                    f"[liferay-workflows.users-must-exist] user '{email}' does not exist: deploy the users first (user-permission-management skill) "
                    "or fix the address"
                )
        problems += self.function_problems(workflows.named_functions(root))
        for link in self.workflow.links:
            structure = self.structure(link["structure"])
            if structure is None:
                problems.append(
                    f"content structure '{link['structure']}' does not exist: deploy its content file first"
                )
            if self.get(f"{SPACES}/{quote(link['space'])}", "the Space") is None:
                problems.append(f"Space '{link['space']}' does not exist: deploy its site file first")
        problems += self.claimed_elsewhere()
        return problems

    def claimed_elsewhere(self):
        """Structures in a Space that another workflow folder of the workspace links too: each run would switch them."""
        mine = {(link["structure"], link["space"]) for link in self.workflow.links}
        problems = []
        for settings in sorted((self.workspace / "liferay" / "workflows").glob("*/workflow.json")):
            if settings.parent.name == self.workflow.folder.name:
                continue
            try:
                links = json.loads(settings.read_text(encoding="utf-8")).get("links") or []
            except (OSError, ValueError, AttributeError):
                continue
            for link in links:
                if isinstance(link, dict) and (link.get("structure"), link.get("space")) in mine:
                    problems.append(
                        f"[liferay-workflows.one-workflow-per-structure] structure '{link['structure']}' in Space '{link['space']}' is also linked by "
                        f"{settings.parent.as_posix()}: a structure has one workflow per Space; remove the link "
                        "from one of the two workflow.json files"
                    )
        return problems

    def function_problems(self, functions):
        """Each function#<erc> must be a workflowAction of a deployed microservice project in the workspace.

        Liferay accepts a definition whose function does not exist; the entry then stays pending at that node."""
        if not functions:
            return []
        defined = {}
        for project in microservices.find_projects(self.workspace):
            descriptor = (project / "client-extension.yaml").read_text(encoding="utf-8")
            for erc in microservices.descriptor_entries(descriptor, "workflowAction"):
                defined[erc] = project
        problems = []
        for function in functions:
            project = defined.get(function)
            if project is None:
                problems.append(
                    f"[liferay-workflows.backend-action-deployed] function#{function}: no microservice project in liferay/client-extensions/ defines a "
                    f"workflowAction '{function}'; build the backend action first (liferay-microservices skill) or "
                    "fix the name"
                )
            elif not (self.workspace / "osgi" / "client-extensions" / f"{project.name}.zip").is_file():
                problems.append(
                    f"[liferay-workflows.backend-action-deployed] function#{function}: its project '{project.name}' is not deployed; run deploy_microservice.py "
                    f"liferay/client-extensions/{project.name} first"
                )
        return problems

    def structure(self, erc):
        return self.get(f"{OBJECTS}/by-external-reference-code/{quote(erc)}", f"structure {erc}")

    # ---- deploying -------------------------------------------------------------------------------------------------

    def stored(self):
        """The definition with the folder's ERC. Without endpoints by ERC (2026.Q3, 2026.Q1 LTS), the one with the
        folder's name, when it carries the folder's ERC."""
        wf = self.workflow
        if self.by_erc:
            return self.get(f"{DEFINITIONS}/by-external-reference-code/{quote(wf.erc)}", "the workflow")
        named = self.by_name()
        return named if named and named.get("externalReferenceCode") == wf.erc else None

    def by_name(self):
        return self.get(f"{DEFINITIONS}/by-name/{quote(self.workflow.name)}", "the workflow")

    def deploy(self):
        wf = self.workflow
        stored = self.stored()
        if stored is None:
            stored = self.by_name()
            if stored:
                print(
                    f"Workflow '{wf.name}' exists with ERC '{stored.get('externalReferenceCode')}'; it is updated and "
                    f"gets the ERC '{wf.erc}'."
                )
        if stored and self.unchanged(stored):
            print(f"Workflow '{wf.name}' (id {stored['id']}, version {stored['version']}) is unchanged.")
        else:
            if self.by_erc:
                saved = self.call(
                    "PUT",
                    f"{DEFINITIONS}/by-external-reference-code/{quote(wf.erc)}",
                    {"content": wf.xml, "title_i18n": wf.title, "active": True},
                    f"deploying workflow '{wf.name}'",
                )
            else:
                # No PUT by ERC here (#565): deploy by name, which makes a redeploy the next version.
                saved = self.call(
                    "POST",
                    f"{DEFINITIONS}/deploy",
                    workflows.deploy_body(wf.xml, wf.name, wf.erc, wf.title),
                    f"deploying workflow '{wf.name}'",
                )
            verb = "updated" if stored else "created"
            print(f"Workflow '{wf.name}' {verb} and published (id {saved['id']}, version {saved['version']}).")
        definition = self.stored()
        self._links = None  # a new version moved this workflow's links: read them again
        for link in wf.links:
            self.link(link, definition)

    def unchanged(self, stored):
        wf = self.workflow
        return (
            stored.get("active") is True
            and stored.get("name") == wf.name
            and stored.get("externalReferenceCode") == wf.erc
            and _covers(stored.get("title_i18n"), wf.title)
            and workflows.same_definition(wf.root, stored.get("content") or "{}")
        )

    def link(self, link, definition):
        """Link the structure in the Space to this version, detaching any other link it has (#255)."""
        wf = self.workflow
        structure = self.structure(link["structure"])
        version = int(definition["version"])
        where = f"structure '{link['structure']}' in Space '{link['space']}'"
        rows = self.links_of(structure, link)
        fit = next(
            (k for k in rows if workflows.fits(k, structure["className"], link["space"], wf.name, version)), None
        )
        for row in rows:
            if row is not fit:
                self.detach(row, where)
        if fit is not None:
            print(f"Workflow '{wf.name}' is linked to {where} already.")
            return
        body = {"className": structure["className"], "groupExternalReferenceCode": link["space"]}
        try:
            erc = workflows.post_link(
                self.liferay, definition, body, workflows.link_erc(wf.name, link["space"], link["structure"])
            )
        except workflows.LinkError as error:
            raise Stop(str(error)) from None
        print(f"Workflow '{wf.name}' (version {version}) linked to {where} ({erc}).")

    def detach(self, row, where):
        what = f"workflow '{row.get('workflowDefinitionName')}' version {row.get('workflowDefinitionVersion')}"
        body = workflows.detached(row)
        if body is None:
            raise Stop(
                f"{where} has a link without an external reference code ({what}); choose this workflow in the "
                "Space's workflow settings, then run this folder again"
            )
        self.call(
            "PUT",
            f"{WORKFLOW}/workflow-definition-links/by-external-reference-code/{quote(body['externalReferenceCode'])}",
            body,
            f"detaching link {body['externalReferenceCode']}",
        )
        print(f"Link {body['externalReferenceCode']} ({what}) detached from {where}.")

    def links_of(self, structure, link):
        """The links of a structure in a Space, whatever workflow they belong to."""
        if self._links is None:
            self._links = self.all_links()
        return [
            k
            for k in self._links
            if k.get("className") == structure["className"] and k.get("groupExternalReferenceCode") == link["space"]
        ]

    def all_links(self):
        """Every workflow link of the instance (links are listed per definition)."""
        data = self.get(f"{DEFINITIONS}?pageSize=200", "the workflow definitions") or {}
        found = []
        for definition in data.get("items") or []:
            links = self.get(f"{DEFINITIONS}/{definition['id']}/workflow-definition-links?pageSize=500", "links")
            found += (links or {}).get("items") or []
        return found

    # ---- verifying (read only) -------------------------------------------------------------------------------------

    def verify(self):
        """(problems, the definition's links) after comparing Liferay with the folder."""
        wf = self.workflow
        stored = self.stored()
        if stored is None:
            return [f"workflow '{wf.name}' (ERC {wf.erc}) does not exist"], []
        problems = []
        if stored.get("name") != wf.name:
            problems.append(f"the definition with ERC {wf.erc} is named '{stored.get('name')}', not '{wf.name}'")
        if stored.get("active") is not True:
            problems.append(f"workflow '{wf.name}' is not published (active is {stored.get('active')})")
        if not _covers(stored.get("title_i18n"), wf.title):
            problems.append(f"title is {stored.get('title_i18n')}, expected {wf.title}")
        if not workflows.same_definition(wf.root, stored.get("content") or "{}"):
            problems.append(f"the stored definition (version {stored.get('version')}) differs from workflow.xml")
        version = int(stored.get("version") or 0)
        self._links = None
        links = self.get(
            f"{DEFINITIONS}/by-external-reference-code/{quote(wf.erc)}/workflow-definition-links?pageSize=500",
            "the workflow's links",
        )
        own = (links or {}).get("items") or []
        for link in wf.links:
            structure = self.structure(link["structure"])
            if structure is None:
                problems.append(f"content structure '{link['structure']}' does not exist")
                continue
            match = [
                k
                for k in own
                if k.get("className") == structure["className"] and k.get("groupExternalReferenceCode") == link["space"]
            ]
            for other in self.links_of(structure, link):
                if other.get("workflowDefinitionName") != wf.name:
                    problems.append(
                        f"structure '{link['structure']}' in Space '{link['space']}' is also linked to workflow "
                        f"'{other.get('workflowDefinitionName')}' (link {other.get('externalReferenceCode')}): run this "
                        "folder without --verify to detach it"
                    )
            if not match:
                problems.append(
                    f"workflow '{wf.name}' is not linked to structure '{link['structure']}' in Space '{link['space']}'"
                )
            elif int(match[0].get("workflowDefinitionVersion") or 0) != version:
                problems.append(
                    f"the link to structure '{link['structure']}' points to version "
                    f"{match[0].get('workflowDefinitionVersion')}, not {version}"
                )
        return problems, own

    def linked_elsewhere(self, own):
        """The links the folder doesn't manage (objects link themselves), named for the report."""
        managed = set()
        for link in self.workflow.links:
            structure = self.structure(link["structure"])
            if structure:
                managed.add((structure["className"], link["space"]))
        places = {}
        for link in own:
            if (link.get("className"), link.get("groupExternalReferenceCode")) in managed:
                continue
            places.setdefault(link.get("className"), []).append(link.get("groupExternalReferenceCode") or "instance")
        if not places:
            return []
        data = self.get(f"{OBJECTS}?pageSize=500", "the object definitions") or {}
        ercs = {o.get("className"): o.get("externalReferenceCode") for o in data.get("items") or []}
        return [f"{ercs.get(c, c)} ({', '.join(where)})" for c, where in places.items()]


def _covers(stored, wanted):
    """Whether a stored translation map holds every translation the file gives."""
    return languages.covers(stored, wanted)


def new_folder(name, root=Path("liferay/workflows")):
    if not workflows.NAME.match(name):
        sys.exit(
            "Error: [liferay-workflows.name-format] the name must be lowercase letters, digits and '-' (e.g. claim-approval)."
        )
    folder = Path(root) / name
    if (folder / "workflow.xml").exists():
        sys.exit(f"Error: {(folder / 'workflow.xml').as_posix()} exists already; edit it instead.")
    folder.mkdir(parents=True, exist_ok=True)
    xml = (TEMPLATE / "workflow.xml").read_text(encoding="utf-8")
    (folder / "workflow.xml").write_text(xml.replace("<name>sample-approval</name>", f"<name>{name}</name>"), "utf-8")
    settings = json.loads((TEMPLATE / "workflow.json").read_text(encoding="utf-8"))
    settings["title"] = {"en_US": " ".join(word.capitalize() for word in name.split("-"))}
    (folder / "workflow.json").write_text(json.dumps(settings, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Created {folder.as_posix()}/workflow.xml and workflow.json from the template. Edit them, then run --check.")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", nargs="?", help="the workflow folder (liferay/workflows/<name>)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="validate the folder offline, without Liferay")
    mode.add_argument("--verify", action="store_true", help="compare Liferay with the folder and write nothing")
    mode.add_argument("--new", metavar="NAME", help="create liferay/workflows/NAME from the template")
    args = parser.parse_args()
    if args.new:
        new_folder(args.new)
        return
    if not args.folder:
        parser.error("name the workflow folder")
    try:
        workflow = Workflow(args.folder)
    except Stop as error:
        sys.exit(f"Error: {error}")
    if workflow.problems:
        print(f"Error: {args.folder} has {len(workflow.problems)} problem(s):")
        for problem in workflow.problems:
            print(f"  - {problem}")
        sys.exit(1)
    if args.check:
        nodes = sum(1 for e in workflow.root if workflows.local(e.tag) in workflows.NODES)
        print(f"OK: {args.folder} is valid (workflow '{workflow.name}', {nodes} nodes). Liferay was not contacted.")
        return
    deployer = Deployer(Liferay(), workflow)
    try:
        missing = deployer.missing()
        if missing:
            print(f"Error: workflow '{workflow.name}' cannot be deployed yet; nothing was deployed:")
            for problem in missing:
                print(f"  - {problem}")
            sys.exit(1)
        if not args.verify:
            deployer.deploy()
        problems, own = deployer.verify()
        elsewhere = deployer.linked_elsewhere(own)
    except Stop as error:
        sys.exit(f"Error: {error}")
    if elsewhere:
        print(f"Also linked, by their own files: {'; '.join(elsewhere)}.")
    if problems:
        print(f"Error: workflow '{workflow.name}' differs from {args.folder} in {len(problems)} point(s):")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    if args.verify:
        print(f"Workflow '{workflow.name}' matches {args.folder}. Nothing was changed.")
        return
    print(f"Workflow '{workflow.name}' deployed and verified.")


if __name__ == "__main__":
    main()
