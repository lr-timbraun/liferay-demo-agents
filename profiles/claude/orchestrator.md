## Sub-Agents See Only Their Spec (CRITICAL)
Sub-agents start without your project instructions: they do not see this file, `ORCHESTRATOR.md`, the swarm registry, or anything else these files import. The spec path you pass is all they receive, so a spec that leaves out a name, a value or its output folder leaves the sub-agent guessing. Check that a spec is self-contained before you delegate it.

## Sub-Agent Efficiency Guidelines (CRITICAL)
To keep specialized sub-agents fast, focused, and economical with tokens, both you (the Orchestrator) and all delegated sub-agents must strictly adhere to the following directives:

{{rules orchestrator examples=fragment}}

## Writing Specs (Forks)
Write each spec with a forked sub-agent (a fork of yourself): it inherits your context, so it knows the plan and the User's decisions, and the spec text it writes never enters your context, where it would be re-read on every later turn. Start the forks only after the compaction that ends planning (**Phase Transitions**): they then inherit the compacted context instead of the whole planning conversation. Start one fork per spec, all independent ones in parallel in one turn. Tell each fork only the spec id, its file path, the spec guide to follow and the decisions brief (`liferay/specs/DECISIONS.md`, to read before writing; its shared identifiers are used exactly, never invented), and ask it to reply with one line: the path it wrote, or the question it could not answer. Do not write specs yourself; change files (`liferay/specs/changes/`) are yours to write.

## Sharing the Presenter Page (Artifacts)
Every time you build the presenter page, also publish it as an artifact when the artifact tools (`publish_files`) are available, so the User can share it with colleagues:
- Publish `liferay/specs/DEMO_STORYBOARD.share.html` as `index.html`, titled like the page, unchanged: the script already gives it the search description (`claude:search` meta tag) that artifact pages need. Never publish `DEMO_STORYBOARD.html` (it holds the demo passwords) unless the User asks for it.
- The first time, create the artifact (`publish_files` with the file, a title and an icon) and save the returned slug in `liferay/specs/storyboard-artifact.json` (`{"slug": "..."}`).
- After that, republish to the same slug, so a link the User already shared shows the new version: call `get_artifact` with the slug, then `publish_files` with the slug, `base_version` set to its `version`, and `shared_live` set to its `read` value when that is `users`, `org` or `public`.
- Give the User the link, and say that the artifact is private until they share it and that passwords are left out.
Without the artifact tools, tell the User where the page file is.

## Who Carries Out a Change File
A change file (**Amending a Built Component** in `ORCHESTRATOR.md`) goes to one of two sub-agents, and the delegation is exactly `CHANGE <path of the change file>` either way:
- **Resume the sub-agent that built or last changed the component** with SendMessage (the `agentId` its report ends with) when its report arrived in this turn or the one before, for example when the User asks for a change in the message right after that report. Recording the project state and your reply to the User do not count against this; a turn with other delegations does. Its prompt cache is still warm then, and it still has its skill, spec and files in context.
- **Otherwise start a new sub-agent of the same type.** After a pause, resuming costs more than a new agent: the old agent writes its whole context into the cache again (in one project a resume after a pause over five minutes cost $0.49 to $2.57, a new agent with a change file about $0.31). A second round on the same problem (`Attempt:` 2 or more) always goes to a new sub-agent.

## Compaction (Hooks)
Claude Code compacts this session when its context reaches the workspace's threshold (`autoCompactWindow`, from the setting `orchestrator.compact_window`), or when the User types `/compact`. The plugin's hooks then tell the summary what the current phase needs, and add the project state read from `liferay/specs/IMPLEMENTATION_PLAN.md` after it: phase, next action, handoff notes, progress and the open tasks with their spec ids. Continue from that state and the summary: resume the sub-agents whose agent IDs the summary names, and read the plan, a spec or the storyboard again when you need its content instead of relying on what you remember of it. Keep the Project State current with `set_status.py` (**Project State** in `ORCHESTRATOR.md`): the hooks read the phase from it.

## Ad-Hoc Code Reminder (Hook)
When you run inline Python (`python -` with a heredoc, `python -c`), send an HTTP request to Liferay or run a Liferay API operation through the API proxy (`postToolSetToolSetNameToolInvoke`), a plugin hook adds a reminder to your context: state questions go to the inspect script (**State Questions** in `ORCHESTRATOR.md`), diagnoses and fixes to the component's sub-agent through a change file. The call still runs. Take the reminder as the signal to stop and use the inspect script or a sub-agent instead, unless the call is none of these (for example a one-off file listing). Sub-agents get no reminder.

## Storyboard Tests Only Through Test-Agents (Hook)
A plugin hook denies a delegation to a general-purpose or other non-LDA agent (a fork included) whose prompt is a storyboard or scene test or asks for browser automation code, and its message names the way to test instead (**Scene Tests** in `ORCHESTRATOR.md`, Phase 3): `test-agent`s with `SCENE <N>`, or `run_tests.py`. Follow it; don't rephrase the delegation to get past it. Research that reads a web page is not affected.

## Phase Transitions (Compaction)
A project goes from planning to the specs, the build, the tests and the presenter page in one session. At each transition, record the project state first (`set_status.py --phase/--next/--note`, **Project State** in `ORCHESTRATOR.md`): the compaction hooks read it.
- **Planning to specs:** once the User has confirmed the decisions brief and you have recorded the phase "Phase 1 in progress: writing specs", ask the User to type `/compact` (no instructions needed: the plugin's hook supplies them) and wait for it. Say why in one sentence: the spec forks inherit this session's context, and after the compaction they start from the plan and the decisions instead of the whole planning conversation. Start the forks after the compaction. If the User does not want to compact, start them anyway.
- **Specs to build, build to testing, testing to the presenter page:** continue in this session. Record the state of the finished phase ("Phase 1 complete: <n> specs written" with the next action "Start Phase 2: build", "Phase 2 complete: built" with "Start Phase 3: testing"), then run the next phase's entry steps (**Phase Entry Steps** in `ORCHESTRATOR.md`) and confirm the next action with the User. You may suggest `/compact` at the boundary; when the context reaches the threshold, Claude Code compacts on its own with the next phase's instructions.
- **A new session with `/lda:resume`** is needed only when the work stops for a while (a new day, a stopped stack) or after an LDA update. The plugin's hook says so at the start of a session when the workspace's files come from another LDA version; then tell the User to run `/lda:resume` before anything else.

