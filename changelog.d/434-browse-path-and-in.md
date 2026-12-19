### Fixed
- **Page paths in Git Bash on Windows** (`browser-use`): a page path such as `/web/acme/claims` that Git Bash rewrote into a path under its install folder no longer opens Liferay's 404 page; the browser scripts recover the path and print a note (set `MSYS_NO_PATHCONV=1` or pass a full URL to avoid it).
- **`browse.py --in` with a selector that matches nothing** (`browser-use`): prints a message that `--in` takes a CSS selector and exits 1, instead of waiting 15 seconds and ending in a traceback.
