#!/usr/bin/env python3
"""Runs every check a pull request needs, each as its own step, and ends with one verdict.

  python scripts/check.py           all checks (the pre-push hook runs this)
  python scripts/check.py --fast    without the unit tests

Steps: the structural audit (strict), Ruff lint, Ruff format check, the unit tests and the changelog check. Every
step runs, also after an earlier one failed, so one run shows every problem. A failed step prints the end of its
output. The last line is "CHECKS PASSED" or "CHECKS FAILED: <step>, ..."; the exit code is 1 when any step failed.

Run it from anywhere in the clone or a worktree. Never pipe a check's output through another command to shorten it:
the pipe's exit code is the last command's, so a failure goes unnoticed (#490).
"""

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

# Step output can hold any character; a Windows console's code page cannot print all of them.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
TAIL = 25  # lines of a failed step's output to show


def steps(fast=False):
    """(name, command, unit tests?) of every check, in the order CI's jobs run them."""
    python = sys.executable
    checks = [
        ("audit", [python, "tests/dry_run_audit.py", "--strict"], False),
        ("lint", [python, "-m", "ruff", "check", "."], False),
        ("format", [python, "-m", "ruff", "format", "--check", "."], False),
        ("unit tests", [python, "-m", "pytest", "tests/unit", "-q"], True),
        ("changelog", [python, "scripts/changelog.py", "--check"], False),
    ]
    return [check for check in checks if not (fast and check[2])]


def summary(output):
    """The line that says how a step ended: its own summary line, else its last line."""
    lines = [line.strip() for line in output.splitlines() if line.strip() and not line.startswith("LDA ")]
    for pattern in (r"^SUMMARY:", r"\d+ (passed|failed|error)", r"^(OK|All checks passed|\d+ files? )"):
        found = [line for line in lines if re.search(pattern, line)]
        if found:
            return found[-1]
    return lines[-1] if lines else "(no output)"


def clean_environment():
    """This process's environment without Git's GIT_* variables. Git sets GIT_DIR and others for a hook; a check
    that runs git in a temporary folder (a unit test) would otherwise change the repository being pushed (#490)."""
    return {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}


def run(checks, cwd=ROOT, out=print):
    """Runs every check; returns the names of the failed ones."""
    failed = []
    env = clean_environment()
    for name, command, _ in checks:
        try:
            result = subprocess.run(
                command, cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace"
            )
            output, code = result.stdout + result.stderr, result.returncode
        except OSError as error:
            output, code = f"cannot run {command[0]}: {error}", 1
        if "No module named ruff" in output or "No module named pytest" in output:
            output += "\nInstall the dev tools: python -m pip install -r requirements-dev.txt"
        line = summary(output)
        if code == 0:
            out(f"ok      {name}: {line}")
            continue
        failed.append(name)
        out(f"FAILED  {name} (exit code {code}): {line}")
        for text in output.rstrip().splitlines()[-TAIL:]:
            out(f"        | {text}")
    return failed


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--fast", action="store_true", help="skip the unit tests")
    args = parser.parse_args()
    failed = run(steps(args.fast))
    if failed:
        print(f"CHECKS FAILED: {', '.join(failed)}")
        sys.exit(1)
    print("CHECKS PASSED" + (" (unit tests skipped: --fast)" if args.fast else ""))


if __name__ == "__main__":
    main()
