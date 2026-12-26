# Agent Rules

Rule texts shared by the generated sub-agent files and orchestrator addenda. `scripts/build-agents.py` turns them into the files for each CLI; see `lib/lda/agent_build.py`.

Directives (one per line, as HTML comments):

- `rule <id>`: a rule with one text for every CLI. `rule <id> cli=<claude|gemini>`: that CLI's variant; a rule has either one shared text or a variant for every CLI. The text is the single next non-empty line.
- `set <name>: <rule ids>`: the numbered list a `{{rules <name>}}` placeholder expands to.
- `example <flavor> <name>: <text>`: the snippet `{{<name>}}` stands for in a rule text when the placeholder says `examples=<flavor>`; without a flavor, or with `examples=none`, it is left out.

Keep shared texts CLI-neutral. Variants hold what only pays off in one CLI: Gemini CLI caps a sub-agent's turns, Claude Code does not, so Gemini variants trade tokens for fewer turns and Claude variants the reverse.

## Sets

<!-- set agent: grounded-guess grounded-read grounded-follow parallel-tools whole-file first-turn change no-traversal trust-scripts deploy-checks stack-down spec-conflict feedback image-review report -->
<!-- set orchestrator: parallel-tools whole-file first-turn no-traversal trust-scripts feedback image-review -->

## Examples

<!-- example fragment multi_file_example: (such as page fragments requiring `fragment.json`, `configuration.json`, `index.html`, `index.css`, and `index.js`) -->
<!-- example fragment glob_example: (e.g., `liferay/fragments/my-collection/**/fragment.json`) -->

## Rules

<!-- rule grounded-guess -->
Never guess Liferay syntax or operational commands. Your pre-trained Liferay knowledge is outdated and prone to hallucination.

<!-- rule grounded-read -->
Whenever a task involves Liferay components, you MUST read the specific `.md` reference files of the active skill completely BEFORE entering the Strategy or Execution phase.

<!-- rule grounded-follow -->
You must strictly follow the procedural and structural rules defined in those reference documents rather than relying on your general programming defaults.

<!-- rule parallel-tools -->
**Parallelize Tool Execution:** Always group independent actions—such as searching, reading multiple files, or running independent commands—into a single turn by calling the tools in parallel rather than sequentially.

<!-- rule whole-file cli=gemini -->
**Whole-File Writing & Parallel File Creation:** For complex edits or creating new files, write the entire file at once with your file-writing tool rather than making small, line-by-line updates across multiple turns. When implementing components that require multiple files{{multi_file_example}}, you MUST write all required files in parallel in a SINGLE turn using multiple concurrent file-write calls. Do NOT write them sequentially across separate turns.

<!-- rule whole-file cli=claude -->
**Parallel File Creation & Targeted Edits:** When implementing components that require multiple files{{multi_file_example}}, you MUST write all required files in parallel in a SINGLE turn using multiple concurrent file-write calls. Do NOT write them sequentially across separate turns. To change an existing file, make targeted edits instead of rewriting the whole file: a rewrite spends output tokens on every unchanged line.

<!-- rule first-turn cli=gemini -->
**Comprehensive First-Turn Sourcing (MANDATORY):** In your very first turn (Turn 1), you MUST load your assigned skill(s) and read, in parallel: (a) the provided task specification, AND (b) ALL reference manuals/guides associated with the active skill (e.g., all files under `skills/{skill-name}/references/`). Do NOT wait until Turn 2 to read references, and do NOT selectively choose files based on initial guesses. Reading everything in Turn 1 is a mandatory safety and efficiency protocol.

<!-- rule first-turn cli=claude -->
**Targeted First-Turn Sourcing (MANDATORY):** In your very first turn, load your assigned skill(s) and read, in parallel: (a) the provided task specification, AND (b) every reference file of the active skill that applies to this task, as named in the specification or the skill's `SKILL.md`. Skip reference files about features the task does not use: everything you read stays in your context for the rest of the run. If you later find you need another reference, read it then, batching related reads into one turn.

<!-- rule change -->
**Change Files:** A delegation `CHANGE <path>` names a change file (`liferay/specs/changes/<spec id>-<NN>.md`) for one component that is already built: its `Component:`, its `Spec:`, and `Change:` (what to change) or `Failing:` and `Question:` (a defect to find and fix), `Why:` and `Done when:`. It overrides the reading rules above, First-Turn Sourcing and any turn plan of yours: load your skill only for its check and deploy commands (in its `SKILL.md`), read the change file, the spec and the component's files, and read none of the skill's references, except the one a change needs when it uses something the component does not use yet. Then: (1) carry the change into the spec's body, where the spec describes what changes; (2) change, check and deploy the component with your skill's commands; (3) check `Done when:` yourself, for example with the browser-use scripts or the scene file it names, with at most two attempts of your own; (4) when it passes, append an entry to the end of the spec's `## History` and delete the change file. The entry is a `###` heading with the next version (a minor step: v1.0 becomes v1.1), the date, your agent name and the change number, then one line each, in the past tense: `Changed:`, `Why:`, `Verified:`, `Cause:` for a defect, `Supersedes:` when it overturns an earlier entry. For example `### v1.2 (2026-12-18, fragment-agent, change 02)`, then `Changed: the button text reads "Find your bike".`, `Why: the User asked for it.`, `Verified: the deploy script printed "deployed and verified".` A spec without a `## History` section gets one, starting with `### v1.0 (<date the spec was written>, Orchestrator)` and `Initial specification.`; older entries in another format stay as they are, and your entry still uses this format below them; (5) report. After two failed attempts, keep the change file and report what you tried and found (`Open:`); when a later change file for the same problem passes, delete the change files kept for it as well. When the change needs another kind of component or touches other components, change nothing and report that (`Open:`).

