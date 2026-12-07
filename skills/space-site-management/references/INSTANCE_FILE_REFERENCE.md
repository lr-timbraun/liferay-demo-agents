# Instance File Reference

The instance file (`liferay/instance.json`) holds settings for the whole Liferay instance rather than for one site. Deploy it with `scripts/deploy_instance_settings.py`. A demo has at most one instance file, and the main Site & Space spec states its values.

```json
{"landingPage": "/web/acme/dashboard", "logoutPage": "/web/acme"}
```

| Property | Description |
| --- | --- |
| `landingPage` | Where every user lands after signing in, e.g. `/web/acme/dashboard`. `""` resets it to Liferay's default, the page the user came from. |
| `logoutPage` | Where every user lands after signing out, e.g. `/web/acme`. `""` resets it to Liferay's default. |

Set at least one property. A property you leave out keeps its current value.

## Behavior

- Only the keys in the file change. All other instance settings stay as they are.
- Liferay can't read these settings back remotely, so the script checks that each page responds instead. A page that doesn't exist yet only gives a warning, because pages are usually built after the site. To get a clean check, deploy the file again once the pages exist.
- Liferay has no headless API for these settings, so the script uses JSON-WS (`company/update-preferences`, `company/remove-preferences`).

## Not Covered

- **Home URL** (where `/` goes): Liferay's only remote call for it also overwrites the instance name and legal details, and those can't be read back first. Instead, give the site a `virtualHost` in the site file so a hostname opens the site directly.
- **Site logo and "show site name":** there is no safe remote call. Set them in the UI if the demo needs them.
- **Site default Style Book and site-wide global CSS/JS:** set them on the master page in its layout file. Every page that uses the master gets them.
