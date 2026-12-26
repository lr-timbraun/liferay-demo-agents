"""LDM versions: parsing, the installed version and the range LDA supports (lda.requirements MIN_LDM_VERSION and
TESTED_LDM_VERSION; policy in COMPATIBILITY.md, "Supported LDM versions").

  python "<extension_root>/lib/lda/ldm_version.py"   The minimum, tested and installed LDM versions (for /lda:init).
"""

import re
import subprocess
import sys
from pathlib import Path

if not __package__:  # run as a script: make the lda package importable
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lda.ldm import command as ldm_command  # noqa: E402
from lda.requirements import MIN_LDM_VERSION, TESTED_LDM_VERSION  # noqa: E402

# A release version: `2.27.4`, `v2.27.4`, `ldm 2.27.4`. Pre-releases (`2.27.4-pre.1`) don't count as releases.
_PATTERN = re.compile(r"(?:^|[\sv])(\d+)\.(\d+)\.(\d+)(-[0-9A-Za-z.]+)?")


def parse(text):
    """The release version in `text` as a tuple (2, 27, 4), or None when there is none or it is a pre-release."""
    match = _PATTERN.search(str(text or "").strip())
    if not match or match.group(4):
        return None
    return tuple(int(part) for part in match.groups()[:3])


def parse_installed(text):
    """The version an installed LDM reports, pre-releases included: ((2, 28, 1), "pre.2"), ((2, 28, 0), "") for a
    release, or None when `text` holds no version."""
    match = _PATTERN.search(str(text or "").strip())
    if not match:
        return None
    return tuple(int(part) for part in match.groups()[:3]), (match.group(4) or "").lstrip("-")


def label(version, pre=""):
    return ".".join(str(part) for part in version) + (f"-{pre}" if pre else "")


MINIMUM = parse(MIN_LDM_VERSION)
TESTED = parse(TESTED_LDM_VERSION)


def installed():
    """The installed LDM version from `ldm --version` as parse_installed gives it, and a reason when it can't be
    read: ((version, pre), "") or (None, reason)."""
    try:
        result = subprocess.run(ldm_command("--version"), capture_output=True, text=True, timeout=60)
    except FileNotFoundError:
        return None, "ldm is not on PATH"
    except subprocess.TimeoutExpired:
        return None, "`ldm --version` did not answer within 60 seconds"
    version = parse_installed(result.stdout) or parse_installed(result.stderr)
    if version is None:
        output = (result.stdout or result.stderr).strip().splitlines()
        return None, f"`ldm --version` printed {output[-1]!r}" if output else "`ldm --version` printed nothing"
    return version, ""


def assess(version, pre=""):
    """("ok" | "old" | "pre" | "newer", message) for an installed LDM version. A pre-release comes before its
    release: 2.28.1-pre.2 meets a minimum of 2.28.0, 2.28.0-pre.3 does not."""
    if version < MINIMUM or (pre and version == MINIMUM):
        return "old", (
            f"LDM {label(version, pre)} is older than LDA needs ({MIN_LDM_VERSION} or newer): update it with "
            "`ldm upgrade -y`"
        )
    if pre:
        return "pre", (
            f"LDM {label(version, pre)} is a pre-release; LDA was tested with {TESTED_LDM_VERSION}: it should work, "
            "but it is untested"
        )
    if version > TESTED:
        return "newer", (
            f"LDM {label(version)} is newer than the version LDA was tested with ({TESTED_LDM_VERSION}); it should "
            "work, but it is untested"
        )
    return "ok", f"LDM {label(version)} is supported"


def compatibility_problems(text):
    """Where the "Supported LDM versions" section of COMPATIBILITY.md names other versions than MIN_LDM_VERSION and
    TESTED_LDM_VERSION. An empty list when they match."""
    section = re.search(r"^## Supported LDM versions\s*$(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    if not section:
        return ["no '## Supported LDM versions' section"]
    problems = []
    for name, wanted in (("Minimum", MIN_LDM_VERSION), ("Tested", TESTED_LDM_VERSION)):
        row = re.search(rf"^\|\s*{name}\b[^|]*\|\s*([^|]+?)\s*\|", section.group(1), re.MULTILINE)
        if not row:
            problems.append(f"'Supported LDM versions' has no '{name}' row")
        elif parse(row.group(1)) != parse(wanted):
            problems.append(f"'Supported LDM versions' {name} is {row.group(1)}, lib/lda/requirements.py has {wanted}")
    return problems


def main():
    print(f"LDM versions LDA supports (COMPATIBILITY.md): minimum {MIN_LDM_VERSION}, tested {TESTED_LDM_VERSION}")
    version, reason = installed()
    if version is None:
        print(f"Installed: unknown ({reason})")
        return 1
    state, message = assess(*version)
    print(f"Installed: {label(*version)}. {message}.")
    return 1 if state == "old" else 0


if __name__ == "__main__":
    sys.exit(main())
