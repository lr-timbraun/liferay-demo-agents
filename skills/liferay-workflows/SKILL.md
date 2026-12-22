---
name: liferay-workflows
description: Builds one Kaleo workflow definition (review tasks, role or creator assignments, notifications, task timers, parallel review, backend actions) from a workflow folder that a script checks, deploys, publishes, links to CMS content structures in Spaces and verifies.
---

# Skill: Liferay Workflows (Kaleo Definitions)

## Description
This skill builds one workflow definition from its specification: the review steps an object entry or a CMS item goes through, who acts at each step, what each step notifies and sets. A folder of two files describes it, and `scripts/deploy_workflow.py` checks it, looks up every role, user and backend action it names, deploys and publishes it, links it to CMS content structures and reads everything back. Objects link their workflow in their own definition file (liferay-objects skill).

## Mandatory Reads

Read these before writing a file; never write a definition from memory:

- **[WORKFLOW_FILE_REFERENCE.md](references/WORKFLOW_FILE_REFERENCE.md)**: the two files, every element LDA builds, its order, and what Liferay does with it.
- **[WORKFLOW_RECIPES.md](references/WORKFLOW_RECIPES.md)**: the section your spec calls for (section 5 below).

## 1. Spec Ingestion
- **Read the Spec:** Locate and read the workflow specification (`liferay/specs/workflows/<workflow-name>-spec.md`). It lists every node, assignment, transition, label, action, notification and timer. Build from it alone.
- **Keep the Names:** Use the spec's workflow name, node names, transition names, role names and message texts exactly. Object entries files take transitions by these names, and demo storyboards click the labels.

## 2. The Files
Every workflow has its own folder, `liferay/workflows/<workflow-name>/`:

```
liferay/workflows/claim-approval/
├── workflow.xml    the Kaleo definition
└── workflow.json   its title per language, and the CMS content structures it is linked to
```

