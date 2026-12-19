### Fixed
- **Update questions are never skipped** (`init`, `activate`, `resume`): when a newer LDA is published, the session now always stops and asks whether to update or continue on the current version, in the same prompt as the LDM and Blade updates, instead of sometimes only mentioning it in a progress message. Missing browser and PDF tools are asked about the same way.
