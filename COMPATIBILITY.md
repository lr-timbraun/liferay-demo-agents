# Supported Liferay Versions

LDA builds demos through Liferay's APIs, and those APIs change between releases. This page lists the Liferay DXP versions LDA supports and tests against, and the result of the latest test run on each.

## Policy

- LDA supports the **latest two quarterly releases**, plus the **latest LTS release** if it isn't one of those two.
- Only the **newest patch release** of each is supported. When Liferay ships a new patch release, it replaces the previous one in this list.
- Before every LDA release, and whenever this list changes, every skill is tested on every supported version (version test suite, [#78](https://github.com/lr-timbraun/liferay-demo-agents/issues/78)).

Other versions may work, but they are not tested. You can still use them: `/lda:init` recommends the supported versions and warns before using another one, and the preflight warns when the instance runs an unsupported version. For an existing workspace, `/lda:resume` recommends an upgrade when its version is no longer supported or a newer patch release is, and `/lda:upgrade` carries it out with a snapshot to fall back on.

## Supported versions

As of 2026-12-10:

| Liferay DXP | Docker image | Why it is supported | Last full test run |
| --- | --- | --- | --- |
| 2026.Q4.3 | `liferay/dxp:2026.q4.3` | Latest quarterly release | Not run yet |
| 2026.Q3.10 | `liferay/dxp:2026.q3.10` | Previous quarterly release | Not run yet |
| 2026.Q1.15 LTS | `liferay/dxp:2026.q1.15-lts` | Latest LTS release | Not run yet |

During development, the skills were checked live on 2026.Q4.0, 2026.Q4.1 and 2026.Q4.2; until v1.0.0, this list follows Liferay's releases without a full test run each time. The full test run on every supported version happens before the release ([#189](https://github.com/lr-timbraun/liferay-demo-agents/issues/189)). The first full test runs will show whether 2026.Q3 and the 2026.Q1 LTS release have every feature LDA needs (the Page Management API, design libraries, the new CMS and the MCP Server). Where a feature is missing on a version, the affected skills will be listed as not available on it.

## Results per skill

One row per skill whose scripts call Liferay, one column per supported version. The version test suite ([#78](https://github.com/lr-timbraun/liferay-demo-agents/issues/78)) fills in each cell with pass, fail or not available and the date of the run; "Known limits" names what a skill can't do on a version. The audit fails when a skill with scripts has no row or the columns differ from the supported versions.

| Skill | 2026.Q4.3 | 2026.Q3.10 | 2026.Q1.15 LTS | Known limits |
| --- | --- | --- | --- | --- |
| `catalog-management` | Not run yet | Not run yet | Not run yet | |
| `create-custom-element` | Not run yet | Not run yet | Not run yet | |
| `create-fragment` | Not run yet | Not run yet | Not run yet | |
| `data-set-creation` | Not run yet | Not run yet | Not run yet | |
| `global-css-creation` | Not run yet | Not run yet | Not run yet | |
| `global-js-creation` | Not run yet | Not run yet | Not run yet | |
| `liferay-content` | Not run yet | Not run yet | Not run yet | |
| `liferay-microservices` | Not run yet | Not run yet | Not run yet | |
| `liferay-objects` | Not run yet | Not run yet | Not run yet | |
| `page-creation` | Not run yet | Not run yet | Not run yet | |
| `space-site-management` | Not run yet | Not run yet | Not run yet | |
| `style-book-creation` | Not run yet | Not run yet | Not run yet | |
| `upgrade` | Not run yet | Not run yet | Not run yet | |
| `user-permission-management` | Not run yet | Not run yet | Not run yet | |
| `workspace-snapshots` | Not run yet | Not run yet | Not run yet | |

## Keeping this list current

When Liferay ships a new patch, quarterly or LTS release:

1. Update the table above by the policy, the version columns of "Results per skill" (with "Not run yet" in the new ones), and the list `SUPPORTED_VERSIONS` in `lib/lda/requirements.py` in the same change (the audit fails when they differ).
2. Run the version test suite on the new versions.
3. Record the results here, and open issues for every failure.

A weekly check (`.github/workflows/liferay-releases.yml`) reads the `liferay/dxp` tags on Docker Hub and opens an issue, "Liferay releases changed the supported versions", when a new release changes the list. To run the same comparison locally: `python scripts/check-liferay-releases.py`.
