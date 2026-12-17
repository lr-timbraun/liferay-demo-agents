# Fragment Recipes

Tested ways to build parts that many demos need. Read the recipe your spec calls for; SKILL.md, "Recipes", says when. Verified on 2026.Q4.2.

## The Site Header: Sign-In, Sign-Out, Logo, Language
Master pages switch off the Classic theme's own header, which held sign-in and the user menu, so the site's header fragment carries them. <!-- skill-rule create-fragment.site-header -->
- **Sign-in and sign-out:** take the URLs from `themeDisplay`, never a hardcoded link; signing in returns users to the page they came from.
  ```html
  [#if themeDisplay.isSignedIn()]
    <span class="acme-header__user">${themeDisplay.getUser().getFirstName()}</span>
    <a class="acme-header__sign-out" href="${themeDisplay.getURLSignOut()}">${languageUtil.get(locale, "sign-out")}</a>
  [#else]
    <a class="acme-header__sign-in" href="${themeDisplay.getURLSignIn()}">${languageUtil.get(locale, "sign-in")}</a>
  [/#if]
  ```
- **Logo:** an image editable inside a plain link to the site's home page. The master page's layout file sets the logo file (SVG works); Liferay's own site logo setting is not used. <!-- skill-rule create-fragment.header-logo -->
  ```html
  <a class="acme-header__home" href="${themeDisplay.getScopeGroup().getDisplayURL(themeDisplay)}">
    <img class="acme-header__logo" src="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg'/%3E" alt="" data-lfr-editable-id="logo" data-lfr-editable-type="image">
  </a>
  ```
- **Navigation:** a `navigationMenuSelector` field ([FRAGMENT_LFR_CONFIGURATION_TYPES.md](FRAGMENT_LFR_CONFIGURATION_TYPES.md)). <!-- skill-rule create-fragment.header-menu-field -->
- **Language selector:** embed Liferay's widget ("Embedding Widgets" below).

## Embedding Widgets
A fragment embeds a Liferay widget with a widget tag or the runtime macro. The widget renders with its default settings.
- **Widget tags** exist only for these aliases: `nav`, `breadcrumb`, `search-bar`, `site-map`, `categories-nav`, `tags-nav`, `tag-cloud`, `related-assets`, `media-gallery`, `iframe`, `form`, `asset-list`, `web-content`, `rss`. Liferay rejects any other alias, and `deploy_fragments.py` refuses it. `asset-list`, `web-content` and `rss` are legacy widgets: show content with a Collection Display instead. <!-- skill-rule create-fragment.no-legacy-widgets -->
  ```html
  <div class="acme-header__search"><lfr-widget-search-bar></lfr-widget-search-bar></div>
  ```
- **Any other widget** by its portlet id (see the widget catalog of the page-creation skill), e.g. the language selector:
  ```html
  <div class="acme-header__language">
    [@liferay_portlet["runtime"] portletName="com_liferay_site_navigation_language_web_portlet_SiteNavigationLanguagePortlet" /]
  </div>
  ```
- Never embed the Sign-In widget in a header: link to sign-in as above.

## Translations
- **Editables and localized configuration:** the default content is in the site's default language; the page's layout file sets every language (`{"en-US": "...", "de-DE": "..."}`). A `text` configuration field takes per-language values with `"localizable": true`.
- **Fixed interface text** that is neither (a "Sign in" link, a "Read more" label, an empty-state message): use Liferay's own translation key where one exists, `${languageUtil.get(locale, "read-more")}`, which renders "Read More" and "Weiterlesen". Otherwise make the text an editable.
- `fragment.json` and configuration labels have one value, in the site's default language. <!-- skill-rule create-fragment.one-name -->

## Clickable Cards
Editables cannot sit inside a link editable. To make a whole card clickable, put a link editable with Clay's `stretched-link` last in the card: it stretches over the nearest positioned ancestor, so a click anywhere on the card follows the link, while the title and text stay editables.
```html
<article class="acme-card card position-relative">
  <img class="card-img-top" src="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg'/%3E" alt="" data-lfr-editable-id="image" data-lfr-editable-type="image">
  <div class="card-body">
    <h3 class="card-title" data-lfr-editable-id="title" data-lfr-editable-type="text">Smart metering</h3>
    <p class="card-text" data-lfr-editable-id="text" data-lfr-editable-type="text">Read your meter from your phone.</p>
    <a class="stretched-link" href="#" data-lfr-editable-id="link" data-lfr-editable-type="link">Learn more</a>
  </div>
</article>
```
In a Collection Display, the page maps the link to each item's display page.

## Formatted Dates
- A date the page maps from a content item or object field: a `date-time` editable; the layout file sets the field and the Java date pattern.
- A date from an API: `${(item.dateCreated?datetime.iso?string("dd.MM.yyyy"))!''}` ([FRAGMENT_API_CALLS_FREEMARKER.md](FRAGMENT_API_CALLS_FREEMARKER.md), "Dates").
