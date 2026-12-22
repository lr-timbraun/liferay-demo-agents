---
name: settings
description: Show, check and change the settings of an LDA workspace (Liferay connection, the feature flags and OSGi settings the scaffold writes, the image provider and its API keys), and choose the image provider with the user. Only run when the user explicitly invokes /lda:settings, or when init, activate or resume send you to its "Image provider" section.
disable-model-invocation: true
---

# LDA Settings

LDA keeps every setting a workspace needs in one registry (`lib/lda/settings.py`). Settings live in these places:

| Where | What | Who changes it |
|---|---|---|
| `.env` (workspace root) | Liferay URL and admin login, API keys | LDA writes the connection values; the user adds API keys |
| `files/portal-ext.properties`, `osgi/configs/`, `files/tomcat/conf/Catalina/localhost/ROOT.xml` | the feature flags, OSGi settings and Tomcat proxy setting LDA needs | the scaffold (`/lda:resume` refreshes them) |
| `lda-settings.properties` (workspace root) | choices for this workspace, such as the image provider | the user, through this command; LDA never overwrites the file |
| `~/.lda/settings.properties` (the user's home folder) | choices and image API keys for every workspace on this machine | the user, through this command (`set --global`) or by hand; LDA never overwrites the file |
| system environment variables | image API keys | the user, outside LDA |
| `.claude/settings.local.json` (workspace) | Claude Code's local settings; LDA owns only `autoCompactWindow`, written from `orchestrator.compact_window` | the user (Claude Code writes approved permissions there); LDA merges its one key on every scaffold and on `set` |

Choices and image API keys cascade, highest first: the workspace (`lda-settings.properties` for choices, `.env` for keys), the global file, then the system environment (keys) or the built-in default (choices). `show` names the layer each value comes from. The Liferay connection is kept only in the workspace's `.env`; the scripts read it through `lda.env`.

**Compaction threshold (Claude Code):** `orchestrator.compact_window` (default `250000`, at least `150000`, or `auto` for Claude Code's own default) is the context size at which Claude Code compacts the orchestrator's session. It cascades like the other choices, and LDA writes the resolved value into the workspace's `.claude/settings.local.json` as `autoCompactWindow` (removes the key for `auto`): the one exception to LDA's rule that it never writes into a file the user owns. It changes only that key, keeps every other entry and never touches permissions; when the file is not valid JSON it changes nothing and says so. `check orchestrator` reports when the file differs from the setting. Claude Code reads the value when a session starts: a change applies from the next session on, not to a session that is already running (checked with Claude Code 2.1.352). Compaction sets in somewhat below the number (at about 125-130k for `150000`).

LDA does not change LDM's machine-wide `common` folder: a project's own `files/portal-ext.properties` overrides it, and that is where the scaffold writes the flags.

**Extension root:** `<extension_root>` is the root folder of the Liferay Demo Agents extension, two levels above this skill's directory (this skill lives in `<extension_root>/skills/settings/`). Run every command from the workspace root. If the user supplied arguments with the command, take them into account (for example a group to check, or a setting to change).

**Asking the user:** use your structured question tool for every choice below, with the options named here.

## Protocol for /lda:settings

1. **Show:** run `python "<extension_root>/scripts/settings.py" show` and give the user the list, grouped as it prints it: each setting, its value and where it lives. Secret values are printed only as set or not set.
2. **Check:** run `python "<extension_root>/scripts/settings.py" check` (or `check <group>` when the user asked about one group). Report what fails with the fix it names.
3. **Change:** ask what the user wants to change, unless the arguments already say it.
   - A choice: ask whether it applies to this workspace only or to every workspace, unless the user already said. This workspace: `python "<extension_root>/scripts/settings.py" set <key> <value>`; every workspace: `python "<extension_root>/scripts/settings.py" set --global <key> <value>`. It validates the value, writes it and reads it back, and says when this workspace overrides a global value.
   - A secret (an API key, the admin password): never ask the user to type or paste it into the chat, and never write it yourself. Tell them the variable (for example `GEMINI_API_KEY`) and where it can go: `.env` in the workspace root for this workspace, or, for API keys, the global file `~/.lda/settings.properties` or a system environment variable for every workspace. Ask them to add the line `<VARIABLE>=<value>` themselves and tell you when it is done (a new system environment variable is only seen after the CLI restarts). Then run `check <group>`.
   - A setting managed by LDA (connection, flags, OSGi): explain that `/lda:resume` refreshes it. Don't edit those files.
   - For the image provider, follow the section below.
4. Never read or print `.env`, `~/.lda/settings.properties` or the API key environment variables yourself; the script reads them.

## Image provider

Init, activate and resume run this section after the preflight. Agents take their images from the provider set in `images.provider` (in this workspace or globally), so the choice must be the user's, made once and stored.

1. Run `python "<extension_root>/scripts/settings.py" check images`. It lists each provider with `ok`, `missing` (no key) or `FAIL` (key rejected, model not available), and the provider chosen so far. It generates nothing.
   - `gemini` and `openai` generate images (each needs its key, and each call costs money on the user's account).
   - `pixabay` (free key) and `openverse` (no key) find license-free stock photos that need no attribution. Openverse is restricted to CC0 and public domain photos.
2. Decide by what works:
   - **The chosen provider works**, whether it was chosen for this workspace or globally (the check says which): say which one is used and continue. Don't ask again.
   - **No image generator works:** tell the user, and ask with these options: add a key (name the variables: `GEMINI_API_KEY` for Gemini, `OPENAI_API_KEY` for OpenAI, `PIXABAY_API_KEY` for Pixabay), or use stock photos only (`pixabay` when it works, otherwise `openverse`). Say that Openverse alone has few usable photos of people, so portraits and team photos may stay unfilled; Pixabay, with a free key, has many more. If they add a key, wait until they say it is in place (`.env`, `~/.lda/settings.properties` or a system environment variable), then run step 1 again.
   - **Exactly one generator works:** tell the user it will be used, and store it (step 3).
   - **More than one generator works:** ask which one to use; mention that both cost money per image.
   - **The chosen provider fails:** show its error and ask: fix the key (then run step 1 again), or choose one of the working providers.
3. Store the choice. In the same question as the choice (or, when exactly one generator works, as the only question), ask whether it applies to every workspace on this machine (recommended: later workspaces then don't ask again) or to this workspace only. Every workspace: `python "<extension_root>/scripts/settings.py" set --global images.provider <name>`; this workspace: `python "<extension_root>/scripts/settings.py" set images.provider <name>`. It refuses a provider whose check fails. Whatever the provider, the image script falls back to stock photos when the chosen provider fails during a build, and says so.
