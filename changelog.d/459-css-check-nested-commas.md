### Fixed
- **Global CSS check and selector lists** (`global-css-creation`): `deploy_global_css.py --check` no longer refuses valid rules with a comma inside `:is()`, `:where()`, `:not()`, `:has()` or an attribute value, such as `:where(#wrapper) .agc-prose :is(h1, h2, h3)`. A leading `:is()` list of bare elements without a class of your own is still refused.
