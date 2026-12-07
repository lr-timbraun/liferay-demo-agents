# Changelog

All notable changes to LDA are documented in this file. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and LDA uses [Semantic Versioning](https://semver.org/). Versions below 1.0.0 are initial development: anything may still change.

## [Unreleased]

## [0.3.0] - 2026-12-07

A preview of LDA 1.0. It is the first release that runs in Claude Code as well as in Gemini CLI. It is not feature-complete: the open work towards 1.0.0 is tracked in the [LDA Roadmap](https://github.com/users/lr-timbraun/projects/2).

### Upgrading from 0.2.x

Start a new demo workspace with `/lda:init`. Workspaces created with 0.2.x contain copies of the old scripts and use the old spec formats, which 0.3.0 doesn't read.

From 0.3.0 on, no upgrade step is needed: scripts, skills and agents are no longer copied into demo workspaces but run from the plugin, so updating the plugin updates every workspace.

### Added

- **Claude Code plugin** next to the Gemini CLI extension, with the same agents, skills, scripts and Liferay API proxy. The agent files for each CLI are generated from one source.
- **Deploy-and-verify scripts** for the agents. Each validates its input file, deploys it through Liferay's headless APIs, reads the result back and prints Liferay's ids:
  - sites and Spaces (any friendly URL, virtual host), navigation menus, and the instance's landing and logout pages;
  - roles, organizations, accounts, user groups and demo users (birth dates, personal addresses, account groups);
  - CMS content structures with their items, and Space taxonomy (vocabularies, categories, tags);
  - Commerce catalogs: channel, products, SKUs, price lists, discounts, warehouses and stock;
  - microservice client extensions in Python or Spring Boot for object and workflow actions;
  - data sets, fragments and style books (into design libraries), and pages through the Page Management API: master pages, content pages and display page templates.
- **Specs for every buildable item**, self-contained and linked to the storyboard by the implementation plan.
- **Presenter storyboard page** built from `DEMO_PLAN.md`, with a copy without passwords that can be shared.
- **Demo-day dates:** one command moves time-relative object entries to the day of the demo.
- **`/lda:resume`** hands the work over between sessions; **`/lda:feedback`** turns the agents' feedback files into a report for the LDA maintainer.
- **Preflight** that checks feature flags, APIs and OSGi settings before building.
- `CONTRIBUTING.md` (the development standard) and `COMPATIBILITY.md` (supported Liferay versions).

### Changed

- `/lda:init` offers the LDM update first and runs `ldm init` and `blade init` in parallel.
- Taxonomy lives only in Spaces. Fragments and style books go into design libraries.

### Removed

- The project upgrader (`upgrades/`): it copied new script versions into each workspace, which is unnecessary now that everything runs from the plugin.
- The Playwright-based fragment and style book import, replaced by API-based deploy scripts.

### Known limits

- The scripts were checked during development on Liferay DXP 2026.Q4.0 and 2026.Q4.1 only. The other supported versions (2026.Q3.10, 2026.Q1.15 LTS) and 2026.Q4.2 have not been tested yet.
- Master pages and display page templates are still deployed to the site, not into design libraries.
- Several skills still work from guides without a deploy script, among them workflows and custom elements.

[Unreleased]: https://github.com/lr-timbraun/liferay-demo-agents/compare/v0.3.0...develop
[0.3.0]: https://github.com/lr-timbraun/liferay-demo-agents/compare/v0.2.2...v0.3.0
