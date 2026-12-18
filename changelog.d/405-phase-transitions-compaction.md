### Added
- **Decisions brief** (`demo-planning`, orchestrator): after the implementation plan, the orchestrator writes `liferay/specs/DECISIONS.md` with every decision of the planning conversation that the storyboard and the plan don't hold, and asks you to confirm it. Specs, and later spec revisions, take their decisions from it.
- **LDA version check at session start** (Claude Code): the scaffold records the LDA version in `.lda-version`; when a session starts with another version (an update since the last `/lda:init`, `/lda:activate` or `/lda:resume`), the orchestrator asks you to run `/lda:resume`.

### Changed
- **One session from planning to the presenter page** (orchestrator, `resume`, Claude Code): the build no longer needs a new session and `/lda:resume`. Before the specs are written the orchestrator asks you to type `/compact`, so the spec writers start from the plan and the decisions instead of the whole planning conversation; every later phase starts in the same session with its entry steps (the preflight before the build; the preflight, the scene test check and the snapshot before testing) and your confirmation. Gemini CLI keeps a new session per phase.
