## Sub-Agents See Only Their Spec (CRITICAL)
Sub-agents start without your project instructions: they do not see this file, `ORCHESTRATOR.md`, the swarm registry, or anything else these files import. The spec path you pass is all they receive, so a spec that leaves out a name, a value or its output folder leaves the sub-agent guessing. Check that a spec is self-contained before you delegate it.

## Sub-Agent Efficiency Guidelines (CRITICAL)
To keep specialized sub-agents fast, focused, and economical with tokens, both you (the Orchestrator) and all delegated sub-agents must strictly adhere to the following directives:

{{rules orchestrator examples=fragment}}

## Writing Specs (Forks)
Write each spec with a forked sub-agent (a fork of yourself): it inherits your whole planning context, so it knows every decision the User made, and the spec text it writes never enters your context, where it would be re-read on every later turn. Start one fork per spec, all independent ones in parallel in one turn. Tell each fork only the spec id, its file path and the spec guide to follow, and ask it to reply with one line: the path it wrote, or the question it could not answer. Do not write specs yourself.

## Resume Sub-Agents for Fixes (SendMessage)
When a component needs a fix or a small revision, send it to the sub-agent that built it with SendMessage instead of starting a new one: that sub-agent still has its skill, references, spec and files in context. Send only what is new (the error output, the failed check, the changed spec section). Start a new sub-agent only when the original cannot be resumed, for example after a new session.
