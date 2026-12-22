#!/usr/bin/env python3
"""
Reads a source that a plain web fetch gets wrong (#37): a page rendered in the browser by JavaScript (a fetch sees an
almost empty HTML shell), or a PDF (a fetch sees compressed binary data).

  python <skill_dir>/scripts/read_page.py <url or file> [-o <file>] [--html] [--max-chars N]

A URL is opened in a headless browser and its text is read once the page has rendered; --html returns the rendered
HTML instead (the literal markup and classes, e.g. to copy a site). A PDF (a .pdf URL, a URL that answers with a PDF,
or a local .pdf file) is downloaded and its text extracted with pypdf, page by page. The text goes to the console, or
to -o. A result with almost no text is reported: the page may need a sign-in, a cookie banner may cover it, or the
PDF is scanned (images only). Exit code 0 when text was read, 1 otherwise.
"""

import argparse
import io
import re
import sys
import tempfile
import urllib.request
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import tls
from lda.browser import Browser, BrowserError

THIN = 200  # characters: less than this is reported as a nearly empty result
USER_AGENT = "Mozilla/5.0 (compatible; LDA research)"


def pdf_text(data):
    """The text of a PDF, page by page."""
    try:
        from pypdf import PdfReader
    except ImportError:
        sys.exit("Error: pypdf is not installed: python -m pip install pypdf")
    reader = PdfReader(io.BytesIO(data))
    pages = []
    for number, page in enumerate(reader.pages, 1):
        pages.append(f"--- page {number} ---\n{(page.extract_text() or '').strip()}")
    return "\n\n".join(pages)


def fetch(url):
    """(content type, bytes) of a URL."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    context = tls.context_for(url)  # the local LDM host against mkcert's root CA, other sites the normal way
    with urllib.request.urlopen(request, timeout=60, context=context) as response:
        return response.headers.get("Content-Type", ""), response.read()


def is_pdf_url(url):
    if url.lower().split("?")[0].endswith(".pdf"):
        return True
    try:
        request = urllib.request.Request(url, method="HEAD", headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=20) as response:
            return "pdf" in response.headers.get("Content-Type", "").lower()
    except Exception:
        return False


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("source", help="a URL, or a local PDF file")
    parser.add_argument("-o", "--output", help="write the result to this file instead of the console")
    parser.add_argument("--html", action="store_true", help="the rendered HTML instead of the text (web pages)")
    parser.add_argument("--max-chars", type=int, default=0, help="print at most this many characters (0: all)")
    args = parser.parse_args()
    source = args.source
    kind = "text"
    try:
        if not re.match(r"^https?://", source, re.I):
            path = Path(source)
            if not path.is_file() or path.suffix.lower() != ".pdf":
                sys.exit("Error: give a URL (http or https) or a local .pdf file")
            result, kind = pdf_text(path.read_bytes()), "PDF text"
        elif is_pdf_url(source):
            _, data = fetch(source)
            result, kind = pdf_text(data), "PDF text"
        else:
            with Browser(root=tempfile.gettempdir()) as browser:
                session = browser.open("guest")
                session.goto(source)
                result = session.page.content() if args.html else session.page.locator("body").inner_text()
                kind = "rendered HTML" if args.html else "rendered text"
                session.close()
    except BrowserError as error:
        sys.exit(f"Error: {error}")
    except Exception as error:
        sys.exit(f"Error: cannot read {source}: {error}")
    words = len(re.sub(r"<[^>]+>", " ", result).split())
    if args.output:
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        Path(args.output).write_text(result, encoding="utf-8")
        print(f"Wrote {kind} of {source} to {Path(args.output).as_posix()} ({len(result)} characters, {words} words)")
    else:
        print(result[: args.max_chars] if args.max_chars else result)
    if len(re.sub(r"\s+", "", re.sub(r"<[^>]+>", "", result))) < THIN:
        print(
            f"Warning: {source} gave almost no text: it may need a sign-in, a cookie banner may cover it, or the "
            "PDF holds only images",
            file=sys.stderr,
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
