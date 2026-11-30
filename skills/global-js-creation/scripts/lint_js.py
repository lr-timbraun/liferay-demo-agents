#!/usr/bin/env python3
"""
PLACEHOLDER: planned Global JS client extension linter. Not implemented; performs no checks.

Planned checks (to be built and tested against this skill's own templates):
  - client-extension.yaml and custom.js present
  - descriptor type is globalJS and custom.js is listed under urls
  - balanced braces in custom.js
  - DOM access deferred until the document is ready

Do not reference this script from skills or agents until it is implemented.
The audit (tests/dry_run_audit.py) recognises the marker below and skips it.
"""
import sys

LDA_PLACEHOLDER = True

if __name__ == '__main__':
    print("[LINTER] Global JS client extension linter is a placeholder; no checks performed.")
    sys.exit(0)
