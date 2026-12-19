#!/usr/bin/env python3
"""
Regenerates templates/SWARM_REGISTRY.md from agents-src/*.md.

Run after adding, removing, or changing an agent (its description or Skills Portfolio).
tests/dry_run_audit.py fails while the registry is out of date.
"""

import sys

# Locate the extension's shared library (lib/lda) from wherever this script lives
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import registry


def main():
    content = registry.render()
    path = registry.REGISTRY_PATH
    if path.exists() and path.read_text(encoding="utf-8") == content:
        print(f"{path.relative_to(registry.EXTENSION_ROOT).as_posix()} is up to date.")
        return
    path.write_text(content, encoding="utf-8", newline="\n")
    print(f"Wrote {path.relative_to(registry.EXTENSION_ROOT).as_posix()}.")


if __name__ == "__main__":
    main()
