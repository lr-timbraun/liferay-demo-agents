---
name: data-set-creation
description: Creates or updates one Liferay Data Set (table, list and card views with columns, filters, sorts and actions) over object entries, CMS content or a headless endpoint, from a data set file deployed and verified by a script; pages show it with a dataSet element.
---

# Skill: Data Sets

## Description
A data set is described in a **data set file** (`liferay/data-sets/<slug>/data-set.json`) and deployed by `scripts/deploy_data_set.py`, which creates or updates it by external reference code with all its columns, views, filters, sorts and actions, removes children the file no longer lists, and checks that its data source answers. Pages place it with a `{"dataSet": "<ERC>"}` element in their layout file (page-creation skill).

## STRICT EXECUTION PROTOCOL (MANDATORY READS)

Before writing a data set file, read:
- **[references/DATA_SET_FILE_REFERENCE.md](references/DATA_SET_FILE_REFERENCE.md)**: the file format.
- **[templates/data-set.json](templates/data-set.json)**: the example.

Never create data sets with hand-written API calls: the script handles Liferay's pitfalls (the REST path built from the definition, child ERCs, column order, children that cannot be dropped from an update, labels without which the fragment breaks).

## Workflow

1. **Write the data set file** from the Data Set specification: every field, label, filter, sort and action exactly as the spec states; the spec's Check As rows go into `checkAs`: the script then checks, as each demo user and as a guest, who sees the rows.
2. **Validate offline:**
   ```
   python <skill_dir>/scripts/deploy_data_set.py liferay/data-sets/<slug>/data-set.json --check
   ```
3. **Deploy** (from the workspace root), the same command without `--check`. Success ends with `deployed and verified`. Any other outcome is a failure: report the script's message, do not work around it with manual API calls.

**Read-only check:** `--verify` instead of `--check` compares the data set Liferay holds with the file (its own settings, and each column, list and card slot, filter, sort and action by ERC, including ones Liferay holds that the file does not list), checks that its data source answers and runs the `checkAs` checks. It writes nothing, prints one line per difference (item, field, found, expected) and exits 1 if there is one; on a match it ends with `Nothing was changed.` Ids, dates and other fields Liferay fills in are not compared.

The object or content structure the data set reads must exist first; the script stops and names it otherwise.

Before 2026.Q4 (on the 2026.Q1 LTS and on 2026.Q3), data sets exist only behind the Data Set Manager feature flag; the workspace scaffold turns it on there, and the preflight reports it when it is off. A data set that answers 404 on that release means the flag is not active yet: run the preflight, it names the fix. Data sets work the same there, and the page-creation skill uses the LTS's Data Set fragment by itself.

## Available Resources
- Deployment script: `scripts/deploy_data_set.py`
- File format: `references/DATA_SET_FILE_REFERENCE.md`
- Example: `templates/data-set.json`
