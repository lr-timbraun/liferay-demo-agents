# Guide: Reading Web Pages and PDFs

A web fetch sees the bytes a server sends. Two kinds of sources need more:

- **Pages rendered in the browser:** a single-page app sends an almost empty HTML shell, and JavaScript fills in the content. A web fetch returns the shell: a title, a script tag, a sentence such as "You need to enable JavaScript".
- **PDFs:** their text is compressed. A web fetch returns binary data (`%PDF-1.7`, `stream`, `FlateDecode`) or nothing useful.

`read_page.py` reads both:

```bash
python <skill_dir>/scripts/read_page.py https://www.example.com/products              # rendered text
python <skill_dir>/scripts/read_page.py https://www.example.com/products --html -o liferay/input/products.html
python <skill_dir>/scripts/read_page.py https://www.example.com/annual-report.pdf -o liferay/input/annual-report.txt
python <skill_dir>/scripts/read_page.py liferay/input/brochure.pdf                    # a PDF the User supplied
```

- A web page opens in a headless browser; the script waits until it has rendered and returns its text, or with `--html` its rendered HTML (the literal markup and classes a site copy needs).
- A PDF (a `.pdf` URL, a URL that answers with a PDF, or a local `.pdf` file) is read with pypdf, page by page (`--- page N ---`).
- `-o` writes the result to a file and prints one line; `--max-chars` shortens what is printed.
- A result with almost no text is reported (exit code 1): the page may need a sign-in, a cookie banner may cover it, or the PDF holds only scanned images. Tell the User instead of guessing the content.

**When to switch:** use a web fetch first for ordinary pages. When it returns binary data, an almost empty page, or a page that says it needs JavaScript, read the same URL with `read_page.py`. For a PDF, use `read_page.py` directly.
