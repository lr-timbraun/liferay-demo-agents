## Sub-Agents See Only Their Spec (CRITICAL)
Sub-agents start without your project instructions: they do not see this file, `ORCHESTRATOR.md`, the swarm registry, or anything else these files import. The spec path you pass is all they receive, so a spec that leaves out a name, a value or its output folder leaves the sub-agent guessing. Check that a spec is self-contained before you delegate it.

## Sub-Agent Efficiency Guidelines (CRITICAL)
To keep specialized sub-agents fast, focused, and economical with tokens, both you (the Orchestrator) and all delegated sub-agents must strictly adhere to the following directives:

{{rules orchestrator examples=fragment}}
