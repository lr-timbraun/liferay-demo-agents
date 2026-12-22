# Content File Reference

A content file describes one CMS content structure and the content items to create with it in one Space. `scripts/deploy_content.py` creates or extends the structure, publishes it, saves every item by external reference code (with translations, images, categories and tags), and verifies the result. Write the file to `liferay/content/<structure-erc>/content.json`, with the item images in the same folder; the example is `templates/content.json`.

Text values are a plain string in the default language or a map per language: `{"en-US": "Headline", "de-DE": "Überschrift"}`.

## Top level

| Property | Required | Description |
| --- | --- | --- |
| `space` | yes | ERC of the Space that stores the items. It must exist (site file). |
| `defaultLanguage` | no | e.g. `en-US` (default). |
| `languages` | no | Languages the texts are written in, including the default. |
| `guestView` | no | `true` lets visitors who are not signed in see every item of the structure in the Space: the ones in the file and every item created later, by editors in the CMS or by other code (needed on public pages; Liferay does not grant it by default). `false` takes that away again, unless the Space is public (see Guest visibility). Leave it out to keep whatever the structure has. |
| `checkAs` | no | Who must and must not see the items, checked after the deploy: `[{"user": "<email>", "sees": true}, {"user": "guest", "sees": false}]`. A user is a demo user from `liferay/users/*/users.json` (the script reads the password there); `guest` is a visitor who is not signed in. The deploy fails when someone sees items they must not see, or misses one they must (each item is read by its id). |
| `structure` | yes | The structure (below). |
| `items` | no | The content items (below). |

## `structure`

| Property | Required | Description |
| --- | --- | --- |
| `kind` | no | `content` (default): items are texts, which may carry images (no other files: a document that goes with a text is an item of a file type). `file`: a file type, each item is a file with its metadata (a brochure, data sheet, contract, policy): items appear in the CMS Files section, and editors add more with the Files "New" menu. Set once: the script refuses to change it. <!-- skill-rule liferay-content.kind-fixed --> <!-- skill-rule liferay-content.content-kind-images-only --> |
| `erc` | yes | Structure ERC, e.g. `ACME_NEWS_ARTICLE`. Liferay's system name and REST path are derived from it (`AcmeNewsArticle`, `/o/c/acmenewsarticles`). It uses only uppercase letters, digits and `_`, starts with a letter and never with `L_` (Liferay's own prefix). <!-- skill-rule liferay-content.structure-erc-format --> |
| `name`, `pluralName` | yes / no | Text values; editors see them in the CMS. The name in the default language is also how vocabularies refer to the structure. |
| `urlSeparator` | yes | Path segment of every item URL: items open at `/web/<site>/<separator>/<space friendly URL>/<item URL title>`. A short lowercase word, unique among all structures and objects. Set once: the script refuses to change it later, because that breaks every item URL. <!-- skill-rule liferay-content.url-separator-format --> <!-- skill-rule liferay-content.url-separator-fixed --> |
| `titleField` | yes | The `text` field used as the item title; an item without `urlTitle` gets its URL title from it. <!-- skill-rule liferay-content.title-field-text --> On the 2026.Q1 LTS, name it `title`: that CMS lists the items of a structure by a field named `title` and shows any other structure's items as "Untitled Asset" (pages and Collections show the right title either way); `deploy_content.py` warns there. <!-- skill-rule liferay-content.lts-title-field --> |
| `fileExtensions` | no | Kind `file` only: the file types editors may upload, e.g. `["pdf", "docx"]` (lowercase, without a dot). Default: any. |
| `fields` | yes | One entry per field: `name` (camelCase; pages map editables to it), `label` (text value), `type`, `required`, `translated`, `searchable`. |

