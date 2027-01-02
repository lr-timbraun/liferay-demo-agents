# Instance File Reference

The instance file (`liferay/instance.json`) holds settings for the whole Liferay instance rather than for one site. Deploy it with `scripts/deploy_instance_settings.py`. A demo has at most one instance file, and the main Site & Space spec states its values. <!-- skill-rule space-site-management.one-instance-file -->

The demo's main site uses it so that the instance's own URL behaves like that site: `/` opens its home page, signing in lands on its pages and signing out returns to it. Don't give the main site the instance's hostname as `virtualHost` for this: that hostname belongs to the instance, and the site script refuses it. <!-- skill-rule space-site-management.instance-routes-main-site -->

```json
{"name": "Acme Group", "homeUrl": "/web/acme/home", "landingPage": "/web/acme/dashboard", "logoutPage": "/web/acme/home"}
```

| Property | Description |
| --- | --- |
| `homeUrl` | Where `/` goes on the instance's own hostname, e.g. `/web/acme/home`: Liferay shows that page at `/`. `""` resets it to Liferay's default, the Guest site. Needs `name`. |
| `name` | The instance name, shown at the end of every page title and in e-mails, e.g. `Acme Group`. Needs `homeUrl`: Liferay sets both in one call. It must differ from the name of every site and Space (Liferay refuses it; the script checks this first). <!-- skill-rule space-site-management.instance-name-unique --> |
| `landingPage` | Where every user lands after signing in, e.g. `/web/acme/dashboard`. `""` resets it to Liferay's default, the page the user came from. |
| `logoutPage` | Where every user lands after signing out, e.g. `/web/acme/home`. `""` resets it to Liferay's default. |

Set at least one property. A property you leave out keeps its current value.

## Behavior

- Only the keys in the file change. All other instance settings stay as they are.
- Setting `homeUrl` and `name` also clears the instance's legal details (legal name, ID, type, SIC code, ticker symbol, industry, type and size), which a demo instance doesn't use. Liferay's only call for the home URL writes them too and doesn't report their current values. The virtual host, mail domain and logo stay as they are.
- Liferay can't read these settings back remotely, so the script checks what a guest sees instead: each page responds, and `/` shows the `homeUrl` page with `name` at the end of its title. A page that doesn't exist yet only gives a warning, because pages are usually built after the site. To get a clean check, deploy the file again once the pages exist. `--verify` makes the same checks without saving anything and fails when a page answers 404 or `/` shows something else; for the landing and logout pages it cannot tell whether the stored values are still the file's.
- Liferay has no headless API for these settings, so the script uses JSON-WS (`company/update-preferences`, `company/remove-preferences`, `company/update-company`).

## Not Covered

- **Site logo and "show site name":** there is no headless API for them (the site's `logo` is read-only), and Liferay's site logo rejects SVG files ("Unsupported image type", verified on 2026.Q4.2). Put the logo in the site's header fragment instead: an image editable that the master page's layout file sets from the logo file. The page script uploads it, SVG included. <!-- skill-rule space-site-management.no-site-logo -->
- **Site default Style Book and site-wide global CSS/JS:** set them on the master page in its layout file. Every page that uses the master gets them. <!-- skill-rule space-site-management.style-book-on-master-page -->
