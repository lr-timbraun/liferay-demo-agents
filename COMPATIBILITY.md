# Supported Liferay and LDM Versions

LDA builds demos through Liferay's APIs, and those APIs change between releases. This page lists the Liferay DXP versions LDA supports and tests against, the result of the latest test run on each, and the LDM versions LDA works with.

## Policy

- LDA supports the **latest two quarterly releases**, plus the **latest LTS release** if it isn't one of those two.
- Only the **newest patch release** of each is supported. When Liferay ships a new patch release, it replaces the previous one in this list.
- Before every LDA release, and whenever this list changes, every skill and every build agent is tested on every supported version (version test suite, [#78](https://github.com/lr-timbraun/liferay-demo-agents/issues/78); agent test suite, [#467](https://github.com/lr-timbraun/liferay-demo-agents/issues/467)). Only a release candidate becomes a minor or major release, and only with passing runs of both suites on every supported version on exactly that candidate ("Suite runs" below).

Other versions may work, but they are not tested. You can still use them: `/lda:init` recommends the supported versions and warns before using another one, and the preflight warns when the instance runs an unsupported version. For an existing workspace, `/lda:resume` recommends an upgrade when its version is no longer supported or a newer patch release is, and `/lda:upgrade` carries it out with a snapshot to fall back on.

## Supported versions

As of 2026-12-23:

| Liferay DXP | Docker image | Why it is supported | Last full test run |
| --- | --- | --- | --- |
| 2026.Q4.4 | `liferay/dxp:2026.q4.4` | Latest quarterly release | 2026-12-24, LDM 2.28.1: 50 pass |
| 2026.Q3.11 | `liferay/dxp:2026.q3.11` | Previous quarterly release | 2026-12-24, LDM 2.28.1: 49 pass, 1 not available |
| 2026.Q1.16 LTS | `liferay/dxp:2026.q1.16-lts` | Latest LTS release | 2026-12-24, LDM 2.28.1: 49 pass, 1 not available |

During development, the skills were checked live on 2026.Q4.0, 2026.Q4.1 and 2026.Q4.2; until v1.0.0, this list follows Liferay's releases without a full test run each time. The full test run on every supported version happens before the release ([#189](https://github.com/lr-timbraun/liferay-demo-agents/issues/189)). The first full test runs will show whether 2026.Q3 and the 2026.Q1 LTS release have every feature LDA needs (the Page Management API, design libraries, the new CMS and the MCP Server). Where a feature is missing on a version, the affected skills will be listed as not available on it.

## Results per skill

One row per skill whose scripts call Liferay, one column per supported version. The version test suite ([#78](https://github.com/lr-timbraun/liferay-demo-agents/issues/78)) fills in each cell with pass, fail or not available and the date of the run; "Known limits" names what a skill can't do on a version. The audit fails when a skill with scripts has no row or the columns differ from the supported versions.

| Skill | 2026.Q4.4 | 2026.Q3.11 | 2026.Q1.16 LTS | Known limits |
| --- | --- | --- | --- | --- |
| `browser-use` | Pass (2026-12-24) | Pass (2026-12-24) | Pass (2026-12-24) | |
| `catalog-management` | Pass (2026-12-24) | Pass (2026-12-24) | Pass (2026-12-24) | |
| `collection-creation` | Pass (2026-12-24) | Not available (2026-12-24) | Not available (2026-12-24) | |
| `create-custom-element` | Pass (2026-12-24) | Pass (2026-12-24) | Pass (2026-12-24) | |
| `create-fragment` | Pass (2026-12-24) | Pass (2026-12-24) | Pass (2026-12-24) | 2026.Q1 LTS has no design libraries: fragments go into the Global site, which every site can use ([#506](https://github.com/lr-timbraun/liferay-demo-agents/issues/506)). |
| `data-set-creation` | Pass (2026-12-24) | Pass (2026-12-24) | Pass (2026-12-24) | 2026.Q1 LTS and 2026.Q3 have data sets only behind the Data Set Manager flag (`LPS-164563`; the LTS also needs `LPD-34594`); the scaffold turns them on there ([#533](https://github.com/lr-timbraun/liferay-demo-agents/issues/533)), and pages on the LTS use its Data Set fragment ([#507](https://github.com/lr-timbraun/liferay-demo-agents/issues/507)). A CMS structure as source needs Spaces, which the LTS has only behind other flags ([#524](https://github.com/lr-timbraun/liferay-demo-agents/issues/524)). |
| `generate-images` | Not run yet | Not run yet | Not run yet | Calls image providers, not Liferay: the Liferay version does not affect it. |
| `global-css-creation` | Pass (2026-12-24) | Pass (2026-12-24) | Pass (2026-12-24) | |
| `global-js-creation` | Pass (2026-12-24) | Pass (2026-12-24) | Pass (2026-12-24) | |
| `liferay-content` | Pass (2026-12-24) | Pass (2026-12-24) | Pass (2026-12-24) | 2026.Q1 LTS has the CMS only behind its flags (`LPD-17564`, with `LPD-11235` and `LPD-34594`); the scaffold turns them on there. Turn them on before Liferay's first start: on an instance whose flags came later, the CMS app stayed without pages after restarts (Spaces and content still deploy, pages show them); the preflight warns. That CMS lists a structure's items by a field named `title` and shows other items as "Untitled Asset" ([#524](https://github.com/lr-timbraun/liferay-demo-agents/issues/524)). |
| `liferay-microservices` | Pass (2026-12-24) | Pass (2026-12-24) | Pass (2026-12-24) | |
| `liferay-objects` | Pass (2026-12-24) | Pass (2026-12-24) | Pass (2026-12-24) | |
| `liferay-workflows` | Pass (2026-12-24) | Pass (2026-12-24) | Pass (2026-12-24) | |
| `page-creation` | Pass (2026-12-24) | Pass (2026-12-24) | Pass (2026-12-24) | Master pages and display page templates are deployed into the site on every version. 2026.Q4 design libraries can hold display page templates, but only through the UI and only with the Blank master; 2026.Q3 design libraries cannot hold them; 2026.Q1 LTS has no design libraries ([#13](https://github.com/lr-timbraun/liferay-demo-agents/issues/13)). |
| `space-site-management` | Pass (2026-12-24) | Pass (2026-12-24) | Pass (2026-12-24) | 2026.Q1 LTS has no design libraries: a site file's `designLibraries` are skipped there ([#506](https://github.com/lr-timbraun/liferay-demo-agents/issues/506)). Its earlier CMS API rejects every Space update through REST: names, languages and the friendly URL are set through JSON-WS there ([#524](https://github.com/lr-timbraun/liferay-demo-agents/issues/524)). |
| `style-book-creation` | Pass (2026-12-24) | Pass (2026-12-24) | Pass (2026-12-24) | 2026.Q1 LTS has no design libraries: a Style Book goes into each site its design library is connected to in the site files ([#511](https://github.com/lr-timbraun/liferay-demo-agents/issues/511)). |
| `upgrade` | Pass (2026-12-24) | Pass (2026-12-24) | Pass (2026-12-24) | |
| `user-permission-management` | Pass (2026-12-24) | Pass (2026-12-24) | Pass (2026-12-24) | |
| `workspace-snapshots` | Pass (2026-12-24) | Pass (2026-12-24) | Pass (2026-12-24) | |

## Suite runs

The latest run of each test suite on each supported version: the version test suite ([#78](https://github.com/lr-timbraun/liferay-demo-agents/issues/78), "Scripts") runs every skill's scripts, the agent test suite ([#467](https://github.com/lr-timbraun/liferay-demo-agents/issues/467), "Agents") every build agent. Each run records itself here: the date, the LDA version and the commit it tested, and Pass or Fail. A skill that is not available on a version is not a failure.

A release (`vX.Y.Z`) is published only when every row says Pass on the code being released (for a minor or major release, the release candidate; for a patch release, the hotfix branch): the run is at most 7 days older than the tag and tested a commit that is part of the release, after which nothing but results, the changelog and the version changed ([#553](https://github.com/lr-timbraun/liferay-demo-agents/issues/553)), so a run on an earlier candidate doesn't count, and no skill above says Fail on a supported version ([#189](https://github.com/lr-timbraun/liferay-demo-agents/issues/189); `scripts/release-notes.py` checks it on the release pull request into `master`, the required check `release-gate`, and again on the tag, [#562](https://github.com/lr-timbraun/liferay-demo-agents/issues/562)). The audit fails when the rows differ from the supported versions.

| Liferay DXP | Suite | Date | LDA | Result |
| --- | --- | --- | --- | --- |
| 2026.Q4.4 | Scripts | 2026-12-24 | 1.0.1-dev.646 (`30ac13f306da`) | Pass |
| 2026.Q4.4 | Agents | 2026-12-24 | 1.0.1-dev.646 (`30ac13f306da`) | Pass |
| 2026.Q3.11 | Scripts | 2026-12-24 | 1.0.1-dev.646 (`30ac13f306da`) | Pass |
| 2026.Q3.11 | Agents | 2026-12-24 | 1.0.1-dev.646 (`30ac13f306da`) | Pass |
| 2026.Q1.16 LTS | Scripts | 2026-12-24 | 1.0.1-dev.646 (`30ac13f306da`) | Pass |
| 2026.Q1.16 LTS | Agents | 2026-12-24 | 1.0.1-dev.646 (`30ac13f306da`) | Pass |

## Supported LDM versions

LDA runs every workspace with [Liferay Docker Manager (LDM)](https://github.com/peterrichards-lr/liferay-docker-manager) and relies on its behavior: the project layout, snapshots and restores, and the containers and routes of microservices. Some LDM bugs need workarounds in LDA, so LDA names the LDM versions it works with:

| LDM | Version | Meaning |
| --- | --- | --- |
| Minimum | 2.28.0 | The oldest release LDA works with: the first one that installs and upgrades without admin rights, and the one every test run of LDA 1.0.0 passed on. The setup check of `/lda:init` and the preflight fail on an older one and name the update command. |
| Tested | 2.28.1 | The newest release a test run passed on (every test run of LDA 1.0.1). Newer releases should work; the preflight and `/lda:init` say when yours is newer. |

- An LDM release is **supported once a test run passes on it**; then it becomes the tested version. Releases between the minimum and the tested version are expected to work but aren't tested again.
- When an LDM release fixes a bug LDA works around, the minimum moves up to that release and the workaround is removed.
- Every test run (the version test suite and the release test) records the LDM version it ran on.
- `MIN_LDM_VERSION` and `TESTED_LDM_VERSION` in `lib/lda/requirements.py` must name the same versions as this table (the audit fails when they differ). To see them and your installed version: `python lib/lda/ldm_version.py`.

## Keeping this list current

When Liferay ships a new patch, quarterly or LTS release:

1. Update the table above by the policy, the version columns of "Results per skill" (with "Not run yet" in the new ones), the rows of "Suite runs" (two per version, "Not run yet"), the list `SUPPORTED_VERSIONS` in `lib/lda/requirements.py` and the Liferay versions of the bug report form (`.github/ISSUE_TEMPLATE/1-bug.yml`) and the version columns of the agent test suite's table (`tests/agents/RESULTS.md`, "Not run yet" in the new ones) in the same change (the audit fails when they differ).
2. Run the version test suite and the agent test suite on the new versions.
3. Record the results here, and open issues for every failure.

A weekly check (`.github/workflows/liferay-releases.yml`) reads the `liferay/dxp` tags on Docker Hub and opens an issue, "Liferay releases changed the supported versions", when a new release changes the list. To run the same comparison locally: `python scripts/check-liferay-releases.py`.

A daily check (`.github/workflows/ldm-releases.yml`) reads LDM's latest release on GitHub and opens an issue, "New LDM release: test LDA on it", when it is newer than the tested version. After a test run passes on it, raise `TESTED_LDM_VERSION` and the table above. To check locally: `python scripts/check-ldm-releases.py`.

Both checks file their issue in the next release: the earliest open milestone whose title starts with a version, with the label `release-check` and, in the LDA Roadmap, Priority P1, Area "Repository / CI" and the matching Target version (`.github/scripts/release_check_issue.py`). Before a release candidate, `scripts/release.py X.Y.Z --candidate` runs the Liferay comparison on the candidate's commit and refuses while the list is out of date; it only warns about a newer LDM release.
