"""Shared Python library for Liferay Demo Agents scripts.

Scripts inside the extension import it with the standard header:

    from pathlib import Path
    sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
    from lda import env

Importing lda also switches the console output to UTF-8, so non-ASCII text (arrows, umlauts, Liferay messages) cannot
crash a script on a Windows console, and prints which LDA copy runs (to stderr, once), so a stale plugin copy shows
up at once. Set LDA_QUIET=1 to suppress that line.
"""

import os
import sys

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

if not os.environ.get("LDA_QUIET"):
    from lda import version as _version

    print(_version.describe(), file=sys.stderr)
    os.environ["LDA_QUIET"] = "1"  # child processes of this script stay quiet
