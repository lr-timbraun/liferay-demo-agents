---
name: generate-images
description: Produces web-ready demo images (heroes, banners, product shots, portraits, article images) with the workspace's image provider - AI generation (Gemini, OpenAI) or license-free stock photos (Pixabay, Openverse) - in the right aspect ratio and size, as compressed JPEGs with a recorded source, plus the review every image must pass.
---

# Skill: Generate Images

Every image a demo uses comes from one script, whatever the source. It reads the provider the user chose (setting `images.provider`, for this workspace or globally; see the `settings` skill) and the provider's key from `.env`, the global settings file or the system environment, in that order. You never call an image API yourself, never choose another provider, and never look for keys or read their variables.

## Providers

| Provider | Kind | Needs | Notes |
|---|---|---|---|
| `gemini` | generates | `GEMINI_API_KEY` | model from setting `images.gemini-model` |
| `openai` | generates | `OPENAI_API_KEY` | model from setting `images.openai-model` |
| `pixabay` | stock photos | `PIXABAY_API_KEY` | Pixabay Content License, no attribution required |
| `openverse` | stock photos | nothing | only CC0 and public domain photos |

Details, licenses and limits: [PROVIDERS.md](references/PROVIDERS.md). When no provider is chosen, the script uses stock photos.

## Producing an image

Run from the workspace root:

```bash
python "<skill_dir>/scripts/images.py" generate --out <path>.jpg --prompt "<what the image shows>" --query "<3-6 search words>" --aspect 16:9 --size 1K
```

- **Always give both** `--prompt` and `--query`. The prompt is for generators, the query for stock photos. When the chosen provider fails (quota, a rejected key), the script falls back to stock photos with your query and prints `Fallback:`.
- **Prompt:** describe the subject, setting, light and style the spec asks for, consistent with the demo's other images; say "no text, no logos, no watermarks". Generators still draw garbled labels on things that usually carry them (shelves, boxes, signs, screens, vehicles, containers): describe those as plain and unlabeled ("plain unlabeled racks, no labels, no signs, no numbers").
- **Query:** a few concrete nouns ("modern office team meeting", "stainless steel valve"); stock search does not understand long sentences.
- **Aspect and size:** `--aspect` takes W:H (`16:9` heroes and banners, `1:1` products and portraits, `4:3` cards); the image is cropped to it, keeping the center of wide images and the top of tall ones. `--size 1K` (long edge up to 1600 px) fits almost every slot; use `2K` (up to 2400 px) for full-width heroes and banners, and only for them. Images are never enlarged: Gemini's 1K, for example, is about 1376 px wide.
- **Output:** a compressed JPEG at `--out`, saved where the deploying skill expects it (next to the content, catalog or users file), and a source record in `liferay/image-sources/<path>.json` (provider, model or page, creator, license). Don't write files next to the image yourself: fragment folders are deployed with every file in them.
- **Running again** with the same `--out` replaces the image and its source record.
- **Another stock result:** when a stock photo fails the review, run the same command with `--pick 2` (then 3, ...) or a better query. Stock results that are too small once cropped (under 800 px on the long edge) are skipped. Openverse has few usable photos of people: when it is the source and portraits keep failing the review, report it to the orchestrator instead of trying more than five results.

You don't need to run a check before generating: `generate` says what failed. `python "<skill_dir>/scripts/images.py" --check` shows which providers work and which one is chosen; it generates nothing.

## Image Review (MANDATORY)

Open and look at every image with your file-reading tool before it is used, whether it was generated or found. Check each one:
- safe for work and business-appropriate: people fully and professionally dressed, no suggestive poses, no violence, nothing a prospect could find offensive;
- fits its slot: the subject, setting and style the spec describes, consistent with the other images of the demo;
- no readable text, letters, numbers or watermarks (generated text comes out garbled);
- for a fictional place or company: no real landmarks, real people, real logos or brands.

Never choose an image by its title, file name or search snippet: a stock photo titled "woman wearing sweater" turned out to be unusable. Regenerate, pick another result or change the query for every image that fails.

## When No Image Comes Back

The script exits with an error when the chosen provider and every stock source fail. Don't retry more than once, and don't try other keys, endpoints or websites. Then:
- **decorative slots** (hero backgrounds, banners, card headers): make a gradient in the style book's colours, which has no text:
  `python "<skill_dir>/scripts/images.py" placeholder --out <path>.jpg --colors "#rrggbb,#rrggbb" --aspect 16:9`
- **slots that need a real subject** (people, products, places): use only sources the spec names, review each image as above, and tell the orchestrator which images still need a proper source;
- record a feedback file (`tool-gap`, area `generate-images`) with the errors the script printed.

When `--check` says the chosen provider does not work (a key expired), tell the orchestrator: the user fixes it with `/lda:settings`.