Start a new workflow from the minimal template, from the workspace root (`<skill_dir>` is this skill's own directory, the directory this `SKILL.md` was loaded from):

```bash
python <skill_dir>/scripts/deploy_workflow.py --new claim-approval
```

It writes a definition with a start state, one review task assigned to Administrators, and approved and rejected end states. It deploys as it is; then write the spec's nodes into it. Write every file as UTF-8 with your file-writing tool.

Never call the workflow APIs yourself: the script handles what Liferay accepts without an error and then gets wrong (below).

## 3. Rules Every Workflow Follows
These are checked by `--check` and by the script before it deploys; each message names the node and the fix. Verified on 2026.Q4.3:

- **Name:** `<name>` is the folder's name, lowercase with `-` (`claim-approval`). It is the definition's identity in Liferay: object definition files and links refer to it. <!-- skill-rule liferay-workflows.name-format -->
- **Header and order:** copy the header from the template (namespace `urn:liferay.com:liferay-workflow_7.4.0`). Liferay requires the child elements of each node in a fixed order and answers anything else with "Unable to parse definition"; the order is in WORKFLOW_FILE_REFERENCE.md.
- **Nodes:** `state`, `task`, `fork`, `join` and `join-xor`. Exactly one state has `<initial>true</initial>`; at least one state has no transitions (an end state). Every node except the initial state has a transition leading to it. <!-- skill-rule liferay-workflows.initial-and-end-states -->
- **No scripts:** Liferay refuses Groovy, Java and DRL scripts (Script Management is off by default), so there are no script actions, scripted assignments or condition nodes. Set statuses with `<status>`; let a backend action decide what a script would (WORKFLOW_RECIPES.md, "Backend actions"). <!-- skill-rule liferay-workflows.no-scripts -->
- **Statuses:** end states set the item's status with a `<status>` action on entry: `0` approved, `4` denied. Without one the item stays pending. <!-- skill-rule liferay-workflows.end-state-status -->
- **Default transition:** a transition is the default unless it says `<default>false</default>`. A task may have only one default: mark all others false. <!-- skill-rule liferay-workflows.one-default-transition -->
- **Labels:** every task, and every transition of a task, has `<labels>` with a `<label language-id="...">` for each language of the title in `workflow.json`. Reviewers see these as the task name and the buttons; without them, Liferay shows the raw name. <!-- skill-rule liferay-workflows.task-labels -->
- **Positions:** every node has `<metadata><![CDATA[{"xy": [x, y]}]]></metadata>` right after its `<name>`, and end states add `"terminal": true`. Process Builder draws nodes without a position on top of each other. Lay the nodes out left to right in process order, 350 apart (`x` = 100, 450, 800 ...), branches 200 apart (`y` = 150, 350).
- **Roles must exist:** a task assigned to a role names the role by its name with its `<role-type>`: `regular` (anywhere), `site` (entries of site-scoped objects), `depot` (CMS items in a Space). Liferay creates a role it does not find, empty, so nobody gets the task: the script refuses a role that doesn't exist or has another type. Organization and account roles are refused: Liferay gives an object entry's task to nobody for them. Space roles have internal names: `Asset Library Content Reviewer`, not its label "Space Content Reviewer". <!-- skill-rule liferay-workflows.roles-must-exist --> <!-- skill-rule liferay-workflows.no-organization-account-roles --> <!-- skill-rule liferay-workflows.space-role-internal-name -->
- **Users by email:** a specific user is `<user><email-address>...</email-address></user>`, and must exist; `<user/>` alone is the item's creator. <!-- skill-rule liferay-workflows.users-must-exist -->
- **Notification templates:** `<template-language>freemarker</template-language>` when the text uses `${...}`. `userName`, `entryType`, `entryClassPK` and the others listed in WORKFLOW_FILE_REFERENCE.md are always set (`taskName` in tasks). Any other variable needs a default (`${url!""}`) or a guard (`<#if url??>`, `?has_content`): an undefined variable stops the workflow, and the item stays pending without a task. Notification types: `user-notification` (the bell menu) and `email` (needs a mail server). <!-- skill-rule liferay-workflows.notification-variables --> <!-- skill-rule liferay-workflows.notification-types -->
- **Backend actions:** `<script-language>function#<erc></script-language>` with an empty `<script>`, where `<erc>` is the `workflowAction` of a deployed microservice in `liferay/client-extensions/` (lowercase, `-`, no `_`). The script refuses a function no deployed project defines; Liferay would accept it and leave items stuck. <!-- skill-rule liferay-workflows.backend-action-deployed -->

## 4. Deploy and Verify
Run from the workspace root, for your own workflow's folder:

```bash
python <skill_dir>/scripts/deploy_workflow.py liferay/workflows/<workflow-name> --check    # offline
python <skill_dir>/scripts/deploy_workflow.py liferay/workflows/<workflow-name>
```

- **Before deploying**, the script looks up every role, user, backend action, content structure and Space the folder names, and deploys nothing while one is missing. Each missing item belongs to another task (roles and users: user-permission-management; backend actions: liferay-microservices; structures: liferay-content); report it to the orchestrator with the exact command to run again.
- **Deploying** publishes the definition and links it to each structure in `workflow.json`, then reads both back. Success ends with `deployed and verified`, and the script lists the objects that link the workflow themselves.
- **Running again:** safe. An unchanged definition is not sent (every deploy creates a new version). A changed one becomes a new version: links move to it, and items already in the workflow finish on their version.
- **Read-only check:** `--verify` compares Liferay with the folder, writes nothing, prints every difference and exits 1 if there is one.

Any outcome other than `deployed and verified` is a failure: fix the folder and run it again, or report the script's message.

## 5. Recipes
[WORKFLOW_RECIPES.md](references/WORKFLOW_RECIPES.md) has tested excerpts for what specs often ask. Read the section your spec calls for:
- **Review with resubmit:** the reviewer sends the item back to its creator, who revises and resubmits it.
- **Notifications:** messages to the reviewers, the creator or a named user, in the bell menu or by email.
- **Timers and escalation:** reminders while a task waits, and reassignment after a deadline.
- **Parallel review:** several reviewers at the same time, all of them (`join`) or the first one (`join-xor`).
- **Backend actions:** a microservice checks the item and takes the transition.
- **CMS content in Spaces:** items of a content structure go through review in a Space.
- **Entries in the workflow:** how object entries files seed entries as approved, rejected or waiting.

## Available Resources
- Script: `scripts/deploy_workflow.py`
- Templates: `templates/workflow.xml`, `templates/workflow.json`
- Liferay Learn, Workflow: https://learn.liferay.com/w/dxp/low-code/workflow
