# Version test suite

Checks every skill that calls Liferay on a supported Liferay version, the way a demo build uses them ([#78](https://github.com/lr-timbraun/liferay-demo-agents/issues/78)). It runs on the maintainer's machine, not in CI: it needs LDM, Docker, Blade and about 8 GB of Docker memory.

```bash
python tests/versions/run.py --version 2026.Q4.3       # one supported version
python tests/versions/run.py --version all             # every supported version, one after another
python tests/versions/run.py --list                    # the steps, in order
```

One-time setup (CONTRIBUTING.md, "Version test suite"):
- add `versions.demo` and `acmeclaimsactions.versions.demo` to your hosts file;
- put a DXP activation key (`activation-key-*.xml`) into LDM's common folder `~/.ldm/common/`, from where LDM copies it into every project it starts, or pass it with `--license` on every run. Without a key, every page redirects to license activation. LDM copies everything else in that folder (portal properties, OSGi configurations) into the suite's workspace too, so keep it to what every project should get.

Before a release, run both suites on the release candidate with one command, `python tests/release_suites.py vX.Y.Z-rc.N` ([#564](https://github.com/lr-timbraun/liferay-demo-agents/issues/564); CONTRIBUTING.md, *Release candidates*): per version this suite with `--keep`, then the agent suite with `--reuse`, then the teardown.

## What a run does

1. **Preconditions:** `ldm`, `docker` and `blade` are on PATH, the host names resolve, Docker answers, a DXP activation key is available, and fewer than `--max-running` (default 2) Liferay containers run.
2. **Workspace:** the same steps `/lda:init` takes, without prompts, in `~/lda-test-workspaces/versions/` (outside the clone, so that the agent test suite can share it: Claude Code refuses an agent's writes inside the plugin folder it tests): `ldm init`, `blade init`, `scripts/scaffold-workspace.py`, `ldm run`, `scripts/provision-agent-admin.py` and `scripts/preflight.py`. Then the fixture folders are copied into the workspace where a demo keeps such files (`stage` in `suite.json`).
3. **Steps** (`steps` in `suite.json`), in dependency order. Each runs a skill's script from the workspace root, `--check` first for a deploy. The deploy reads its result back and fails on a mismatch. The steps cover every fixture, a new fragment, custom element, global CSS, global JS and Python microservice from the skills' templates (`--new`), `check_page.py` as guest and as the buyer persona, a snapshot taken and restored, the microservice's check after the restart, and `upgrade_workspace.py --status`.
4. **Teardown:** `ldm down --delete`, unless `--keep`.
5. **Results:** `results/<tag>.md` (pass, fail, skipped or not available per step and skill, the error tail of each failure, the Liferay and LDM versions, the date) and, in `COMPATIBILITY.md`, the version's cells in "Results per skill" and its "Scripts" row in "Suite runs": the date, the LDA version and commit that ran, and Pass when nothing failed (a step that is not available is no failure). The release gate ([#189](https://github.com/lr-timbraun/liferay-demo-agents/issues/189)) reads that row. A full run refuses to start while files other than its outputs have uncommitted changes, so the recorded commit is what ran. Reports of versions that are no longer supported are deleted. The full output of every command goes to `test-projects/version-suite-logs/<tag>.log`.

A step whose dependency did not pass is skipped. A step listed as `unavailable` for a quarterly release (`"2026.Q1": "<reason and the skill reference that documents it>"`) is reported as not available on every patch of that release instead of being run.

## Options

| Option | Effect |
| --- | --- |
| `--keep` | Leave the workspace running after the run. |
| `--reuse` | Run in the kept workspace: no init, no teardown; it repairs the microservices' routes (#158) before the preflight. A scaffold step (`--new`) whose folder (`creates` in `suite.json`) exists already counts as done instead of running, because the scripts refuse to overwrite a scaffold ([#568](https://github.com/lr-timbraun/liferay-demo-agents/issues/568)). With `--steps`, reruns a step after a fix. |
| `--steps a,b` | Only these steps; the others are reported as skipped and `COMPATIBILITY.md` is not changed (no Suite runs entry). |
| `--license <file>` | The DXP activation key, copied into the workspace's `osgi/modules/`; needed when `~/.ldm/common/` has none. |
| `--ldm <path>` | Use this `ldm` binary instead of the one on PATH: its folder goes first on PATH for every command. This tests a new LDM release before you install it. |
| `--workspace <dir>` | Another folder than `~/lda-test-workspaces/versions/`. |
| `--host <name>` | Another host name than `suite.json`'s `versions.demo`, so that two runs can work side by side (`tests/release_suites.py --parallel`); its microservice subdomains need hosts entries too. |
| `--max-running <n>` | How many Liferay containers fit into Docker's memory (default 2). |

## LDM releases

Every report records `ldm --version`. A run covers what LDA needs from LDM: `ldm init`, `ldm run`, a microservice's first deploy with its restart, hot deploy of frontend client extensions, a snapshot and its restore. When a run passes on an LDM newer than `TESTED_LDM_VERSION` (`lib/lda/requirements.py`), the runner says so. Raising the constant, and the "Tested" row in `COMPATIBILITY.md`, is a pull request of its own.

## Files

- `run.py`: the command line: preconditions, workspace, teardown and writing the results.
- `suite.py`: the logic the agent test suite ([#467](https://github.com/lr-timbraun/liferay-demo-agents/issues/467)) reuses: manifest checks, running the steps, the report, the `COMPATIBILITY.md` update. Unit tests: `tests/unit/test_version_suite.py`.
- `suite.json`: the manifest.
- `results/`: one report per supported version.
