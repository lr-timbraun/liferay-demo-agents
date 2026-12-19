# Changelog files

Each pull request with a change users will notice adds one file here instead of editing `CHANGELOG.md`, so pull requests that are open at the same time never conflict over the changelog.

- Name: `<issue number>-<slug>.md`, lower case, for example `356-search-results.md`.
- Content: one or more [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) sections (`### Added`, `### Changed`, `### Deprecated`, `### Removed`, `### Fixed`, `### Security`), each with its `- ` lines, written like the entries in `CHANGELOG.md`:

```markdown
### Fixed
- **Search for members and guests** (`init`, `activate`, `resume`): what changed for users, and how to use it.
```

`python scripts/changelog.py --check` checks the files (the audit runs it too), `--preview` shows the Unreleased section as it will be released, and the release branch runs `--release X.Y.Z` to move everything into `CHANGELOG.md` and delete the files ([CONTRIBUTING.md, Versions, changelog and releases](../CONTRIBUTING.md#versions-changelog-and-releases)).
