# Editables and Drop Zones

An editable is an element of the fragment whose content the page sets: its layout file fills it by the editable id (page-creation skill), with a fixed value per language or a field mapped from a content item or object entry. These are the types a layout file can fill; `deploy_fragments.py` refuses others (such as `action`). Verified on 2026.Q4.2. <!-- skill-rule create-fragment.editable-types -->

- `data-lfr-editable-id` is unique within the fragment, case-sensitive, and stays fixed once pages use it: a renamed id shows its default on every page until their layout files use the new one. <!-- skill-rule create-fragment.editable-ids-unique -->
- The element's own content is the default: what the fragment shows until a page sets the editable. Write real, short default text, never "Lorem ipsum".
- Editables have no `configuration.json` field. Configuration is for settings (a layout variant, a color, a toggle), editables are for content.
- Editables cannot sit inside a link editable. For a card that is clickable as a whole, see "Clickable Cards" in FRAGMENT_RECIPES.md.

## `text`

Plain text, one line or a few. Any element that holds text.

```html
<h2 class="acme-hero__title" data-lfr-editable-id="title" data-lfr-editable-type="text">Your energy, managed</h2>
```

## `rich-text`

Formatted text (paragraphs, bold, lists, links inside the text).

```html
<div class="acme-hero__body" data-lfr-editable-id="body" data-lfr-editable-type="rich-text">
  <p>One portal for contracts, meter readings and invoices.</p>
</div>
```

## `html`

Raw HTML the page sets, such as an embed code. Prefer `rich-text` for text.

```html
<div class="acme-embed" data-lfr-editable-id="embed" data-lfr-editable-type="html"></div>
```

## `image`

An image the page sets from a Space document or a mapped image field. The default `src` is a neutral placeholder: an inline SVG data URI or an empty value. Fragments carry no image files (`deploy_fragments.py` refuses `[resources:...]`, a `resources/` folder and an image data URI over 1 KB, such as an embedded logo). Give the image a size or `aspect-ratio` in `index.css` so the layout does not jump while it loads.

```html
<img
  class="acme-hero__image"
  src="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 9'%3E%3Crect width='16' height='9' fill='%23e7e7ed'/%3E%3C/svg%3E"
  alt=""
  data-lfr-editable-id="image"
  data-lfr-editable-type="image"
>
```

## `link`

A link whose text and target the page sets: a page, a content item, a document or an external URL. The default `href` is `#`, never a URL into Liferay.

```html
<a class="btn btn-primary" href="#" data-lfr-editable-id="cta" data-lfr-editable-type="link">Request a quote</a>
```

**Icons in a link.** A link text the page sets replaces the whole inner HTML of the link editable: an icon inside it (an inline `<svg>`, an `<i>` or a `<span>`) disappears, and the link shows only the text. A page that sets only the target keeps the fragment's own content, icon included, but then the page cannot change the label. Verified on 2026.Q4.3. So keep the link editable's content plain text and draw the icon in CSS, as a pseudo-element of the link, so it stays part of the clickable link: <!-- skill-rule create-fragment.link-icons -->

```html
<a class="acme-cta" href="#" data-lfr-editable-id="cta" data-lfr-editable-type="link">Request a quote</a>
```

```css
.acme-cta::after {
  content: "";
  display: inline-block;
  width: 1em;
  height: 1em;
  margin-left: 0.25em;
  vertical-align: -0.125em;
  background: currentColor;
  mask: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'%3E%3Cpath d='M6 3l5 5-5 5' fill='none' stroke='black' stroke-width='2'/%3E%3C/svg%3E") center / contain no-repeat;
}
```

The mask takes the link's color, also on hover. An icon that is not part of the link (a decorative symbol before a list of links, for example) can also sit outside the editable, next to it.

## `date-time`

A date the page maps from a content item or object field and formats with a Java date pattern in its layout file (`{"field": "publishDate", "format": "dd.MM.yyyy"}`). The default content is a sample date.

```html
<time class="acme-news__date" data-lfr-editable-id="date" data-lfr-editable-type="date-time">8 December 2026</time>
```

Dates the template reads from an API are formatted in FreeMarker instead (see FRAGMENT_API_CALLS_FREEMARKER.md, "Dates").

## Drop Zones

A drop zone is an area of the fragment that the page fills with other elements (fragments, widgets, containers). `data-lfr-drop-zone-id` names it; pages fill it by that id, and `deploy_fragments.py` refuses a drop zone without one. <!-- skill-rule create-fragment.drop-zone-ids -->

```html
<section class="acme-panel">
  <h2 data-lfr-editable-id="title" data-lfr-editable-type="text">Your account</h2>
  <lfr-drop-zone data-lfr-drop-zone-id="body"></lfr-drop-zone>
</section>
```

A renamed drop zone loses what pages placed in it until their layout files use the new id; an added one stays empty until a layout file fills it.
