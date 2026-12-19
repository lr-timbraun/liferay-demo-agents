# Image Providers

The image script (`scripts/images.py`, library `lib/lda/images.py`) supports four providers. The user chooses one for a workspace or for every workspace (setting `images.provider`, with `/lda:settings`). Keys come from the workspace's `.env`, then the global file `~/.lda/settings.properties`, then system environment variables; the models (`images.gemini-model`, `images.openai-model`) cascade from the workspace to the global file to their defaults. This page says what each one does, what it needs and what its license allows. Agents never call these APIs directly.

## Fallback order

1. The chosen provider.
2. Pixabay, when `PIXABAY_API_KEY` is set and Pixabay was not the chosen provider.
3. Openverse.

One generator is never tried in place of another: each call costs money on the user's account, and the user chose one. With no provider chosen, the script starts at step 2.

## gemini (generates)

- Key: `GEMINI_API_KEY` (Google AI Studio).
- Model: setting `images.gemini-model`, default `gemini-3.1-flash-image` (stable).
- Call: `POST https://generativelanguage.googleapis.com/v1beta/models/<model>:generateContent`, key in the `x-goog-api-key` header, `generationConfig.responseModalities` `["TEXT", "IMAGE"]` and `generationConfig.imageConfig` with `aspectRatio` (one of 1:1, 1:4, 1:8, 2:3, 3:2, 3:4, 4:1, 4:3, 4:5, 5:4, 8:1, 9:16, 16:9, 21:9) and `imageSize` (`1K`, `2K`). Another aspect ratio is not sent; the script crops the result instead. The image is the `inlineData` part of the answer.
- Check: `GET .../v1beta/models` lists the models the key may use; a rejected key answers HTTP 400.

## openai (generates)

- Key: `OPENAI_API_KEY`.
- Model: setting `images.openai-model`, default `gpt-image-2.5-sunburst`. `gpt-image-1` was shut down on 23 October 2026.
- Call: `POST https://api.openai.com/v1/images/generations` with `model`, `prompt`, `size` (WIDTHxHEIGHT, both divisible by 16, ratio between 1:3 and 3:1, long edge at most 3840, a minimum pixel count; the script derives it from the aspect ratio with the long edge of the final image, 1600 for 1K and 2400 for 2K, and crops the result), `quality` (`medium` for 1K, `high` for 2K), `output_format` `jpeg`, `n` 1. The image is `data[0].b64_json`.
- Check: `GET https://api.openai.com/v1/models/<model>`; a rejected key answers HTTP 401, an unknown model 404. That call works without credit, so the check then sends an image request with the invalid size `1x1`, which generates nothing: an account without credit answers HTTP 429 ("You have no credits remaining"), an account with credit HTTP 400 for the size.

## pixabay (stock photos)

- Key: `PIXABAY_API_KEY` (free with a Pixabay account; shown on the API documentation page when signed in).
- Search: `GET https://pixabay.com/api/` with `q`, `image_type=photo`, `orientation`, `safesearch=true`. The script downloads `largeImageURL` (up to 1280 px), because Pixabay forbids hotlinking its URLs, and skips results that are too small once cropped.
- License: Pixabay Content License. Use is free, without attribution. Don't sell or redistribute the images on their own, and don't use them in a misleading way or as a trademark.
- Limit: 100 requests a minute per key; a rejected key answers HTTP 400.

## openverse (stock photos, no key)

- Search: `GET https://api.openverse.org/v1/images/` with `q` and `license=cc0,pdm`, so only CC0 and public domain photos come back and no attribution is needed. Mature results, illustrations and PNG, SVG and GIF files (mostly cut-outs) are skipped. The search does not filter by aspect ratio or size: Openverse knows them for too few images. Results whose orientation matches come first, and every download is checked after the crop.
- Limit for anonymous use: 100 requests a minute and 1,000 a day.
- Good for scenes, places, objects and backgrounds. Weak for people: few CC0 photos of people exist, and many are private snapshots of real, identifiable people, which the review rejects for a fictional company. For portraits and people at work, use a generator or Pixabay.

## Not supported

- Pexels: new API keys are not issued at present, and its guidelines ask for attribution.
- Unsplash: its API guidelines require hotlinking and attribution.
