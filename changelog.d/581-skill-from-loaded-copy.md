### Fixed
- **Sub-agents use only the LDA version the session loaded** (all agents): each agent loads its skill first and runs scripts only from that skill's folder; it no longer finds and runs scripts from an older plugin version in the cache, which could fail on releases those scripts did not support yet.
