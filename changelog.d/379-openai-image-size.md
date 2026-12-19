### Fixed
- **OpenAI images in 2K** (`generate-images`): the `openai` provider now asks for the final image size (1600 px long edge for 1K, 2400 px for 2K) instead of always 1536 px, so `--size 2K` gives a 2K image and 1K images are no longer slightly smaller than requested.
- **OpenAI key without credit** (`init`, `settings`, `generate-images`): the image check now reports an OpenAI account without credit as not working, so `/lda:init` and `/lda:settings` no longer offer it as an image generator that would then fail during the build.
