"""Opens or updates the issue of a release check and files it in the next release (#623).

Used by .github/workflows/liferay-releases.yml and ldm-releases.yml, after their check script found the supported
Liferay versions or the tested LDM version out of date and wrote the issue text:

  python .github/scripts/release_check_issue.py --title <title> --body-file <file> [--dry-run]

It opens the issue, or updates the open one with the same title, and then:
- adds the label release-check (created when the repository has none), which scripts/release.py looks for;
- sets the milestone of the next release: the earliest open milestone whose title starts with a version ("v1.0.2: ..."
  before "v1.1: ..."). An open issue moves there when it has no milestone, a milestone without a version, or an earlier
  release's; a later release's milestone, set by hand, stays;
- with ROADMAP_TOKEN (Projects read and write; the default token can't write to a user-owned project): adds the issue
  to the LDA Roadmap and sets Priority P1, Area "Repository / CI" and the Target version named like the milestone's
  version, and Status Todo when the issue is new. Options are found by name. Without the token, a warning.

gh runs with GH_TOKEN and GH_REPO from the environment; --dry-run prints what it would change and changes nothing.
"""

import argparse
import json
import os
import re
import subprocess
import sys

for _stream in (sys.stdout, sys.stderr):  # UTF-8 console output, also on Windows
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

LABEL = "release-check"
LABEL_COLOR = "d93f0b"
LABEL_DESCRIPTION = "Opened by a release check; scripts/release.py looks for it before a candidate"
PROJECT_ID = "PVT_kwHOCU-E6M4Bui1R"  # the LDA Roadmap, as in roadmap-status.js
FIELDS = {"Priority": "P1", "Area": "Repository / CI"}
NEW_ISSUE_FIELDS = {"Status": "Todo"}
VERSION = re.compile(r"^(v(\d+)\.(\d+)(?:\.(\d+))?)(?=[:\s]|$)")


def milestone_version(title):
    """(text, (major, minor, patch)) of a release milestone's title, such as ("v1.1", (1, 1, 0)); None otherwise."""
    match = VERSION.match(title or "")
    if not match:
        return None
    return match.group(1), (int(match.group(2)), int(match.group(3)), int(match.group(4) or 0))


def next_milestone(milestones):
    """The earliest open release milestone ({"number", "title"}), or None."""
    releases = [m for m in milestones if milestone_version(m["title"])]
    return min(releases, key=lambda m: milestone_version(m["title"])[1], default=None)


def should_move(current, target):
    """Whether an issue in milestone current (a dict, or None) moves to target: when it has none, one without a
    version (Backlog), or an earlier release's. A later release's milestone was set by hand and stays."""
    if not current:
        return True
    if current.get("number") == target["number"]:
        return False
    found = milestone_version(current.get("title"))
    return found is None or found[1] < milestone_version(target["title"])[1]


def target_option(milestone_title, options):
    """The Target version option named like the milestone's version: "v1.0.2" for "v1.0.2: ...", "v1.1" for
    "v1.1: ..." (also "v1.1.0: ..."). None when the project has no such option."""
    text, (major, minor, patch) = milestone_version(milestone_title)
    names = [text, f"v{major}.{minor}.{patch}"] + ([f"v{major}.{minor}"] if patch == 0 else [])
    by_name = {option["name"]: option for option in options}
    return next((by_name[name] for name in names if name in by_name), None)


# --- gh ---------------------------------------------------------------------------------------------------------------


def gh(*args, token=None, stdin=None):
    env = dict(os.environ)
    if token:
        env["GH_TOKEN"] = token
    result = subprocess.run(
        ["gh", *args], input=stdin, capture_output=True, text=True, encoding="utf-8", env=env, check=False
    )
    if result.returncode != 0:
        raise RuntimeError(f"gh {' '.join(args[:3])} failed: {(result.stderr or result.stdout).strip()}")
    return result.stdout


def graphql(query, token, **variables):
    payload = json.dumps({"query": query, "variables": variables})
    data = json.loads(gh("api", "graphql", "--input", "-", token=token, stdin=payload))
    if data.get("errors"):
        raise RuntimeError(f"GraphQL: {data['errors']}")
    return data["data"]


def open_issue(title):
    found = json.loads(
        gh(
            "issue",
            "list",
            "--state",
            "open",
            "--search",
            f'in:title "{title}"',
            "--json",
            "number,title,milestone,labels,id",
        )
    )
    return next((issue for issue in found if issue["title"] == title), None)


