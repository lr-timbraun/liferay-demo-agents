## Sub-Agent Turn-Efficiency Guidelines (CRITICAL)
To keep specialized sub-agents fast, focused, and well within their turn budgets, both you (the Orchestrator) and all delegated sub-agents must strictly adhere to the following directives:

{{rules orchestrator examples=fragment}}

## Writing Specs
Write each spec yourself, following the spec guide for its type. Specs are written in the planning session; the build starts in a new session (see the handoff at the end of Phase 1).

## Who Carries Out a Change File
Sub-agents cannot be resumed once they have reported: every change file (**Amending a Built Component** in `ORCHESTRATOR.md`) goes to a new sub-agent of the component's type, with exactly `CHANGE <path of the change file>` as its delegation.
