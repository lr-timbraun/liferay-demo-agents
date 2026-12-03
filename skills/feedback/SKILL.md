---
name: feedback
description: Collect the feedback the LDA agents recorded about the plugin (missing docs, missing tooling, bugs, Liferay quirks, protocol friction, work that could be scripted) into one report the user can share with the plugin maintainer. Only run when the user explicitly invokes /lda:feedback.
disable-model-invocation: true
---

# LDA Feedback Report

Every LDA agent, and you as the orchestrator, writes one short file per plugin issue into `liferay/feedback/` while working (rule "Record Plugin Feedback"). This protocol turns those files into one report for the plugin maintainer. If the user supplied arguments with the command, take them into account.

**Extension root:** `<extension_root>` is the root folder of the Liferay Demo Agents extension, two levels above this skill's directory (this skill lives in `<extension_root>/skills/feedback/`).

1. **Add what only you know.** Before building the report, think back over this session for plugin issues nobody recorded yet, such as protocol friction you hit as orchestrator, a sub-agent failure you diagnosed yourself, a workaround the user gave you, or steps you repeated by hand that a script could do (`scriptable`). Write each as a feedback file with `agent: orchestrator`, in the same format as the rule describes. Do not repeat issues that already have a file: run step 2 with `--check` first if you are unsure what exists.
2. **Build the report:** from the workspace root, run
   `python "<extension_root>/scripts/feedback-report.py"`
   It numbers every entry with a unique id (F1, F2, ... for problems; S1, S2, ... in a separate Could Be Scripted section for work agents did step by step that a script could do), adds the LDA, Liferay and LDM versions, and writes `liferay/feedback/LDA_FEEDBACK_REPORT.md`. It replaces the host, `.env` values, e-mail addresses, tokens and local paths with placeholders. If it lists format problems, fix those feedback files and run it again.
3. **Review with the user.** Tell the user where the report is and how many entries it holds by impact. Remind them to read it before sharing: the placeholders do not cover names or details from the demo itself, such as the prospect's name or confidential content. Offer to replace any of those in the feedback files and rebuild the report.
4. **Sharing:** the user sends the report to the plugin maintainer themselves. Do not post it anywhere (issue trackers, chat, e-mail) unless the user explicitly asks you to in this session.