def ensure_label(dry_run):
    names = {label["name"] for label in json.loads(gh("label", "list", "--limit", "500", "--json", "name"))}
    if LABEL in names:
        return
    print(f"Creating the label {LABEL}")
    if not dry_run:
        gh("label", "create", LABEL, "--color", LABEL_COLOR, "--description", LABEL_DESCRIPTION)


def open_milestones():
    repo = os.environ.get("GH_REPO") or "{owner}/{repo}"
    return json.loads(gh("api", f"repos/{repo}/milestones?state=open&per_page=100", "--jq", "[.[] | {number, title}]"))


FIELDS_QUERY = """query($project: ID!) { node(id: $project) { ... on ProjectV2 {
  fields(first: 50) { nodes { ... on ProjectV2SingleSelectField { id name options { id name } } } } } } }"""
ADD_ITEM = """mutation($project: ID!, $content: ID!) {
  addProjectV2ItemById(input: {projectId: $project, contentId: $content}) { item { id } } }"""
SET_FIELD = """mutation($project: ID!, $item: ID!, $field: ID!, $option: String!) {
  updateProjectV2ItemFieldValue(input: {projectId: $project, itemId: $item, fieldId: $field,
    value: {singleSelectOptionId: $option}}) { projectV2Item { id } } }"""


def roadmap_values(milestone_title, fields, created):
    """[(field, option)] to set: Priority, Area, Target version, and Status on a new issue. Raises when the project
    lacks a field or option, so that a renamed option is noticed instead of skipped."""
    by_name = {field["name"]: field for field in fields if field.get("name")}
    wanted = {**FIELDS, **(NEW_ISSUE_FIELDS if created else {})}
    values = []
    for name, option_name in wanted.items():
        field = by_name.get(name)
        option = next((o for o in (field or {}).get("options", []) if o["name"] == option_name), None)
        if not option:
            raise RuntimeError(f"the Roadmap has no {name} option {option_name!r}")
        values.append((field, option))
    target = by_name.get("Target version")
    option = target_option(milestone_title, (target or {}).get("options", []))
    if not option:
        raise RuntimeError(f"the Roadmap has no Target version option for the milestone {milestone_title!r}")
    values.append((target, option))
    return values


def update_roadmap(issue_id, number, milestone_title, created, dry_run):
    token = os.environ.get("ROADMAP_TOKEN")
    if not token:
        print(f"::warning::#{number}: ROADMAP_TOKEN is not set, so the issue's Roadmap fields stay as they are")
        return
    fields = graphql(FIELDS_QUERY, token, project=PROJECT_ID)["node"]["fields"]["nodes"]
    values = roadmap_values(milestone_title, fields, created)
    shown = ", ".join(f"{field['name']} {option['name']}" for field, option in values)
    if dry_run:
        print(f"#{number}: would add it to the Roadmap and set {shown}")
        return
    item = graphql(ADD_ITEM, token, project=PROJECT_ID, content=issue_id)["addProjectV2ItemById"]["item"]["id"]
    for field, option in values:
        graphql(SET_FIELD, token, project=PROJECT_ID, item=item, field=field["id"], option=option["id"])
    print(f"#{number}: Roadmap fields set: {shown}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Open or update a release check's issue in the next release.")
    parser.add_argument("--title", required=True)
    parser.add_argument("--body-file", required=True)
    parser.add_argument("--dry-run", action="store_true", help="print what would change; change nothing")
    args = parser.parse_args(argv)
    dry = args.dry_run

    ensure_label(dry)
    issue = open_issue(args.title)
    created = issue is None
    if created:
        print(f"Opening the issue {args.title!r}")
        if dry:
            issue = {"number": "(new)", "id": None, "milestone": None, "labels": []}
        else:
            url = gh("issue", "create", "--title", args.title, "--body-file", args.body_file, "--label", LABEL).strip()
            issue = json.loads(gh("issue", "view", url, "--json", "number,title,milestone,labels,id"))
    else:
        print(f"Updating #{issue['number']}")
        if not dry:
            gh("issue", "edit", str(issue["number"]), "--body-file", args.body_file, "--add-label", LABEL)
    number = issue["number"]

    target = next_milestone(open_milestones())
    if not target:
        print(f"::warning::#{number}: no open milestone starts with a version, so it stays without a release")
        return 0
    if should_move(issue.get("milestone"), target):
        print(f"#{number}: milestone {target['title']}")
        if not dry:
            gh("issue", "edit", str(number), "--milestone", target["title"])
        title = target["title"]
    else:
        title = issue["milestone"]["title"]
        print(f"#{number}: stays in the milestone {title}")
    update_roadmap(issue["id"], number, title, created, dry)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except RuntimeError as error:
        print(f"release_check_issue: {error}", file=sys.stderr)
        sys.exit(1)
