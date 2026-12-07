# Site File Reference

A site file describes one site and the Spaces it uses. `scripts/deploy_site.py` creates or updates them by external reference code, connects the Spaces to their sites, and reads everything back to verify it. Write the file to `liferay/sites/<site-slug>/site.json`; the example is `templates/site.json`.

Text values (names, descriptions) are a plain string in the default language or a map per language: `{"en-US": "Acme Newsroom", "de-DE": "Acme Pressebereich"}`. Language codes use the `en-US` form.

## `site`

| Property | Required | Description |
| --- | --- | --- |
| `erc` | yes | Site ERC: uppercase letters, digits, `_`. Never `L_...` (reserved for Liferay's own sites). |
| `name` | yes | Text value; must include the default language. |
| `description` | no | Text value. |
| `friendlyUrl` | yes | Path such as `/acme`; pages open at `/web/acme/<page>`. Lowercase letters, digits, `-`. Set it once: every page and item URL contains it. |
| `membershipType` | no | `private` (default; administrators add members), `restricted` (users request membership) or `open` (anyone may join). |
| `defaultLanguage` | yes | e.g. `en-US`. |
| `languages` | yes | Every language the site offers, including the default. The script always sets them explicitly: a site that inherits its languages from the instance can report a wrong default language, which later breaks page deployment. |
| `virtualHost` | no | A hostname for the site's public pages, e.g. `acme.demo`. That host then opens the site at `/`, with pages at `/<page>` instead of `/web/acme/<page>`. `""` removes the hostname; leave the property out to keep the current one. A hostname can belong to only one site. It must also resolve to Liferay (through DNS or the hosts file, and the LDM proxy), otherwise the browser can't reach it. |

## `spaces`

One entry per Space the site uses.

| Property | Required | Description |
| --- | --- | --- |
| `erc` | yes | Space ERC. |
| `create` | no | `true` (default): this file creates and updates the Space. `false`: the Space is created by another site's file; this file only connects it (the script stops if it does not exist yet). Every Space is created by exactly one site file. |
| `name`, `description` | created Spaces | Text values. |
| `friendlyUrl` | created Spaces | Path such as `/acme-newsroom`. It is part of every CMS item URL: `/web/<site>/<structure URL separator>/<space friendly URL>/<item URL title>`. Set it once. |
| `defaultLanguage`, `languages` | created Spaces | The Space's content languages. |
| `connectedSites` | no | `[{"site": "<site ERC>", "searchable": true}]`: the sites whose pages show the Space's content. Default: only this file's site, searchable. A site's pages can only show items from Spaces connected to it. |

Space members and roles are not part of the site file: they are set in the users file, after the users exist.

## `designLibraries`

One entry per design library the site uses. A design library holds the custom fragment sets (deployed by the fragment-agent with `deploy_fragments.py`); pages of connected sites use them.

| Property | Required | Description |
| --- | --- | --- |
| `erc` | yes | Design library ERC, e.g. `ACME_DESIGN`. Each fragment set's `collection.json` names it as `designLibrary`. |
| `create` | no | `true` (default) or `false` (another site file creates it; this file only connects it). |
| `name`, `description` | created libraries | Text values in the site's languages. |
| `connectedSites` | no | `[{"site": "<site ERC>"}]`: the sites whose pages use the library's fragments. Default: only this file's site. |

## Behavior

- Running the same file again updates the site and its Spaces in place; nothing is duplicated.
- A Space's type is always `Space`; a design library's is `DesignLibrary`.
- Success ends with `deployed and verified` and the site URL. Any other outcome is a failure: report the script's message.
