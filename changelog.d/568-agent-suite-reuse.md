### Fixed
- **Agent test suite in a kept workspace** (`tests/agents/run.py --reuse`): runs in the workspace a `tests/versions/run.py --keep` run left behind. The scaffold steps (`--new`) whose folder exists already count as done instead of stopping the setup, and a reuse run whose setup fails no longer records an "Agents: Fail" row in `COMPATIBILITY.md`; its report says that no case ran.
