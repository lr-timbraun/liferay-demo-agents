# Specification Guide: Workflows (`liferay/specs/workflows/`)

A Workflow specification describes one Kaleo workflow definition: the review or approval process an object entry or a CMS item goes through, who acts at each step, and what each step notifies and sets. The workflow-agent builds and deploys the workflow from this file alone, so every node, role, label and message is written out here.

Name the file after the workflow: `liferay/specs/workflows/<workflow-name>-spec.md`.

What a workflow can do in LDA: review tasks assigned to a role, a named user or the item's creator; approve, reject and send-back transitions; notifications in the bell menu or by email; reminders and reassignment on task timers; parallel review (all reviewers, or the first one); and backend actions (a microservice checks the item and takes a transition). There are no scripts (Groovy, Java, DRL) and no condition nodes: a decision the process makes on its own is a backend action. Not built either: AI nodes (AI Hub, from v1.1), HTTP request and service nodes, timers on states, forks and joins, and task forms. Timers go on tasks; calls to other systems are backend actions.

---

## Mandatory Markdown Structure

### Build Target
*   **Output:** `liferay/workflows/<workflow-name>/` (`workflow.xml` and `workflow.json`).
*   **Depends on:** the roles and users the tasks are assigned to or notify, the backend actions it calls (backend action specs, by ERC), and for CMS content the content structure and the Space it is linked to. The workflow-agent stops and names anything missing.

### 1. Identity
*   **Workflow Name:** the definition's name (lowercase, `-`), e.g. `claim-approval`. It is also the folder name, and object specs name the workflow by it.
*   **Title and Description:** the title per language the demo uses (administrators see it in Process Builder); one description sentence.
*   **Applies To:** what goes through it:
    *   **Objects** (by ERC): the object spec names the workflow under **Workflow**, and the object-agent links it.
    *   **CMS content structures in Spaces** (structure ERC, Space ERC): the workflow-agent links them. A structure has one workflow per Space.

### 2. Nodes
One row per node in process order: node name (lowercase, `-`), type (`state`, `task`, `fork`, `join`, `join-xor`), label per language (tasks only: reviewers see it as the task name) and its role in the process. The process has exactly one initial state and at least one end state (e.g. `approved`, `rejected`). No transition may lead back to the initial state: a send-back goes to a task assigned to the item's creator. Every fork has a join (all branches must finish) or join-xor (the first one decides).

### 3. Task Assignments
One row per task node: who acts on it, as one of:
*   a role, by its name, with its role type: `regular` (anywhere), `site` (entries of site-scoped objects), `depot` (CMS items in a Space; for "Space Content Reviewer" write its internal name `Asset Library Content Reviewer`). Organization and account roles cannot be assigned: Liferay gives the task to nobody.
*   a specific user, by email address;
*   the item's creator (needed for "send back to the submitter" and for tasks a backend action completes).

Name every role exactly as its role spec or the portal names it; the role must exist before the workflow.

### 4. Transitions
One row per transition: from node, transition name (lowercase, `-`), button label per language (transitions of tasks), and target node. Mark one default per node. Object specs take transitions by these names when they seed entries.

### 5. Actions and Notifications
*   **Statuses:** each end state sets the item's status: `approved` or `denied`. A task that sends the item back to its creator keeps it `pending`.
*   **Backend actions:** the node (a task, assigned to the item's creator) and the backend action's ERC; which transitions the service takes and when.
*   **Notifications:** per node, when (the task is assigned, the item reaches or leaves a state), who is notified (the task's assignees, the creator, a role, a user by email), the channel (in-app notification, the default for demos, or email, which needs a mail server) and the full text in the demo's main language (a notification has one text for every recipient, whatever their language). Texts may use the item's type, the name of the user who acted last (not always the creator), the task's node name (not its label; tasks and their timers only) and the reviewer's comment when there is one; nothing else about the item.

### 6. Timers and Escalation
Only tasks have timers. Per task: after how long (minutes for something the presenter shows live, otherwise hours or days), whether it repeats, and what happens: a reminder notification (to whom, text) or reassignment to a role or user. Write `None` if the workflow has no timers.

### 7. Seed States
The steps demo entries must be at, as transitions taken in order and the status they end in: e.g. "approved: `approve`", "sent back: `reject` (pending, with the creator)", "waiting: none". Object specs copy these into their entries' Workflow column. Only object entries can take transitions when they are seeded. A CMS item is either approved (saved before the workflow is linked) or waiting at the first task (saved after it); for CMS content, name which items are in which of these two steps.

### Demo Requirements
Concrete outcomes the demo relies on, e.g. "a claim submitted by `anna.berger@acme.com` appears in the task list of every Claims Reviewer", "approving sends the creator an in-app notification".
