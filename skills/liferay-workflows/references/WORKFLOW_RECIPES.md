# Workflow Recipes

Excerpts for what workflow specs often ask, each deployed with `deploy_workflow.py` and run through with entries on Liferay 2026.Q4.3. Start from the template (`--new`), keep its header, and copy the nodes you need. Positions (`<metadata>`) are shown on the first recipe only; every node needs one (SKILL.md, "Positions").

## Review with resubmit
The reviewer approves the item or sends it back to its creator, who revises and resubmits it. The item stays pending while it is with its creator.

```xml
<task>
	<name>review</name>
	<metadata><![CDATA[{"xy": [450, 250]}]]></metadata>
	<assignments>
		<roles>
			<role>
				<role-type>regular</role-type>
				<name>Claims Reviewer</name>
			</role>
		</roles>
	</assignments>
	<labels>
		<label language-id="en_US">Review request</label>
	</labels>
	<transitions>
		<transition>
			<labels>
				<label language-id="en_US">Approve</label>
			</labels>
			<name>approve</name>
			<target>approved</target>
		</transition>
		<transition>
			<labels>
				<label language-id="en_US">Send back</label>
			</labels>
			<name>reject</name>
			<target>update</target>
			<default>false</default>
		</transition>
	</transitions>
</task>
<task>
	<name>update</name>
	<metadata><![CDATA[{"xy": [450, 450]}]]></metadata>
	<actions>
		<action>
			<name>deny</name>
			<status>4</status>
			<priority>1</priority>
			<execution-type>onAssignment</execution-type>
		</action>
		<action>
			<name>pending</name>
			<status>1</status>
			<priority>2</priority>
			<execution-type>onAssignment</execution-type>
		</action>
	</actions>
	<assignments>
		<user />
	</assignments>
	<labels>
		<label language-id="en_US">Revise request</label>
	</labels>
	<transitions>
		<transition>
			<labels>
				<label language-id="en_US">Resubmit</label>
			</labels>
			<name>resubmit</name>
			<target>review</target>
		</transition>
	</transitions>
</task>
```

- `<user />` assigns the task to the item's creator. The two status actions (denied, then pending) are what Liferay's own Single Approver does: the item shows as pending again while it is revised.
- With more than one language in `workflow.json`, every `<labels>` has one `<label>` per language.

## Notifications
A notification is an action of a state or task. These went out as written:

```xml
<actions>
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
</actions>
```

```xml
<notification>
	<name>update-notification</name>
	<template><![CDATA[Your ${entryType} was sent back<#if taskComments?has_content>: ${taskComments}</#if>. Please revise and resubmit it.]]></template>
	<template-language>freemarker</template-language>
	<notification-type>user-notification</notification-type>
	<recipients>
		<user />
	</recipients>
	<execution-type>onAssignment</execution-type>
</notification>
```

- **Recipients:** `<assignees />` (whoever has the task), `<user />` (the creator), `<user><email-address>...</email-address></user>` (a named user, who must exist), `<roles>` with roles as in assignments (every member; the role must exist).
- **When:** `onAssignment` in tasks (fires again on every reassignment, also when a reviewer assigns the task to themself), `onEntry` when the item reaches the node, `onExit` when it leaves.
- **Type:** `user-notification` shows in the bell menu, which is what demos show. `email` needs a mail server.
- **Variables:** use only the ones WORKFLOW_FILE_REFERENCE.md lists as always set; guard any other (`taskComments` above). An undefined variable stops the workflow and leaves the item pending without a task.
- A state's notification to the creator on approval:
  ```xml
  <state>
  	<name>approved</name>
  	<metadata><![CDATA[{"terminal": true, "xy": [800, 250]}]]></metadata>
  	<actions>
  		<action>
  			<name>approve</name>
  			<status>0</status>
  			<execution-type>onEntry</execution-type>
  		</action>
  		<notification>
  			<name>approved-notification</name>
  			<template><![CDATA[Your ${entryType} was approved.]]></template>
  			<template-language>freemarker</template-language>
  			<notification-type>user-notification</notification-type>
  			<recipients>
  				<user />
  			</recipients>
  			<execution-type>onEntry</execution-type>
  		</notification>
  	</actions>
  </state>
  ```

## Timers and escalation
Task timers go after `<labels>` and before `<transitions>` of a task. A reminder every day while the task waits, and reassignment to another role after three days:

```xml
<task-timers>
	<task-timer>
		<name>reminder</name>
		<delay>
			<duration>1</duration>
			<scale>day</scale>
		</delay>
		<recurrence>
			<duration>1</duration>
			<scale>day</scale>
		</recurrence>
		<blocking>false</blocking>
		<timer-actions>
			<timer-notification>
				<name>reminder-notification</name>
				<template><![CDATA[Reminder: a ${entryType} is waiting for your review (${taskName}).]]></template>
				<template-language>freemarker</template-language>
				<notification-type>user-notification</notification-type>
				<recipients>
					<assignees />
				</recipients>
			</timer-notification>
		</timer-actions>
	</task-timer>
	<task-timer>
		<name>escalation</name>
		<delay>
			<duration>3</duration>
			<scale>day</scale>
		</delay>
		<blocking>true</blocking>
		<timer-actions>
			<reassignments>
				<roles>
					<role>
						<role-type>regular</role-type>
						<name>Claims Manager</name>
					</role>
				</roles>
			</reassignments>
		</timer-actions>
	</task-timer>
</task-timers>
```

