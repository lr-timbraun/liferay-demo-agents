#!/usr/bin/env python3
"""
PLACEHOLDER: planned Global CSS client extension linter. Not implemented; performs no checks.

Planned checks (to be built and tested against this skill's own templates):
  - client-extension.yaml and custom.css present
  - descriptor type is globalCSS and custom.css is listed under urls
  - balanced braces in custom.css
  - selectors scoped under a site-specific wrapper (no raw global element selectors)

Do not reference this script from skills or agents until it is implemented.
The audit (tests/dry_run_audit.py) recognises the marker below and skips it.
"""
import sys

LDA_PLACEHOLDER = True

if __name__ == '__main__':
    print("[LINTER] Global CSS client extension linter is a placeholder; no checks performed.")
    sys.exit(0)
