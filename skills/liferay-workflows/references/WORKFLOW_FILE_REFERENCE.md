# Workflow File Reference

A workflow folder, `liferay/workflows/<workflow-name>/`, holds two files: `workflow.xml`, the Kaleo definition, and `workflow.json`, its title and the CMS content structures it is linked to. `scripts/deploy_workflow.py` checks both (`--check`), looks up what they name in Liferay, deploys and publishes the definition, links it and reads everything back. `--new <name>` creates the folder from `templates/`. Everything here was checked on 2026.Q4.3, against the XSD and validators the instance ships and by running entries through each element.

## workflow.json

```json
{
  "title": {"en_US": "Claim Approval", "de_DE": "Schadenfreigabe"},
  "links": [
    {"structure": "ACME_NEWS", "space": "ACME_NEWSROOM"}
  ]
}
```

| Key | Required | Meaning |
| --- | --- | --- |
| `title` | yes | The workflow's title per language (`en_US`, underscore), as Process Builder and the workflow settings show it. Its languages are the languages every task and task transition needs a label in. |
| `links` | no | CMS content structures whose items go through this workflow, each in one Space: `{"structure": <structure ERC>, "space": <Space ERC>}` (WORKFLOW_RECIPES.md, "CMS content in Spaces"). Objects are not listed here: an object links its workflow in its own definition file (`"workflow": "<workflow-name>"`, liferay-objects skill). <!-- skill-rule liferay-workflows.objects-link-themselves --> |

The definition's ERC is derived from its name (`claim-approval` becomes `CLAIM_APPROVAL`); each structure link's ERC is `<workflow ERC>_<Space ERC>_<structure ERC>`.

## workflow.xml

```xml
<?xml version="1.0"?>

<workflow-definition
	xmlns="urn:liferay.com:liferay-workflow_7.4.0"
	xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
	xsi:schemaLocation="urn:liferay.com:liferay-workflow_7.4.0 http://www.liferay.com/dtd/liferay-workflow-definition_7_4_0.xsd"
>
	<name>claim-approval</name>
	<description>What the workflow does, as administrators see it.</description>
	... nodes ...
</workflow-definition>
```

- `<name>`: the folder's name, lowercase letters, digits and `-`. Liferay identifies the definition by it: deploying the same name again updates that definition (a new version), whatever ERC it had.
- `<description>`: optional; Liferay shows it as the definition's description. Leave `<version>` out: Liferay counts versions itself.
- Nodes follow, in any order. Each node's name is unique, at most 200 characters.

### Element order

Liferay requires the children of each element in this order and answers any other order, and any element not listed, with "Unable to parse definition". `?` marks an optional element, `+` one or more, `*` any number.

| Element | Children in order |
| --- | --- |
| `state` | `name`, `description?`, `metadata`, `actions?`, `initial?`, `labels?`, `transitions?` |
| `task` | `name`, `description?`, `metadata`, `actions?`, `assignments`, `labels`, `task-timers?`, `transitions` |
| `fork`, `join`, `join-xor` | `name`, `description?`, `metadata`, `actions?`, `labels?`, `transitions` |
| `transition` | `labels?` (required in tasks), `name`, `target`, `default?` |
| `action` | `name`, `description?`, `status` or (`script`, `script-language`), `priority?`, `execution-type` |
| `notification` | `name`, `description?`, `template`, `template-language`, `notification-type+`, `recipients*`, `execution-type` |
| `recipients` | `address*`, `roles?`, `user*`, `assignees?` |
| `role` | `role-type`, `name` |
| `task-timer` | `name`, `description?`, `delay`, `recurrence?`, `blocking?`, `timer-actions` |
| `delay`, `recurrence` | `duration`, `scale` |

`actions` holds `action` and `notification` elements in any order; `timer-actions` holds `timer-action`, `timer-notification` and `reassignments` in any order. A `timer-action` is an `action` without `execution-type`; a `timer-notification` is a `notification` without `execution-type`.

### Nodes

| Node | What it does |
| --- | --- |
| `state` | Runs its actions and moves on by its default transition. The one with `<initial>true</initial>` is where every item starts (no transition may lead to it); a state without transitions ends the workflow. <!-- skill-rule liferay-workflows.no-return-to-initial --> |
| `task` | Waits for a person: the assignees see it in My Workflow Tasks and take one of its transitions. |
| `fork` | Starts all its transitions at once (parallel review). Needs two or more transitions and its own `join` or `join-xor`. <!-- skill-rule liferay-workflows.fork-needs-join --> |
| `join` | Waits until every branch of its fork has arrived, then moves on. |
| `join-xor` | Moves on when the first branch arrives; the other branch's open task is closed. |

