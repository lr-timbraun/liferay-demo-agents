#!/usr/bin/env python3
"""
Runs the visual and UX checks on one Liferay page as a persona, a guest or the admin: exactly one H1, no repeated
heading, WCAG AA text contrast, equal card heights in a row, gaps between cards, alignment with neighbouring blocks.

  python <skill_dir>/scripts/check_page.py <url or path> [--as <persona email|admin|guest>]
         [--allow <check,...>] [--shot <png>]

Run it from the workspace root. Each finding names its check, the element (CSS selector) and what is wrong; the
screenshot (by default tests/receipts/checks/<time>.png, the whole page) outlines every element found in magenta.
--allow skips checks by id (h1, headings, contrast, heights, gaps, alignment) for a deviation the User accepted.
The page's errors (error messages, failed API calls, script errors) are reported too. Exit code 0 when the page
passes, 1 when anything was found.
"""

import argparse
import datetime
import sys
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import ux_checks
from lda.browser import Browser, BrowserError, errors_on_page


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("url", help="page path (e.g. /web/acme) or absolute URL")
    parser.add_argument("--as", dest="user", default="guest", help="persona email address, admin or guest")
    parser.add_argument("--allow", default="", help="checks to skip, comma-separated: " + ", ".join(ux_checks.CHECKS))
    parser.add_argument("--shot", help="screenshot path (default tests/receipts/checks/<time>.png)")
    args = parser.parse_args()
    allow = [a.strip() for a in args.allow.split(",") if a.strip()]
    unknown = [a for a in allow if a not in ux_checks.CHECKS]
    if unknown:
        sys.exit(f"Error: unknown check(s) {', '.join(unknown)}; checks are {', '.join(ux_checks.CHECKS)}")
    shot = args.shot or f"tests/receipts/checks/{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
    try:
        with Browser() as browser:
            session = browser.open(args.user)
            start = session.mark()
            session.goto(args.url)
            findings = ux_checks.run(session, allow)
            errors = errors_on_page(session, start)
            path = ux_checks.highlight(session, shot)
            url = session.page.url
            session.close()
    except BrowserError as error:
        sys.exit(f"Error: {error}")
    for finding in findings:
        print(f"{finding['check']}: {finding['message']}\n    at {finding['selector']}")
    for error in errors:
        print(f"error: {error}")
    print(f"Screenshot: {path}" + (" (findings outlined in magenta)" if findings else ""))
    if findings or errors:
        print(f"FAILED: {len(findings)} finding(s), {len(errors)} error(s) on {url}")
        sys.exit(1)
    print(f"OK: {url} passes the visual and UX checks" + (f" (skipped: {', '.join(allow)})" if allow else ""))


if __name__ == "__main__":
    main()
