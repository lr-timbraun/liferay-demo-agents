#!/usr/bin/env python3
"""
Generates the Claude Code and Gemini CLI agent files and orchestrator addenda from agents-src/ and profiles/.

Run after changing anything in agents-src/ or profiles/; never edit the generated files by hand.
See lib/lda/agent_build.py for the source and output layout.

  python scripts/build-agents.py           write the generated files
  python scripts/build-agents.py --check   exit 1 if any generated file is out of date
"""

import argparse
import sys
from pathlib import Path

# Locate the extension's shared library (lib/lda) from wherever this script lives
sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import agent_build


def main():
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument("--check", action="store_true", help="only report generated files that are out of date")
    args = parser.parse_args()
    root = agent_build.EXTENSION_ROOT
    try:
        if args.check:
            stale = agent_build.stale_outputs()
            for path in stale:
                print(f"out of date: {path.relative_to(root).as_posix()}")
            if stale:
                sys.exit("Run python scripts/build-agents.py to regenerate.")
            print("All generated agent files are up to date.")
            return
        written, removed = agent_build.write_outputs()
    except agent_build.BuildError as error:
        sys.exit(f"Error: {error}")
    for path in written:
        print(f"Wrote {path.relative_to(root).as_posix()}")
    for path in removed:
        print(f"Removed {path.relative_to(root).as_posix()} (no source in agents-src/)")
    if not written and not removed:
        print("All generated agent files are up to date.")


if __name__ == "__main__":
    main()