Not built, and refused by the check: `condition` (needs a Groovy, Java or DRL script, which Liferay refuses while Script Management is off; a condition with `function#` has no evaluator and leaves the item stuck), the AI nodes `ai-decision`, `ai-hub-agent` and `llm` (AI Hub, from v1.1), `http-request`, `service`, `timers` on states, forks and joins, and `task-forms`. <!-- skill-rule liferay-workflows.unbuilt-elements -->

### Metadata

Every node has `<metadata><![CDATA[{"xy": [x, y]}]]></metadata>`: its position in Process Builder's diagram. End states add `"terminal": true` (`{"terminal": true, "xy": [800, 150]}`), so Process Builder draws them as End nodes. Without positions, Process Builder draws all nodes on top of each other. A readable layout: process order from left to right, `x` = 100, 450, 800, 1150 ...; branches above and below, `y` = 150 and 350, the main line at 250.

### Transitions

```xml
<transition>
	<labels>
		<label language-id="en_US">Approve</label>
	</labels>
	<name>approve</name>
	<target>approved</target>
</transition>
```

- `name`: unique within its node. Object entries files and backend actions take transitions by this name.
- `target`: the name of the node it leads to.
- `default`: `true` unless set to `false`. A task may have only one default transition (Liferay refuses more); a state moves on by its default transition.
- `labels`: what the reviewer sees on the button. Required for every transition of a task, in every language of the title.

### Labels

```xml
<labels>
	<label language-id="en_US">Review claim</label>
	<label language-id="de_DE">Schaden prüfen</label>
</labels>
```

A task's labels are its name in My Workflow Tasks and on the item; a transition's labels are its button. Required on every task and every transition of a task, for each language of the title; optional on states, forks and joins (Process Builder shows them). Without labels, Liferay shows the raw node or transition name.

### Actions

```xml
<action>
	<name>approve</name>
	<status>0</status>
	<execution-type>onEntry</execution-type>
</action>
```

- `status`: sets the item's workflow status: `0` approved, `1` pending, `2` draft, `3` expired, `4` denied, `5` inactive, `6` incomplete, `7` scheduled. End states set `0` or `4`; without such an action the item stays pending after the workflow ends.
- A backend action instead of `status`: an empty `<script><![CDATA[]]></script>` followed by `<script-language>function#<erc></script-language>`, where `<erc>` is the `workflowAction` key of a microservice project in `liferay/client-extensions/` (WORKFLOW_RECIPES.md, "Backend actions"). Liferay requires the ERC to start with a lowercase letter and hold only letters, digits and single `-`.
- `priority`: actions of the same node and execution type run in ascending priority.
- `execution-type`: `onEntry` (the item arrives at the node), `onExit` (it leaves), and in tasks `onAssignment` (the task is assigned, also again on every reassignment and on Assign to Me).
- `groovy`, `java` and `drl` script languages are refused: Liferay refuses scripts while Script Management is off, the default since 2024.Q3.

### Notifications

```xml
<notification>
	<name>review-notification</name>
	<template><![CDATA[${userName} sent you a ${entryType} to review.]]></template>
	<template-language>freemarker</template-language>
	<notification-type>user-notification</notification-type>
	<recipients>
		<assignees />
	</recipients>
	<execution-type>onAssignment</execution-type>
</notification>
```

