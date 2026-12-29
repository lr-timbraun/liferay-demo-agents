---
name: collection-creation
description: Creates or updates one Liferay Collection - a saved list of CMS content items or site-scoped object entries with its own filters (fields, dates, tags, categories, keywords), sort order and scope, or hand-picked items in order - from a collection file deployed and verified by a script; pages show it with a Collection Display.
---

# Skill: Collections

## Description
A Collection is a saved list of items that Collection Displays on pages show. It decides which items appear and in which order:
- **dynamic:** the items of one CMS content structure (from chosen Spaces) or one site-scoped object that match its filter rules (the structure's own fields, dates, tags, categories, keywords and common fields such as title or display date), sorted by up to two fields;
- **manual:** hand-picked items, in the order listed.

Every list of CMS content on a page shows a Collection, also a plain "all items, newest first" one: a Collection Display directly over a structure shows its items only to administrators (page-creation skill). For object entries, use a Collection whenever a list needs its own order ("featured first", by event date, alphabetical), field filters, or a fixed selection; without one, a Collection Display over the object shows the newest entries first.

A Collection is described in a **collection file** (`liferay/collections/<slug>/collection.json`) and deployed by `scripts/deploy_collection.py`, which creates or updates it by external reference code, reads back the items it lists, and fails when they do not match the file. Pages show it with `"collection": {"collection": "<ERC>"}` in a Collection Display (page-creation skill).

## STRICT EXECUTION PROTOCOL (MANDATORY READS)

Before writing a collection file, read:
- **[references/COLLECTION_FILE_REFERENCE.md](references/COLLECTION_FILE_REFERENCE.md)**: the file format and Liferay's rules.
- **[templates/collection.json](templates/collection.json)** (dynamic) and **[templates/manual-collection.json](templates/manual-collection.json)** (manual): the examples.

Never create Collections with hand-written API calls: the script handles what Liferay does not check (the item type a Collection needs for field mapping, the rule format, fields that must be searchable, titles that must be unique, the order of hand-picked items).

## Who builds it
- A Collection of **CMS content**: the content-agent, after the structure and its items.
- A Collection of **site-scoped object entries**: the object-agent, after the object and its entries.

## Workflow

1. **Write the collection file** from the Collection specification: every filter rule, sort level and item exactly as the spec states; the spec's expected result goes into `expect` (dynamic) so the deploy checks it.
2. **Validate offline:**
   ```
   python <skill_dir>/scripts/deploy_collection.py liferay/collections/<slug>/collection.json --check
   ```
3. **Deploy** (from the workspace root), the same command without `--check`. Success ends with `deployed and verified` and prints the items the Collection lists. Any other outcome is a failure: report the script's message, do not work around it with manual API calls.
4. **Read-only check** (for example after a Liferay upgrade): the same command with `--verify` reads the Collection back as the deploy does (type, item type, title, the items it lists in order: `items` of a manual Collection, `expect` of a dynamic one), writes nothing, prints every difference with what it found and what the file expects, and exits 1 if there is one. Success ends with `Nothing was changed.` Liferay has no API that reads a Collection's filters, sort or Spaces back, so a dynamic Collection's rules are checked only through `expect`: give it one.

The site or Space, the structure or object, the items, categories and picklists must exist first; the script stops and names what is missing. A field the Collection filters or sorts by must be searchable: when it is not, the script names the content or definition file to change, which is a change for the task that owns that file.

## Available Resources
- Deployment script: `scripts/deploy_collection.py`
- File format: `references/COLLECTION_FILE_REFERENCE.md`
- Examples: `templates/collection.json`, `templates/manual-collection.json`
