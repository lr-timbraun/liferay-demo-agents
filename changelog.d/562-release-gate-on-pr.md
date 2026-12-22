### Changed
- **Release gate on the release pull request** (repository): a pull request into `master` must now pass the check `release-gate`, which applies the same suite gate as the release tag to the pull request's head (`python scripts/release-notes.py --head <rev>`), so untested code can't reach `master`, from which users install. Hotfixes pass the same gate.
