# Security policy

LDA builds Liferay demo systems from a coding agent. It handles Liferay credentials and OAuth secrets, calls Liferay's APIs and runs scripts on your machine, so security problems in it matter even though the systems it builds are demos.

## Supported versions

| Version | Security fixes |
| --- | --- |
| The latest release on `master` (currently 0.3.x) | Yes, as a patch release |
| Development builds from `develop` | Yes, on `develop` |
| Older releases | No; update to the latest release |

## Reporting a vulnerability

**Don't open a public issue.** Report privately through GitHub: on the repository's **Security** tab, choose **Report a vulnerability** ([direct link](https://github.com/lr-timbraun/liferay-demo-agents/security/advisories/new)).

Please include:

- what an attacker could do, and under which conditions;
- the LDA version (`claude plugin list` or `gemini extensions list`), the CLI (Claude Code or Gemini CLI) and, if relevant, the Liferay version;
- the steps to reproduce, or a proof of concept.

Never include real credentials, tokens or customer data. Use placeholders.

## What to expect

- An acknowledgment within 5 working days.
- An assessment: whether it is a vulnerability in LDA, how severe it is, and what the fix will be. You can follow and discuss this in the private advisory.
- A fix in a patch release (and on `develop`), then a published security advisory that credits you, unless you'd rather stay anonymous.

## Scope

In scope:

- the plugin's scripts and libraries (`skills/*/scripts/`, `lib/lda/`, `scripts/`);
- the Liferay API proxy (`index.js`), the MCP server both CLIs start;
- credential handling: reading the workspace's `.env`, passing credentials to Liferay, anything that could write or print them where they don't belong;
- the microservice templates in `skills/liferay-microservices/templates/` and the code agents generate from them;
- this repository's GitHub workflows.

Out of scope (report these to their own projects):

- Liferay DXP itself, Liferay Docker Manager (LDM), Claude Code and Gemini CLI;
- the demo credentials and demo data in a demo system, which are meant to be shared with the audience;
- problems that need an attacker who already controls your machine or your workspace files.

LDA is meant for demo systems. Don't point it at production instances.
