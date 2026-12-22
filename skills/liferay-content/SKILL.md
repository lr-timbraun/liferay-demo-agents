---
name: liferay-content
description: Creates or updates CMS content in Spaces - one content structure with its items (translations, images, categories, tags, guest visibility) - and taxonomy in the CMS for all or chosen Spaces (vocabulary, category tree, tags), from content and taxonomy files deployed and verified by scripts.
---

# Skill: CMS Content and Taxonomy

## Description
Content editors publish lives in **Spaces** as items of **CMS content structures** (Liferay's object-based CMS). Two file types, each deployed and verified by a script:
- A **content file** (`liferay/content/<structure-erc>/content.json`) describes one structure and its items. A structure is of kind `content` (items are texts, which may carry images) or `file` (each item *is* a file with its metadata: it appears in the CMS Files section); `scripts/deploy_content.py` creates or extends the structure, publishes it and saves the items.
- A **taxonomy file** (`liferay/taxonomy/<slug>/taxonomy.json`) describes a vocabulary with its categories, and/or tags. Taxonomy lives in the CMS, outside any Space, and is made available to all Spaces or to the Spaces the file lists: only then does the CMS editor offer it; `scripts/deploy_taxonomy.py` saves it. <!-- skill-rule liferay-content.taxonomy-in-cms -->

Both match everything by external reference code, so running a file again updates in place. Presentation is not part of this skill: items appear on pages through display page templates and Collection Displays (page-creation skill).

## STRICT EXECUTION PROTOCOL (MANDATORY READS)

Read the reference and example for the file you write:
- CMS Content spec: **[references/CONTENT_FILE_REFERENCE.md](references/CONTENT_FILE_REFERENCE.md)**, examples **[templates/content.json](templates/content.json)** and, for a file type, **[templates/file-type.json](templates/file-type.json)**.
- Taxonomy spec: **[references/TAXONOMY_FILE_REFERENCE.md](references/TAXONOMY_FILE_REFERENCE.md)**, examples **[templates/taxonomy.json](templates/taxonomy.json)** and **[templates/tags.json](templates/tags.json)**.

Never create structures, items, vocabularies or categories with hand-written API calls: the scripts handle Liferay's pitfalls (Space settings of a structure, translations, image uploads, guest visibility as a Space rule, taxonomy in the CMS with its Spaces and visibility, category trees, content types by label).

## Workflow

1. **Write the file** from the specification: every ERC, field, text, category and tag exactly as the spec states. In a content file, the spec's Check As rows go into `checkAs`: the script then checks, as each demo user and as a guest, who sees the items.
2. **Images and files (content file):** generate each image the spec describes with the `generate-images` skill (compressed, web-ready) and save it next to the content file under the name the content file uses. The files of a file type come from `liferay/input/` or are written as the spec describes, and are saved next to the content file the same way.
3. **Validate offline:**
   ```
   python <skill_dir>/scripts/deploy_content.py liferay/content/<structure-erc>/content.json --check
   python <skill_dir>/scripts/deploy_taxonomy.py liferay/taxonomy/<slug>/taxonomy.json --check
   ```
   Fix every reported problem; the scripts list them all at once.
4. **Deploy** (from the workspace root), the same commands without `--check`. Success ends with `deployed and verified`. Any other outcome is a failure: report the script's message, do not work around it with manual API calls.

**Generated items:** when the spec asks for generated items ("18 further news articles, 50% product news"), write them into the content file too, with the ERC prefix the spec gives (`ACME_NEWS_GEN_001`). You may produce them with a small generator script of your own, kept in the structure's folder; only `deploy_content.py` talks to Liferay. Texts are real and in the prospect's terms, never "test" or "lorem ipsum"; generate the images the spec briefs. Check the spec's Demo Requirements against the result. <!-- skill-rule liferay-content.generated-items -->

**Item pages:** an item opens at its own URL only on a site that is connected to the Space and has a display page template for the structure, marked as the default for it (`"default": true`, page-creation skill). When the spec says items need their own page (a "read more" link, a detail page, a link in a menu or email), make sure that display page template is planned as its own page task; the content file alone gives items no page. Items shown only in Collection Displays or mapped fields need no display page template. <!-- skill-rule liferay-content.item-pages-need-display-page -->

The Space must exist before a content file is deployed, and the categories its items use must exist, in vocabularies available to the items' Space, before the items are saved: if they do not, the script deploys the structure and stops, so the taxonomy can be deployed and the content file run again.

## Available Resources
- Scripts: `scripts/deploy_content.py`, `scripts/deploy_taxonomy.py`
- File formats: `references/CONTENT_FILE_REFERENCE.md`, `references/TAXONOMY_FILE_REFERENCE.md`
- Examples: `templates/content.json` (with `templates/plant-opening.png`), `templates/file-type.json` (a file type, with `templates/pump-x200.pdf`), `templates/taxonomy.json`, `templates/tags.json`
