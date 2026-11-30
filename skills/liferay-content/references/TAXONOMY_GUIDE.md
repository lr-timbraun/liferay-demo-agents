# Guide: Vocabularies, Categories and Tags (Liferay 2026.Q4)

Build a vocabulary exactly as the Taxonomy specification states: every name, ERC and category comes from the spec. All requests use the admin credentials from `lda.env`. Check by ERC before creating, so a re-run updates instead of duplicating.

## Vocabulary

*   **Create:** `POST /o/headless-admin-taxonomy/v1.0/sites/{siteId}/taxonomy-vocabularies`. `{siteId}` also accepts the site ERC; Global is `L_GLOBAL`.
*   **Fields:** `name_i18n`, `externalReferenceCode`, `description_i18n`, `visibilityType` (`PUBLIC`, `INTERNAL`), `multiValued`, `assetTypes` and `assetLibraries`.
    *   `assetTypes`: one entry per content type (`type`, `subtype`, `typeId`, `required`). All types: `{"type": "AllAssetTypes", "subtype": "AllAssetSubtypes", "typeId": 0}`.
    *   `assetLibraries`: the Spaces the vocabulary is limited to; leave it empty for all Spaces. Global vocabularies apply to Spaces.
*   **Read / update by ERC:** `.../sites/{siteId}/taxonomy-vocabularies/by-external-reference-code/{ERC}`.
*   Global already holds the CMS vocabularies `L_TOPIC`, `L_AUDIENCE` and `L_STAGE`; reuse one only when the spec says so.

## Categories

*   **Top level:** `POST /o/headless-admin-taxonomy/v1.0/taxonomy-vocabularies/{vocabularyId}/taxonomy-categories`.
*   **Children:** `POST /o/headless-admin-taxonomy/v1.0/taxonomy-categories/{parentCategoryId}/taxonomy-categories`. Create parents before children.
*   **Fields:** `name_i18n`, `externalReferenceCode`, `description_i18n`. Read by ERC at `.../taxonomy-vocabularies/{vocabularyId}/taxonomy-categories/by-external-reference-code/{ERC}`.

## Tags

*   **Space:** `POST /o/headless-admin-taxonomy/v1.0/asset-libraries/{spaceId}/keywords` (numeric id only; the ERC returns 404). **Site:** `.../sites/{siteId}/keywords`.
*   **Fields:** `name`, `externalReferenceCode`.

## Content Types

A CMS structure or object is categorized under its object definition's class name (`com.liferay.object.model.ObjectDefinition#<code>`, from `GET /o/object-admin/v1.0/object-definitions/by-external-reference-code/{ERC}`), and its `enableCategorization` must be `true`. Not yet verified: the exact `type`/`typeId` values that limit a vocabulary to one structure. When the spec limits a vocabulary to specific types, check the result in the vocabulary's settings after creating it.

Pages filter by a vocabulary with the Category Facet widget, configured as `<group ERC>&&<vocabulary ERC>` (e.g. `L_GLOBAL&&ACME_TOPICS`).
