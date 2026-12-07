---
name: generate-images
description: Workflow management for Imagen 4 / Gemini 3.1 Flash Image generation and post-processing. Use when generating AI assets, enforcing aspect ratios (e.g. 16:9), changing resolutions (1K or 2K), or optimizing file sizes for web delivery.
---

# Skill: Generate Images (Sub-Agent Implementation)

## Description
This skill provides implementation guidance for generating high-quality product assets, homepage heroes, and B2B media catalogs using the `gemini-3.1-flash-image` API model. It is designed to be executed by sub-agents to prepare pristine visual assets for Liferay projects.

## STRICT EXECUTION PROTOCOL (MANDATORY READS)

You MUST NOT attempt to write API calls to the model from memory. You MUST read the following reference document BEFORE generating images:

- **Gemini Flash Image API Usage**: You MUST read **[GEMINI_3_1_FLASH_IMAGE_GUIDE.md](references/GEMINI_3_1_FLASH_IMAGE_GUIDE.md)** to obtain the correct Python script templates, endpoint URLs, and valid parameter configurations (e.g., `aspectRatio`, `sampleImageSize`).

## Supplemental Guidance

### 1. Model Configuration
- **Model ID:** Always use the active `gemini-3.1-flash-image` model.
- **Endpoint Structure:** Run standard `generateContent` requests directly against the Google Generative Language v1beta REST API using the user's `GEMINI_API_KEY` (or fallback keys).

### 2. Implementation: Aspect Ratio & Size
- **Descriptive Prompt Hints:** Because native JSON properties can vary, always append aspect ratio and resolution preferences directly to the text prompt string (e.g., `"Aspect Ratio: 16:9, Size: 1K"`).
- **Resolution Cap:** Prefer generating `1K` over `2K` to ensure optimal performance, low latency, and rapid image processing on target local systems.

### 3. Image Post-Processing (Pillow)
- **Web-Ready Compression:** After generating images, use Python's standard `Pillow` library to resize and compress large PNG payloads to highly optimized, compact JPEGs before uploading to Liferay, reducing bandwidth congestion.

### 4. Image Review (MANDATORY)
Open and look at every image with your file-reading tool before it is used, whether you generated, downloaded or copied it. Check each one:
- safe for work and business-appropriate: people fully and professionally dressed, no suggestive poses, no violence, nothing a prospect could find offensive;
- fits its slot: the subject, setting and style the spec describes, consistent with the other images of the demo;
- no readable text, letters, numbers or watermarks (generated text comes out garbled);
- for a fictional place or company: no real landmarks, real people, real logos or brands.

Never choose an image by its title, file name or search snippet: a stock photo titled "woman wearing sweater" turned out to be unusable. Regenerate or replace every image that fails.

### 5. When Generation Fails (403, quota, no API key)
Stop after two failed attempts; do not try other keys or endpoints. Then:
- for decorative slots (hero backgrounds, banners, card headers): create a clean placeholder with Pillow in the style book's colours (gradient or simple geometric shapes, no text);
- for slots that need a real subject (people, products, places): use only sources the spec names, review each image as above, and tell the Orchestrator which images still need a proper source;
- record a feedback file (`tool-gap`, area `generate-images`) with the exact error.

## Available Resources
- Liferay Learn - Documents and Media APIs: https://learn.liferay.com/w/dxp/content-authoring-and-management/documents-and-media/developer-guide/apis
- Reference: Gemini 3.1 Flash Image Guide: `references/GEMINI_3_1_FLASH_IMAGE_GUIDE.md`
