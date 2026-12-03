#!/usr/bin/env python3
"""
PLACEHOLDER: planned Page Fragment linter. Not implemented; performs no checks.

Planned checks (to be built and tested against this skill's own templates):
  - fragment folder sits directly in its collection folder: liferay/fragments/<collection>/<fragment>/ (no fragments/ subfolder)
  - mandatory files present (fragment.json, configuration.json, index.html, index.css, index.js)
  - fragment.json and configuration.json parse, with cssPath/configurationPath set
  - balanced braces in index.css and index.js
  - every index.css selector scoped under the fragment's wrapper class

Do not reference this script from skills or agents until it is implemented.
The audit (tests/dry_run_audit.py) recognises the marker below and skips it.
"""
import sys

for _stream in (sys.stdout, sys.stderr):  # UTF-8 console output, also on Windows
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")


LDA_PLACEHOLDER = True

if __name__ == '__main__':
    print("[LINTER] Page Fragment linter is a placeholder; no checks performed.")
    sys.exit(0)
