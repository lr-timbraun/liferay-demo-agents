---
name: settings
description: Show, check and change the settings of an LDA workspace (Liferay connection, the feature flags and OSGi settings the scaffold writes, the image provider and its API keys), and choose the image provider with the user. Only run when the user explicitly invokes /lda:settings, or when init, activate or resume send you to its "Image provider" section.
disable-model-invocation: true
---

# LDA Settings

LDA keeps every setting a workspace needs in one registry (`lib/lda/settings.py`). Each setting lives in one place:

| Where | What | Who changes it |
|---|---|---|
| `.env` (workspace root) | Liferay URL and admin login, API keys | LDA writes the connection values; the user adds API keys |
| `files/portal-ext.properties`, `osgi/configs/` | the feature flags and OSGi settings LDA needs | the scaffold (`/lda:resume` refreshes them) |
| `lda-settings.properties` (workspace root) | choices for this workspace, such as the image provider | the user, through this command; LDA never overwrites the file |

LDA does not change LDM's machine-wide `common` folder: a project's own `files/portal-ext.properties` overrides it, and that is where the scaffold writes the flags.

**Extension root:** `<extension_root>` is the root folder of the Liferay Demo Agents extension, two levels above this skill's directory (this skill lives in `<extension_root>/skills/settings/`). Run every command from the workspace root. If the user supplied arguments with the command, take them into account (for example a group to check, or a setting to change).

**Asking the user:** use your structured question tool for every choice below, with the options named here.

## Protocol for /lda:settings

1. **Show:** run `python "<extension_root>/scripts/settings.py" show` and give the user the list, grouped as it prints it: each setting, its value and where it lives. Secret values are printed only as set or not set.
2. **Check:** run `python "<extension_root>/scripts/settings.py" check` (or `check <group>` when the user asked about one group). Report what fails with the fix it names.
3. **Change:** ask what the user wants to change, unless the arguments already say it.
   - A workspace setting: `python "<extension_root>/scripts/settings.py" set <key> <value>`. It validates the value, writes it and reads it back.
   - A secret (an API key, the admin password): never ask the user to type or paste it into the chat, and never write it yourself. Tell them the variable (for example `GEMINI_API_KEY`) and the file (`.env` in the workspace root), and ask them to add the line `<VARIABLE>=<value>` there themselves and tell you when it is done. Then run `check <group>`.
   - A setting managed by LDA (connection, flags, OSGi): explain that `/lda:resume` refreshes it. Don't edit those files.
   - For the image provider, follow the section below.
4. Never read or print `.env` yourself; the script reads it through `lda.env`.

## Image provider

Init, activate and resume run this section after the preflight. Agents take their images from the provider set in `images.provider`, so the choice must be the user's, made once and stored.

1. Run `python "<extension_root>/scripts/settings.py" check images`. It lists each provider with `ok`, `missing` (no key) or `FAIL` (key rejected, model not available), and the provider chosen so far. It generates nothing.
   - `gemini` and `openai` generate images (each needs its key, and each call costs money on the user's account).
   - `pixabay` (free key) and `openverse` (no key) find license-free stock photos that need no attribution. Openverse is restricted to CC0 and public domain photos.
2. Decide by what works:
   - **The chosen provider works** (resume, activate on a workspace that has one): say which one is used and continue. Don't ask again.
   - **No image generator works:** tell the user, and ask with these options: add a key (name the variables: `GEMINI_API_KEY` for Gemini, `OPENAI_API_KEY` for OpenAI, `PIXABAY_API_KEY` for Pixabay), or use stock photos only (`pixabay` when it works, otherwise `openverse`). Say that Openverse alone has few usable photos of people, so portraits and team photos may stay unfilled; Pixabay, with a free key, has many more. If they add a key, wait until they say it is in `.env`, then run step 1 again.
   - **Exactly one generator works:** tell the user it will be used, and set it.
   - **More than one generator works:** ask which one to use; mention that both cost money per image.
   - **The chosen provider fails:** show its error and ask: fix the key (then run step 1 again), or choose one of the working providers.
3. Store the choice: `python "<extension_root>/scripts/settings.py" set images.provider <name>`. It refuses a provider whose check fails. Whatever the provider, the image script falls back to stock photos when the chosen provider fails during a build, and says so.