- The first timer's delay becomes the task's due date in My Workflow Tasks.
- `<blocking>false</blocking>` with a `<recurrence>` repeats; a blocking timer fires once.
- Scales: `second`, `minute`, `hour`, `day`, `week`, `month`, `year`. For a live demo of an escalation, use minutes (tested with 1 and 3 minutes) and say so in the spec.

## Parallel review
A `fork` starts every transition at the same time; a `join` waits for all branches, a `join-xor` for the first one (it closes the other branches' tasks).

```xml
<fork>
	<name>split</name>
	<transitions>
		<transition>
			<name>to-legal</name>
			<target>legal-review</target>
		</transition>
		<transition>
			<name>to-finance</name>
			<target>finance-review</target>
			<default>false</default>
		</transition>
	</transitions>
</fork>
<task>
	<name>legal-review</name>
	<assignments>
		<roles>
			<role>
				<role-type>regular</role-type>
				<name>Legal Reviewer</name>
			</role>
		</roles>
	</assignments>
	<labels>
		<label language-id="en_US">Legal review</label>
	</labels>
	<transitions>
		<transition>
			<labels>
				<label language-id="en_US">Legal approval</label>
			</labels>
			<name>legal-approve</name>
			<target>merge</target>
		</transition>
	</transitions>
</task>
<!-- finance-review: the same, with its own role, labels and transition finance-approve to merge -->
<join>
	<name>merge</name>
	<transitions>
		<transition>
			<name>both-approved</name>
			<target>approved</target>
		</transition>
	</transitions>
</join>
```

- Every fork has a join (or join-xor) that all its branches reach; the script checks this.
- Give the branch transitions different names (`legal-approve`, `finance-approve`): an entries file takes them by name, and the entries script picks the open task that offers each one.
- Place the branches above and below the line (`y` 150 and 350) and the join after them.
- A rejection in one branch: lead it to a final rejected state, or use `join-xor` when the first decision counts.

## Backend actions
A microservice decides what a script would: it checks the item and takes a transition. Its project in `liferay/client-extensions/` defines a `workflowAction` (liferay-microservices skill) and must be deployed before the workflow.

```xml
<task>
	<name>automatic-check</name>
	<actions>
		<action>
			<name>check-claim</name>
			<script><![CDATA[]]></script>
			<script-language>function#acme-claims-auto-approve</script-language>
			<execution-type>onEntry</execution-type>
		</action>
	</actions>
	<assignments>
		<user />
	</assignments>
	<labels>
		<label language-id="en_US">Automatic check</label>
	</labels>
	<transitions>
		<transition>
			<labels>
				<label language-id="en_US">Approve</label>
			</labels>
			<name>approve</name>
			<target>approved</target>
		</transition>
		<transition>
			<labels>
				<label language-id="en_US">Reject</label>
			</labels>
			<name>reject</name>
			<target>rejected</target>
			<default>false</default>
		</transition>
	</transitions>
</task>
```

- Assign the task to `<user />`: the service then takes the transition as the creator. With a role assignment it gets no user's token, and taking the transition fails. <!-- skill-rule liferay-workflows.backend-action-creator-task -->
- The service receives the task's transition names; the transitions it takes must exist on this task.
- A transition to a human review task instead of an end state gives "the service flags, a person decides".
- Entries of an object with this workflow move on their own: an entries file states the status the service leaves them in (`"status": "approved"`) and no `transitions`.

## CMS content in Spaces
Items of a CMS content structure go through review in a Space. The link goes into `workflow.json`; the script makes and checks it:

```json
{
  "title": {"en_US": "Blog Review"},
  "links": [
    {"structure": "L_CMS_BLOG", "space": "ACME_MARKETING"}
  ]
}
```

```xml
<assignments>
	<roles>
		<role>
			<role-type>depot</role-type>
			<name>Asset Library Content Reviewer</name>
		</role>
	</roles>
</assignments>
```

- `structure` is the content structure's ERC (built in, like `L_CMS_BLOG` and `L_CMS_BASIC_WEB_CONTENT`, or one from a content file); `space` is the Space's ERC from the site file. Both must exist.
- Reviewers have a Space role (`depot`), named by its internal name: `Asset Library Content Reviewer` for "Space Content Reviewer", or a Space role from a role file. Users need the role in that Space (users file).
- Deploy the workflow after the structure's content: items saved later go through review and stay pending until someone approves them. Demo items that should wait for review are saved after the workflow. <!-- skill-rule liferay-workflows.cms-seed-states -->
- A structure has one workflow per Space. The script switches a structure that another workflow links (for example after the spec changed) and refuses one that another workflow folder of the workspace also lists. <!-- skill-rule liferay-workflows.one-workflow-per-structure -->

## Entries in the workflow
Object entries files (liferay-objects skill) seed entries at different steps by taking transitions by name:

```json
{"erc": "ACME_REQ_001", "values": {"subject": "New laptop"}, "transitions": ["approve"], "status": "approved"},
{"erc": "ACME_REQ_002", "values": {"subject": "Second monitor"}, "transitions": ["reject"], "status": "pending"},
{"erc": "ACME_REQ_003", "values": {"subject": "Desk lamp"}}
```

- Without `transitions`, the entry waits at the first task, assigned to its reviewers.
- The status an entry ends with follows from the workflow: `reject` to a final rejected state gives `denied`; `reject` back to the creator ("Review with resubmit") keeps it `pending`.
- Parallel review: list each branch's transition (`["legal-approve", "finance-approve"]`); the entries script takes each from the task that offers it.
- Backend actions: no `transitions`; the status the service sets.
- Write the transition names into the workflow spec's Seed States so the object spec can use them.
