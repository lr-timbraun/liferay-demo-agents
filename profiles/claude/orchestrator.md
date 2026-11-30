## Self-Contained Delegation Briefs (CRITICAL)
Sub-agents start without your project instructions: they do not see this file, `ORCHESTRATOR.md`, the swarm registry, or anything else these files import. Everything a sub-agent needs must therefore be in its delegation brief:

1. **The task:** the spec file path, and the IMPLEMENTATION_PLAN task it implements.
2. **The relevant plan excerpts:** quote the storyboard step and the spec sections that apply, rather than telling the sub-agent to read `DEMO_PLAN.md` or the whole plan.
3. **Shared names and rules:** quote the ERCs, field keys, URL rules and other naming conventions the component must use, or cite the file that holds them (for example `liferay/specs/CONVENTIONS.md`, if you keep one) together with the sections to read.
4. **Boundaries:** the exact directories the sub-agent may write to, and what it must not touch.

## Sub-Agent Efficiency Guidelines (CRITICAL)
To keep specialized sub-agents fast, focused, and economical with tokens, both you (the Orchestrator) and all delegated sub-agents must strictly adhere to the following directives:

{{rules orchestrator examples=fragment}}
