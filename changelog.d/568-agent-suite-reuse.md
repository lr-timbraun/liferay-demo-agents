### Fixed
- **Agent test suite in a kept workspace** (`tests/agents/run.py --reuse`): runs in the workspace a `tests/versions/run.py --keep` run left behind. The scaffold steps (`--new`) whose folder exists already count as done instead of stopping the setup. A run whose setup fails still records Fail, and its report now says that no case ran.
