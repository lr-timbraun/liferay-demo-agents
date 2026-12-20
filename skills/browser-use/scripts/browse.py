#!/usr/bin/env python3
"""
Opens a Liferay page as a persona, a guest or the admin, runs actions on it, checks expectations, and prints a
short outline of the page (headings, links, buttons, fields, open dialogs, by role and name) with a screenshot.

  python <skill_dir>/scripts/browse.py <url or path> [--as <persona email|admin|guest>]
         [--do '<JSON action or list>'] [--expect '<JSON expectation or list>'] [--checks]
         [--shot <png>] [--full-page] [--full-outline] [--in <css>] [--urls]

Run it from the workspace root. Actions and expectations use the vocabulary of references/UI_LIBRARY.md, the same
as scene test files, so a step that works here can go into a scene file unchanged. Examples:

  browse.py /web/acme --as anna.berger@acme-industries.com
  browse.py /web/acme/claims --as anna.berger@acme-industries.com --do '[{"click": "New Claim"}]' --expect '{"text": "New Claim"}'
  browse.py / --as admin --do '{"menu": ["Control Panel", "Roles"]}'
  browse.py --setup        only check that Playwright, Chromium and pypdf are installed

--checks also runs the visual and UX checks (check_page.py). The screenshot goes to --shot, by default
tests/receipts/browse/<time>.png. Exit code 0 when every action ran and every expectation and check held, 1
otherwise; the outline is printed either way, so a failed action shows what the page offers instead.
"""

import argparse
import datetime
import json
import sys
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import ux_checks
from lda.browser import Browser, BrowserError, errors_on_page, setup_problems


def as_list(text, what):
    if not text:
        return []
    try:
        value = json.loads(text)
    except ValueError as error:
        sys.exit(f"Error: --{what} is not valid JSON ({error})")
    return value if isinstance(value, list) else [value]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("url", nargs="?", default="/", help="page path (e.g. /web/acme) or absolute URL")
    parser.add_argument("--as", dest="user", default="guest", help="persona email address, admin or guest")
    parser.add_argument("--do", help="JSON action or list of actions")
    parser.add_argument("--expect", help="JSON expectation or list of expectations")
    parser.add_argument("--checks", action="store_true", help="also run the visual and UX checks")
    parser.add_argument("--shot", help="screenshot path (default tests/receipts/browse/<time>.png)")
    parser.add_argument("--full-page", action="store_true", help="screenshot of the whole page, not the viewport")
    parser.add_argument("--full-outline", action="store_true", help="outline with Liferay's control and product menus")
    parser.add_argument("--in", dest="within", help="outline only this part of the page (CSS selector)")
    parser.add_argument("--urls", action="store_true", help="show link URLs in the outline")
    parser.add_argument("--no-outline", action="store_true", help="print no outline")
    parser.add_argument(
        "--setup", action="store_true", help="only check that Playwright, Chromium and pypdf are installed"
    )
    args = parser.parse_args()
    if args.setup:
        problems = setup_problems()
        for what, command in problems:
            print(f"MISSING: {what}: {command}")
        print(
            "OK: Playwright, Chromium and pypdf are installed."
            if not problems
            else "Install what is missing, then check again."
        )
        sys.exit(1 if problems else 0)
    actions, expectations = as_list(args.do, "do"), as_list(args.expect, "expect")
    shot = args.shot or f"tests/receipts/browse/{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
    failed = False
    try:
        with Browser() as browser:
            session = browser.open(args.user)
            start = session.mark()
            session.goto(args.url)
            try:
                session.run(actions)
                if actions:
                    print(f"OK: {len(actions)} action(s) ran")
            except (LookupError, ValueError, BrowserError) as error:
                print(f"FAILED: {error}")
                failed = True
            if not failed:
                for problem in session.expect(expectations, since=start):
                    print(f"FAILED: {problem}")
                    failed = True
                if expectations and not failed:
                    print(f"OK: {len(expectations)} expectation(s) hold")
            for note in session.dialog_notes(start):
                print(f"NOTE: {note}")
            if args.checks:
                findings = ux_checks.run(session)
                for finding in findings:
                    print(f"CHECK {finding['check']}: {finding['message']} ({finding['selector']})")
                failed = failed or bool(findings)
                if not findings:
                    print("OK: visual and UX checks passed")
            errors = errors_on_page(session, start)
            if errors:
                print("Page errors: " + "; ".join(errors[:5]))
            print(f"Screenshot: {session.screenshot(shot, full_page=args.full_page)}")
            if not args.no_outline:
                if args.within:
                    part = session.page.locator(args.within)
                    try:
                        matches = part.count()
                    except Exception:  # Playwright's Error for a selector it can't parse: same message as no match
                        matches = 0
                    if matches:
                        print(f"URL: {session.page.url}\n## {args.within}")
                        print(part.first.aria_snapshot())
                    else:
                        # The outline prints ARIA roles (- main:), but --in takes CSS: Liferay's main region is no <main>
                        print(
                            f"FAILED: --in '{args.within}' matches nothing on {session.page.url} "
                            "(--in takes a CSS selector such as '#main-content', not a role from the outline)"
                        )
                        failed = True
                else:
                    print(session.outline(full=args.full_outline, urls=args.urls))
            session.close()
    except BrowserError as error:
        sys.exit(f"Error: {error}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
