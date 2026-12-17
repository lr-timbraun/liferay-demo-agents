### Added
- **Settings command** (`/lda:settings`): shows every setting of a workspace and where it lives, checks them, and changes workspace choices. Passwords and API keys are only shown as set or not set and never go through the chat: you add them to `.env`. Workspace choices are kept in `lda-settings.properties`, which LDA creates once and never overwrites.
- **Image sources** (`generate-images`, `init`, `activate`, `resume`): images come from Gemini or OpenAI (generated), or from Pixabay or Openverse (license-free stock photos that need no attribution; Openverse needs no key). Init checks which sources work and asks you to choose when none or several generators work. When the chosen generator fails during a build, agents fall back to stock photos. Each image's source and license is recorded in `liferay/image-sources/`.

### Changed
- **Image generation** (`generate-images`): agents use one script for every image instead of calling the Gemini API themselves; a missing or expired key is reported by init and `/lda:settings`, not first by a building agent. Images are cropped to the requested aspect ratio and written as compressed JPEGs.

### Removed
- **Manual feature flag setup** (README): the setup no longer asks you to add feature flags to LDM's `common/portal-ext.properties`. The scaffolding writes them into each project's own `files/portal-ext.properties`, which takes precedence over LDM's `common` folder.
