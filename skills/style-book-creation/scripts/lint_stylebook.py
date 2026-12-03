#!/usr/bin/env python3
"""
PLACEHOLDER: planned Style Book linter. Not implemented; performs no checks.

Planned checks (to be built and tested against this skill's own templates):
  - style-book.json and frontend-tokens-values.json present and parse
  - style-book.json has the keys Liferay's importer requires
  - color token values are valid hex colors

Do not reference this script from skills or agents until it is implemented.
The audit (tests/dry_run_audit.py) recognises the marker below and skips it.
"""
import sys

for _stream in (sys.stdout, sys.stderr):  # UTF-8 console output, also on Windows
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")


LDA_PLACEHOLDER = True

if __name__ == '__main__':
    print("[LINTER] Style Book linter is a placeholder; no checks performed.")
    sys.exit(0)
