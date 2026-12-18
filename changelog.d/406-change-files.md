### Changed
- **Changes and fixes of built components** (orchestrator, every builder agent): the orchestrator writes a short change file (`liferay/specs/changes/<spec id>-<NN>.md`) instead of a `PATCH` delegation or a revised spec. The sub-agent carries the change into the spec, redeploys the component, checks the change file's `Done when:` itself and records the change in the spec's History. In Claude Code the agent that built the component is resumed only right after its report; otherwise a new agent of the same type takes the change file, which costs much less than resuming an agent whose cache has expired.
- **Spec History** (`spec-creation`): one entry per version (`### v1.3 (date, author, change NN)` with `Changed:`, `Why:`, `Verified:`, `Cause:`, `Supersedes:`) instead of a one-line table. Existing specs keep their table; new entries go below it.

### Added
- **Round limit for fixes** (orchestrator): when the same flow or storyboard step fails again after a change, the second change file asks for everything the flow needs; when that fails too, the orchestrator stops and asks you whether to simplify the feature, accept a workaround or try again.
