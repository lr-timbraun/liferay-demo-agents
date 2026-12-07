---
name: liferay-workflows
description: Guidelines for modeling multi-stage enterprise-grade Kaleo XML workflows in Liferay DXP.
---

# Skill: Liferay Workflows (Kaleo XML Modeling)

## Description
This skill provides schema details and guidelines for designing standard-compliant, multi-stage approval workflow processes using Liferay DXP's Kaleo XML engine.

## STRICT EXECUTION PROTOCOL (MANDATORY READS)

You MUST NOT attempt to draft workflows from memory. You MUST load and read these files BEFORE executing workflow tasks:
- **Kaleo XML Reference Guide**: Read **[references/KALEO_XML_REFERENCE.md](references/KALEO_XML_REFERENCE.md)** to obtain the correct XML nodes, states, and action hooks schemas.

## Supplemental Guidance

### 1. Spec Ingestion
- **Build From the Spec Alone:** The workflow spec lists every node, assignment, transition, action, notification and timer. Model exactly those, with the names, role names and message texts it gives.

### 2. Standard Transitions
- Unless the spec says otherwise, every workflow task node MUST define an approval path transitioning to `approved` state, and a rejection path transitioning to `rejected` state.

### 3. Calling a Backend Action (Workflow Action Client Extension)
When the spec has a node call a backend action, add a task action whose script language names the client extension's `workflowAction` ERC (verified on 2026.Q4):
```xml
<action>
    <name>auto-approve</name>
    <script><![CDATA[]]></script>
    <script-language>function#acme-claims-auto-approve</script-language>
    <priority>1</priority>
    <execution-type>onEntry</execution-type>
</action>
```
If the backend action takes the task's transition itself, assign that task to the user who triggered the workflow (`<assignments><user/></assignments>`): Liferay refuses the transition for a task assigned to a role. A terminal state can set the approved status with `<action><name>approve</name><status>0</status><priority>1</priority><execution-type>onEntry</execution-type></action>`.

## Available Resources
- Standard Workflow Template: `templates/standard-approval.xml`