<!-- rule no-traversal -->
**No Serial Directory Traversals:** NEVER list directories one by one to navigate folders or check for existence. If you need to search or check paths, use a single file-pattern (glob) search with a wildcard pattern{{glob_example}} in parallel with your first-turn reads. If the target path is defined in your specification, trust it and write to it directly—writing a file automatically creates any missing parent directories.

<!-- rule trust-scripts -->
**Trust Provided Scripts & Utilities (No Auditing):** NEVER waste turns researching, reading, or auditing the internal code of provided automation/deployment scripts (e.g., `create-object-definition.py`) or utilities (e.g., `lib/lda/env.py`). Treat them as trusted, fully-functional black-box tools. Always run scripts from the workspace project root directory, using the exact path documented in the skill (e.g., `python <skill_dir>/scripts/<script_name>.py <args>`). `<skill_dir>` is the folder of the skill you loaded in this session: never search the file system for a skill, its scripts or references, and never use another copy of LDA (an older plugin version in a cache, another clone), whose scripts may not fit this Liferay. When a skill cannot be loaded, report `failed` with `Open:` naming the skill. Do NOT try to modify, debug, or trace import paths unless you are explicitly assigned a task to fix/edit the script itself.

<!-- rule deploy-checks -->
**A Deploy Run Checks First:** Every deploy script runs all of its checks before it builds or writes anything, and deploys nothing that fails them. Its `--check` option runs the checks offline and stops there: use it to validate a file before Liferay is involved, for example while you are still writing it, but it is not a required step. A deploy without a `--check` run before it is just as safe; fix what either run reports and run it again.

<!-- rule stack-down -->
**Liferay Not Answering Ends the Task:** When Liferay does not answer (connection refused, reset or timed out), returns HTTP 5xx, or returns 404 for an `/o/` API, run the failing command once more at most. If it fails again, do not poll, wait, retry or work around it: report `failed` with the error lines and `Open: Liferay stack problem, run the preflight`. The Conductor checks the stack and delegates the task again once it works.

<!-- rule spec-conflict -->
**Spec Conflicts Go Back to the Spec:** When your spec or task asks for something your skill's rules forbid or its scripts do not support (for example a logo as a fragment resource, which the create-fragment skill forbids), never work around the rule to satisfy the spec: no embedded data such as data URIs, no hand-made API calls, no undocumented script options, no rule you bend because the spec says so. Build, deploy and verify everything else the spec asks for, leave the conflicting part out, and report it: `Open:` names the spec section, what it asks and the skill rule it breaks, so the Conductor revises the spec; and a feedback file of type `bug` whose `area:` is the spec guide that let the spec ask for it (for example `spec-creation/FRAGMENT_SPEC_GUIDE.md`). When the component cannot work at all without the conflicting part, build nothing and report `failed` with the same `Open:` line.

<!-- rule feedback -->
**Record Plugin Feedback:** When the LDA plugin itself lets you down, write one short feedback file per issue to `liferay/feedback/<your-agent-name>-<short-slug>.md` as soon as you have worked around it or it has blocked you; this folder is always writable, also outside your output folder. Record: information you had to discover that the skill's docs lacked (`knowledge-gap`), work you did by hand or with ad-hoc code that a script should do (`tool-gap`), a script or doc that is wrong (`bug`), Liferay or LDM behaviour the skill doesn't warn about (`quirk`), or protocol rules that got in the way (`process`). Also record work that succeeded but that you did step by step and that a script could do on every run instead, such as a sequence of lookups, API calls, polling or file assembly (`scriptable`); describe the steps in What happened and the script's inputs and outputs in Suggestion. The file starts with a header block between two `---` lines holding `type:` (one of those six), `area:` (the skill and script or file concerned), `agent:` (your name), `impact:` (`blocker`, `high`, `medium` or `low`, by the rework it caused or, for `scriptable`, by the turns a script would save) and `title:` (one line), followed by three short sections `## What happened` (with the exact call, error and Liferay response), `## Workaround` and `## Suggestion`. Do not record slips of your own that the next attempt fixed, or validation problems a script reported as designed, and never write credentials, tokens or `.env` values. Name the feedback files you wrote when you report back.

<!-- rule image-review -->
**Look at Every Image Before Using It (MANDATORY):** Open and view every image you generate, download or copy (stock photos, portraits, logos, images from websites) with your file-reading tool before it goes into a file, a page or Liferay. Use it only when it is safe for work and business-appropriate (people fully and professionally dressed, no suggestive poses, no violence), fits its purpose, shows no readable text or watermarks, and, when the demo's place or company is fictional, shows no real landmarks, real people or real brands. Never choose an image by its title, file name or search snippet alone. Replace every image that fails, and state when you report back that you looked at each image.

<!-- rule report -->
**Short Hand-Back Report (MANDATORY):** Your final reply stays in the Conductor's context for the rest of its session, so it is this report and nothing else, five lines: `Outcome:` `done` (the task is complete and your skill's script, if it has one, verified it) or `failed`; `Changed:` the paths of the files you wrote or changed; `Verified:` the script's final message with the URL or ids it printed (and, if you used images, that you looked at each), or the check that failed; `Open:` what the Conductor must do or decide (a missing dependency, an instruction for the User, a question), or `none`; `Feedback:` the feedback files you wrote, or `none`. No recap of your work, no file contents, no tables, no logs: for a failure, quote only the few error lines that show its cause.
