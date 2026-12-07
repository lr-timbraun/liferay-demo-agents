# Specification Guide: Workflows (`liferay/specs/workflows/`)

A Workflow specification describes one Kaleo workflow definition: the review or approval process an item goes through, who acts at each step, and what happens on each transition. The workflow-agent writes the Kaleo XML from this file alone, so every node, role and message is written out here.

Name the file after the workflow: `liferay/specs/workflows/<workflow-name>-spec.md`.

---

## Mandatory Markdown Structure

### Build Target
*   **Output:** `liferay/workflows/<workflow-name>/` (the Kaleo XML definition).
*   **Depends on:** the roles the tasks are assigned to, and the object or content structure the workflow is attached to, by identifier.

### 1. Identity
*   **Workflow Name:** the definition's name (lowercase, `-`), e.g. `claim-approval`. It is also the folder name.
*   **Title and Description:** as administrators see them, per language the demo uses.
*   **Applies To:** what the workflow is attached to: an object (by ERC), a content structure in a Space (by ERC), or another asset type, and in which site or Space.

### 2. Nodes
One row per node in process order: node name, type (`state`, `task`, `condition`, `fork`, `join`, `timer`), label per language, and its role in the process. The process has exactly one initial state and at least one terminal state (e.g. `approved`, `rejected`).

### 3. Task Assignments
One row per task node: who acts on it, as a role name with its role type (regular, site, organization or account role), a specific user (email address), or the item's creator. Name every role exactly as it exists in the portal.

### 4. Transitions
One row per transition: from node, transition name, label as the user sees it on the button, and target node. Mark each node's default transition.

### 5. Actions and Notifications
*   **Actions:** per node, what happens on entry or exit: status updates (e.g. set the item to `approved`), field updates on an object entry, or a call to a workflow action client extension (by its ERC; the workflow references it as `function#<ERC>`). State the exact values written. When that backend action takes the task's transition itself, the task must be assigned to the user who triggered the workflow (`<user/>`): Liferay refuses the transition for a task assigned to a role.
*   **Notifications:** per node, who is notified (role, user, creator), through which channel (email, in-app notification), and the full message text per language, including the placeholders it uses (e.g. the item's title).

### 6. Timers and Escalation
Deadlines on task nodes (e.g. "after 2 business days"), and what happens when they expire: a reminder, a reassignment, or an automatic transition. Write `None` if the workflow has no timers.

### Demo Requirements
Concrete outcomes the demo relies on, e.g. "a claim submitted by `anna.berger@acme.com` appears in the task list of every Claims Reviewer", "approving sends the creator an in-app notification with the claim title".