Field types: `text`, `longText`, `richText`, `image`, `date`, `dateTime`, `boolean`, `integer`, `decimal`. Only `text`, `longText` and `richText` can be `translated`. A field cannot be named `file`: a file type gets that field from the script (a required, locked attachment field, the one Liferay's CMS recognizes file types by), and pages map it as `{"field": "file"}`. Example: `templates/file-type.json`. <!-- skill-rule liferay-content.field-types --> <!-- skill-rule liferay-content.translated-text-fields --> <!-- skill-rule liferay-content.no-file-field -->

`"searchable": true` puts a `date`, `dateTime`, `integer` or `decimal` field into the search index, so that a Collection (collection-creation skill) can filter or sort by it, e.g. news by a `publishedOn` date. Text and boolean fields are always searchable; other types cannot be. Mark only the fields a Collection uses; running the file again makes a field searchable that was not. <!-- skill-rule liferay-content.searchable-fields -->

Running the file again adds fields that are new in the file and updates `required`: a required field can become optional, but Liferay cannot make an existing field of a published structure required, so the script refuses that before changing anything (add a new required field under another name instead). A field's type cannot change, and fields removed from the file stay in Liferay. <!-- skill-rule liferay-content.no-later-required --> <!-- skill-rule liferay-content.field-type-fixed -->

## `items`

| Property | Required | Description |
| --- | --- | --- |
| `erc` | yes | Item ERC; pages show one specific item by it. |
| `urlTitle` | no | The item's readable URL title, the last part of its URL (`new-plant-opens`): lowercase letters and digits joined by `-`, unique among the file's items. A text value, so it can differ per language. Without it, Liferay derives the URL title from the title field (`Acme opens its plant!` gives `acme-opens-its-plant-`). Changing it later keeps the old URL working: Liferay redirects it to the new one. <!-- skill-rule liferay-content.url-title-format --> |
| `file` | kind `file` | The item's file, next to the content file (`pump-x200.pdf`). Uploaded and compared like images: an unchanged file is kept, a changed one uploaded again. |
| `values` | yes | Field name to value. Translated fields take a text value; `image` takes a file name next to the content file (`plant-opening.jpg`); `date` is `2027-03-15`; `dateTime` is `2027-03-15T09:00:00Z`; numbers and booleans are JSON values. Required fields must be present. |
| `categories` | no | Category ERCs from vocabularies available to the item's Space (taxonomy files: `spaces`, or all Spaces). <!-- skill-rule liferay-content.categories-available-in-space --> |
| `tags` | no | Tag names (lowercase), with Liferay's tag rules: at most 75 characters, none of `& ' @ \ ] } : , = > / < [ { % \| + # ? " ; * ~`, the backtick or line breaks; write `and` instead of `&`. The item API answers a refused tag with a bare HTTP 500, so `--check` refuses it first (see TAXONOMY_FILE_REFERENCE.md). |

Images and files keep the local file name, so it must be one Liferay accepts: none of `\ // : * ? " < > | ^` and no `../`, not ending in a space or `.`, not a reserved device name (`con`, `prn`, `aux`, `nul`, `com1` to `com9`, `lpt1` to `lpt9`, with any extension), at most 255 characters (`DLValidatorImpl`). `--check` refuses a name that breaks a rule; rename the file. <!-- skill-rule liferay-content.file-names -->

Images are uploaded as CMS documents of the Space. On a re-run, the script compares each image with the stored one: the same content is kept (no copies), a changed file is uploaded again, also under the same name.

## Behavior

- Running the same file again updates the structure and items in place; nothing is duplicated.
- Categories are checked before any item is saved. If one is missing, or its vocabulary is not available to the Space, the script stops after deploying the structure: deploy the taxonomy file (a vocabulary limited to this structure can only be created once the structure exists), then run the file again.
- Every structure is offered in the CMS "New" menu of its section (Contents or Files), so editors can add items in the CMS. Items the script saves are published at once.
- Every structure keeps versions of its items, as structures made in the CMS structure builder do: editors see an item's version history and can compare and restore versions. Each save of an item, by the script or an editor, adds a version.
- Guests can read an item by its id and list the Space's approved items, `/o/c/<plural>/scopes/<Space ERC>/approved` (custom elements use this path for public lists); each guest sees only the items they may view. The plain list, `/o/c/<plural>/scopes/<Space ERC>`, stays closed to guests (403), because it would also show them drafts. Data sets over CMS content read the approved list, so they work on public pages too.

## Guest visibility

`guestView` is a rule on the structure, not a grant on each item: the script gives Liferay's Guest role `VIEW` on the structure's items with the Space's scope (for a file type also `DOWNLOAD_FILE`: without it, guests see the item but its download link is empty). Liferay checks the rule whenever an item is read, so it covers items created later, and removing it hides old and new items again.

- `true` adds the rule, `false` removes it, a missing `guestView` leaves it as it is. Other structures and other roles are not touched.
- A Space closed to signed-in users without a role (`signedInView: false` in the site file) refuses `guestView: true` before anything is deployed: Liferay gives signed-in users every Guest permission, so the Guest rule would show the structure's items to all of them. <!-- skill-rule liferay-content.no-guest-view-in-closed-space -->
- A public Space (`guestView` of the Space in the site file) makes all its content visible to guests. With `guestView: false` in a content file of such a Space, the script keeps the rule and says so: the Space's setting decides.
- The script writes no permission on single items. Guest grants that earlier LDA versions put on the file's items are removed, so they no longer keep items visible after `guestView` is switched off; other roles' item permissions stay as they are.
- With `guestView: true` the script also makes sure guests may call the list of approved items: a default Service Access Policy entry `LDA_GUEST_CMS_LISTS` for that one method (Liferay answers 403 to guests before it checks any permission without one). The entry opens the method for the whole instance and grants nothing: item permissions still decide what each guest sees. It is never removed.
- After the deploy, a guest reads every item by its id (and gets each file's download link) and finds every item in the Space's list of approved items; `checkAs` adds checks as demo users.
- A guest with view permission can read an item that is still a draft through the API, by its id. Pages show only approved content.
- Images in `image` fields are Documents and Media files of the Space, not items of the structure, so the rule does not cover them. Images the script uploads are open to guests by Liferay's default. Images that editors add later in the CMS open for guests only when the Space is public (site file). For guests, an image's `link.href` stays empty; use its `fileURL`. <!-- skill-rule liferay-content.guest-images-need-public-space -->
- Items are visible on a site only through a display page template (page-creation skill) or a Collection Display, and only on sites connected to the Space. An item's own URL works only when the site has a display page template for the structure marked as its default (`"default": true` in the layout file); without one the URL returns 404, so every structure whose items need their own page needs that template.
- Success ends with `deployed and verified`. Any other outcome is a failure: report the script's message.