- `template`: the message; not empty. Wrap it in CDATA when it holds `<` or `&`. A notification has one template for every recipient, in one language: write it in the demo's main language (the first language of the title). <!-- skill-rule liferay-workflows.notification-one-text -->
- `template-language`: `freemarker` (for `${...}` variables) or `text`. Liferay refuses `velocity`.
- `notification-type`: one or more of `user-notification` (the bell menu, shown at once; checked live) and `email` (Liferay sends it through the instance's mail server; a demo instance usually has none, so demos rely on user notifications). Liferay refuses `im`; LDA does not build `private-message` and `push-notification`.
- `recipients`: `<assignees />` (the task's assignees; in tasks only), `<user />` (the item's creator), `<user><email-address>...</email-address></user>` (that user; must exist), `<roles><role>...</role></roles>` (every member of the role; must exist), `<address>someone@example.com</address>` (an email address). `receptionType="cc"` or `"bcc"` on `<recipients>` for email; the default is `to`.

**FreeMarker variables.** Set for every notification: `userName` (the user who acted last), `userId`, `entryType` (for object entries, the object's label), `entryClassPK` (the item's id), `entryClassName`, `groupId`, `companyId`; in tasks and their timers also `taskName` (the node's name, not its label) and `workflowTaskAssignees`. Any other variable needs a default or a guard: `${url!""}`, `<#if url??>...</#if>`, `<#if taskComments?has_content>: ${taskComments}</#if>`. An undefined variable stops the workflow at that node, and the item stays pending without a task. `url` is not set for object entries; `taskComments` holds the reviewer's comment when there is one.

### Assignments

Each task has one kind of assignment:

| Assignment | Who gets the task |
| --- | --- |
| `<roles><role><role-type>regular</role-type><name>Claims Reviewer</name></role></roles>` | Every member of the role (several `role` elements: members of any of them). Members see the task under Assigned to My Roles and take it with Assign to Me. |
| `<user />` | The item's creator. Needed when a backend action takes the task's transition (WORKFLOW_RECIPES.md, "Backend actions"), and for the resubmit step. |
| `<user><email-address>anna.berger@acme.com</email-address></user>` | That user (several `user` elements: any of them). |
| `<resource-actions><resource-action>UPDATE</resource-action></resource-actions>` | Every user who has that permission on the item (action keys in capitals: `UPDATE`, `VIEW`, `DELETE`, ...). |

Role types: `regular` works for every item. `site` reaches the role's members in the item's site, so it fits entries of site-scoped objects; `depot` reaches the role's members in the item's Space, for CMS items. Name a role by its internal name (`Asset Library Content Reviewer`, shown as "Space Content Reviewer"); the script names the internal name when you give the label. `organization` and `account` roles are refused: Liferay accepts them, but the task of an object entry then gets no assignee.

Liferay creates a role it does not find, empty, and the task then reaches nobody; the script refuses a role that doesn't exist or has another type, and a user that doesn't exist. Not built: `role-id`, `user-id`, `screen-name` (they differ between instances) and `scripted-assignment` (Groovy).

### Task timers

```xml
<task-timers>
	<task-timer>
		<name>reminder</name>
		<delay>
			<duration>2</duration>
			<scale>day</scale>
		</delay>
		<recurrence>
			<duration>1</duration>
			<scale>day</scale>
		</recurrence>
		<blocking>false</blocking>
		<timer-actions>
			... timer-notification, timer-action, reassignments ...
		</timer-actions>
	</task-timer>
</task-timers>
```

- `delay`: when the timer fires after the task is created; `duration` is a number above 0, `scale` one of `second`, `minute`, `hour`, `day`, `week`, `month`, `year`. The first timer's delay is the task's due date.
- `recurrence` with `<blocking>false</blocking>`: the timer fires again at that interval while the task is open. `<blocking>true</blocking>` fires once.
- `timer-actions`: `timer-notification` (a notification without `execution-type`; `assignees` are the task's current assignees), `timer-action` (an action without `execution-type`), `reassignments` (an assignment as above: the task moves to them).

Fired on time on 2026.Q4.3 (minute scales for the test): a reminder every minute while the task was open, and a reassignment after three minutes.

## What the script does

1. **Checks offline** (`--check` stops here): both files, the element order, the nodes and transitions, labels, positions, actions, notifications, assignments and timers as above.
2. **Looks up** every role (name and type), user, backend action (a `workflowAction` of a microservice project under `liferay/client-extensions/` whose zip is deployed), content structure and Space, and whether a listed structure is linked to another workflow. Nothing is deployed while one of them is missing.
3. **Deploys**: `PUT` by ERC with `active: true` (without it Liferay saves the definition unpublished). It compares the stored definition with the file first and sends nothing when they match, because every deploy creates a new version. A new version moves every link to it; items already in the workflow finish on their version.
4. **Links** each structure in its Space (`groupExternalReferenceCode` = the Space ERC). A structure already linked to another workflow in that Space is switched to this one: Liferay's API has no delete for links and keeps the old version number when a link switches workflows, so the script detaches the old link (an empty workflow name on a class name that is no model) and creates a new one, `<ERC>_2` and so on when the first ERC is taken. Before deploying, it refuses a structure that another folder in `liferay/workflows/` links in the same Space: every run of either folder would switch it.
5. **Reads back** the definition (name, published, title, content) and each link (workflow and version), and lists the objects that link the workflow themselves. `--verify` does only steps 2 and 5.

Error messages and what to do:
- `role '...' does not exist`, `user '...' does not exist`: the role or user comes from a roles or users file; ask for it to be deployed first, or fix the name.
- `function#...: no microservice project ... defines`, `... is not deployed`: the backend action is built and deployed by the liferay-microservices skill first.
- `content structure ... does not exist`, `Space ... does not exist`: the content or site file is deployed first.
- `the stored definition ... differs from workflow.xml` after a deploy: report it; it means Liferay changed the definition while saving it.
