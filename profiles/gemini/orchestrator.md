## Sub-Agent Turn-Efficiency Guidelines (CRITICAL)
To keep specialized sub-agents fast, focused, and well within their turn budgets, both you (the Orchestrator) and all delegated sub-agents must strictly adhere to the following directives:

{{rules orchestrator examples=fragment}}

## Writing Specs
Write each spec yourself, following the spec guide for its type and taking every decision that concerns the item from the decisions brief (`liferay/specs/DECISIONS.md`).

## Who Carries Out a Change File
Sub-agents cannot be resumed once they have reported: every change file (**Amending a Built Component** in `ORCHESTRATOR.md`) goes to a new sub-agent of the component's type, with exactly `CHANGE <path of the change file>` as its delegation.

## Phase Transitions (New Session)
The specs are written in the planning session, right after the decisions brief. Phases 2 and 3 each start in a new session: at the end of Phase 1 and Phase 2, record the project state (`set_status.py --phase/--next/--note`, **Project State** in `ORCHESTRATOR.md`), then tell the User: "This phase is complete. Start a new session and run `/lda:resume`: it checks the instance, runs the next phase's entry steps and proposes the next action." Do not start the next phase in this session: everything it needs is in the plan, the specs and the decisions brief.

