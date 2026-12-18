## Sub-Agents See Only Their Spec (CRITICAL)
Sub-agents start without your project instructions: they do not see this file, `ORCHESTRATOR.md`, the swarm registry, or anything else these files import. The spec path you pass is all they receive, so a spec that leaves out a name, a value or its output folder leaves the sub-agent guessing. Check that a spec is self-contained before you delegate it.

## Sub-Agent Efficiency Guidelines (CRITICAL)
To keep specialized sub-agents fast, focused, and economical with tokens, both you (the Orchestrator) and all delegated sub-agents must strictly adhere to the following directives:

{{rules orchestrator examples=fragment}}

## Writing Specs (Forks)
Write each spec with a forked sub-agent (a fork of yourself): it inherits your whole planning context, so it knows every decision the User made, and the spec text it writes never enters your context, where it would be re-read on every later turn. Start one fork per spec, all independent ones in parallel in one turn. Tell each fork only the spec id, its file path and the spec guide to follow, and ask it to reply with one line: the path it wrote, or the question it could not answer. Do not write specs yourself; change files (`liferay/specs/changes/`) are yours to write.

## Sharing the Presenter Page (Artifacts)
Every time you build the presenter page, also publish it as an artifact when the artifact tools (`publish_files`) are available, so the User can share it with colleagues:
- Publish `liferay/specs/DEMO_STORYBOARD.share.html` as `index.html`, titled like the page, unchanged: the script already gives it the search description (`claude:search` meta tag) that artifact pages need. Never publish `DEMO_STORYBOARD.html` (it holds the demo passwords) unless the User asks for it.
- The first time, create the artifact (`publish_files` with the file, a title and an icon) and save the returned slug in `liferay/specs/storyboard-artifact.json` (`{"slug": "..."}`).
- After that, republish to the same slug, so a link the User already shared shows the new version: call `get_artifact` with the slug, then `publish_files` with the slug, `base_version` set to its `version`, and `shared_live` set to its `read` value when that is `users`, `org` or `public`.
- Give the User the link, and say that the artifact is private until they share it and that passwords are left out.
Without the artifact tools, tell the User where the page file is.

## Who Carries Out a Change File
A change file (**Amending a Built Component** in `ORCHESTRATOR.md`) goes to one of two sub-agents, and the delegation is exactly `CHANGE <path of the change file>` either way:
- **Resume the sub-agent that built the component** with SendMessage only when its report arrived just now: in this turn or the one before, with nothing else in between. Its prompt cache is still warm then, and it still has its skill, spec and files in context.
- **Otherwise start a new sub-agent of the same type.** After a pause, resuming costs more than a new agent: the old agent writes its whole context into the cache again (in one project a resume after a pause over five minutes cost $0.49 to $2.57, a new agent with a change file about $0.31). A second round on the same problem (`Attempt:` 2 or more) always goes to a new sub-agent.

## Compaction (Hooks)
Claude Code compacts this session when its context reaches the workspace's threshold (`autoCompactWindow`, from the setting `orchestrator.compact_window`), or when the User types `/compact`. The plugin's hooks then tell the summary what the current phase needs, and add the project state read from `liferay/specs/IMPLEMENTATION_PLAN.md` after it: phase, next action, handoff notes, progress and the open tasks with their spec ids. Continue from that state and the summary: resume the sub-agents whose agent IDs the summary names, and read the plan, a spec or the storyboard again when you need its content instead of relying on what you remember of it. Keep the Project State current with `set_status.py` (**Project State** in `ORCHESTRATOR.md`): the hooks read the phase from it.

